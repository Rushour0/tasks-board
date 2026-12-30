// Pictures, videos and files for a message. Each one is made ready (which also takes the location out) and kept on this device
// until the board has the message.
export const MAX = 25_000_000, MOST = 10;
const WEEK = 7 * 86400_000;
const NO_STORE = "This browser can't keep files here. Open the board outside a private window.";
const NO_PICTURE = "This browser can't open that picture. Send it from the phone, or save it as JPEG first.";
const KINDS = "Only pictures, videos, PDFs and plain text can be sent.";
const LONG_VIDEO = "That video is over 25 MB. Trim it in Photos first.";
class Refused extends Error {}
const no = (why) => { throw new Refused(why); };

let opened;
const database = () => (opened ??= new Promise((done, fail) => {
  const r = indexedDB.open("files", 1);
  setTimeout(fail, 3000, new Error("no answer")); // some browsers never say
  r.onupgradeneeded = () => r.result.createObjectStore("files", { keyPath: "id" });
  r.onsuccess = () => done(r.result);
  r.onerror = () => fail(r.error);
}));
async function act(mode, what) {
  const db = await database();
  return new Promise((done, fail) => {
    const t = db.transaction("files", mode), r = what(t.objectStore("files"));
    t.oncomplete = () => done(r?.result);
    t.onabort = t.onerror = () => fail(t.error);
  });
}
export const get = (id) => act("readonly", (s) => s.get(id)).catch(() => undefined);
const all = () => act("readonly", (s) => s.getAll()).catch(() => []);
const put = (record) => act("readwrite", (s) => s.put(record));

// One object URL per file, gone with it. null: the file is not on this device.
const urls = new Map();
const urlOf = (r) => urls.get(r.id) ?? urls.set(r.id, URL.createObjectURL(new Blob([r.body], { type: r.type }))).get(r.id);
export const src = (id) => urls.get(id);
export async function warm(ids) {
  for (const id of ids) { const r = await get(id); if (r) urlOf(r); else urls.set(id, null); }
}
export async function forget(ids) {
  for (const id of ids) { const url = urls.get(id); if (url) URL.revokeObjectURL(url); urls.delete(id); }
  await act("readwrite", (s) => { ids.forEach((id) => s.delete(id)); }).catch(() => {});
}
export const clear = async (box) => forget((await all()).filter((r) => r.box === box).map((r) => r.id));

const text = (bytes, at, n) => String.fromCharCode(...bytes.subarray(at, at + n));
function sniff(head) {
  if (head[0] === 0xff && head[1] === 0xd8) return "jpeg";
  if (text(head, 1, 3) === "PNG") return "png";
  if (text(head, 0, 4) === "GIF8") return "gif";
  if (text(head, 0, 4) === "RIFF" && text(head, 8, 4) === "WEBP") return "webp";
  if (text(head, 4, 4) === "ftyp") return /^(hei|hev|mif1|msf1|avi)/.test(text(head, 8, 4)) ? "heic" : text(head, 8, 4) === "qt  " ? "mov" : "mp4";
  if (head[0] === 0x1a && head[1] === 0x45 && head[2] === 0xdf && head[3] === 0xa3) return "webm";
  if (text(head, 0, 5) === "%PDF-") return "pdf";
  return "";
}

// Where a phone writes the place a video was taken: "udta" and "meta" under "moov" and under each "trak". Each becomes an empty
// box of the same length, so nothing else in the file moves.
export function unplace(buffer) {
  const bytes = new Uint8Array(buffer), view = new DataView(buffer);
  let found = false;
  const walk = (from, to, level) => {
    for (let at = from, size; at + 8 <= to; at += size) {
      let head = 8;
      size = view.getUint32(at);
      if (size === 1 && at + 16 <= to) { size = view.getUint32(at + 8) * 2 ** 32 + view.getUint32(at + 12); head = 16; }
      else if (!size) size = to - at;
      if (size < head || at + size > to) return;
      const name = text(bytes, at + 4, 4);
      if (level === 0 && name === "moov") { found = true; walk(at + head, at + size, 1); }
      else if (level === 1 && name === "trak") walk(at + head, at + size, 2);
      else if (level && (name === "udta" || name === "meta")) { bytes.set([102, 114, 101, 101], at + 4); bytes.fill(0, at + head, at + size); }
    }
  };
  walk(0, bytes.length, 0);
  return found;
}

