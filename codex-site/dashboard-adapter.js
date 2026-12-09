const siteDashboard = (() => {
  const endpoint = (collection, id) => "/api/records/" + collection
    + (id === undefined ? "" : "/" + encodeURIComponent(id));
  const revisions = new Map();
  const keyOf = (collection, id) => collection + "/" + id;

  async function call(path, options) {
    const response = await fetch(path, options);
    const data = await response.json();
    if (!response.ok) throw Object.assign(new Error(data.error), { status: response.status });
    return data;
  }

  function fromRecord(collection, row) {
    revisions.set(keyOf(collection, row.id), row.revision);
    return { id: row.id, exists: true, data: () => row.data };
  }

  function collection(name) {
    function doc(id) {
      const path = endpoint(name, id);
      const key = keyOf(name, id);
      async function get() {
        try {
          return fromRecord(name, await call(path));
        } catch (error) {
          if (error.status !== 404) throw error;
          return { id, exists: false };
        }
      }
      async function save(data, merge) {
        if (merge && !revisions.has(key)) await get();
        const revision = revisions.get(key);
        if (merge && !revision) throw new Error("Record missing");
        const row = await call(path, {
          method: merge ? "PATCH" : "PUT",
          headers: { "content-type": "application/json",
            ...(revision ? { "if-match": revision } : { "if-none-match": "*" }) },
          body: JSON.stringify(data),
        });
        return fromRecord(name, row);
      }
      return {
        get,
        set: data => save(data, false),
        update: data => save(data, true),
        async delete() {
          const revision = revisions.get(key);
          if (!revision) throw new Error("Record missing");
          await call(path, { method: "DELETE", headers: { "if-match": revision } });
          revisions.delete(key);
        },
      };
    }

    return {
      doc,
      onSnapshot(change, fail) {
        let previous;
        let stopped = false;
        async function poll() {
          try {
            const records = [];
            let next = null;
            do {
              const suffix = next ? "?after=" + encodeURIComponent(next) : "";
              const page = await call(endpoint(name) + suffix);
              records.push(...page.records);
              next = page.next;
            } while (next);
            const version = JSON.stringify(records.map(row => [row.id, row.revision]));
            // Keep the revision shown in the form until the form is refreshed.
            const active = document.activeElement;
            const editing = active?.closest("main")
              && ["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName) && active.id !== "appq";
            if (!stopped && version !== previous && (!editing || previous === undefined)) {
              previous = version;
              change({ docs: records.map(row => fromRecord(name, row)) });
            }
          } catch (error) {
            if (!stopped) fail(error);
          } finally {
            if (!stopped) setTimeout(poll, 15_000);
          }
        }
        poll();
        return () => { stopped = true; };
      },
    };
  }

  return { collection };
})();
