import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";
import { createWorker } from "./worker.mjs";
import { classifyImport, parseSnapshot } from "./import-model.mjs";

function fixture() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("./drizzle/0000_records.sql", import.meta.url), "utf8"));
  const worker = createWorker("<html>dashboard</html>");
  const env = {
    JOBHUNT_RUNNER_KEY: "fixture-key",
    JOBHUNT_OWNER_EMAIL: ["owner","example.test"].join("@"),
    DB: {
      prepare: sql => ({
        bind: (...args) => ({
          first: async () => db.prepare(sql).get(...args) ?? null,
          all: async () => ({ results: db.prepare(sql).all(...args) }),
        }),
      }),
    },
  };
  return (method, path, data, options = {}) => {
    const headers = options.actor === "owner"
      ? { "oai-authenticated-user-email": env.JOBHUNT_OWNER_EMAIL, origin: "https://site.test" }
      : options.actor === "runner" ? { authorization: "Bearer fixture-key" } : {};
    if (data !== undefined) headers["content-type"] = "application/json";
    if (options.create) headers["if-none-match"] = "*";
    if (options.revision) headers["if-match"] = options.revision;
    return worker.fetch(new Request("https://site.test" + path, {
      method, headers, body: JSON.stringify(data),
    }), env);
  };
}

const pathname = (collection, id = "main") => "/api/records/" + collection + "/" + id;
const runner = { actor: "runner" };
const owner = { actor: "owner" };

test("dashboard access and conflict handling", async () => {
  const call = fixture();
  assert.equal((await call("GET", "/")).status, 403);
  assert.equal(await (await call("GET", "/", undefined, owner)).text(), "<html>dashboard</html>");
  const path = pathname("profile");
  const created = await call("PUT", path, { name: "Applicant", extra: 42 }, { ...owner, create: true });
  assert.equal(created.status, 201);
  const { revision } = await created.json();
  assert.equal((await call("PATCH", path, { name: "Updated" }, { ...runner, revision })).status, 200);
  assert.equal((await call("PUT", path, { name: "Stale" }, { ...owner, revision })).status, 409);
  assert.deepEqual((await (await call("GET", path, undefined, runner)).json()).data,
    { name: "Updated", extra: 42 });
  const result = await (await call("GET", "/api/records/profile", undefined, owner)).json();
  assert.equal(result.records.length, 1);
});

test("only one parallel claim wins, including recovery after an uncertain submission", async () => {
  const call = fixture();
  const path = pathname("claims", "company-role");
  const start = () => call("PUT", path, { state: "submit_pending" }, { ...runner, create: true });
  const results = await Promise.all([start(), start()]);
  assert.deepEqual(results.map(response => response.status).sort(), [201, 409]);
  assert.equal((await start()).status, 409);
  const { revision } = await (await call("GET", path, undefined, runner)).json();
  assert.equal((await call("PATCH", path, { state: "confirmed" }, { ...runner, revision })).status, 200);
  assert.equal((await start()).status, 409);
});

test("the runner cannot approve drafts, add queue entries or store handoff codes", async () => {
  const call = fixture();
  const options = { ...runner, create: true };
  assert.equal((await call("PUT", pathname("inbox"), { draftStatus: "approved" }, options)).status, 403);
  assert.equal((await call("PUT", pathname("applications"), { userAction: "done" }, options)).status, 403);
  assert.equal((await call("PUT", pathname("queue"), { status: "pending" }, options)).status, 403);
  assert.equal((await call("PUT", pathname("handoffs"), { code: "1234" }, options)).status, 400);
});

test("neither a runner nor the owner can schedule a live run during the preview", async () => {
  const call = fixture();
  const path = pathname("schedule");
  assert.equal((await call("PUT", path, { mode: "live" }, { ...runner, create: true })).status, 400);
  const created = await call("PUT", path, { mode: "dry" }, { ...owner, create: true });
  assert.equal(created.status, 201);
  const { revision } = await created.json();
  assert.equal((await call("PATCH", path, { mode: "live" }, { ...owner, revision })).status, 400);
});

test("import drops live scheduler and approval state, classifies duplicates, and rejects duplicate IDs", () => {
  const rows = [
    { collection: "claims", id: "1", data: {} },
    { collection: "schedule", id: "main", data: { triggerId: "old", enabled: true, cron: "retained" } },
    { collection: "handoffs", id: "1", data: { code: "1234", status: "open" } },
    { collection: "inbox", id: "1", data: { draftStatus: "approved", approvedBody: "old", draft: "old" } },
  ];
  const parse = records => parseSnapshot(JSON.stringify({ version: 1, records }));
  assert.deepEqual(parse(rows).map(row => row.data),
    [{ enabled: false, cron: "retained", mode: "dry" }, { status: "open" }, { draftStatus: "proposed", draft: "old" }]);
  assert.equal(classifyImport(null, { enabled: false }), "new");
  assert.equal(classifyImport({ b: 2, a: 1 }, { a: 1, b: 2 }), "identical");
  assert.equal(classifyImport({ a: 1 }, { a: 2 }), "conflict");
  assert.throws(() => parse([rows[1], rows[1]]), /Duplicate/);
});
