"""The cut for other editors (FCPXML, CMX 3600 EDL) from the Deliver page and back."""
import json
import re
import subprocess
import time
import unittest
import urllib.request
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from unittest import mock
from urllib.parse import unquote, urlparse

from tests.page import QUIET, PageTest

CATCH = "(()=>{window.kept=[];const f=URL.createObjectURL;URL.createObjectURL=(b)=>{if(b instanceof Blob&&/text/.test(b.type))b.text().then((t)=>window.kept.push(t));return f.call(URL,b)}})()"


def secs(s):
    return Fraction(s[:-1]) if "/" in s else Fraction(s[:-1])


class Exchange(PageTest):
    def make(self):
        a, b = self.clip("Tom & Jerry's day.mp4"), self.clip("second (1).mp4", "testsrc2=s=1080x1920:r=25")
        music = self.clip("song.mp4", "color=black:s=64x64:r=30", 6)
        f = self.dir / "sign é.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=300x200", "-frames:v", "1", str(f)], check=True, **QUIET)
        pic = self.api("/api/video/studio/media", {"file": str(f)})["media"]["id"]
        pid = self.film([{"media": a, "in": 1, "out": 3}, {"media": b, "in": 0.5, "out": 3.5, "speed": 2}, {"media": pic, "in": 0, "out": 2}],
                        audio=[{"id": "m", "media": music, "start": 0.5, "in": 1, "out": 4, "volume": 0.5}], overlays=[{"id": "o", "media": pic, "start": 2.2, "dur": 1, "in": 0, "x": 0.5, "y": 0.5, "w": 0.4}],
                        marks=[{"id": "k", "t": 2.5, "name": "Here <now>"}])
        pg = self.page(pid, CATCH)
        self.tab(pg, "Deliver")
        return pid, pg

    def press(self, pg, t):
        self.until(pg, f"(()=>{{const x=[...document.querySelectorAll('.dv-cut button')].find(x=>x.textContent.trim()==={json.dumps(t)}&&!x.disabled);x&&x.click();return !!x}})()")
        self.until(pg, "window.kept.length>0")
        return pg.run("window.kept.shift()")

    def bring(self, pg, text, name):
        pg.run("(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()==='File'&&x.getAttribute('role')==='tab'||x.textContent.trim()==='File'&&x.closest('.dv-tabs'));b&&b.click()})()")
        self.until(pg, "[...document.querySelectorAll('.dv-fold>button')].some(x=>x.textContent.trim()==='Timeline for Other Editors')")
        pg.run("(()=>{const x=[...document.querySelectorAll('.dv-fold>button')].find(x=>x.textContent.trim()==='Timeline for Other Editors');if(x.getAttribute('aria-expanded')!=='true')x.click()})()")
        self.until(pg, "!!document.querySelector('input[accept*=\".edl\"]')")
        pg.run(f"(()=>{{const i=document.querySelector('input[accept*=\".edl\"]'),d=new DataTransfer();d.items.add(new File([{json.dumps(text)}],{json.dumps(name)}));i.files=d.files;i.dispatchEvent(new Event('change',{{bubbles:true}}))}})()")

    def test_fcpxml_and_back(self):
        pid, pg = self.make()
        text = self.press(pg, "FCPXML")
        x = ET.fromstring(text)
        self.assertEqual((x.tag, x.get("version"), text.splitlines()[1]), ("fcpxml", "1.9", "<!DOCTYPE fcpxml>"))
        assets, formats = {a.get("id"): a for a in x.iter("asset")}, {f.get("id"): f for f in x.iter("format")}
        self.assertEqual(len(assets), 4)
        for a in assets.values():
            f = Path(unquote(urlparse(a.find("media-rep").get("src")).path).lstrip("/") if re.match(r"file:///[A-Za-z]:", a.find("media-rep").get("src")) else unquote(urlparse(a.find("media-rep").get("src")).path))
            self.assertTrue(f.is_file(), f)  # the other editor finds the file by itself
            self.assertTrue(a.get("format") is None or a.get("format") in formats)
        still = next(a for a in assets.values() if a.get("duration") == "0s")
        self.assertEqual(formats[still.get("format")].attrib, {"id": still.get("format"), "name": "FFVideoFormatRateUndefined", "width": "300", "height": "200"})
        self.assertEqual({(f.get("width"), f.get("height")) for f in formats.values()}, {("1920", "1080"), ("640", "360"), ("1080", "1920"), ("64", "64"), ("300", "200")})
        spine, t = x.find(".//spine"), Fraction(0)
        self.assertEqual([c.tag for c in spine], ["asset-clip", "asset-clip", "video"])
        for c in spine:  # one after the other, everything on whole frames
            self.assertEqual(secs(c.get("offset")), t)
            t += secs(c.get("duration"))
        self.assertEqual(secs(x.find(".//sequence").get("duration")), t)
        for e in x.iter():
            for k in ("offset", "start", "duration", "time", "value"):
                if e.tag != "marker" and e.get(k):
                    self.assertEqual((secs(e.get(k)) * 30).denominator, 1, (e.tag, k, e.get(k)))
        self.assertEqual([p.get("value") for p in spine[1].iter("timept")], ["0s", "4s"])
        lanes = {k.get("lane"): k for c in spine for k in c if k.get("lane")}
        self.assertEqual({k: v.tag for k, v in lanes.items()}, {"1": "video", "-1": "asset-clip"})
        self.assertEqual(x.find(".//marker").get("value"), "Here <now>")
        self.back(pid, pg, text, "cut.fcpxml", overlays=1)

    def test_edl_and_back(self):
        pid, pg = self.make()
        text = self.press(pg, "EDL")
        ev = [re.match(r"(\d{3})  (\S+) +(\S+) +C +(\S+) (\S+) (\S+) (\S+)$", l) for l in text.splitlines() if re.match(r"\d{3} ", l)]
        self.assertTrue(text.startswith("TITLE: Test\r\nFCM: NON-DROP FRAME\r\n"))
        self.assertEqual([e[1] for e in ev], ["001", "002", "003", "004"])
        self.assertEqual([e[6] for e in ev], sorted(e[6] for e in ev))
        self.assertEqual([e[3] for e in ev], ["B", "A2", "B", "V"])
        self.assertEqual((ev[0][4], ev[0][5], ev[0][6], ev[0][7]), ("00:00:01:00", "00:00:03:00", "01:00:00:00", "01:00:02:00"))
        self.assertIn("M2   AX       060.0                00:00:00:15", text)
        self.assertIn("* FROM CLIP NAME: Tom & Jerry's day.mp4", text)
        self.back(pid, pg, text, "cut.edl", overlays=0)

    def back(self, pid, pg, text, name, overlays):
        want = self.api(f"/api/video/studio/projects/{pid}")["project"]
        self.bring(pg, text, name)
        cut = lambda p: [(c["media"], round(c["in"], 1), round(c["out"], 1), c["speed"]) for c in p["clips"]]  # noqa: E731
        end = time.time() + 15
        while (got := self.api(f"/api/video/studio/projects/{pid}")["project"])["clips"][0]["id"] == "c0" and time.time() < end:
            time.sleep(0.2)
        self.assertNotEqual(got["clips"][0]["id"], "c0", "the timeline file was not taken")
        self.assertEqual(cut(got), cut(want))
        self.assertEqual([(a["media"], round(a["start"], 1), a["in"], a["out"]) for a in got["audio"]], [(a["media"], round(a["start"], 1), a["in"], a["out"]) for a in want["audio"]])
        self.assertEqual(len(got["overlays"]), overlays)


if __name__ == "__main__":
    unittest.main()
