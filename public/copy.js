// Taking things along: a Copy button on every text block of a task, and Save for pictures and videos. Neither ever sends anything.
const say = document.createElement("p"); // read out by a screen reader
say.className = "sr"; say.setAttribute("role", "status");

function select(node) {
  const r = document.createRange(), s = getSelection();
  r.selectNodeContents(node); s.removeAllRanges(); s.addRange(r);
}
for (const pre of document.querySelectorAll(".body pre")) {
  const box = document.createElement("div"), top = document.createElement("div"), b = document.createElement("button"), code = pre.querySelector("code") ?? pre;
  let back;
  const show = (text, ms) => { b.textContent = say.textContent = text; clearTimeout(back); back = setTimeout(() => { b.textContent = "Copy"; say.textContent = ""; }, ms); };
  box.className = "copy"; top.className = "copy-top"; b.type = "button"; b.textContent = "Copy";
  b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(code.textContent.replace(/\n$/, "")); show("Copied", 2000); } // the last line break is the mark's own
    catch { select(code); show("Selected, copy it by hand", 6000); }
  });
  top.append(b); pre.replaceWith(box); box.append(top, pre);
}
if (document.querySelector(".copy")) document.body.append(say);

// On a phone the share sheet, which can put it in Photos or in another app. Elsewhere, or when the phone can't, a download.
const phone = matchMedia("(pointer: coarse)").matches;
let ready = null; // {url, file}: got, but the browser wanted a new tap before it opens the sheet
export async function save(button, url, name) {
  const word = (t) => { button.textContent = t; };
  try {
    if (phone && navigator.canShare) {
      if (ready?.url !== url) {
        word("Getting it"); button.disabled = true;
        const r = await fetch(url);
        if (!r.ok) throw new Error(r.status);
        const blob = await r.blob();
        ready = { url, file: new File([blob], name, { type: blob.type }) };
      }
      button.disabled = false;
      if (navigator.canShare({ files: [ready.file] })) {
        try { await navigator.share({ files: [ready.file] }); } catch (e) {
          if (e.name === "NotAllowedError") return word("Tap to save");
          if (e.name !== "AbortError") throw e;
        }
        ready = null;
        return word("Save");
      }
    }
    const a = document.createElement("a");
    a.href = url; a.download = name; a.click();
    word("Save");
  } catch { button.disabled = false; ready = null; word("Try again"); }
}
