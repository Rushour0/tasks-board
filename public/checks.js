// The Checks page: Run now, Pause and Fix it without leaving it, and the rows as the laptop reports them. Without this file every
// button is a plain form.
import { watch } from "./bell.js";
import { voice } from "./voice.js";

const box = document.querySelector("#checks");
let drawn = box?.innerHTML; // the same again is not drawn again

const speech = new WeakMap(), wire = (form) => speech.set(form, voice(form));

// Puts the rows of a fresh page in place of these, keeping what is open and where the focus is.
async function draw(answer) {
  const fresh = new DOMParser().parseFromString(await answer.text(), "text/html").querySelector("#checks");
  if (!fresh) return false;
  if (fresh.innerHTML === drawn) return true;
  drawn = fresh.innerHTML;
  const open = new Set([...box.querySelectorAll("details[open]")].map((d) => d.dataset.key));
  for (const d of fresh.querySelectorAll("details")) d.open = open.has(d.dataset.key) || d.open;
  const at = box.contains(document.activeElement) ? document.activeElement.closest("[data-key]")?.dataset.key : null;
  // A box someone writes or speaks in is carried over as it is, with its words and its microphone.
  const held = document.activeElement?.matches?.(".ck-say textarea") && box.contains(document.activeElement) ? document.activeElement : null, caret = held && [held.selectionStart, held.selectionEnd];
  const boxes = new Map([...box.querySelectorAll(".ck-say")].map((f) => [f.dataset.box, f]));
  for (const f of fresh.querySelectorAll(".ck-say")) { const was = boxes.get(f.dataset.box); if (was) f.replaceWith(was); else wire(f); }
  box.replaceChildren(...fresh.childNodes);
  if (held?.isConnected) { held.focus({ preventScroll: true }); held.setSelectionRange(...caret); }
  else if (at) [...box.querySelectorAll("[data-key]")].find((e) => e.dataset.key === at)?.querySelector("summary, button, a")?.focus({ preventScroll: true });
  return true;
}

if (box) {
  box.querySelectorAll(".ck-say").forEach(wire);
  let sending = false, pressed = 0;
  box.addEventListener("submit", async (e) => {
    const form = e.target;
    e.preventDefault();
    if (sending) return;
    speech.get(form)?.begin();
    if (form.elements.text && !form.elements.text.value.trim()) return;
    sending = true;
    pressed++;
    // Where the answer is no page of checks (signed out, offline), the browser sends it its own way and shows what comes back.
    const answer = await fetch(form.action, { method: "POST", body: new URLSearchParams(new FormData(form)) }).catch(() => null);
    if (answer?.ok && form.elements.text) { form.elements.text.value = ""; speech.get(form)?.sent(); } // refused: the words stay
    const done = answer && (await draw(answer).catch(() => false));
    sending = false;
    if (!done) form.submit();
  });
  watch(async () => {
    const before = pressed, answer = await fetch("/checks", { cache: "no-store" }).catch(() => null);
    if (answer?.ok && !sending && before === pressed) await draw(answer); // one that left before a press would undo it on the screen
  });
}
