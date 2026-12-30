// A box to write in and what hangs on it: voice, files, the kept draft, sending.
// app.js wires the one on the page, peek.js the one in the sheet; "signal" takes everything off again when the sheet closes, and "send" takes
// the place of sending the form, once its files have arrived.
import { voice } from "./voice.js";
import * as outbox from "./outbox.js";
import * as files from "./files.js";

const outgoing = () => new Set(outbox.list().flatMap((m) => m.files ?? []).map((f) => f.id));

export function wire(form, { signal, after = null, chatting = false, send = null } = {}) {
  const talk = form.matches(".talk"), at = { signal };
  // The held answers (see .hold) also ignore a press that began before they could be pressed, however late the finger lifts.
  if (form.matches(".hold")) {
    let began = false;
    form.addEventListener("pointerdown", () => (began = true), true);
    form.addEventListener("click", (e) => { if (e.detail && !began) { e.preventDefault(); e.stopPropagation(); } }, true);
  }
  const speech = voice(form, signal);
  const tray = files.tray(form, speech.say, outgoing, after, signal);
  // Takes the message out of the box. It is stored before the box is emptied.
  function take(quote, first) {
    const { text, about, spoken } = form.elements;
    speech.begin();
    const list = tray.list();
    if (!text.value.trim() && !list.length) return null;
    if (list.length > files.MOST) { speech.say(`Up to ${files.MOST} files in one message.`); return null; }
    const stored = outbox.add({ text: text.value.trim(), about: about?.value ?? "", title: about ? document.querySelector("#pk-title, h1:not(.sr)").textContent : "", spoken: spoken.value === "1", quote: quote?.() ?? null, ...(first && { first: true }), ...(list.length && { files: list }) });
    text.value = "";
    speech.sent();
    tray.release();
    return { stored, files: list.length };
  }
  // Send waits for a file that is still being made ready; nothing goes without it.
  let waits = false;
  async function ready() {
    if (waits) return false;
    if (!tray.busy) return true;
    waits = true;
    const all = await tray.settled();
    waits = false;
    return all;
  }
  if (talk && !chatting) form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (tray.busy && !(await ready())) return;
    const next = !outbox.list().length, took = take(undefined, e.submitter?.name === "first");
    if (!took) return;
    // A head start; Chat tries again with the same id. Files are sent from Chat, where their progress shows.
    if (!took.stored || (next && !took.files)) { const trip = outbox.post(outbox.list()[0]); if (!took.stored) await trip; }
    location.assign("/chat");
  });
  // An answer with files: they go first, then the form, with the button that was pressed. Without files it is sent as ever.
  if (!talk) {
    let going = false;
    const buttons = () => form.querySelectorAll("button"), free = () => { going = false; buttons().forEach((b) => (b.disabled = false)); };
    const extra = (name, value) => {
      let input = form.querySelector(`input[type=hidden][name=${name}]`);
      if (!input) form.append((input = Object.assign(document.createElement("input"), { type: "hidden", name })));
      input.value = value;
    };
    form.addEventListener("submit", async (e) => {
      speech.begin(); // the words stay on this device until the next page says they arrived
      if (!tray.count && !going) return;
      e.preventDefault();
      if (going) return;
      going = true;
      const by = e.submitter, choice = by?.name === "choice" ? by.value : "", first = by?.name === "first" ? "1" : "";
      buttons().forEach((b) => (b.disabled = true));
      if (!(await tray.settled())) return free();
      const list = tray.list();
      for (const [n, f] of list.entries()) {
        speech.say(`Sending file ${n + 1} of ${list.length}`);
        const file = await files.get(f.id), got = file ? await outbox.upload(file) : "lost";
        if (got === "sent") continue;
        free();
        if (got === "lost") return speech.say("Not sent: a file is no longer on this device.");
        if (got === "refused") return speech.say("Not sent: that file can't be sent.");
        return speech.say(got === "signed out" ? "Not sent: sign in again first." : "Not sent.", () => form.requestSubmit(by), "Try again");
      }
      speech.say("Sending");
      extra("files", list.map((f) => f.id).join(","));
      extra("choice", choice);
      extra("first", first);
      if (!send) return form.submit();
      going = false;
      send();
    });
    addEventListener("pageshow", (e) => { if (e.persisted && going) { free(); speech.say(""); } }, at);
  }

  // Leaving with a half-typed note would lose it.
  const note = form.elements.note ?? (form.elements.about ? form.elements.text : null);
  if (note) {
    const answer = note.name === "note", store = answer ? localStorage : sessionStorage, key = "note:" + (form.elements.about?.value ?? new URL(form.action).pathname);
    note.value ||= store.getItem(key) ?? "";
    note.addEventListener("input", () => form.elements.spoken?.value || store.setItem(key, note.value)); // spoken words are kept by voice.js
    form.addEventListener("submit", () => answer || store.removeItem(key)); // an answer stays on this device until the next page says it arrived
  }
  return { speech, tray, take, ready };
}
