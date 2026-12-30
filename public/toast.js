// The note with Undo at the top. Without this file it leaves by itself. This adds the ways to put it away: a swipe up, the X and Esc.
// Put away or gone, it does not come back: the address no longer names what it was about. The answer itself stays sent.
const FAR = 24; // pixels of swipe that count

export function wear(note) {
  let from = null, swiped = false;
  const off = new AbortController(), at = { signal: off.signal };
  function gone() {
    off.abort();
    if (!note.isConnected) return; // another one took its place
    note.remove();
    const u = new URL(location.href);
    for (const k of ["sent", "later", "replied", "posting", "gone"]) u.searchParams.delete(k);
    history.replaceState(history.state, "", u);
  }
  function away() {
    note.classList.add("away");
    setTimeout(gone, 400); // for a page in the background, where no animation ends
  }
  const x = document.createElement("button");
  x.type = "button"; x.className = "hide"; x.setAttribute("aria-label", "Hide");
  x.addEventListener("click", away);
  note.prepend(x);
  note.addEventListener("animationstart", (e) => e.animationName === "leave" && note.classList.add("away")); // from here on nothing holds it
  note.addEventListener("animationend", (e) => e.animationName === "leave" && gone());

  note.addEventListener("pointerdown", (e) => { if (e.isPrimary && e.pointerType !== "mouse") { from = e.clientY; swiped = false; note.classList.add("held"); } });
  addEventListener("pointermove", (e) => {
    if (from === null || !e.isPrimary) return;
    const up = Math.min(0, e.clientY - from);
    if (up < -6) swiped = true;
    note.style.transform = swiped ? `translateY(${up}px)` : "";
  }, at);
  const lift = (e) => {
    if (from === null || !e.isPrimary) return;
    const up = e.clientY - from;
    from = null; note.classList.remove("held");
    if (e.type === "pointerup" && up <= -FAR) away(); else note.style.transform = "";
  };
  addEventListener("pointerup", lift, at);
  addEventListener("pointercancel", lift, at);
  note.addEventListener("click", (e) => { if (swiped) { e.preventDefault(); e.stopPropagation(); swiped = false; } }, true); // a swipe over Undo is no tap on it

  // On the document, so it has its turn before the page's own Esc (keys.js), which goes back.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || e.defaultPrevented || e.isComposing || !note.isConnected) return;
    if (document.activeElement?.matches("input, textarea, select") || document.querySelector("dialog[open], details.machines[open], [aria-expanded=true]")) return;
    e.preventDefault();
    away();
  }, at);
}
const first = document.querySelector(".toast");
if (first) wear(first);
