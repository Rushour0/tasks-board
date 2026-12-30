"""Makes the pictures in the README from made-up tasks, on a local board only.
Usage: start an empty one with  npx wrangler dev --port 8799 --persist-to $(mktemp -d)
then   uv run --with playwright==1.58.0 python test/demo.py     (needs ffmpeg)"""
import hashlib, hmac, json, os, subprocess, sys, tempfile, threading, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF, DOCS = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", Path(__file__).resolve().parent.parent / "docs"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
W, HT = 390, 760


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def item(i, state, project, title, summary="", **k):
    api("PUT", "items/" + i, {"state": state, "project": project, "title": title, "summary": summary, "session": "Demo", **k})


def question(i, project, title, summary, options, why):
    item(i, "review", project, title, summary, options=options, pick=0, why=why, body="Both were tried.", research="Checked the code and ran the tests. " * 10)


if api("GET", "items"):
    sys.exit("This board has tasks in it. Use an empty one, so nothing real ends up in a picture.")
item("d1", "done", "Recipe site", "Search finds recipes by ingredient", "Type two ingredients to see what you can cook.")
item("d2", "done", "Budget app", "Fix the wrong total in March", "The total now skips refunds.")
item("w1", "building", "Photo app", "Sort albums by place")
item("n1", "queued", "Budget app", "Export to a spreadsheet")

FINGER = """addEventListener('DOMContentLoaded',()=>{const d=document.createElement('div');
Object.assign(d.style,{position:'fixed',zIndex:9999,width:'44px',height:'44px',margin:'-22px 0 0 -22px',borderRadius:'50%',background:'rgba(20,20,20,.32)',border:'2px solid rgba(255,255,255,.8)',opacity:0,transition:'opacity .25s',pointerEvents:'none'});
document.documentElement.append(d);const m=e=>{const t=e.touches[0];if(t){d.style.left=t.clientX+'px';d.style.top=t.clientY+'px';d.style.opacity=1}};
addEventListener('touchstart',m,{capture:true,passive:true});addEventListener('touchmove',m,{capture:true,passive:true});addEventListener('touchend',()=>d.style.opacity=0,{capture:true,passive:true})})"""

# A phone with popups already on: a headless browser cannot turn them on, and would show the row that offers it.
POPUPS_ON = """addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='.offer,#bell{display:none!important}';document.head.append(s)})"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium-headless-shell")
    tmp = tempfile.mkdtemp()
    ck = {"name": "board", "value": COOKIE, "url": BASE}
    c = b.new_context(viewport={"width": W, "height": HT}, has_touch=True, is_mobile=True, record_video_dir=tmp, record_video_size={"width": W, "height": HT})
    c.add_cookies([ck]); c.add_init_script(FINGER); c.add_init_script(POPUPS_ON)
    still = b.new_context(viewport={"width": W, "height": HT}, has_touch=True, is_mobile=True, device_scale_factor=2)
    still.add_cookies([ck]); still.add_init_script(POPUPS_ON); s = still.new_page()
    g = c.new_page(); x = c.new_cdp_session(g)
    api("GET", "messages?after=0")  # the laptop is on
    hold = lambda sec: g.wait_for_timeout(sec * 1000)
    touch = lambda t, *a: x.send("Input.dispatchTouchEvent", {"type": t, "touchPoints": [{"x": a[0], "y": a[1]}] if a else []})
    shot = lambda name, path: (s.goto(BASE + path), s.wait_for_timeout(400), s.screenshot(path=DOCS / name))

    def tap(sel):
        r = g.locator(sel).first.bounding_box()
        touch("touchStart", r["x"] + r["width"] * .6, r["y"] + r["height"] / 2); g.wait_for_timeout(260); touch("touchEnd")

    g.goto(BASE + "/"); hold(1.6)
    question("q1", "Recipe site", "Show cooking time on every recipe card?", "People pick a recipe faster when they see it.", ["Show it", "Leave it out"], "4 of 5 popular recipe sites do.")
    time.sleep(.05)
    question("q2", "Photo app", "Delete the 312 duplicate photos?", "Frees 1.4 GB. They stay in the bin for 30 days.", ["Move them to the bin", "Show me the list first"], "All 312 match another photo exactly.")
    time.sleep(.05)
    question("q3", "Budget app", "Round amounts to whole numbers?", "The monthly page gets easier to scan.", ["Round them", "Keep the cents"], "Exact amounts are still one tap away.")
    shot("question.png", "/t/q1"); shot("board.png", "/all")
    g.goto(BASE + "/"); hold(2.4)
    tap(".opt.pick"); hold(2.4)
    y = g.locator("h1").bounding_box()["y"] + 60
    touch("touchStart", W - 60, y)
    for n in range(1, 16): touch("touchMove", W - 60 - 17 * n, y); g.wait_for_timeout(22)
    touch("touchEnd"); hold(2.2)
    tap(".tabbar a[href='/chat']"); hold(1.2)
    g.locator(".talk textarea").press_sequentially("Add dark mode to the recipe site", delay=45); hold(.4)
    tap(".talk .send"); hold(.8)
    api("GET", "messages?after=0"); api("POST", "agent", {"busy": "Starting a session"}); hold(3.6)
    m = api("GET", "messages?after=0")[-1]["id"]
    api("POST", "messages", {"text": "Started **Dark mode** for the recipe site.\n\nI'll put a before and after picture on your board when it's ready.", "upto": m}); hold(6)
    shot("chat.png", "/chat")
    # Auto learning, with made-up rules only.
    rule = lambda i, text, said, days, by="typed": {"id": i, "rule": text, "from": said, "short": "x", "at": int((time.time() - days * 86400) * 1000), "by": by}
    api("PUT", "learned", {"done": 0, "rules": [rule("r1", "Pages: the result first, 150 words at most.", "too long again", 2), rule("r2", "New look: show pictures before building.", "always show me first", 3),
                                              rule("r3", "Call the recipe site \"the kitchen\".", "I meant the kitchen", 8)],
                           "heard": [rule("m1", "Put the garden news first on Fridays.", "", 1, "heard")], "dropped": [rule("d1", "Use big letters.", "", 20)], "own": ["Times always say which time zone."]})
    shot("learned.png", "/learned")
    c.close(); video = next(Path(tmp).glob("*.webm"))
    b.close()
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.4", "-i", str(video), "-vf",
                "fps=12,scale=320:-1:flags=lanczos,pad=iw+4:ih+4:2:2:color=0xd5dbd8,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle", str(DOCS / "demo.gif")], check=True)
print({f.name: f"{f.stat().st_size // 1000} KB" for f in DOCS.iterdir()})
