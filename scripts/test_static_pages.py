"""Offline checks for diagnosis URLs, social previews, crawler output and sitemap dates."""
import json
from html import unescape
from pathlib import Path
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import static_pages as pages


class StaticPages(unittest.TestCase):
    def test_indexable_diagnoses(self):
        base = pages.ROOT
        types = pages.load(base/"data/types.json")
        sitemap = ET.parse(base/"sitemap.xml")
        state = pages.load(base/pages.CHANGELOG)
        collected = {el.findtext("{*}loc"):el.findtext("{*}lastmod") for el in sitemap.getroot()}
        self.assertEqual(len(collected), len(types) + len(pages.FIXED))
        self.assertEqual(len(collected), len(sitemap.getroot()))
        self.assertEqual(set(collected), {pages.BASE + ("" if name=="index.html" else name[:-len("index.html")] if name.endswith("/index.html") else name) for name in state})
        home = pages.read(base/"index.html")
        self.assertNotIn("type.html?t=", home)
        titles = set()
        descriptions = set()
        for t in types:
            filename = pages.filename(t["k"])
            url = pages.BASE + filename
            body = pages.read(base/filename)
            title = t["n"]+" | Enclave"
            def extract(pattern):
                values = re.findall(pattern, body)
                self.assertEqual(len(values), 1, (filename,pattern))
                return unescape(values[0])
            self.assertEqual(extract(r"<title>([^<]+)</title>"), title)
            self.assertEqual(extract(r'<h1 id="pageh1">([^<]+)</h1>'), t["n"])
            self.assertEqual(extract(r'<html lang="en" data-diagnosis="([^"]+)">'), t["k"])
            self.assertEqual(extract(r'<link rel="canonical" href="([^"]+)">'), url)
            self.assertEqual(extract(r'<meta property="og:url" content="([^"]+)">'), url)
            desc = extract(r'<meta name="description" content="([^"]+)">')
            for key, value in (("title", title), ("description",desc), ("image", pages.BANNER)):
                self.assertEqual(extract(f'<meta property="og:{key}" content="([^"]+)">'), value)
                self.assertEqual(extract(f'<meta name="twitter:{key}" content="([^"]+)">'), value)
            ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', body)[1])
            self.assertEqual((ld["name"],ld["url"],ld["description"]), (title,url,desc))
            self.assertIn(f'href="{filename}"', home)
            self.assertIn('src="diagnosis-pages.js"', body)
            self.assertIn('href="diagnosis-pages.css"', body)
            self.assertEqual(collected[url],state[filename]["date"])
            self.assertNotIn("type.html?t=",body)
            titles.add(title)
            descriptions.add(desc)
        self.assertEqual(len(titles), len(types))
        self.assertEqual(len(descriptions), len(types))
        for value in collected.values():
            self.assertRegex(value,r"^\d{4}-\d{2}-\d{2}$")
            pages.date.fromisoformat(value)

    def test_legacy_resolution(self):
        # The old query route renders without a network redirect and preserves anchors.
        script = pages.INLINE.search(pages.read(pages.ROOT/"type.html"))[1]
        probe = """
const vm=require("node:vm"), assert=require("node:assert/strict");
const script = %s;
for(const key of ["small-cell-lung-cancer","childhood-hodgkin-lymphoma","unknown","../index","__proto__"]) {
 const location=new URL("https://enclavecancer.com/type.html?t="+encodeURIComponent(key)+"#patient");
 const head=[], attrs={}, destination=[];
 const document={head:{appendChild:e=>head.push(e)},createElement:()=>({setAttribute(k,v){this[k]=v;}}),
     documentElement:{dataset:attrs},querySelector:()=>({})};
 const history={replaceState:(state,title,url)=>destination.push(url)};
 vm.runInNewContext(script,{location,document,history,URLSearchParams,URL});
 if(["small-cell-lung-cancer","childhood-hodgkin-lymphoma"].includes(key)) {
   assert.equal(attrs.diagnosis,key);
   const expected="https://enclavecancer.com/diagnosis-"+key+".html";
   assert.deepEqual(destination,[expected+"#patient"]);
   assert.equal(head.find(v=>v.rel==="canonical").href,expected);
 }else{
   assert.equal(destination.length,0);
   assert.equal(head[0].content,"noindex");
 }
}
""" % json.dumps(script)
        subprocess.run(["node"],input=probe,text=True,check=True)
        subprocess.run(["node","--check",str(pages.ROOT/"diagnosis-pages.js")],check=True)

    def test_last_modified_tracks_content(self):
        unchanged = pages.fingerprint({"updated":"old","items":[{"title":"same","fetched":"now"}]})
        current = pages.fingerprint({"updated":"new","items":[{"title":"same","fetched":"later"}]})
        self.assertEqual(unchanged, current)
        old = pages.entry(None, unchanged, "2026-12-17")
        self.assertEqual(pages.entry(old, current, "2026-12-18"),old)
        new = pages.fingerprint({"items":[{"title":"different"}]})
        self.assertEqual(pages.entry(old, new, "2026-12-18")["date"],"2026-12-18")
        with self.assertRaises(ValueError):
            pages.filename("../../index")


if __name__ == "__main__":
    unittest.main()