async function picture(file) {
  try { return await createImageBitmap(file, { imageOrientation: "from-image" }); } catch {}
  const url = URL.createObjectURL(file), img = new Image();
  try { img.src = url; await img.decode(); if (img.naturalWidth) return img; } catch {} finally { URL.revokeObjectURL(url); }
  no(NO_PICTURE);
}
// Drawn again from the pixels, so nothing the camera wrote along with them comes through.
async function redraw(file, photo) {
  const image = await picture(file), k = Math.min(1, Math.sqrt((photo ? 6e6 : 12e6) / (image.width * image.height)));
  const canvas = document.createElement("canvas"), w = (canvas.width = Math.max(1, Math.round(image.width * k))), h = (canvas.height = Math.max(1, Math.round(image.height * k)));
  const draw = (white) => {
    const c = canvas.getContext("2d");
    c.clearRect(0, 0, w, h);
    if (white) { c.fillStyle = "#fff"; c.fillRect(0, 0, w, h); }
    c.drawImage(image, 0, 0, w, h);
  };
  const as = (type, quality) => new Promise((done) => canvas.toBlob(done, type, quality));
  let out;
  if (photo) { draw(true); out = await as("image/jpeg", .86); }
  else { draw(false); out = await as("image/png"); if (out?.size > 3 * 1024 * 1024) { draw(true); out = await as("image/jpeg", .9); } }
  image.close?.();
  canvas.width = canvas.height = 0; // phones keep little room for canvases
  if (!out) no(NO_PICTURE);
  return { type: out.type, w, h, body: await out.arrayBuffer() };
}
const frameOf = (body, type) => new Promise((done) => {
  const v = document.createElement("video"), url = URL.createObjectURL(new Blob([body], { type }));
  const end = () => { clearTimeout(timer); done({ w: v.videoWidth, h: v.videoHeight }); v.removeAttribute("src"); v.load(); URL.revokeObjectURL(url); };
  const timer = setTimeout(end, 4000);
  v.muted = true; v.preload = "metadata"; v.onloadedmetadata = v.onerror = end; v.src = url;
});

// What gets sent for a chosen file: {name, type, w, h, size, body}. Anything that can't be sent is refused in words.
export async function prepare(file) {
  const kind = sniff(new Uint8Array(await file.slice(0, 16).arrayBuffer()));
  const name = (file.name || "").replace(/[^A-Za-z0-9._-]/g, "-").replace(/^[.-]+/, "") || "file", renamed = (end) => name.replace(/\.[^.]*$/, "") + "." + end;
  let out;
  if (kind === "gif") {
    if (file.size > MAX) no("That picture is over 25 MB.");
    const image = await picture(file);
    out = { name, type: "image/gif", w: image.width, h: image.height, body: await file.arrayBuffer() };
  } else if (["jpeg", "png", "webp", "heic"].includes(kind) || file.type.startsWith("image/")) {
    out = await redraw(file, kind === "jpeg" || kind === "heic");
    out.name = renamed(out.type === "image/jpeg" ? "jpg" : "png");
  } else if (["mp4", "mov", "webm"].includes(kind)) {
    if (file.size > MAX) no(LONG_VIDEO);
    const body = await file.arrayBuffer(), type = kind === "mov" ? "video/quicktime" : "video/" + kind;
    if (kind !== "webm" && !unplace(body)) no("That video can't be read, so it was not added.");
    out = { name, type, body, ...(await frameOf(body, type)) };
  } else {
    if (file.size > MAX) no(file.type.startsWith("video/") ? LONG_VIDEO : "That file is over 25 MB.");
    const body = await file.arrayBuffer();
    if (kind !== "pdf") {
      try { if (!body.byteLength || new TextDecoder("utf-8", { fatal: true }).decode(body).includes("\0")) no(KINDS); } catch { no(KINDS); }
    }
    out = { name, type: kind === "pdf" ? "application/pdf" : "text/plain", w: 0, h: 0, body };
  }
  out.size = out.body.byteLength;
  if (out.size > MAX) no(out.type.startsWith("video/") ? LONG_VIDEO : "That file is over 25 MB.");
  return out;
}

