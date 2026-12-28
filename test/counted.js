// The board as it is, with a counter around it: what Cloudflare would count of its free limits. For tests only, never deployed.
//   npx wrangler dev test/counted.js ...   then GET /count
// Counted: requests to the Worker, calls to the stored board (each one is a request too), seconds the board was awake, rows read and written.
import app, { Board as Real } from "../src/index.js";

const n = { requests: 0, calls: 0, ms: 0, read: 0, written: 0, wakes: 0 }, by = {};
let open = 0, since = 0; // calls that overlap are one stretch of time
const enter = () => { if (!open++) since = Date.now(); };
const leave = () => { if (!--open) n.ms += Date.now() - since; };

function watch(sql) {
  return { exec(...q) {
    const c = sql.exec(...q), seen = { r: 0, w: 0 };
    const add = () => { n.read += c.rowsRead - seen.r; n.written += c.rowsWritten - seen.w; seen.r = c.rowsRead; seen.w = c.rowsWritten; };
    add();
    return { toArray() { const a = c.toArray(); add(); return a; }, one() { const a = c.one(); add(); return a; }, [Symbol.iterator]: function* () { for (const x of c) { add(); yield x; } add(); } };
  }, get databaseSize() { return sql.databaseSize; } };
}

export class Board extends Real {
  constructor(ctx, env) {
    n.wakes++;
    Object.defineProperty(ctx.storage, "sql", { value: watch(ctx.storage.sql), configurable: true });
    super(ctx, env);
  }
  async alarm(...a) { n.calls++; enter(); try { return await super.alarm(...a); } finally { leave(); } }
}

const counting = (stub) => new Proxy(stub, { get(t, k) {
  const v = Reflect.get(t, k);
  if (typeof v !== "function" || k === "then") return v;
  return async (...a) => { n.calls++; by[k] = (by[k] ?? 0) + 1; enter(); try { return await t[k](...a); } finally { leave(); } };
} });

export default { async fetch(request, env, ctx) {
  const path = new URL(request.url).pathname;
  if (path === "/count") return Response.json({ ...n, by });
  n.requests++;
  const what = "/" + path.split("/").slice(1, 3).join("/"); by[what] = (by[what] ?? 0) + 1;
  const BOARD = { idFromName: (x) => env.BOARD.idFromName(x), get: (id) => counting(env.BOARD.get(id)) };
  return app.fetch(request, { ...env, BOARD }, ctx);
} };
