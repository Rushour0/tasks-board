// "Find" at the top of Home, Tasks and Chat opens a box over the page. The board searches while you type. Without this file, or before it
// has loaded, Find is a link to the page that does the same (/find).
let box = null, input, found, status, opener = null, at = 0, asked = 0, shown = 0, timer;

function show(html) {
  found.innerHTML = html;
  status.textContent = found.querySelector(".fn")?.textContent ?? "";
  found.scrollTop = 0;
}
// Only the reply to the last thing typed is drawn: an older one that comes late is dropped.
async function search() {
  const turn = asked, q = input.value.trim();
  const r = q && (await fetch("/find?part=1&q=" + encodeURIComponent(q), { cache: "no-store", signal: AbortSignal.timeout(10_000) }).catch(() => null));
  const html = r?.ok ? await r.text().catch(() => null) : null;
  if (turn !== asked) return;
  if (r?.status === 401) return location.assign("/find?q=" + encodeURIComponent(q)); // signed out: the page says so
  shown = turn;
  show(!q ? "" : html ?? `<p class="fn">The board is not reached.</p>`);
}
function typed() {
  clearTimeout(timer);
  asked++;
  if (!input.value.trim()) { shown = asked; return show(""); }
  timer = setTimeout(search, 150);
}

function build() {
  box = document.createElement("dialog");
  box.className = "find";
  box.setAttribute("aria-label", "Find a task");
  box.innerHTML = `<form class="fbar" role="search"><input name="q" aria-label="Find a task" placeholder="Find a task" maxlength="200" autocomplete="off" autocapitalize="none" spellcheck="false" enterkeyhint="search"><button type="button">Close</button></form><p class="sr" role="status"></p><div class="found"></div>`;
  const form = box.firstChild;
  form.prepend(document.querySelector("nav a.find .i").cloneNode(true));
  input = form.elements.q;
  status = box.children[1];
  found = box.lastChild;
  form.querySelector("button").addEventListener("click", () => box.close());
  input.addEventListener("input", typed);
  // Enter opens the first one on a computer. On a phone it puts the keyboard away, so the list can be read.
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!matchMedia("(pointer:fine)").matches) return input.blur();
    if (shown !== asked) { clearTimeout(timer); await search(); }
    found.querySelector("a")?.click();
  });
  box.addEventListener("keydown", (e) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!step) return;
    const rows = [...found.querySelectorAll("a")], n = rows.indexOf(document.activeElement);
    e.preventDefault();
    const to = n + step < 0 ? input : rows[Math.min(rows.length - 1, n + step)];
    to?.focus();
    to?.scrollIntoView({ block: "nearest" });
  });
  // The task takes the place of the box in the history, so its Back leads to the page the person came from.
  found.addEventListener("click", (e) => {
    const link = e.target.closest("a");
    if (!link || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    location.replace(link.href);
  });
  box.addEventListener("close", () => {
    clearTimeout(timer);
    asked++;
    (opener?.isConnected && opener !== document.body ? opener : document.querySelector("nav a.find"))?.focus({ preventScroll: true });
    scrollTo(0, at);
    if (history.state?.find) history.back(); // Close, Esc and the phone's Back are the same step
  });
  document.body.append(box);
}

document.addEventListener("click", (e) => {
  const link = e.target.closest("a.find");
  if (!link || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  if (!box) build();
  if (box.open) return;
  const had = document.activeElement;
  opener = had && had !== document.body ? had : link;
  at = scrollY;
  input.value = "";
  show("");
  history.pushState({ find: true }, "");
  box.showModal();
  input.focus(); // in the same tap: only then does an iPhone bring up the keyboard
});
addEventListener("popstate", () => { if (box?.open && !history.state?.find) box.close(); });
addEventListener("pageshow", (e) => { if (e.persisted && box?.open) box.close(); });
if (history.state?.find) history.back(); // came back to a box that is no longer drawn
