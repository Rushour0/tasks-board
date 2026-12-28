"""What a day costs on Cloudflare's free plan, measured with the real pages and the real assistant on a local board. It fails when a day
with one laptop, one phone and one open Chat would use a fifth or more of any free limit.
Usage: uv run --with playwright==1.58.0 python test/budget.py      (about 4 minutes; starts its own boards, with their own keys)
       SECONDS=60 for a quicker, rougher look. ONLY="idle home,idle chat" for some of it. JOBS sets how many boards run at once."""
import contextlib, glob, hashlib, hmac, json, os, shutil, signal, subprocess, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT, PORT, LOOK = Path(__file__).resolve().parent.parent, int(os.environ.get("PORT", 8960)), float(os.environ.get("SECONDS", 120))
BASE, ONLY = f"http://localhost:{PORT}", [s for s in os.environ.get("ONLY", "").split(",") if s]
# Free limits for one day, read on 28 Dec 2026: developers.cloudflare.com/durable-objects/platform/pricing/ and /workers/platform/limits/
LIMITS = {"requests": 100_000, "calls": 100_000, "gbs": 13_000, "read": 5_000_000, "written": 100_000}
NAMES = {"requests": "page requests", "calls": "calls to the stored board", "gbs": "GB-seconds awake", "read": "rows read", "written": "rows written"}
SHARE = 0.20
HOURS = ["idle home", "idle chat", "chat, waiting for a reply", "phone in the background", "the assistant", "a session waiting for an answer", "all day"]
TIMES = {"five messages, answered": 20, "ten changed tasks": 30, "five pages opened": 60}  # a day

if "PART" not in os.environ:  # each part on a board of its own, several at once
    def part(k, name):
        p = subprocess.run([sys.executable, __file__], env={**os.environ, "PART": name, "PORT": str(PORT + k)}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=900)
        if p.returncode: sys.exit(f"{name}: {p.stdout[-500:]} {p.stderr[-1500:]}")
        return json.loads(p.stdout.splitlines()[-1])
    names = [n for n in [*HOURS, *TIMES] if not ONLY or n in ONLY]
    with ThreadPoolExecutor(int(os.environ.get("JOBS", 5))) as pool:
        day = dict(zip(names, pool.map(part, range(len(names)), names)))
    row = lambda d: "  ".join(f"{NAMES[k]} {d[k]:,.0f}" for k in LIMITS)
    print(f"An hour of each, from {LOOK:.0f} seconds:")
    for n in names: print(f"  {n:32}", row(day[n]), "" if n in TIMES else f" (woke {day[n]['wakes']:.0f} times)", f"x {TIMES[n]} a day" if n in TIMES else "")
    fails = 0
    if not ONLY:
        print("\nA day with one laptop, one phone and one Chat open for 24 hours, 100 messages, 300 changed tasks and 300 pages opened:")
        for k, limit in LIMITS.items():
            total = 24 * day["all day"][k] + sum(day[n][k] * t for n, t in TIMES.items())
            fails += total >= SHARE * limit
            print("ok  " if total < SHARE * limit else "FAIL", f"{NAMES[k]}: {total:,.0f} of {limit:,} ({total / limit:.1%})")
    print("FAILED" if fails else "ALL PASS", fails)
    sys.exit(bool(fails))

PART = os.environ["PART"]
exe = [f for f in glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-1208/*/*")) + glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-1208/*/*"))
       if os.path.basename(f) in ("chrome-headless-shell", "headless_shell")][0]
home = Path(tempfile.mkdtemp(prefix="board-budget-"))
conf = home / ".config/review-board"; conf.mkdir(parents=True)
(home / ".claude").mkdir()
view, pub = "view-key-for-this-test-only", "publish-key-for-this-test-only"
(conf / "view.key").write_text(view); (conf / "publish.key").write_text(pub); (conf / "config.json").write_text(json.dumps({"url": BASE, "owner": "Sam"}))
vapid = subprocess.run(["node", "-e", "crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign']).then(k=>crypto.subtle.exportKey('jwk',k.privateKey)).then(({kty,crv,x,y,d})=>console.log(JSON.stringify({kty,crv,x,y,d})))"], capture_output=True, text=True, check=True).stdout.strip()
(home / "keys").write_text(f"VIEW_KEY={view}\nPUBLISH_KEY={pub}\nVAPID_KEY='{vapid}'\n")
(home / "claude").write_text("#!/bin/sh\ncat >/dev/null\necho '{\"type\":\"result\",\"result\":\"Done.\",\"session_id\":\"s\"}'\n"); (home / "claude").chmod(0o755)
COOKIE = hmac.new(view.encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
ENV = {**os.environ, "HOME": str(home), "REVIEW_BOARD_URL": BASE, "AGENT_CLAUDE": str(home / "claude"), "PYTHONUNBUFFERED": "1"}


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + pub})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def count(): return json.loads(urllib.request.urlopen(BASE + "/count", timeout=20).read())


