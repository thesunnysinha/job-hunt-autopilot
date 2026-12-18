const importable = new Set([
  "accounts", "answers", "applications", "handoffs", "inbox", "leads",
  "memory", "meta", "platforms", "profile", "queue", "runs", "schedule", "shots",
]);

export function parseSnapshot(file) {
  const snapshot = JSON.parse(file);
  if (snapshot?.version !== 1 || !Array.isArray(snapshot.records)) {
    throw new Error("Expected a Job Hunt snapshot with version 1 and a records array.");
  }
  const seen = new Set();
  const records = [];
  for (const row of snapshot.records) {
    if (!row || typeof row.collection !== "string") throw new Error("Invalid record in snapshot.");
    if (row.collection === "claims" || row.collection === "lanes" || row.collection === "lock") continue;
    if (!importable.has(row.collection) || typeof row.id !== "string" || !row.id.length
        || row.id.length > 300 || /[\/\u0000-\u001f]/.test(row.id)
        || !row.data || typeof row.data !== "object" || Array.isArray(row.data)) {
      throw new Error("Invalid record in snapshot.");
    }
    const key = row.collection + "/" + row.id;
    if (seen.has(key)) throw new Error("Duplicate record " + key);
    seen.add(key);
    const data = { ...row.data };
    if (row.collection === "schedule") {
      for (const key of ["triggerId", "nextRunAt", "lastRunAt", "syncedAt"]) delete data[key];
      data.enabled = false;
      data.mode = "dry";
    }
    if (row.collection === "handoffs") delete data.code;
    if (row.collection === "accounts") {
      for (const key of Object.keys(data)) {
        if (/^(password|passwd|passcode|secret|otp|token|cookie|session)$/i.test(key)) delete data[key];
      }
    }
    if (row.collection === "inbox" && data.draftStatus === "approved") {
      data.draftStatus = "proposed";
      delete data.approvedBody;
    }
    records.push({ collection: row.collection, id: row.id, data });
  }
  return records;
}

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  }
  return value;
}

export function classifyImport(existing, incoming) {
  if (existing === null) return "new";
  return JSON.stringify(canonical(existing)) === JSON.stringify(canonical(incoming))
    ? "identical" : "conflict";
}
