// The first page: the button counts what is ticked, the box takes speech, and what the laptop finds appears by itself.
import { voice } from "./voice.js";
import { watch } from "./bell.js";
const form = document.querySelector("form.start");
if (form) {
  const put = form.querySelector(".put"), box = form.elements.note;
  const draw = () => {
    const ticked = form.querySelectorAll("[name=pick]:checked").length, own = box.value.trim() ? 1 : 0;
    put.disabled = !ticked && !own;
    put.textContent = ticked ? `Put ${ticked + own} on my board` : "Start";
  };
  for (const kind of ["input", "change", "put"]) form.addEventListener(kind, draw, true); // "put": words that were spoken
  voice(form);
  draw();
  const looking = () => form.querySelector("#found[data-looking]");
  const look = async () => {
    if (!looking()) return; // what is on the screen may have been ticked: it is left alone
    const r = await fetch("/start", { cache: "no-store" }).catch(() => null);
    const next = r?.ok && new DOMParser().parseFromString(await r.text(), "text/html").querySelector("#found");
    if (!next || !looking() || looking().isEqualNode(next)) return;
    looking().replaceWith(next);
    draw();
  };
  watch(look);
  setTimeout(look, Number(form.dataset.wait) + 500); // by then it says that the laptop has not answered
}
