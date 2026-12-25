"""Remind me later, with an hour shortened to six seconds. Start the board like this first:
  npx wrangler dev --port 8799 --persist-to $(mktemp -d) --var REMIND_MS:6000 --var TIMEZONE:<zone>
Usage: BASE=http://localhost:8799 TZ=<zone> python3 test/later.py"""
import datetime, hashlib, hmac, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

BASE, CONF, fails = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board", 0
PUB = (CONF / "publish.key").read_text().strip()
CK = "board=" + hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None


go = urllib.request.build_opener(Stay)


def http(method, path, data=None, **h):
    try: r = go.open(urllib.request.Request(BASE + path, method=method, data=data, headers=h), timeout=20)
    except urllib.error.HTTPError as e: r = e
    return r.status, r.read().decode(), r.headers


api = lambda m, p, d=None: json.loads(http(m, "/api/" + p, d and json.dumps(d).encode(), authorization="Bearer " + PUB)[1])
page = lambda p: http("GET", p, cookie=CK)[1]
later = lambda i, origin=BASE, cookie=CK, **f: http("POST", f"/t/{i}/later", urllib.parse.urlencode(f).encode(), cookie=cookie, origin=origin)
ask = lambda i, **k: api("PUT", "items/" + i, {"state": "review", "title": "Question " + i, "options": ["Yes", "No"], "pick": 0, "why": "w", **k})
popups = lambda: [p["title"] for p in json.loads(page("/push/next"))["show"]]


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more)


night = not 8 <= datetime.datetime.now().hour < 22
print("local time there:", datetime.datetime.now().strftime("%H:%M"), "(quiet hours)" if night else "")
try:
    ask("a"); ask("b")
    check("only the signed-in page can put it off", later("a", cookie="", **{"in": "1h"})[0] == 401 and later("a", origin="https://evil.example", **{"in": "1h"})[0] == 403)
    check("a time in the past is refused", later("a", at="2020-01-01T10:00", **{"in": ""})[0] == 400 and later("a", at="soon", **{"in": ""})[0] == 400)
    s, _, h = later("a", **{"in": "8h"}); home = page(h["location"])
    want = datetime.datetime.now() + datetime.timedelta(hours=8)
    check("it leaves the home page, which says when it is back", "Question b" in home and f"at {want:%H:%M}" in re.search(r'class="toast".*?</div>', home, re.S).group(), h["location"])
    it = api("GET", "items/a")
    check("the session still sees an open question and no answer", it["state"] == "review" and it["answer"] is None and it["history"] == [])
    everything = page("/all")
    check("it waits under Up next", everything.index('id="lane2"') < everything.index('href="/t/a"') < everything.index('id="lane3"') and "Back " in everything)
    ask("a", title="Question a, reworded"); check("a changed text does not bring it back early", "Question a" not in page("/").split("<h1>")[1][:60] and api("GET", "items/a")["back"])
    later("a", **{"in": "now"}); check("it can be brought back at once", not api("GET", "items/a")["back"])
    for value, hour, days in (("tonight", 20, 0), ("morning", 9, 0 if datetime.datetime.now().hour < 5 else 1)):
        later("a", **{"in": value}); d = datetime.datetime.now() + datetime.timedelta(days=days); t = d.replace(hour=hour, minute=0, second=0, microsecond=0)
        if t > datetime.datetime.now(): check(f"{value} means {hour}:00 on the person's clock", abs(api("GET", "items/a")["later"] / 1000 - t.timestamp()) < 2, api("GET", "items/a")["later"])
    d = (datetime.datetime.now() + datetime.timedelta(days=40)).replace(second=0, microsecond=0); later("a", at=d.strftime("%Y-%m-%dT%H:%M"), **{"in": ""})
    check("an own time works, also weeks ahead", api("GET", "items/a")["later"] / 1000 == d.timestamp() and f"on {d.day} " in api("GET", "items/a")["back"])
    later("a", **{"in": "1h"}); before = api("GET", "push")["sent"]["at"]; time.sleep(3)
    check("no popup before its time", not any("Question a" in x for x in popups()), popups())
    time.sleep(5)
    check("back on time with its own popup, at night too", any(x.startswith("You asked for this now: Question a") for x in popups()) and api("GET", "push")["sent"]["at"] > before, popups())
    check("and on the home page again", not api("GET", "items/a")["back"])
    if night: check("other reminders wait for the morning", not any(x.startswith("Still waiting") for x in popups()), popups())
    else: check("the hourly reminder still works for the other one", any(x.startswith("Still waiting: Question b") for x in popups()), popups())
    v = api("GET", "items/a")["version"]; http("POST", "/t/a/answer", urllib.parse.urlencode({"version": v, "choice": "0", "note": ""}).encode(), cookie=CK, origin=BASE); time.sleep(8.5)
    check("it can be answered as usual", api("GET", "items/a")["answer"]["choice"] == "Yes")
finally:
    for i in "ab": api("DELETE", "items/" + i)
print("FAILED" if fails else "ALL PASS", fails); sys.exit(bool(fails))
