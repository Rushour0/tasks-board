// Now and Proposed: the big picture and the small one in its corner. A tap on the small one swaps them.
const still = matchMedia("(prefers-reduced-motion:reduce)");
const other = (pair) => pair.querySelector(pair.classList.contains("flip") ? ".shot.proposed" : ".shot.now");

// The small one is pressed through the button over it, so the link under it is out of the way.
export function settle(root) {
  for (const pair of root.querySelectorAll(".pair.two")) for (const shot of pair.querySelectorAll(".shot")) shot.inert = shot === other(pair);
}
document.addEventListener("click", (e) => {
  const button = e.target.closest(".swap");
  if (!button) return;
  const pair = button.parentElement, flip = pair.classList.toggle("flip"), [big, small] = flip ? ["Now", "Proposed"] : ["Proposed", "Now"];
  settle(pair.parentElement);
  button.setAttribute("aria-label", `Show ${small} big`);
  pair.querySelector("[aria-live]").textContent = `${big} is big`;
  if (!still.matches) for (const m of pair.querySelectorAll("img, video")) m.animate([{ opacity: .35 }, { opacity: 1 }], 180);
});
settle(document);

// On a question the first pair stays above the answer bar, as far as a picture can be that low and still be read.
const first = document.querySelector("main>.pair"), bar = document.querySelector("main>.abar");
if (first && bar) {
  const fit = () => {
    first.style.removeProperty("--h");
    const h = parseFloat(getComputedStyle(first).getPropertyValue("--h")) / 100 * innerHeight, room = innerHeight - bar.offsetHeight - (first.getBoundingClientRect().top + scrollY) - 10;
    if (!first.classList.contains("wide") && room < h) first.style.setProperty("--h", Math.max(180, room) + "px");
  };
  addEventListener("resize", fit);
  new ResizeObserver(fit).observe(document.querySelector("main>nav")); // the offer of popups arrives late and pushes it down
}