const make = (tag, attrs = {}, ...inside) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.append(...inside);
  return n;
};
const icon = () => document.querySelector(".file-icon").content.firstElementChild.cloneNode(true);
// The same as filesHtml() in pages.js draws them, so nothing moves when the board's own message takes the place of this one.
export function drawFiles(files, alone) {
  const seen = (f) => /^(image|video)\//.test(f.type);
  const div = make("div", { class: files.filter(seen).length > 1 ? "files many" : "files" });
  if (alone) div.classList.add("alone"); // no words under them
  for (const f of files) {
    const href = "/chat/files/" + f.id, url = src(f.id);
    if (!seen(f)) { div.append(make("a", { class: "doc", href, download: f.name }, icon(), make("span", {}, f.name))); continue; }
    const w = f.w || 220, h = f.h || 165, k = Math.min(1, 220 / w, 260 / h), size = { width: Math.max(44, Math.round(w * k)), height: Math.max(44, Math.round(h * k)) };
    const media = f.type.startsWith("image/") ? make("img", { ...(url && { src: url }), loading: "lazy", alt: f.name, ...size })
      : make("video", { ...(url && { src: url + "#t=0.1" }), preload: "metadata", muted: "", playsinline: "", "aria-label": f.name, ...size });
    div.append(make("a", { class: "view", href }, media));
  }
  return div;
}

