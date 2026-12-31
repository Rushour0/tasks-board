// "Share as a picture" on Your numbers: the four numbers, drawn here in the browser, and nothing else. The phone's share sheet where
// there is one, else a download. Without this file the button is not there.
const button = document.querySelector("#share");
function picture() {
  const look = getComputedStyle(document.documentElement), c = (name) => look.getPropertyValue(name).trim();
  const canvas = Object.assign(document.createElement("canvas"), { width: 1080, height: 1080 }), g = canvas.getContext("2d");
  const font = (size, weight) => (g.font = `${weight} ${size}px ui-rounded, system-ui, sans-serif`);
  g.fillStyle = c("--bg"); g.fillRect(0, 0, 1080, 1080);
  g.fillStyle = c("--ink"); font(72, 700); g.fillText("My numbers", 80, 170);
  g.fillStyle = c("--muted"); font(40, 400); g.fillText("Last 7 days", 80, 236);
  [...document.querySelectorAll(".nn div")].forEach((tile, n) => {
    const x = 80 + (n % 2) * 470, y = 300 + Math.floor(n / 2) * 360;
    g.fillStyle = c("--soft"); g.beginPath(); g.roundRect ? g.roundRect(x, y, 450, 330, 40) : g.rect(x, y, 450, 330); g.fill();
    g.fillStyle = c("--ink"); font(96, 700); g.fillText(tile.querySelector("b").textContent, x + 40, y + 140, 370);
    g.fillStyle = c("--muted"); font(36, 400);
    let line = "", at = y + 210;
    for (const word of tile.querySelector("small").textContent.split(" ")) {
      if (line && g.measureText(`${line} ${word}`).width > 370) { g.fillText(line, x + 40, at); line = word; at += 48; } else line = line ? `${line} ${word}` : word;
    }
    g.fillText(line, x + 40, at);
  });
  return new Promise((done) => canvas.toBlob(done, "image/png"));
}
if (button) {
  button.hidden = false;
  button.addEventListener("click", async () => {
    const file = new File([await picture()], "my-numbers.png", { type: "image/png" });
    if (navigator.canShare?.({ files: [file] })) return navigator.share({ files: [file] }).catch(() => {}); // closed without sharing
    const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(file), download: file.name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  });
}
