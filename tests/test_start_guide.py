"""The one-minute start: it opens by itself for an account without any AI, takes a key, and asks the first question."""
import json
import unittest

from tests.browser import Page
from tests.page import PageTest

FAKE = """
window.__posted=[];window.__asked=[];
const real=window.fetch;
window.fetch=(u,o)=>{
  const url=String(u.url||u), body=o&&o.body&&typeof o.body==='string'?JSON.parse(o.body):null, method=(o&&o.method)||'GET';
  const say=(d)=>Promise.resolve(new Response(JSON.stringify(d),{headers:{'content-type':'application/json'}}));
  if(url.includes('/api/ws/info')) return say({models:MODELS,capabilities:{}});
  if(url.endsWith('/api/providers')&&method==='POST'){window.__posted.push(body);const ok=body.api_key==='good-key-good-key-123';return say({providers:[],presets:{},id:'x1',test:ok?{ok:true,models:['m1']}:{ok:false,error:'Wrong key.'}})}
  if(url.includes('/api/providers/')&&method==='DELETE'){window.__posted.push('deleted');return say({providers:[],presets:{}})}
  if(url.endsWith('/api/command')){window.__asked.push(body.text);return say({queued:true})}
  return real(u,o)};
"""
CLICK = "(t)=>{const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===t);b&&b.click();return !!b}"
TYPE = "(v)=>{const i=document.querySelector('[aria-label=\"API key\"]');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,v);i.dispatchEvent(new Event('input',{bubbles:true}));return 1}"
GUIDE = "!!document.querySelector('[aria-label=\"Start with FULATO\"]')"


class TestStartGuide(PageTest):
    def page(self, models="[]", w=390, h=844):
        pg = Page(self.b, w, h, scripts=(f"localStorage.setItem('session',{json.dumps(self.session)})", FAKE.replace("MODELS", models)))
        pg.open(f"http://127.0.0.1:{self.port}/")
        return pg

    def test_key_then_first_question(self):
        pg = self.page()
        self.until(pg, GUIDE)
        self.until(pg, "!!document.querySelector('a[href*=\"aistudio.google.com\"]')")
        self.assertLessEqual(pg.run("document.documentElement.scrollWidth"), 390)
        pg.run(f"({TYPE})('wrong')")
        self.until(pg, f"({CLICK})('Connect')")
        self.until(pg, "document.body.textContent.includes('This key did not work')")
        self.assertEqual(pg.run("window.__posted.at(-1)"), "deleted", "a key that does not work is not kept")
        pg.run(f"({TYPE})('good-key-good-key-123')")
        self.until(pg, f"({CLICK})('Connect')")
        self.until(pg, "document.body.textContent.includes('FULATO is ready')")
        self.assertEqual(pg.run("window.__posted.at(-1).kind"), "gemini")
        pg.run(f"({CLICK})('What can you do for me?')")
        self.until(pg, "window.__asked.length===1")
        self.until(pg, "!(" + GUIDE + ")")
        pg.close()

    def test_not_shown_when_an_ai_is_there(self):
        pg = self.page('[{"value":"auto"},{"value":"api:x/m"}]')
        self.until(pg, "!!document.querySelector('header.win-pad')")
        self.until(pg, "performance.now()>3000")
        self.assertFalse(pg.run(GUIDE))
        pg.close()


if __name__ == "__main__":
    unittest.main()