// The files waiting on a box: the row above it, the button, dropping and pasting. "held" gives the ids that already left with a message.
export function tray(form, say, held, after, signal) {
  const row = form.querySelector(".tray"), clip = form.querySelector(".clip"), pick = form.querySelector(".pick-file"), box = form.elements.text ?? form.elements.note;
  // The same key as voice.js, so files stay with their own task.
  const key = box.name === "note" ? new URL(form.action).pathname : form.elements.about?.value ?? "";
  const must = box.required, asks = box.placeholder;
  let items = [], queue = Promise.resolve(), busy = 0, refused = 0, stamp = 0;
  const next = () => (stamp = Math.max(Date.now(), stamp + 1));
  const plus = make("button", { type: "button", class: "plus", "aria-label": "Add a picture or file" });
  const waiting = () => make("div", { class: "att wait", role: "status", "aria-label": "Getting the file ready" });
  function show() {
    form.classList.toggle("with", !!items.length);
    box.required = must && !items.length;
    row.hidden = !items.length;
    // With files on it, a phone's box is too narrow for a long hint beside its three buttons.
    if (!form.querySelector(".live")) box.placeholder = items.length && matchMedia("(max-width:599px)").matches ? "Add words" : asks;
    const want = items.length ? [...items.map((i) => i.node), ...(items.length < MOST ? [plus] : [])] : [];
    [...row.children].forEach((n) => want.includes(n) || n.remove());
    want.forEach((n, k) => row.children[k] === n || row.insertBefore(n, row.children[k] ?? null)); // a video that only stays is not loaded again
  }
  function tile(item, record) {
    const url = urlOf(record), shut = make("button", { type: "button", class: "shut", "aria-label": "Remove " + record.name }, "×");
    const inside = record.type.startsWith("image/") ? [make("img", { src: url, alt: record.name })]
      : record.type.startsWith("video/") ? [make("video", { src: url + "#t=0.1", preload: "metadata", muted: "", playsinline: "", "aria-label": record.name }), make("i", { class: "play" })]
      : [make("span", {}, icon(), make("b", {}, record.name))];
    shut.addEventListener("click", () => {
      const at = items.indexOf(item);
      items.splice(at, 1);
      forget([item.id]);
      say("");
      show();
      (items[at]?.node.querySelector(".shut") ?? (items.length ? plus : clip)).focus({ preventScroll: true });
    });
    item.node = make("div", { class: "att" }, ...inside, shut);
  }
  const meta = ({ id, name, type, w, h, size }) => ({ id, name, type, w, h, size });
  const task = (run) => { busy++; return (queue = queue.then(run).catch(() => {}).finally(() => busy--)); };
  function add(files) {
    say("");
    for (const file of files) {
      if (items.length >= MOST) { refused++; say(`Up to ${MOST} files in one message.`); break; }
      const item = { id: crypto.randomUUID(), at: next(), node: waiting() };
      items.push(item);
      requestAnimationFrame(() => (row.scrollLeft = row.scrollWidth)); // the newest is in view
      task(async () => {
        try {
          const record = { id: item.id, box: key, at: item.at, ...(await prepare(file)) };
          if (!items.includes(item)) return;
          await put(record).catch(() => no(NO_STORE));
          item.meta = meta(record);
          tile(item, record);
          requestAnimationFrame(() => (row.scrollLeft = row.scrollWidth));
        } catch (e) {
          items = items.filter((i) => i !== item);
          refused++;
          say(e instanceof Refused ? e.message : "That file could not be read.");
        }
        show();
      });
    }
    show();
  }
  async function bring(records, first) { // back into the row: after a reload, or from a message that is being changed
    const back = records.filter((r) => r && !items.some((i) => i.id === r.id)).map((r) => { const item = { id: r.id, at: r.at, meta: meta(r) }; tile(item, r); return item; });
    items = first ? [...back, ...items] : [...items, ...back];
    show();
  }

  if (window.indexedDB) clip.hidden = false;
  clip.addEventListener("click", () => pick.click());
  plus.addEventListener("click", () => pick.click());
  pick.addEventListener("change", () => { add([...pick.files]); pick.value = ""; });
  // Not counted as busy: Send only waits for a file that was just chosen.
  queue = queue.then(async () => {
    await after;
    const gone = held(), records = await all();
    await forget(records.filter((r) => !gone.has(r.id) && Date.now() - r.at > WEEK).map((r) => r.id));
    await bring(records.filter((r) => r.box === key && !gone.has(r.id) && Date.now() - r.at <= WEEK).sort((a, b) => a.at - b.at), true);
  }).catch(() => {});

  // A computer: drag anywhere on the page, or paste a screenshot.
  const hint = make("div", { class: "drop", "aria-hidden": "true" }, make("b", {}, "Drop to add"));
  let inside = false, timer; // a picture dragged within the page also counts as "Files"
  const files = (e) => !inside && e.dataTransfer?.types.includes("Files");
  const hide = () => { clearTimeout(timer); hint.remove(); };
  const over = (e) => {
    if (!files(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    if (!hint.isConnected) document.body.append(hint);
    clearTimeout(timer);
    timer = setTimeout(hide, 1500); // a drag that ended without saying so
  };
  addEventListener("dragstart", () => (inside = true), { signal });
  addEventListener("dragend", () => (inside = false), { signal });
  addEventListener("dragenter", over, { signal });
  addEventListener("dragover", over, { signal });
  addEventListener("dragleave", (e) => e.relatedTarget || hide(), { signal });
  signal?.addEventListener("abort", hide); // only leaving the window, not moving over a child
  // On the document, so it comes before the page's own keys (keys.js, on the window): then Escape takes away the hint and does not go Back.
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && hint.isConnected) { e.preventDefault(); hide(); } }, { signal });
  addEventListener("drop", (e) => {
    hide();
    if (!files(e)) return;
    e.preventDefault(); // never open the file in place of the page
    add([...e.dataTransfer.files]);
  }, { signal });
  addEventListener("paste", (e) => {
    const data = e.clipboardData;
    if (!data?.files.length || data.getData("text/plain")) return; // words win
    e.preventDefault();
    add([...data.files]);
  }, { signal });

  return {
    add,
    get count() { return items.length; },
    get busy() { return busy > 0; },
    list: () => items.filter((i) => i.meta).map((i) => i.meta),
    async settled() { const before = refused; while (busy) await queue; return refused === before; }, // false: something was left out
    release() { items = []; show(); }, // the files left with a message and stay stored until the board has it
    async restore(list) {
      const records = [];
      for (const f of list) { const r = await get(f.id); if (r) { records.push({ ...r, box: key, at: next() }); await put(records.at(-1)).catch(() => {}); } }
      await bring(records, true);
    },
    keeps: (id) => items.some((i) => i.id === id),
  };
}
