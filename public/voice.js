// Speak a message: tap the mic, talk, tap Stop, read it, send it. The browser turns speech into words; the board never gets any sound.
const Recogniser = window.SpeechRecognition ?? window.webkitSpeechRecognition;
const DEAF = 15_000; // some iPhones start listening and then never answer

const android = /Android/.test(navigator.userAgent);
// Some Android phones send "add", "add dark", "add dark mode" as three finished results. Only the last one counts.
function wordsOf(results) {
  const parts = [];
  for (const r of results) {
    const text = r[0].transcript.trim(), last = parts.at(-1);
    if (!text) continue;
    if (last && (last.unsure || (android && text.startsWith(last.text + " ")))) parts.pop();
    parts.push({ text, unsure: android && r.isFinal && r[0].confidence === 0 });
  }
  return parts.map((p) => p.text).join(" ");
}
const join = (...parts) => parts.map((p) => p.trim()).filter(Boolean).join(" ");

// Works on a chat box and on the box under a question. Without speech in the browser the mic stays hidden and the box is only for typing.
export function voice(form, signal) {
  const box = form.elements.text ?? form.elements.note, row = box.parentElement, mic = form.querySelector(".mic"), toss = form.querySelector(".toss"), line = form.querySelector(".say");
  // Each question keeps its own words, so they never turn up under another one.
  const answering = box.name === "note", key = "spoken:" + (answering ? new URL(form.action).pathname : form.elements.about?.value ?? ""), hint = box.placeholder;
  const most = box.maxLength * .95; // stop a little before the box is full
  const say = (text, undo, word = "Undo") => {
    line.textContent = text;
    line.hidden = !text;
    if (!undo) return;
    const b = document.createElement("button");
    b.type = "button"; b.textContent = word; b.onclick = undo;
    line.append(b);
  };
  const store = (text) => { try { text ? localStorage.setItem(key, text) : localStorage.removeItem(key); } catch {} };
  const spoken = (on) => { form.elements.spoken.value = on ? "1" : ""; row.classList.toggle("spoken", on); };
  const put = (text) => { box.value = text; store(text); box.dispatchEvent(new Event("put")); box.scrollTop = box.scrollHeight; if (answering && live) row.scrollIntoView({ block: "nearest" }); };
  const done = () => { spoken(false); store(""); say(""); };

  let now = null; // the recogniser whose words still count
  let live = false, before = "", silent = 0, timer, awake;
  const drop = () => { clearTimeout(timer); const r = now; now = null; r?.abort(); };
  function rest(message = "") { // back to a box that can be edited and sent
    clearTimeout(timer);
    live = false;
    row.classList.remove("live");
    box.readOnly = false;
    box.placeholder = hint;
    mic.querySelector("b").textContent = "";
    mic.setAttribute("aria-label", "Speak");
    awake?.then((lock) => lock?.release()).catch(() => {});
    awake = null;
    if (!box.value.trim()) spoken(false);
    say(message);
  }
  const kept = (why) => (box.value.trim() ? `${why} Your words are kept. Tap the mic to carry on.` : `${why} Tap the mic to try again.`);
  const NOTHING = "I didn't hear anything. Tap the mic to try again.";
  const WRONG = {
    "not-allowed": matchMedia("(display-mode: standalone)").matches ? "The microphone is blocked. Hold the Tasks icon on your home screen, open App info, allow the microphone, then tap the mic again."
      : "The microphone is blocked for this site. Allow it in the site settings, next to the address, then tap the mic again.",
    "audio-capture": "No microphone was found, or another app is using it.",
    "service-not-allowed": "This browser can't turn speech into text here. Use the mic on your keyboard.",
    "language-not-supported": "This browser can't turn your language into text here. Use the mic on your keyboard.",
  };

  function listen() {
    const r = (now = new Recogniser());
    let heard = false, wrong = "";
    before = box.value;
    r.lang = navigator.language;
    r.continuous = r.interimResults = true;
    const deaf = () => { drop(); rest(kept("Nothing is coming from the microphone. The mic on your keyboard may work better.")); };
    r.onstart = () => {
      if (now !== r || !live) return;
      box.placeholder = answering ? "Listening. Say your answer." : "Listening. Say what you need.";
      timer = setTimeout(deaf, DEAF);
    };
    r.onresult = (e) => {
      if (now !== r) return;
      clearTimeout(timer);
      const words = wordsOf(e.results);
      heard ||= !!words;
      put(join(before, words));
      if (live && box.value.length > most) { drop(); rest("That is as long as one message can be. Send this first."); }
    };
    r.onerror = (e) => { wrong = e.error; };
    r.onend = () => {
      if (now !== r) return;
      now = null;
      clearTimeout(timer);
      if (!live) { if (!box.value.trim()) rest(line.textContent || NOTHING); return; }
      silent = heard ? 0 : silent + 1;
      if (WRONG[wrong]) return rest(WRONG[wrong]);
      if (wrong === "network") return rest(kept("The connection was lost."));
      if (silent > 1) return rest(box.value.trim() ? "" : NOTHING);
      listen(); // browsers stop after a pause; a person thinking is not finished
    };
    try { r.start(); } catch { drop(); rest(kept("The microphone did not start.")); }
  }
  function start() {
    drop();
    silent = 0;
    live = true;
    spoken(true);
    row.classList.add("live");
    box.readOnly = true; // no keyboard over the words
    box.placeholder = "One moment";
    mic.querySelector("b").textContent = "Stop";
    mic.setAttribute("aria-label", "Stop");
    say("");
    if (answering) row.scrollIntoView({ block: "nearest" });
    awake = navigator.wakeLock?.request("screen").catch(() => null);
    listen();
  }
  // The last words can arrive a moment after Stop. They still count, until the text is edited or sent.
  function stop(message) {
    const r = now;
    rest(message);
    if (!r) return;
    spoken(true);
    r.stop();
    timer = setTimeout(() => { if (now === r) { drop(); if (!box.value.trim()) rest(line.textContent || NOTHING); } }, 2500);
  }

  if (Recogniser) mic.hidden = false;
  mic.addEventListener("click", () => (live ? stop() : start()));
  toss.addEventListener("click", () => {
    const text = box.value;
    drop();
    rest();
    box.value = "";
    done();
    if (text.trim()) say("Thrown away.", () => { spoken(true); put(text); say(""); });
  });
  box.addEventListener("input", () => {
    if (now) drop();
    if (!row.classList.contains("spoken")) return;
    if (box.value) store(box.value); else done();
  });
  document.addEventListener("visibilitychange", () => { if (live && document.visibilityState === "hidden") stop(kept("Listening stopped when the screen went away.")); }, { signal });

  addEventListener("pagehide", () => live && stop(), { signal }); // leaving, or a swipe to the next question
  signal?.addEventListener("abort", () => { if (live || now) { drop(); rest(); } }); // the box is taken away

  let left = "";
  try { left = localStorage.getItem(key) ?? ""; } catch {}
  if (left) { spoken(true); put(left); say("You said this earlier. It was not sent."); }
  else spoken(form.elements.spoken.value === "1" && !!box.value); // a reload can bring both back
  return {
    say,
    begin() { if (live || now) { drop(); rest(); } },
    sent: done,
    back(text, wasSpoken) { // a message that did not get through, to change it
      const all = join(text, box.value);
      if (wasSpoken || row.classList.contains("spoken")) { spoken(true); put(all); } else box.value = all;
      box.focus();
    },
  };
}
