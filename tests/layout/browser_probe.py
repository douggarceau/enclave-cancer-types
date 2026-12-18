"""Rendered layout check for the Enclave layout lock (desktop and mobile).

Loads each locked page in headless Chromium with all outside requests blocked,
then records what a visitor sees of the page chrome: computed fonts and colors,
the horizontal position and width of the masthead, navigation bars, buttons,
homepage photograph and footer, and the order and text of navigation links.
Heights are not compared because text wrapping depends on installed fonts.

  python tests/layout/browser_probe.py            compare with browser_baseline.json
  python tests/layout/browser_probe.py --write    record a new baseline (authorized changes only)
"""
import asyncio, json, sys, threading, functools, http.server
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).with_name("browser_baseline.json")
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}
PAGES = ["index.html", "type.html?t=small-cell-lung-cancer", "diagnosis-childhood-medulloblastoma.html",
         "news.html", "grants.html", "finder.html", "patients.html", "original/index.html"]
SELECTORS = [".alert", ".util", ".util ul", ".mid", ".mid .logo", ".mid .hsearch", ".mid .quick", "nav.menu",
             "nav.menu ul", ".crumb", ".crumb .share", ".hero", ".hero img", ".hero h1", "main.wrap", ".cta",
             ".qbar", ".foot", ".base",
             ".enclave-box", ".enclave-box h1", ".fbseal", ".fbbar", ".ticker", "#oHome", "#cancerMenu",
             "#oNews", "#facilityMenu", ".fband"]
STYLE_KEYS = ["fontFamily", "fontSize", "fontWeight", "color", "backgroundColor", "borderTopColor",
              "borderTopWidth", "paddingLeft", "paddingRight", "textTransform", "display"]
LINK_GROUPS = [".util a, .util button", "nav.menu a", ".mid .quick a", ".crumb .share > *",
               ".fbbar nav a, .fbbar button", ".foot a"]
TOLERANCE = 2
# Elements sized by their text (which depends on installed fonts) are checked for
# presence and styling only. Everything else is checked for position and width too.
TEXT_SIZED = {".util ul", ".mid .logo", ".mid .hsearch", ".mid .quick", ".crumb .share", ".hero h1",
              ".enclave-box h1", ".fbseal"}

SCRIPT = """([sels, keys, groups]) => {
  const out = {boxes: {}, styles: {}, links: {}};
  for (const s of sels) {
    const el = document.querySelector(s);
    if (!el) continue;
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    out.boxes[s] = {x: Math.round(r.left), w: Math.round(r.width), shown: r.width > 0 && cs.visibility !== 'hidden'};
    out.styles[s] = Object.fromEntries(keys.map(k => [k, cs[k]]));
  }
  for (const g of groups) {
    out.links[g] = [...document.querySelectorAll(g)].filter(e => e.getClientRects().length)
      .map(e => (e.innerText || e.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim()).filter(Boolean);
  }
  const hero = document.querySelector('.hero img');
  if (hero) out.heroImage = hero.getAttribute('src');
  const logo = document.querySelector('.mid .logo img, .mid .logo svg, .fbseal');
  if (logo) out.logo = logo.outerHTML.length;
  return out;
}"""


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    handler = functools.partial(_Quiet, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


async def collect(base, chrome=None):
    from playwright.async_api import async_playwright
    result = {}
    async with async_playwright() as p:
        kw = {"args": ["--no-sandbox"]}
        if chrome:
            kw["executable_path"] = chrome
        browser = await p.chromium.launch(**kw)
        for vname, (w, h) in VIEWPORTS.items():
            ctx = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1,
                                            service_workers="block", reduced_motion="reduce")
            await ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base)
                            else route.abort())
            # A fixed first visit: no saved preferences, notices or banners from earlier runs.
            await ctx.add_init_script("try{localStorage.clear();sessionStorage.clear()}catch(e){}")
            page = await ctx.new_page()
            for rel in PAGES:
                if not (ROOT / rel.split("?")[0]).is_file():
                    continue
                await page.goto(base + rel, wait_until="load", timeout=60000)
                await page.wait_for_timeout(600)
                result[f"{vname} {rel}"] = await page.evaluate(SCRIPT, [SELECTORS, STYLE_KEYS, LINK_GROUPS])
            await ctx.close()
        await browser.close()
    return result


def compare(baseline, current):
    problems = []
    for key, exp in baseline.items():
        got = current.get(key)
        if got is None:
            problems.append(f"{key}: page not rendered")
            continue
        for sel, box in exp["boxes"].items():
            g = got["boxes"].get(sel)
            if g is None:
                problems.append(f"{key}: {sel} missing")
            elif g["shown"] != box["shown"] or (sel not in TEXT_SIZED and (
                    abs(g["x"] - box["x"]) > TOLERANCE or abs(g["w"] - box["w"]) > TOLERANCE)):
                problems.append(f"{key}: {sel} moved or resized {box} -> {g}")
        for sel, styles in exp["styles"].items():
            for prop, value in styles.items():
                gv = got["styles"].get(sel, {}).get(prop)
                if gv != value:
                    problems.append(f"{key}: {sel} {prop} {value!r} -> {gv!r}")
        for group, links in exp["links"].items():
            if got["links"].get(group) != links:
                problems.append(f"{key}: links in {group} changed {links} -> {got['links'].get(group)}")
        for item in ("heroImage", "logo"):
            if exp.get(item) != got.get(item):
                problems.append(f"{key}: {item} changed")
    return problems


def main(argv):
    chrome = next((a.split("=", 1)[1] for a in argv if a.startswith("--chrome=")), None)
    server = serve()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        current = asyncio.run(collect(base, chrome))
    finally:
        server.shutdown()
    if "--write" in argv:
        BASELINE.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print("Recorded", len(current), "page views")
        return 0
    problems = compare(json.loads(BASELINE.read_text(encoding="utf-8")), current)
    for p in problems:
        print("::error title=Layout lock::" + p if "--github" in argv else p)
    print(f"{len(current)} page views checked, {len(problems)} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
