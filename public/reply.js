// Reply to one message in Chat: swipe it to the right, double-click it, or press the up arrow in the empty box.
const ENOUGH = 56, EDGE = 24; // how far a swipe has to go; the screen edges belong to the phone's own Back swipe

export function replies(log, talk, say) {
  const box = talk.elements.text, bar = talk.querySelector(".quote"), calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
  const all = () => [...log.querySelectorAll(".msg[data-id]")];
  const nameOf = (who) => (who === "agent" ? "Claude" : "You");
  let quote = null;
  function set(q) {
    quote = q;
    bar.hidden = !q;
    if (q) { bar.querySelector("b").textContent = nameOf(q.who); bar.querySelector("span").textContent = q.text; }
    try { q ? sessionStorage.setItem("quote", JSON.stringify(q)) : sessionStorage.removeItem("quote"); } catch {}
  }
  const pick = (msg) => set({ id: Number(msg.dataset.id), who: msg.classList.contains("agent") ? "agent" : "you", text: msg.dataset.text });
  bar.querySelector("button").addEventListener("click", () => { set(null); });

  // A finger
  let from = null, pulled = null;
  const settle = () => {
    if (pulled) {
      const m = pulled;
      m.classList.remove("pull");
      if (!calm) m.animate([{ transform: m.style.transform }, { transform: "none" }], 160);
      m.removeAttribute("style");
    }
    from = pulled = null;
  };
  const scrollsSideways = (e) => { for (; e && e !== log; e = e.parentElement) if (e.scrollWidth > e.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(e).overflowX)) return true; };
  log.addEventListener("touchstart", (e) => {
    if (from) return settle(); // a second finger
    const t = e.touches[0], msg = e.target.closest(".msg[data-id]");
    if (!msg || e.touches.length > 1 || t.clientX < EDGE || t.clientX > innerWidth - EDGE || visualViewport.scale > 1.01 || !getSelection().isCollapsed || scrollsSideways(e.target)) return;
    from = { x: t.clientX, y: t.clientY, msg, dx: 0 };
  }, { passive: true });
  log.addEventListener("touchmove", (e) => {
    if (!from) return;
    const x = e.touches[0].clientX - from.x, y = e.touches[0].clientY - from.y;
    if (!pulled) {
      if (Math.hypot(x, y) < 10) return;
      if (x < Math.abs(y) * 1.5 || !getSelection().isCollapsed) { from = null; return; }
      pulled = from.msg;
      pulled.classList.add("pull");
    }
    from.dx = x;
    pulled.style.transform = `translateX(${Math.max(0, Math.min(x, ENOUGH + (x - ENOUGH) / 6))}px)`;
    pulled.style.setProperty("--far", x >= ENOUGH ? 1 : .4);
  }, { passive: true });
  log.addEventListener("touchend", (e) => {
    if (!pulled) { from = null; return; }
    e.preventDefault(); // the finger's last spot is no tap on a link
    const { msg, dx } = from;
    settle();
    if (dx < ENOUGH) return;
    pick(msg);
    box.focus();
  });
  log.addEventListener("touchcancel", settle);

  // A mouse
  log.addEventListener("dblclick", (e) => {
    const msg = e.target.closest(".msg[data-id]");
    if (!msg || e.target.closest("a, button")) return;
    getSelection().removeAllRanges();
    pick(msg);
    box.focus();
  });
  // A keyboard
  box.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && quote) { e.preventDefault(); return set(null); }
    if (box.value || box.readOnly || !["ArrowUp", "ArrowDown"].includes(e.key)) return;
    const msgs = all(), at = quote ? msgs.findIndex((m) => Number(m.dataset.id) === quote.id) : msgs.length;
    const next = msgs[at + (e.key === "ArrowUp" ? -1 : 1)];
    if (next) { pick(next); next.scrollIntoView({ block: "nearest" }); }
    if (next || quote) e.preventDefault();
  });

  // A tapped quote shows the message it is about.
  log.addEventListener("click", (e) => {
    const q = e.target.closest("a.q");
    if (!q) return;
    e.preventDefault();
    const msg = document.getElementById(q.hash.slice(1));
    if (!msg) return say("That message is older than this page goes back.");
    msg.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
    msg.animate([{ opacity: 1 }, { opacity: .35 }, { opacity: 1 }], { duration: 700, delay: 250 });
  });

  try { set(JSON.parse(sessionStorage.getItem("quote"))); } catch {}
  return {
    set,
    take() { const q = quote; set(null); return q; },
    touched: () => !!from, // a message replaced under a finger would lose the swipe
    draw(q) { // the same as quoteOf() in pages.js
      const a = document.createElement("a"), b = document.createElement("b"), s = document.createElement("span");
      a.className = "q"; a.setAttribute("href", "#m" + q.id); b.textContent = nameOf(q.who); s.textContent = q.text;
      a.append(b, s);
      return a;
    },
  };
}
