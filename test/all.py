"""Run test files, each on its own empty local board, and stop every program they started, also after Ctrl+C or a crash.
Usage: python3 test/all.py             every test, 4 at a time
       python3 test/all.py home look   only these
JOBS sets how many run at once, PORT the first port, LOGS a folder for what they print.
budget and server take several minutes each, and server needs Docker. Nothing here touches the live board, and no board here has an address
to send totals to (STATS_URL is empty)."""
import os, re, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT, JOBS = int(os.environ.get("PORT", 8800)), int(os.environ.get("JOBS", 4))
LOGS = Path(os.environ.get("LOGS") or tempfile.mkdtemp(prefix="board-tests-"))
CONFIG = next(c for c in ("wrangler.local.jsonc", "wrangler.jsonc") if (ROOT / c).exists())
NOT_TESTS = {"all", "demo"}
ZONE = "Asia/Kolkata"  # any will do, as long as the board and the test have the same one
EXTRA = {"bell": ["--var", "LOOK:3"], "start": ["--var", "FOUND_MS:4000"], "yes_claim": ["--var", "YES_MS:8000", "--var", "TIMEZONE:UTC"], "first_start": ["--var", "YES_MS:8000"], "checks_page": ["--var", "TIMEZONE:" + ZONE], "version_page": ["--var", "PRESS_MS:4000", "--var", "AWAY_MS:5000", "--var", "STATS_TEST:1"], "reads": ["--var", "COUNT_READS:1"], "later": ["--var", "REMIND_MS:6000", "--var", "TIMEZONE:" + ZONE],
         "peek_next": ["--var", "REPLIES_ALWAYS:1"], "stats": ["--var", "STATS_TEST:1", "--var", "TIMEZONE:" + ZONE], "stats_page": ["--var", "STATS_KEY:a-made-up-key", "--var", "STATS_TEST:1", "--var", "TIMEZONE:" + ZONE],
         "replies": ["--var", "REMIND_MS:6000", "--var", "TIMEZONE:" + ZONE, "--var", "REPLIES_ALWAYS:1"]}
groups, lock, stopping = set(), threading.Lock(), threading.Event()


def start(cmd, out, env=None):
    """In a group of its own, so that what it starts can be stopped with it."""
    with lock:
        if stopping.is_set():
            raise SystemExit
        p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        groups.add(p.pid)
    return p


def stop(p):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except (ProcessLookupError, PermissionError):
            break
        time.sleep(.7)
    p.wait()
    groups.discard(p.pid)


def answers(port):
    try:
        return bool(urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2))
    except urllib.error.HTTPError:
        return True  # the sign-in page
    except OSError:
        return False


def one(name, port):
    log, data = LOGS / f"{name}.log", tempfile.mkdtemp(prefix="board-")
    test = ROOT / "test" / f"{name}.py"
    with open(log, "w") as out, open(LOGS / f"{name}.server.log", "w") as noise:
        if answers(port):
            return name, False, f"port {port} is already in use"
        server = start(["npx", "wrangler", "dev", "-c", CONFIG, "--port", str(port), "--inspector-port", str(port + 1000), "--persist-to", data, "--var", "STATS_URL:", *EXTRA.get(name, [])], noise)
        try:
            end = time.time() + 60
            while not answers(port):
                if time.time() > end or server.poll() is not None:
                    return name, False, "the local board did not start, see " + str(noise.name)
                time.sleep(.3)
            python = ["uv", "run", "--with", "playwright==1.58.0", "python"] if "playwright" in test.read_text() else [sys.executable]
            env = {k: v for k, v in os.environ.items() if k not in ("PORT", "JOBS")}  # budget.py starts its own boards on its own ports
            t = start([*python, str(test)], out, {**env, "BASE": f"http://localhost:{port}", "PYTHONUNBUFFERED": "1", **({"TZ": ZONE} if name in ("later", "replies") else {}), **({"JOBS": "5"} if name == "budget" else {})})
            try:
                code = t.wait(600)
            except subprocess.TimeoutExpired:
                code = "stopped after 10 minutes"
            finally:
                stop(t)
        finally:
            stop(server)
            shutil.rmtree(data, ignore_errors=True)
    text = log.read_text(errors="replace")
    ok, bad = len(re.findall(r"^ok\b", text, re.M)), len(re.findall(r"^FAIL ", text, re.M))
    return name, code == 0 and not bad, f"{ok} ok, {bad} failed" + ("" if code == 0 else f", exit {code}")


names = sys.argv[1:] or sorted(f.stem for f in (ROOT / "test").glob("*.py") if f.stem not in NOT_TESTS)
unknown = [n for n in names if not (ROOT / "test" / f"{n}.py").exists()]
if unknown:
    sys.exit("no such test: " + ", ".join(unknown))
signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
pool, results = ThreadPoolExecutor(JOBS), []
try:
    for f in [pool.submit(one, n, PORT + k) for k, n in enumerate(names)]:
        results.append(f.result())
        name, good, words = results[-1]
        print("pass" if good else "FAIL", name, "·", words, flush=True)
except KeyboardInterrupt:
    print("stopping")
finally:
    with lock:
        stopping.set()
    for pid in list(groups):
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    pool.shutdown(wait=True, cancel_futures=True)
good = sum(r[1] for r in results)
print(f"{good} of {len(names)} files pass. What they printed: {LOGS}")
sys.exit(good != len(names))