def spent(before, after):
    d = {k: after[k] - before[k] for k in ("requests", "calls", "read", "written", "ms", "wakes")}
    d["gbs"] = d["ms"] / 1000 * 0.128
    return d


@contextlib.contextmanager
def running(cmd, log):
    p = subprocess.Popen(cmd, cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, stdout=open(home / log, "w"), stderr=subprocess.STDOUT, start_new_session=True)
    try: yield p
    finally:
        with contextlib.suppress(ProcessLookupError): os.killpg(p.pid, signal.SIGTERM)
        p.wait()


agent = lambda: running([sys.executable, "agent/agent.py"], "agent.log")
day = {}
with running(["npx", "wrangler", "dev", "test/counted.js", "-c", "wrangler.jsonc", "--port", str(PORT), "--inspector-port", str(PORT + 1000), "--persist-to", str(home / "db"), "--env-file", str(home / "keys")], "board.log"), sync_playwright() as pw:
    for _ in range(120):
        with contextlib.suppress(OSError): count(); break
        time.sleep(.5)
    # A board that has been used for a while.
    for n in range(400): api("PUT", f"items/old-{n}", {"state": "done" if n > 24 else ("building", "queued")[n % 2], "project": "Garden", "title": f"Task {n}", "summary": "s"})
    for n in range(80): api("POST", "messages", {"text": f"Message {n}", "upto": 0})
    b = pw.chromium.launch(executable_path=exe)

    @contextlib.contextmanager
    def tab(path, hidden=False):
        c = b.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
        c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
        if hidden: c.add_init_script("Object.defineProperty(document,'visibilityState',{get:()=>'hidden'});Object.defineProperty(document,'hidden',{get:()=>true})")
        g = c.new_page(); g.goto(BASE + path, wait_until="domcontentloaded")
        try: yield g
        finally: c.close()

    def hour(name, *things, after=lambda g: None):
        """One hour of these open at once, from LOOK seconds of it."""
        if name != PART: return
        with contextlib.ExitStack() as s:
            pages = [s.enter_context(t()) for t in things]
            time.sleep(8)
            for g in pages: after(g)
            a, t0 = count(), time.time()
            end = t0 + LOOK
            while time.time() < end:
                (next((g for g in pages if hasattr(g, "wait_for_timeout")), None) or type("", (), {"wait_for_timeout": lambda _, ms: time.sleep(ms / 1000)})()).wait_for_timeout(500)
            z, took = count(), time.time() - t0
        d = {k: v * 3600 / took for k, v in spent(a, z).items()}
        day[name] = d

    hour("idle home", lambda: tab("/"))
    hour("idle chat", lambda: tab("/chat"))
    def ask(g): g.fill("form.talk textarea", "Hello"); g.press("form.talk textarea", "Enter")
    hour("chat, waiting for a reply", lambda: tab("/chat"), after=ask)
    api("POST", "messages", {"text": "There you go", "upto": 10_000})
    hour("phone in the background", lambda: tab("/chat", hidden=True))
    hour("the assistant", agent)
    hour("a session waiting for an answer", lambda: running([sys.executable, "bin/review", "wait", "old-1"], "wait.log"))
    hour("all day", agent, lambda: tab("/"), lambda: tab("/chat"))

    def once(name, what):
        """Something that happens now and then, with all of it open."""
        if name != PART: return
        a = count(); what(); time.sleep(3)
        day[name] = spent(a, count())

    if PART in TIMES:
      with agent(), tab("/"), tab("/chat") as g:
        time.sleep(8)
        def talk():
            for n in range(5):
                ask(g); g.wait_for_timeout(9000)
        once("five messages, answered", talk)
        once("ten changed tasks", lambda: [(api("PUT", f"items/old-{n}", {"state": "building", "title": f"New {n}"}), g.wait_for_timeout(1500)) for n in range(10)])
        def pages():
            for p in ("/all", "/t/old-1", "/usage", "/", "/t/old-2"):
                with tab(p) as o: o.wait_for_timeout(1500)
        once("five pages opened", pages)
    b.close()

shutil.rmtree(home, ignore_errors=True)
print(json.dumps(day[PART]))
