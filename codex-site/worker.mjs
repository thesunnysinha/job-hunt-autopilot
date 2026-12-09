const collections = new Set([
  "accounts", "answers", "applications", "claims", "handoffs", "inbox", "leads",
  "memory", "meta", "platforms", "profile", "queue", "runs", "schedule", "shots",
]);
const limits = { shots: 500_000, default: 65_536 };
const privateHeaders = { "cache-control": "no-store", "x-content-type-options": "nosniff" };

function reply(body, status = 200) {
  return Response.json(body, { status, headers: privateHeaders });
}

function record(row) {
  return { id: row.id, data: JSON.parse(row.data), revision: row.revision };
}

function serviceAllowed(collection, previous, data) {
  if (collection === "applications") {
    return ["userAction", "userNote", "userReplyAt"].every(
      key => JSON.stringify(previous[key]) === JSON.stringify(data[key]),
    );
  }
  if (collection === "inbox") {
    return (data.draftStatus !== "approved" || previous.draftStatus === "approved")
      && data.approvedBody === previous.approvedBody;
  }
  if (collection === "queue") {
    return Boolean(previous.url) && data.url === previous.url
      && data.note === previous.note && data.addedAt === previous.addedAt
      && (data.status !== "pending" || previous.status === "pending");
  }
  return true;
}

export function createWorker(page) {
  return {
    async fetch(request, env) {
      const url = new URL(request.url);
      const service = Boolean(env.JOBHUNT_RUNNER_KEY)
        && request.headers.get("authorization") === "Bearer " + env.JOBHUNT_RUNNER_KEY;
      const email = request.headers.get("oai-authenticated-user-email");
      const owner = Boolean(email) && (env.JOBHUNT_OWNER_EMAIL
        ? email.toLowerCase() === env.JOBHUNT_OWNER_EMAIL.toLowerCase() : env.JOBHUNT_OWNER_PRIVATE === "true");
      if (!owner && !service) return reply({ error: "Access denied" }, 403);

      if (url.pathname === "/" && request.method === "GET" && owner) {
        return new Response(page, {
          headers: { ...privateHeaders, "content-type": "text/html; charset=utf-8",
            "content-security-policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'" },
        });
      }

      const match = /^\/api\/records\/([a-z]+)(?:\/([^/]+))?$/.exec(url.pathname);
      if (!match || !collections.has(match[1])) return reply({ error: "Unknown collection" }, 404);
      const collection = match[1];
      let id;
      try {
        id = match[2] && decodeURIComponent(match[2]);
      } catch {
        return reply({ error: "Invalid record ID" }, 400);
      }
      if (id && (id.length > 300 || /[\/\u0000-\u001f]/.test(id))) {
        return reply({ error: "Invalid record ID" }, 400);
      }
      const query = (sql, ...params) => env.DB.prepare(sql).bind(...params);
      const select = "SELECT id, data, revision FROM records WHERE collection = ?";
      if (request.method === "GET") {
        if (id) {
          const row = await query(select + " AND id = ?", collection, id).first();
          return row ? reply(record(row)) : reply({ error: "Record missing" }, 404);
        }
        const after = url.searchParams.get("after") ?? "";
        const limit = collection === "shots" ? 5 : 100;
        const { results } = await query(select + " AND id > ? ORDER BY id LIMIT ?", collection, after, limit + 1).all();
        const rows = results.slice(0, limit);
        return reply({ records: rows.map(record), next: results.length > limit ? rows.at(-1).id : null });
      }

      if (!id) return reply({ error: "Record ID required" }, 400);
      if (!service && request.headers.get("origin") !== url.origin) {
        return reply({ error: "Invalid request origin" }, 403);
      }
      const current = await query(select + " AND id = ?", collection, id).first();
      const expected = request.headers.get("if-match");
      if (request.method === "DELETE") {
        if (!owner) return reply({ error: "Owner access required" }, 403);
        if (!expected) return reply({ error: "Revision required" }, 428);
        const removed = await query(
          "DELETE FROM records WHERE collection = ? AND id = ? AND revision = ? RETURNING id",
          collection, id, expected,
        ).first();
        return removed ? reply({ id }) : reply({ error: "Record changed" }, 409);
      }
      if (!["PUT", "PATCH"].includes(request.method)) return reply({ error: "Method not allowed" }, 405);
      const create = request.headers.get("if-none-match") === "*";
      if (create === Boolean(expected) || (create && request.method === "PATCH")) return reply({ error: "Supply one revision precondition" }, 428);
      if (create ? current : expected !== current?.revision) return reply({ error: "Record changed" }, 409);

      const max = limits[collection] ?? limits.default;
      if (!request.headers.get("content-type")?.startsWith("application/json")) {
        return reply({ error: "Expected JSON" }, 415);
      }
      if (Number(request.headers.get("content-length")) > max) return reply({ error: "Record too large" }, 413);
      const body = await request.text();
      if (new TextEncoder().encode(body).length > max) return reply({ error: "Record too large" }, 413);
      let data;
      try {
        data = JSON.parse(body);
      } catch {
        return reply({ error: "Invalid JSON" }, 400);
      }
      if (!data || typeof data !== "object" || Array.isArray(data)) return reply({ error: "Expected an object" }, 400);
      if (request.method === "PATCH") data = { ...JSON.parse(current.data), ...data };
      if (collection === "schedule" && data.mode !== undefined && data.mode !== "dry") {
        return reply({ error: "The Codex preview supports dry runs only" }, 400);
      }
      if (collection === "handoffs") {
        if (data.code) return reply({ error: "Remove the verification code" }, 400);
        delete data.code;
      }
      if (collection === "accounts" && Object.keys(data).some(key => /^(password|passwd|passcode|secret|otp|token|cookie|session)$/i.test(key))) {
        return reply({ error: "Remove credential fields" }, 400);
      }
      if (!owner && !serviceAllowed(collection, current ? JSON.parse(current.data) : {}, data)) {
        return reply({ error: "Record fields are controlled by the dashboard owner" }, 403);
      }
      const revision = crypto.randomUUID();
      const sql = create
        ? "INSERT INTO records (data, revision, collection, id) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING RETURNING id, data, revision"
        : "UPDATE records SET data = ?, revision = ? WHERE collection = ? AND id = ? AND revision = ? RETURNING id, data, revision";
      const params = create ? [JSON.stringify(data), revision, collection, id] : [JSON.stringify(data), revision, collection, id, expected];
      const row = await query(sql, ...params).first();
      return row ? reply(record(row), create ? 201 : 200) : reply({ error: "Record changed" }, 409);
    },
  };
}
