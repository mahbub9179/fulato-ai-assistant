"""The frame of the desktop app is drawn by the page: its three buttons are on every page, and the bar on top moves the window."""
import json
import os
import time
import unittest
from pathlib import Path

from tests.page import PageTest

SEE = os.environ.get("WINDOW_PICTURES")  # a folder: every page is kept there as a picture
SHELL = """window.calls=[];window.desktop={minimize(){calls.push('minimize')},maximize(){calls.push('maximize')},close(){calls.push('close')}};
window.__TAURI_INTERNALS__={metadata:{currentWindow:{label:'main'}},invoke:(c,a)=>{calls.push(c.split('|')[1]+' '+a.label);return Promise.resolve()}}"""
# every button is in the window, lies on top, and nothing else of the page is under the three
FREE = """(()=>{const l=[...document.querySelectorAll('.win-corner button')];if(l.length!==3)return 'there are '+l.length;
for(const b of l){const r=b.getBoundingClientRect(),e=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);if(!b.contains(e))return b.title+' is covered';if(r.right>innerWidth||r.top<0)return b.title+' is outside'}
const a=l[0].getBoundingClientRect(),z=l[2].getBoundingClientRect(),bad=[...document.querySelectorAll('header button,header select,.fm-bar button,.fm-bar select,.stg-header button')].find(x=>{const r=x.getBoundingClientRect(),v=x.checkVisibility();
return v&&r.width&&r.right>a.left-4&&r.left<z.right&&r.bottom>a.top&&r.top<a.bottom&&!x.closest('[role=dialog][aria-label=Settings].stg-dialog')});return bad?'over '+(bad.title||bad.textContent):''})()"""


class WindowBar(PageTest):
    def mouse(self, pg, kind, x, y, down=False, n=1):
        pg.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left" if down or kind != "mouseMoved" else "none", "buttons": int(down), "clickCount": n if kind != "mouseMoved" else 0})

    def drag(self, pg, x, y):
        self.mouse(pg, "mousePressed", x, y, True)
        for k in (1, 4, 9, 20):
            self.mouse(pg, "mouseMoved", x + k, y + k // 2, True)
        self.mouse(pg, "mouseReleased", x + 20, y + 10)

    def calls(self, pg):
        time.sleep(0.05)
        return pg.run("calls.splice(0)")

    def look(self, pg, name):
        time.sleep(0.6)
        if SEE:
            (Path(SEE) / f"{name}.png").write_bytes(pg.shot())

    def home(self, w=1366, h=800):
        from assistant.engine.browser import Page
        pg = Page(self.b, w, h, scripts=(self.signed_in(), SHELL))
        self.addCleanup(pg.close)
        pg.open(f"http://127.0.0.1:{self.port}/")
        self.until(pg, "!!document.querySelector('header.win-pad')")
        return pg

    def test_the_buttons_are_on_every_page(self):
        pg = self.home()
        self.look(pg, "home")
        self.assertEqual(pg.run(FREE), "")
        for name, press in (("studio", "Video Studio"), ("translate", "Translate"), ("autopilot", "Autopilot"), ("settings", "Settings"), ("admin", "Admin"), ("writing", "Write anything"), ("code", "Write code"), ("agents", "Agents"), ("tasks", "Tasks"), ("skills", "Skills"), ("models", "Local Models")):
            pg.open(f"http://127.0.0.1:{self.port}/")
            self.until(pg, "!!document.querySelector('header.win-pad')")
            got = pg.run(f"(()=>{{const x=[...document.querySelectorAll('button')].filter(x=>x.checkVisibility()&&(x.textContent.trim().startsWith({json.dumps(press)})||x.title.startsWith({json.dumps(press)})||x.getAttribute('aria-label')==={json.dumps(press)}))[0];x&&x.click();return !!x}})()")
            self.assertTrue(got, name)
            time.sleep(1)
            self.look(pg, name)
            self.assertEqual(pg.run(FREE), "", name)

    def test_the_buttons_in_the_editor(self):
        pid = self.film([{"media": self.clip()}])
        for pro in ("1", "0"):
            for w in (1500, 1024):
                pg = self.page(pid, SHELL, f"localStorage.setItem('fulato.pro','{pro}')")
                pg.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": 800, "deviceScaleFactor": 1, "mobile": False})
                self.look(pg, f"editor-{'pro' if pro == '1' else 'creator'}-{w}")
                self.assertEqual(pg.run(FREE), "", (pro, w))
        for k, b in (("minimize", 0), ("maximize", 1), ("close", 2)):
            x, y = pg.run(f"(()=>{{const r=document.querySelectorAll('.win-dot')[{b}].getBoundingClientRect();return [r.x+6,r.y+6]}})()")
            self.mouse(pg, "mousePressed", x, y, True)
            self.mouse(pg, "mouseReleased", x, y)
            self.assertEqual(self.calls(pg), [k])

    def test_the_bar_moves_the_window_from_anywhere(self):
        pg = self.page(self.film([{"media": self.clip()}]), SHELL)
        places = pg.run("""(()=>{const c=(e)=>{const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]},b=document.querySelector('.fm-bar').getBoundingClientRect(),h=document.querySelector('.nle-head');
const last=[...document.querySelectorAll('.fm-bar [role=menuitem]')].pop().getBoundingClientRect();return {empty:[last.right+30,b.y+14],name:[innerWidth/2,h.getBoundingClientRect().y+40],button:c([...h.querySelectorAll('button')].pop())}})()""")
        for name, (x, y) in places.items():
            for _ in range(5):  # every time, not now and then
                self.drag(pg, x, y)
                self.assertEqual(self.calls(pg), ["start_dragging main"], name)
            for _ in range(3):  # and while something on the page has the keyboard: pressing the bar takes it away
                pg.run("(()=>{const i=document.createElement('input');i.style.cssText='position:fixed;left:0;bottom:0';document.body.append(i);i.focus()})()")
                self.drag(pg, x, y)
                self.assertEqual(self.calls(pg), ["start_dragging main"], name + ", something else had the keyboard")
        self.assertFalse(pg.run("!!document.querySelector('.fm-win,[role=dialog]')"))  # moving is no click
        x, y = places["empty"]
        for n in (1, 2):
            self.mouse(pg, "mousePressed", x, y, True, n)
            self.mouse(pg, "mouseReleased", x, y, False, n)
        self.assertEqual(self.calls(pg), ["toggle_maximize main"])
        x, y = pg.run("(()=>{const r=document.querySelector('[data-stage]').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
        self.drag(pg, x, y)  # the picture is not the bar
        self.assertEqual(self.calls(pg), [])

    def test_a_browser_has_its_own_frame(self):
        pg = self.page(self.film([]))
        self.assertFalse(pg.run("!!document.querySelector('.win-corner')||document.documentElement.classList.contains('has-win')"))


if __name__ == "__main__":
    unittest.main()
