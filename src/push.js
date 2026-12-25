// Web push without a payload: the push service (Google, Apple, Mozilla, Microsoft) learns only that something happened.
// The service worker then asks the board, with the sign-in cookie, what to show.
const HOSTS = /(^|\.)(fcm\.googleapis\.com|push\.apple\.com|push\.services\.mozilla\.com|notify\.windows\.com)$/;
const b64 = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
const text = (s) => new TextEncoder().encode(s);

export function validEndpoint(s) {
  try {
    const u = new URL(s);
    return u.protocol === "https:" && !u.port && HOSTS.test(u.hostname) && s.length < 1000;
  } catch { return false; }
}

// VAPID_KEY is the private key as a JWK; browsers need the public half as an uncompressed point.
export function publicKey(env) {
  const { x, y } = JSON.parse(env.VAPID_KEY);
  const raw = (s) => Uint8Array.from(atob(s.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0));
  return b64(new Uint8Array([4, ...raw(x), ...raw(y)]));
}

async function authorization(env, endpoint, origin) {
  const key = await crypto.subtle.importKey("jwk", JSON.parse(env.VAPID_KEY), { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const claims = { aud: new URL(endpoint).origin, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: origin };
  const head = `${b64(text(JSON.stringify({ typ: "JWT", alg: "ES256" })))}.${b64(text(JSON.stringify(claims)))}`;
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, text(head));
  return `vapid t=${head}.${b64(sig)}, k=${publicKey(env)}`;
}

export async function notify(env, board, origin) {
  const results = [];
  for (const endpoint of await board.subscriptions()) {
    try {
      const r = await fetch(endpoint, { method: "POST", headers: { authorization: await authorization(env, endpoint, origin), ttl: "86400", urgency: "high", "content-length": "0" } });
      if (r.status === 404 || r.status === 410) await board.unsubscribe(endpoint);
      results.push(r.status);
    } catch { results.push(0); }
  }
  await board.pushed(origin, results);
  return results;
}
