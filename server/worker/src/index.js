// SBBTracker match upload service.
//   POST /api/v1/game         a finished match from the tracker (public, validated, rate limited)
//   GET  /api/v1/export       oldest stored matches, for the stats job (needs EXPORT_TOKEN)
//   POST /api/v1/ack          delete matches the stats job has backed up (needs EXPORT_TOKEN)
// Matches only sit here until the stats job copies them off, so storage stays small.

const MAX_BODY = 512 * 1024;
const EXPORT_PAGE = 50;

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

function validMatch(m) {
  const str = (v, max) => typeof v === "string" && v.length > 0 && v.length <= max;
  return (
    m && typeof m === "object" && !Array.isArray(m) &&
    str(m["tracker-id"], 64) && str(m["match-id"], 128) && str(m["player-id"], 64) &&
    str(m["build-id"], 64) && /^[1-8]$/.test(String(m["placement"])) &&
    Array.isArray(m["combat-info"]) && m["combat-info"].length <= 40 &&
    Array.isArray(m["players"]) && m["players"].length <= 8
  );
}

async function authorized(request, env) {
  const given = new TextEncoder().encode(request.headers.get("authorization") || "");
  const expected = new TextEncoder().encode(`Bearer ${env.EXPORT_TOKEN}`);
  if (!env.EXPORT_TOKEN || given.byteLength !== expected.byteLength) return false;
  return crypto.subtle.timingSafeEqual(given, expected);
}

async function upload(request, env) {
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (!(await env.UPLOAD_LIMIT.limit({ key: ip })).success) return json({ error: "slow down" }, 429);
  if (Number(request.headers.get("content-length") || 0) > MAX_BODY) return json({ error: "too large" }, 413);

  const body = await request.text();
  if (body.length > MAX_BODY) return json({ error: "too large" }, 413);
  let match;
  try {
    match = JSON.parse(body);
  } catch {
    return json({ error: "invalid json" }, 400);
  }
  if (!validMatch(match)) return json({ error: "invalid match" }, 400);

  await env.DB.prepare(
    "INSERT OR IGNORE INTO matches (match_id, player_id, received_at, body) VALUES (?, ?, ?, ?)"
  ).bind(match["match-id"], match["player-id"], new Date().toISOString(), body).run();
  return json({ ok: true });
}

async function exportMatches(env) {
  const { results } = await env.DB.prepare(
    "SELECT id, received_at, body FROM matches ORDER BY id LIMIT ?"
  ).bind(EXPORT_PAGE).all();
  return json(results.map((r) => ({ id: r.id, received_at: r.received_at, match: JSON.parse(r.body) })));
}

async function ack(request, env) {
  const { through } = await request.json().catch(() => ({}));
  if (!Number.isInteger(through)) return json({ error: "through must be an integer id" }, 400);
  const { meta } = await env.DB.prepare("DELETE FROM matches WHERE id <= ?").bind(through).run();
  return json({ deleted: meta.changes });
}

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    if (pathname === "/api/v1/game" && request.method === "POST") return upload(request, env);
    if (pathname === "/api/v1/export" || pathname === "/api/v1/ack") {
      if (!(await authorized(request, env))) return json({ error: "unauthorized" }, 401);
      if (pathname === "/api/v1/export" && request.method === "GET") return exportMatches(env);
      if (pathname === "/api/v1/ack" && request.method === "POST") return ack(request, env);
    }
    return json({ error: "not found" }, 404);
  },
};
