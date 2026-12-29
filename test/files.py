"""Pictures and files in a message, at phone and laptop size, against an empty local board.
Usage: BASE=http://localhost:8799 uv run --with playwright==1.58.0 python test/files.py [screenshot folder]"""
import hashlib, hmac, json, os, shutil, struct, subprocess, sys, tempfile, time, urllib.request, zlib
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE, CONF = os.environ.get("BASE", "http://localhost:8799"), Path.home() / ".config/review-board"
PUB = (CONF / "publish.key").read_text().strip()
COOKIE = hmac.new((CONF / "view.key").read_text().strip().encode(), b"tasks-board-session-v1", hashlib.sha256).hexdigest()
OUT = sys.argv[1] if len(sys.argv) > 1 else None
fails = 0


def api(method, path, d=None):
    r = urllib.request.Request(BASE + "/api/" + path, method=method, data=d and json.dumps(d).encode(), headers={"authorization": "Bearer " + PUB})
    return json.loads(urllib.request.urlopen(r, timeout=20).read() or b"null")


def raw(fid):
    r = urllib.request.Request(BASE + "/api/uploads/" + fid, headers={"authorization": "Bearer " + PUB})
    return urllib.request.urlopen(r, timeout=30).read()


def answered(i):  # a session sees an answer only after the time to take it back
    for _ in range(40):
        if a := api("GET", "items/" + i).get("answer"): return a
        time.sleep(.3)
    return {}


def inbox():
    out = []
    while more := api("GET", f"messages?after={out[-1]['id'] if out else 0}"): out += more
    return out


def check(name, ok, more=""):
    global fails
    fails += not ok
    print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)


