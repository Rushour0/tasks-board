// A code review page: the pen opens a box, and the pen's Save, the cross and "Put back" are sent from here, so the page does not move.
// Without this file the cross and "Put back" load the page again, and there is no pen.
const main = document.querySelector("main"), bar = main.querySelector(".rbar"), cms = main.querySelector(".cms");
const go = () => bar.querySelector(".go");
const pens = (root) => root.querySelectorAll(".pen").forEach((b) => (b.hidden = false));
const editor = (card, open) => { card.querySelector(".ed").hidden = !open; card.querySelector(":scope>p:not(.at)").hidden = open; };
const unsaved = () => [...cms.querySelectorAll(".ed:not([hidden]) textarea")].some((t) => t.value !== t.defaultValue);
function say(where, words) {
  where.querySelector(":scope>.error")?.remove();
  where.append(Object.assign(document.createElement("p"), { className: "error", role: "alert", textContent: words }));
}

// The ticket goes on the button only where all of it fits on one line.
function also() {
  const button = go().querySelector("summary"), more = button.querySelector(".also");
  if (!more) return;
  more.hidden = false;
  more.hidden = button.offsetHeight > 53;
}
async function send(form, button, how) {
  const card = form.closest(".cm") ?? form, body = new URLSearchParams(new FormData(form, button));
  if (how) body.set("do", how);
  const r = await fetch(form.getAttribute("action"), { method: "POST", body }).catch(() => null);
  const doc = r && new DOMParser().parseFromString(await r.text().catch(() => ""), "text/html"), fresh = doc?.querySelector(".cms");
  if (!r?.ok || !fresh) {
    const box = form.querySelector("[role=switch]");
    if (box) box.checked = box.defaultChecked; // it shows what is stored
    return say(card, doc?.querySelector("main .error")?.textContent ?? "Not saved. Try again.");
  }
  if (fresh.dataset.stamp !== cms.dataset.stamp) return location.reload(); // the session sent a new text: all of it has to be read
  const y = scrollY;
  for (const next of fresh.querySelectorAll(".cm")) {
    const old = cms.querySelector(`.cm[data-n="${next.dataset.n}"]`);
    if (old !== card && old.querySelector(".ed:not([hidden])")) continue; // somebody is still writing in it
    const open = old.querySelector("details")?.open;
    pens(next);
    if (open && next.querySelector("details")) next.querySelector("details").open = true;
    old.replaceWith(next);
  }
  cms.querySelector(".gh").replaceWith(fresh.querySelector(".gh"));
  cms.querySelector(".tnote")?.replaceWith(fresh.querySelector(".tnote"));
  const next = doc.querySelector(".rbar .go");
  next.open = go().open;
  go().replaceWith(next);
  also();
  scrollTo(0, y);
}

bar.classList.add("js");
pens(cms);
also();
cms.addEventListener("change", (e) => { if (e.target.matches("[role=switch]")) send(e.target.form, null, e.target.checked ? "ticket-on" : "ticket-off"); });
cms.addEventListener("click", (e) => {
  const card = e.target.closest(".cm");
  if (e.target.closest(".pen")) { editor(card, true); card.querySelector("textarea").focus(); }
  if (e.target.closest(".cancel")) { card.querySelector("textarea").value = card.querySelector("textarea").defaultValue; card.querySelector(":scope>.error")?.remove(); editor(card, false); }
});
cms.addEventListener("submit", (e) => { e.preventDefault(); send(e.target, e.submitter); });
// What gets posted is what was saved, so a change that is still in a box stops the yes.
bar.addEventListener("submit", (e) => { if (e.target.matches("[action='/yes']") && unsaved()) { e.preventDefault(); say(go().querySelector(".yes"), "Save or cancel your change first."); } });
// An open box has taken its button's place: a tap anywhere else, or Esc, puts it away. What was typed stays in it.
const open = () => bar.querySelector("details[open]");
document.addEventListener("click", (e) => { if (e.target.isConnected && !bar.contains(e.target) && open()) open().open = false; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && open()) { e.preventDefault(); open().open = false; } }, true);
