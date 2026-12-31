const transfer = document.createElement("dialog");
transfer.className = "card";
transfer.setAttribute("aria-labelledby", "import-title");
transfer.style.cssText = "width:min(520px,calc(100% - 32px));color:var(--ink);background:var(--surface);";
transfer.innerHTML = '<h2 id="import-title">Import Claude dashboard data</h2>'
  + '<p>Choose the version 1 JSON export. Preview the changes before importing.</p>'
  + '<input type="file" accept=".json,application/json" aria-label="Dashboard snapshot">'
  + '<button class="btn" type="button" disabled>Import new records</button>'
  + '<p class="sub" role="status"></p><form method="dialog"><button class="btn ghost" type="submit">Close</button></form>';
document.body.prepend(transfer);
// Settings shows this under its own cards; the page calls every S.extras builder when it draws them.
S.extras = [() => h("div", { class: "card row" },
  h("div", { class: "grow" }, h("h2", {}, "Import Claude data"),
    h("div", { class: "sub" }, "Bring records over from a Claude panel export. Existing records are kept.")),
  h("button", { type: "button", class: "btn ghost", onclick: () => transfer.showModal() }, "Choose file"))];
if (S.tab === "settings") render();
const input = transfer.querySelector("input");
const apply = transfer.querySelector("button");
const output = transfer.querySelector("[role=status]");
let pending = [];
function recordUrl(row) {
  return "/api/records/" + row.collection + "/" + encodeURIComponent(row.id);
}
input.onchange = async () => {
  input.disabled = true;
  apply.disabled = true;
  pending = [];
  try {
    if (!input.files.length) return;
    if (input.files[0].size > 20_000_000) throw new Error("Split this export into smaller snapshots.");
    const counts = { new: 0, identical: 0, conflict: 0 };
    for (const row of parseSnapshot(await input.files[0].text())) {
      const response = await fetch(recordUrl(row));
      if (!response.ok && response.status !== 404) throw new Error("Could not preview record " + row.id);
      const existing = response.ok ? (await response.json()).data : null;
      const result = classifyImport(existing, row.data);
      counts[result]++;
      if (result === "new") pending.push(row);
    }
    output.textContent = counts.new + " new, " + counts.identical + " identical, "
      + counts.conflict + " conflicts. Existing records are preserved.";
    apply.disabled = pending.length === 0;
  } catch (error) {
    output.textContent = error.message;
  } finally {
    input.disabled = false;
  }
};
apply.onclick = async () => {
  apply.disabled = true;
  input.disabled = true;
  let inserted = 0;
  let conflicts = 0;
  const remaining = [];
  try {
    for (const row of pending) {
      try {
        const response = await fetch(recordUrl(row), {
          method: "PUT",
          headers: { "content-type": "application/json", "if-none-match": "*" },
          body: JSON.stringify(row.data),
        });
        if (response.ok) inserted++;
        else if (response.status === 409) conflicts++;
        else remaining.push(row);
      } catch {
        remaining.push(row);
      }
    }
    pending = remaining;
    output.textContent = inserted + " imported, " + conflicts + " changed during import, "
      + remaining.length + " failed. Existing records are preserved.";
  } finally {
    input.disabled = false;
    apply.disabled = pending.length === 0;
  }
};