def png(w, h, rgb):
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    rows = b"".join(b"\0" + b"".join(bytes(rgb if (x // 40 + y // 40) % 2 else (240, 240, 232)) for x in range(w)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def f(name, mime, body): return {"name": name, "mimeType": mime, "buffer": body}


SHOT, RED, BLUE = f("screen.png", "image/png", png(600, 400, (30, 115, 80))), f("red.png", "image/png", png(300, 500, (180, 60, 50))), f("blue.png", "image/png", png(500, 500, (50, 80, 170)))
PDF = f("quote for the van.pdf", "application/pdf", b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF")
NOTES = f("notes.md", "", "# Notes\nbuy paint\n".encode())
VIDEOS = []
if shutil.which("ffmpeg"):
    d = Path(tempfile.mkdtemp(prefix="files-"))
    for end, mime in (("mp4", "video/mp4"), ("mov", "video/quicktime")):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10", "-t", "1", "-pix_fmt", "yuv420p", "-metadata", "location=+10.0000+020.0000/", *(["-movflags", "use_metadata_tags"] if end == "mp4" else []), str(d / f"v.{end}")], check=True)
        VIDEOS.append(f(f"clip.{end}", mime, (d / f"v.{end}").read_bytes()))
    shutil.rmtree(d)

api("PUT", "items/done-1", {"state": "done", "project": "Recipe site", "title": "Search finds recipes by ingredient", "session": "Demo", "silent": True})
api("PUT", "items/build-1", {"state": "building", "project": "Recipe site", "title": "A print button", "session": "Demo", "silent": True})
api("PUT", "items/ask-1", {"state": "review", "project": "Recipe site", "title": "Which colour for the header?", "session": "Demo", "options": ["Green", "Blue"], "silent": True})
api("PUT", "items/ask-2", {"state": "review", "project": "Budget app", "title": "What should the report show?", "session": "Demo", "silent": True})

IDB = "new Promise(done => { const r = indexedDB.open('files', 1); r.onupgradeneeded = () => r.result.createObjectStore('files', {keyPath: 'id'}); r.onsuccess = () => { const q = r.result.transaction('files').objectStore('files').getAll(); q.onsuccess = async () => done(await Promise.all(q.result.sort((a, b) => a.at - b.at).map(async x => ({id: x.id, box: x.box, name: x.name, type: x.type, size: x.size, w: x.w, h: x.h, sha: [...new Uint8Array(await crypto.subtle.digest('SHA-256', x.body))].map(n => n.toString(16).padStart(2, '0')).join('')})))); }; })"

try:
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium-headless-shell")

        def screen(w=390, h=760, dark=False, phone=True, init=None):
            c = b.new_context(viewport={"width": w, "height": h}, has_touch=phone, is_mobile=phone, device_scale_factor=2 if phone else 1, color_scheme="dark" if dark else "light", service_workers="block")
            c.set_default_timeout(8000)
            c.add_cookies([{"name": "board", "value": COOKIE, "url": BASE}])
            if init: c.add_init_script(init)
            g = c.new_page(); g.errs, g.held, g.mode, g.puts, g.posts = [], [], {"put": "pass", "post": "pass"}, [], []
            g.on("pageerror", lambda e: g.errs.append(str(e)))
            def handle(kind, method, seen):
                def run(r):
                    if r.request.method != method: return r.continue_()
                    seen.append(r.request.url)
                    mode = g.mode[kind]
                    if mode == "pass": return r.continue_()
                    if mode == "hold": return g.held.append(r)
                    if mode == "lost reply": r.fetch()
                    r.abort()
                return run
            c.route("**/chat/files/**", handle("put", "PUT", g.puts))
            c.route("**/chat", handle("post", "POST", g.posts))
            return g

        def let(g):
            g.mode.update(put="pass", post="pass")
            while g.held:
                try: g.held.pop(0).continue_()
                except Exception: pass
        def until(g, ok, most=10000):
            for _ in range(most // 50):
                if ok(): return True
                g.wait_for_timeout(50)
            return False
        def shot(g, name):
            if OUT: g.wait_for_timeout(250); g.screenshot(path=f"{OUT}/{name}.png")
        def go(g, path): g.goto(BASE + path); g.wait_for_selector(".clip:not([hidden])", state="attached"); g.evaluate("document.querySelector('.offer')?.remove()"); g.wait_for_timeout(150)
        def attach(g, *files):
            n = g.locator(".att:not(.wait)").count()
            g.set_input_files(".pick-file", list(files))
            until(g, lambda: g.locator(".att.wait").count() == 0 and g.locator(".att").count() >= min(10, n + len(files)), 4000)
        atts = lambda g: g.locator(".att").count()
        line = lambda g: g.locator("#log .line").inner_text() if g.locator("#log .line").count() else ""
        said = lambda g: g.locator("form .say").inner_text().strip()
        val = lambda g: g.input_value(".own textarea")
        def send(g, text=""):
            if text: g.fill(".own textarea", text)
            g.click(".send")
        def arrived(g, n, most=12000): return until(g, lambda: len(inbox()) >= n and "Sending" not in line(g), most)
        stored = lambda g: g.evaluate(IDB)
        empty = lambda g: stored(g) == [] and g.evaluate("Object.keys(localStorage).filter(k => !k.startsWith('marks-')).length") == 0
        fits = lambda g: g.evaluate("document.documentElement.scrollWidth <= innerWidth")
        def one_line(g):
            return g.evaluate("""() => { const t = document.querySelector('.own textarea'), s = getComputedStyle(t), c = document.createElement('canvas').getContext('2d'); c.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`;
                const own = document.querySelector('.own'), clip = own.querySelector('.clip').getBoundingClientRect();
                return { h: t.offsetHeight, row: own.offsetHeight, fits: c.measureText(t.placeholder).width <= t.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight), clip: [clip.width, clip.height], tray: document.querySelector('.tray').offsetHeight }; }""")
        def drag(g, kind, related=False, files=(("drop.png", "image/png"),), on="body"):
            g.evaluate("""([kind, related, files, b64, on]) => { const dt = new DataTransfer(), bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
                for (const [n, t] of files) dt.items.add(new File([bytes], n, { type: t }));
                const e = new DragEvent(kind, { bubbles: true, cancelable: true, dataTransfer: dt, relatedTarget: related ? document.body : null });
                document.querySelector(on).dispatchEvent(e); window.stopped = e.defaultPrevented; }""", [kind, related, list(files), __import__("base64").b64encode(SHOT["buffer"]).decode(), on])
        def unfold(g):  # on a question the box is folded away under the suggested answer
            if g.locator(".abar .alt:not([open])").count(): g.locator(".abar .alt>summary").click()
        def paste(g, text=""):
            g.evaluate("""([b64, text]) => { const dt = new DataTransfer(); dt.items.add(new File([Uint8Array.from(atob(b64), c => c.charCodeAt(0))], 'image.png', { type: 'image/png' })); if (text) dt.items.add(text, 'text/plain');
                const e = new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }); document.querySelector('.own textarea').dispatchEvent(e); window.stopped = e.defaultPrevented; }""", [__import__("base64").b64encode(SHOT["buffer"]).decode(), text])

        # The box, with nothing on it and with files, everywhere it is used
        for w, h, phone in ((320, 568, True), (390, 760, True), (1280, 800, False)):
            for dark in (False, True):
                k, g = f"{w} {'dark' if dark else 'light'}", screen(w, h, dark, phone)
                tag = f"{w}-{'dark' if dark else 'light'}"
                for path, name in (("/chat", "chat"), ("/t/done-1", "task"), ("/t/build-1", "building"), ("/t/ask-1", "answer"), ("/t/ask-2", "answer-open")):
                    go(g, path); unfold(g); m = one_line(g)
                    check(f"{k} {name}: one line high, placeholder on one line, a 44px button, nothing sticks out", m["h"] == 52 and m["row"] == 52 and m["fits"] and min(m["clip"]) >= 44 and m["tray"] == 0 and fits(g), m)
                    if name in ("chat", "answer"): shot(g, f"box-{name}-{tag}")
                    attach(g, SHOT, RED, BLUE, PDF, *VIDEOS[:1])
                    m = one_line(g); shut = g.locator(".shut").first.bounding_box()
                    check(f"{k} {name}: with files the row scrolls, not the page", m["fits"] and m["h"] == 52 and m["clip"] == [0, 0] and fits(g) and shut["width"] >= 44 and g.locator(".plus").count() == 1, (m, shut))
                    check(f"{k} {name}: Send shows without words, the mic stays", g.locator(".send").is_visible() and not g.locator(".own textarea").evaluate("t => t.required"))
                    if name in ("chat", "answer"): shot(g, f"files-{name}-{tag}")
                    while atts(g): g.locator(".shut").first.click()
                    check(f"{k} {name}: all taken off again", one_line(g)["clip"][0] >= 44 and stored(g) == [] and g.locator(".tray").is_hidden())
                check(f"{k}: no script errors", not g.errs, g.errs)
                g.context.close()

        # A sent message with pictures, at each size
        for w, h, phone in ((320, 568, True), (390, 760, True), (1280, 800, False)):
            for dark in (False, True):
                tag, g = f"{w}-{'dark' if dark else 'light'}", screen(w, h, dark, phone)
                go(g, "/chat"); n = len(inbox()); attach(g, SHOT); send(g, "The header overlaps on my phone")
                arrived(g, n + 1)
                attach(g, RED, BLUE, SHOT, PDF); g.mode["post"] = "hold"; send(g)
                until(g, lambda: g.held); g.wait_for_timeout(300); boxes = lambda: g.locator(".msg.you").last.bounding_box(); before = boxes(); shot(g, f"sending-{tag}")
                let(g); arrived(g, n + 2); until(g, lambda: g.locator(".msg.you[data-id]").last.locator("img[src^='/chat/files/']").count() == 3); g.wait_for_timeout(400)
                after = boxes(); shot(g, f"sent-{tag}")
                under = g.evaluate("""() => { const m = [...document.querySelectorAll('.msg.you[data-id]')].at(-2), r = document.createRange(); r.selectNodeContents(m.lastChild);
                    return r.getBoundingClientRect().top - m.querySelector('.files').getBoundingClientRect().bottom }""")
                check(f"{tag}: the words stand clear of the picture above them", under >= 4, under)
                check(f"{tag}: the board's own message takes its place without a jump", abs(after["height"] - before["height"]) < 1 and abs(after["width"] - before["width"]) < 1 and fits(g), (before, after))
                check(f"{tag}: nothing stays on the device", until(g, lambda: empty(g), 4000) and not g.errs, (stored(g), g.errs))
                g.context.close()

        g = screen(); go(g, "/chat")
        check("the picker takes what it should", g.get_attribute(".pick-file", "accept").startswith("image/*,video/*,application/pdf,text/plain") and g.get_attribute(".clip", "aria-label") == "Add a picture or file")
        # A file alone
        n = len(inbox()); attach(g, SHOT); kept = stored(g)[-1:]; send(g); arrived(g, n + 1); m = inbox()[-1]
        check("a file without words is sent", m["text"] == "" and [x["id"] for x in m["files"]] == [kept[0]["id"]] and atts(g) == 0, m)
        check("the board gets the bytes the browser kept", hashlib.sha256(raw(kept[0]["id"])).hexdigest() == kept[0]["sha"] and (m["files"][0]["w"], m["files"][0]["h"]) == (600, 400), m["files"])
        same = g.evaluate("""async (meta) => { const { drawFiles } = await import('/files.js'); const a = drawFiles(meta, true), c = document.querySelector('#log .msg.you:last-of-type .files, #log .msg[data-id="' + [...document.querySelectorAll('.msg.you')].at(-1).dataset.id + '"] .files').cloneNode(true);
            for (const n of [a, c]) n.querySelectorAll('[src]').forEach(e => e.removeAttribute('src')); return a.isEqualNode(c) || [a.outerHTML, c.outerHTML]; }""", m["files"])
        check("the page and the board draw it the same", same is True, same)
        check("a picture alone is quoted as Picture", g.locator(".msg.you").last.get_attribute("data-text") == "Picture")
        # Words and two files, in order
        n = len(inbox()); g.mode["put"] = "hold"; attach(g, RED, NOTES); kept = stored(g)[-2:]; send(g, "Two of them")
        until(g, lambda: g.held)
        check("the line says which file is going", line(g) == "Sending file 1 of 2", line(g))
        check("it shows at once, with its picture and its file", g.locator(".msg.you").last.locator("img[src^='blob:']").count() == 1 and "notes.md" in g.locator(".msg.you").last.inner_text())
        let(g); arrived(g, n + 1); m = inbox()[-1]
        check("words and two files arrive once, in order", len(inbox()) == n + 1 and m["text"] == "Two of them" and [x["id"] for x in m["files"]] == [k["id"] for k in kept] and [x["type"] for x in m["files"]] == ["image/png", "text/plain"], m)
        check("both come through unchanged", [hashlib.sha256(raw(k["id"])).hexdigest() for k in kept] == [k["sha"] for k in kept])
        # Where the camera was
        gps = b"MM\0\x2a\0\0\0\x08\0\x01\x01\x12\0\x03\0\0\0\x01\0\x06\0\0\0\0\0\0GPSLatitude+10.0000"
        jpg = bytes(g.evaluate("() => new Promise(done => { const c = document.createElement('canvas'); c.width = 400; c.height = 300; const x = c.getContext('2d'); x.fillStyle = '#2a7'; x.fillRect(0, 0, 200, 300); c.toBlob(async b => done([...new Uint8Array(await b.arrayBuffer())]), 'image/jpeg'); })"))
        jpg = jpg[:2] + b"\xff\xe1" + struct.pack(">H", len(gps) + 8) + b"Exif\0\0" + gps + jpg[2:]
        n = len(inbox()); attach(g, f("IMG_1.jpg", "image/jpeg", jpg)); kept = stored(g)[-1:]; send(g); arrived(g, n + 1); back = raw(kept[0]["id"])
        check("a photo arrives without its place", b"GPS" not in back and b"Exif" not in back and back[:2] == b"\xff\xd8", back[:80])
        check("and turned the right way up", (kept[0]["w"], kept[0]["h"]) == (300, 400), kept)
        big = bytes(g.evaluate("() => new Promise(done => { const c = document.createElement('canvas'); c.width = 4000; c.height = 3000; c.getContext('2d').fillRect(0, 0, 90, 90); c.toBlob(async b => done([...new Uint8Array(await b.arrayBuffer())]), 'image/jpeg'); })"))
        attach(g, f("big.jpg", "image/jpeg", big)); k0 = stored(g)[-1]
        check("a big photo is made smaller, to 6 megapixels", 5_900_000 < k0["w"] * k0["h"] <= 6_010_000, k0); g.locator(".shut").click()
        for v in VIDEOS:
            n = len(inbox()); check(f"{v['name']} has a place in it to begin with", b"+10.0000+020.0000" in v["buffer"])
            attach(g, v); kept = stored(g)[-1:]; send(g); arrived(g, n + 1); back = raw(kept[0]["id"])
            check(f"{v['name']} arrives without it, same length, same bytes as kept", b"+10.0000" not in back and len(back) == len(v["buffer"]) and hashlib.sha256(back).hexdigest() == kept[0]["sha"], (len(back), len(v["buffer"])))
            check(f"{v['name']} still says it is a video", inbox()[-1]["files"][0]["type"] == v["mimeType"], inbox()[-1]["files"])
        # A failure on the way
        n = len(inbox()); g.mode["put"] = "fail"; attach(g, RED, BLUE); send(g, "Through a tunnel"); until(g, lambda: "Not sent" in line(g))
        msg = g.locator(".msg.you").last
        check("a failed upload says so; words and pictures stay", "Try again" in line(g) and "Edit" in line(g) and "Through a tunnel" in msg.inner_text() and msg.locator("img").count() == 2 and len(inbox()) == n, line(g)); shot(g, "failed-390-light")
        g.mode["put"] = "pass"; g.click("text=Try again"); arrived(g, n + 1); g.wait_for_timeout(500)
        check("Try again sends it once", [m["text"] for m in inbox()[n:]] == ["Through a tunnel"] and len(inbox()[-1]["files"]) == 2)
        # Taking it back
        n = len(inbox()); g.mode["put"] = "fail"; attach(g, RED); send(g, "Wrong one"); until(g, lambda: "Not sent" in line(g)); g.click("text=Edit")
        check("Edit puts words and file back in the box", until(g, lambda: atts(g) == 1) and val(g) == "Wrong one" and "Not sent" not in line(g), (atts(g), val(g)))
        g.mode["put"] = "pass"; send(g); arrived(g, n + 1)
        check("and it can be sent again", [m["text"] for m in inbox()[n:]] == ["Wrong one"] and len(inbox()[-1]["files"]) == 1)
        # The reply gets lost
        n = len(inbox()); g.mode["post"] = "lost reply"; attach(g, BLUE); send(g, "Only once"); arrived(g, n + 1); g.wait_for_timeout(600); g.mode["post"] = "pass"
        check("a lost reply does not double it", [m["text"] for m in inbox()[n:]] == ["Only once"] and g.locator(".msg.you", has_text="Only once").count() == 1 and "Not sent" not in line(g), (inbox()[n:], line(g)))
        # Closed during the upload
        n = len(inbox()); g.mode["put"] = "hold"; attach(g, RED); kept = stored(g)[-1:]; send(g, "Closed halfway"); until(g, lambda: g.held); g.mode["put"] = "pass"; g.held.clear(); g.reload(); arrived(g, n + 1); g.wait_for_timeout(500)
        check("closed during the upload: it goes out once, with its file", [m["text"] for m in inbox()[n:]] == ["Closed halfway"] and [x["id"] for x in inbox()[-1]["files"]] == [kept[0]["id"]] and g.locator(".msg.you", has_text="Closed halfway").count() == 1, inbox()[n:])
        # Offline
        n = len(inbox()); g.context.set_offline(True)
        attach(g, RED); a = stored(g)[-1]; send(g, "first offline"); attach(g, BLUE); z = stored(g)[-1]; send(g, "second offline")
        g.wait_for_timeout(500); g.context.set_offline(False); until(g, lambda: "Not sent" in line(g), 6000)
        if "Not sent" in line(g): g.click("text=Try again")
        arrived(g, n + 2)
        check("offline: both go out later, each with its own file", [(m["text"], [x["id"] for x in m["files"]]) for m in inbox()[n:]] == [("first offline", [a["id"]]), ("second offline", [z["id"]])], inbox()[n:])
        check("nothing is left on the device", until(g, lambda: empty(g), 4000), (stored(g), g.evaluate("JSON.stringify(localStorage)")))
        # A file that went from the device
        g.mode["put"] = "fail"; attach(g, RED); send(g, "Gone file"); until(g, lambda: "Not sent" in line(g)); n = len(inbox())
        g.evaluate("new Promise(d => { const r = indexedDB.open('files'); r.onsuccess = () => { const t = r.result.transaction('files', 'readwrite'); t.objectStore('files').clear(); t.oncomplete = d; }; })")
        g.mode["put"] = "pass"; g.click("text=Try again"); until(g, lambda: "no longer" in line(g))
        check("a file that is gone from the device is said so, with Edit", "Not sent: a file is no longer on this device." in line(g) and "Edit" in line(g) and len(inbox()) == n, line(g))
        g.click("text=Edit"); check("and the words come back", val(g) == "Gone file" and atts(g) == 0 and g.locator(".msg.you", has_text="Gone file").count() == 0); g.fill(".own textarea", "")
        # Refused by the board
        g.context.route("**/chat/files/**", lambda r: r.fulfill(status=415, body="{}") if r.request.method == "PUT" else r.fallback())
        attach(g, RED); send(g); until(g, lambda: "Not sent" in line(g))
        check("a file the board refuses is final", "that file can't be sent" in line(g) and "Edit" in line(g) and "Try again" not in line(g), line(g))
        g.click("text=Edit"); until(g, lambda: atts(g) == 1); g.locator(".shut").click(); g.context.unroute("**/chat/files/**")
        check("no script errors in Chat", not g.errs, g.errs)
        g.context.close()

        # From the home page and from a task
        g = screen(); go(g, "/chat"); n = len(inbox())
        go(g, "/t/done-1"); g.mode["put"] = "hold"; attach(g, RED); send(g, "Like this"); g.wait_for_url("**/chat"); until(g, lambda: g.held)
        check("from a task: Chat opens and uploads there", "Sending file 1 of 1" in line(g) and "Search finds recipes" in g.locator(".msg.you").last.inner_text(), line(g))
        let(g); arrived(g, n + 1); check("the assistant gets the task and the file", inbox()[-1]["about"]["id"] == "done-1" and len(inbox()[-1]["files"]) == 1, inbox()[-1])

        # Left the moment it arrived
        go(g, "/t/done-1"); n = len(inbox()); attach(g, RED); send(g, "Leaving at once"); until(g, lambda: len(inbox()) > n); go(g, "/t/done-1"); g.wait_for_timeout(300)
        check("a file that went is no draft again", atts(g) == 0, atts(g))
        go(g, "/chat"); check("and leaves the device", until(g, lambda: empty(g), 4000), (stored(g), g.evaluate("localStorage.outbox")))
        # Drafts stay with their task
        go(g, "/t/done-1"); attach(g, RED); go(g, "/t/build-1"); g.wait_for_timeout(300)
        check("a draft on one task does not show on another", atts(g) == 0)
        go(g, "/chat"); g.wait_for_timeout(300); check("nor in Chat", atts(g) == 0)
        go(g, "/t/done-1"); check("and is there on the way back", until(g, lambda: atts(g) == 1))
        g.locator(".shut").click(); check("taken off, it leaves the device", until(g, lambda: stored(g) == [], 4000), stored(g))

        # Picker, drop, paste, remove
        go(g, "/chat"); url = g.url
        drag(g, "dragenter"); drag(g, "dragover")
        hint = g.locator(".drop")
        check("dragging a file shows a hint that takes no taps", hint.count() == 1 and hint.evaluate("e => getComputedStyle(e).pointerEvents") == "none" and "Drop to add" in hint.inner_text() and g.evaluate("window.stopped"))
        shot(g, "drop-hint-390-light")
        drag(g, "dragleave", related=True, on="#log"); check("moving over a child does not take it away", hint.count() == 1)
        drag(g, "dragleave"); check("leaving the window does", hint.count() == 0)
        drag(g, "dragover"); g.evaluate("addEventListener('keydown', e => window.taken = e.defaultPrevented)"); g.keyboard.press("Escape"); check("so does Escape, which does nothing else then", hint.count() == 0 and g.evaluate("window.taken"))
        check("and stays on the page", g.url == url, g.url)
        k = screen(); go(k, "/chat"); k.keyboard.press("Escape"); check("without the hint Escape goes back, as on every page", until(k, lambda: k.url != url), k.url); k.context.close()
        g.evaluate("() => { const dt = new DataTransfer(); dt.setData('text/plain', 'words'); document.body.dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: dt })); }")
        check("dragged words show no hint", hint.count() == 0)
        drag(g, "dragover"); drag(g, "drop")
        check("a drop adds the file and stays on the page", until(g, lambda: g.locator(".att img").count() == 1) and hint.count() == 0 and g.url == url and g.evaluate("window.stopped"))
        paste(g); check("a pasted screenshot is added", until(g, lambda: g.locator(".att img").count() == 2) and g.evaluate("window.stopped"))
        paste(g, "some words"); g.wait_for_timeout(300); check("when there are words too, the words win", atts(g) == 2 and not g.evaluate("window.stopped"))
        g.locator(".shut").first.focus(); g.keyboard.press("Enter"); g.wait_for_timeout(200); check("a file can be removed with the keyboard", atts(g) == 1 and len(stored(g)) == 1, (atts(g), stored(g)))
        g.locator(".shut").click()
        # What can't go
        attach(g, f("x.heic", "image/heic", b"\0\0\0\x18ftypheic" + b"junk" * 20))
        check("a picture this browser can't open is refused in words", said(g) == "This browser can't open that picture. Send it from the phone, or save it as JPEG first." and atts(g) == 0, said(g))
        attach(g, f("long.mp4", "video/mp4", b"\0\0\0\x18ftypisom" + bytes(26 * 1024 * 1024)))
        check("26 MB is refused", said(g) == "That video is over 25 MB. Trim it in Photos first." and atts(g) == 0, said(g))
        attach(g, f("data.bin", "application/octet-stream", b"\x01\x02\0\x03\xff" * 20))
        check("other kinds are refused in words", said(g) == "Only pictures, videos, PDFs and plain text can be sent." and atts(g) == 0, said(g))
        attach(g, *[f(f"n{i}.txt", "text/plain", f"note {i}".encode()) for i in range(11)])
        check("the 11th file is refused", atts(g) == 10 and said(g) == "Up to 10 files in one message." and g.locator(".plus").count() == 0, (atts(g), said(g)))
        check("ten fit without the page moving sideways", fits(g))
        while atts(g): g.locator(".shut").first.click()
        # A typed yes with a file
        api("PUT", "items/yes-1", {"state": "building", "project": "Recipe site", "title": "Put it live", "yes": "put the search live", "silent": True})
        go(g, "/chat"); n = len(inbox()); attach(g, RED); send(g, "Put the search live"); arrived(g, n + 1)
        check("typed words with a file still count as a yes", bool(api("GET", "items/yes-1").get("typed")), api("GET", "items/yes-1"))

        # Pictures that arrive after the page loaded open in the viewer
        go(g, "/chat"); n = len(inbox()); attach(g, BLUE); send(g, "Look"); arrived(g, n + 1)
        until(g, lambda: g.locator(".msg.you").last.locator("img[src^='/chat/files/']").count() == 1)
        g.locator(".msg.you").last.locator("a.view").click()
        d = g.locator("dialog[open]")
        check("a new picture opens in the viewer, full size", d.count() == 1 and d.locator(".slide img").last.evaluate("e => !e.hasAttribute('width')") and until(g, lambda: d.locator(".slide img").last.evaluate("e => e.naturalWidth == 500 && e.getBoundingClientRect().width > 300")))
        shot(g, "viewer-390-light")
        g.go_back(); check("Back closes it", until(g, lambda: d.count() == 0) and g.url.endswith("/chat"))
        g.locator(".msg.you").last.locator("a.view").dblclick(); g.wait_for_timeout(300)
        check("a double-click opens it and starts no reply", g.locator("dialog[open]").count() == 1 and g.locator(".talk .quote").is_hidden()); g.go_back(); g.wait_for_timeout(300)
        if VIDEOS:
            n = len(inbox()); attach(g, VIDEOS[0]); send(g); arrived(g, n + 1)
            until(g, lambda: g.locator(".msg.you").last.locator("video[src^='/chat/files/']").count() == 1)
            g.locator(".msg.you").last.locator("a.view").click()
            check("a video plays in the viewer", until(g, lambda: g.locator("dialog[open] .slide video[controls]").count() >= 1)); g.go_back()
        check("no script errors in the viewer", not g.errs, g.errs)
        g.context.close()

        # A laptop: drop on a task, and the hint
        g = screen(1280, 800, False, False); go(g, "/t/done-1"); drag(g, "dragover"); shot(g, "drop-hint-1280-light"); drag(g, "drop")
        check("on a laptop a drop on a task is added there", until(g, lambda: g.locator(".att img").count() == 1) and g.url.endswith("/t/done-1")); g.locator(".shut").click()
        g.context.close()

        # Answering with files
        g = screen(); go(g, "/t/ask-2"); attach(g, RED)
        g.fill("textarea[name=note]", ""); g.mode["put"] = "fail"; g.click(".send"); until(g, lambda: "Not sent." in said(g))
        check("a failed answer says so and keeps the file", "Try again" in said(g) and atts(g) == 1 and g.url.endswith("/t/ask-2") and api("GET", "items/ask-2")["state"] == "review", said(g)); shot(g, "answer-failed-390-light")
        g.mode["put"] = "pass"; g.puts.clear(); g.click("text=Try again"); g.wait_for_url("**/*sent=ask-2*")
        a = answered("ask-2")
        check("a file alone is an answer, sent once", len(a["files"]) == 1 and a["choice"] == "" and a["note"] == "" and len(g.puts) == 1, (a, g.puts))
        check("its draft goes when it arrived", until(g, lambda: stored(g) == [], 4000), stored(g))
        check("the toast names it", "Picture" in g.locator(".toast").inner_text() if g.locator(".toast").count() else True)
        go(g, "/t/ask-2"); check("the task shows the picture in your answer", g.locator(".said a.view img").count() == 1 and g.locator(".said strong").count() == 0); shot(g, "answered-390-light")
        go(g, "/t/ask-1"); attach(g, BLUE, PDF); g.mode["put"] = "hold"; g.fill("textarea[name=note]", "Like the picture")
        g.click("button[name=choice][value='1']"); until(g, lambda: g.held)
        check("buttons wait while it sends", g.locator("form.answer .opt").first.is_disabled() and g.locator(".send").is_disabled() and "Sending file 1 of 2" in said(g), said(g)); shot(g, "answer-sending-390-light")
        g.evaluate("document.querySelector('form.answer').requestSubmit()"); g.wait_for_timeout(200)
        check("and a second tap does nothing", len(g.held) == 1); let(g); g.wait_for_url("**/*sent=ask-1*")
        a = answered("ask-1")
        check("an option, words and two files arrive together", a["choice"] == "Blue" and a["note"] == "Like the picture" and [x["type"] for x in a["files"]] == ["image/png", "application/pdf"], a)
        check("nothing is left on the device or in the browser's storage", until(g, lambda: empty(g), 4000), (stored(g), g.evaluate("JSON.stringify(localStorage)")))
        check("no script errors when answering", not g.errs, g.errs)
        g.context.close()

        # The home page does not refresh over files
        g = screen(); api("DELETE", "items/ask-1"); api("DELETE", "items/ask-2"); go(g, "/")
        m = one_line(g); check("home: one line high", m["h"] == 52 and m["fits"] and fits(g), m); shot(g, "home-390-light")
        attach(g, RED); g.evaluate("window.stayed = 1; document.dispatchEvent(new Event('visibilitychange'))"); g.wait_for_timeout(500)
        check("the home page does not reload while files are on the box", g.evaluate("window.stayed === 1") and atts(g) == 1); shot(g, "home-files-390-light")
        n = len(inbox()); g.mode["put"] = "hold"; send(g, "From home with a file"); g.wait_for_url("**/chat"); until(g, lambda: g.held)
        check("from home: the upload happens in Chat", "Sending file 1 of 1" in line(g) and len(inbox()) == n, line(g)); let(g); arrived(g, n + 1)
        check("and arrives once", [x["text"] for x in inbox()[n:]] == ["From home with a file"])
        check("no script errors at home", not g.errs, g.errs)
        g.context.close()

        # No storage for files
        g = screen(init="indexedDB.open = () => { throw new Error('private'); };"); go(g, "/chat"); attach(g, RED)
        check("a browser that can't keep files says so and adds nothing", said(g) == "This browser can't keep files here. Open the board outside a private window." and atts(g) == 0, said(g))
        n = len(inbox()); send(g, "Words still go"); arrived(g, n + 1); check("and words still go", inbox()[-1]["text"] == "Words still go" and not g.errs, g.errs)
        b.close()
finally:
    for i in ("done-1", "build-1", "ask-1", "ask-2", "yes-1"):
        try: api("DELETE", "items/" + i)
        except Exception: pass
print("FAILED" if fails else "ALL PASS", fails)
sys.exit(bool(fails))
