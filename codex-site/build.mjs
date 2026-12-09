import { mkdir, readFile, writeFile } from "node:fs/promises";
import { Script } from "node:vm";

const root = new URL("./", import.meta.url);
const read = relative => readFile(new URL(relative, root), "utf8");
let page = await read("../skills/setup-dashboard/references/dashboard.html");
const adapter = await read("dashboard-adapter.js");
const importUi = (await read("import-model.mjs")).replaceAll("export function ", "function ")
  + "\n" + await read("import-ui.js");

function replaceOnce(before, after) {
  const index = page.indexOf(before);
  if (index < 0 || page.indexOf(before, index + before.length) >= 0) {
    throw new Error("The shared dashboard changed at " + before.slice(0, 80));
  }
  page = page.slice(0, index) + after + page.slice(index + before.length);
}
replaceOnce("<script>", "<script>\n" + adapter);
replaceOnce('await claude.use("db")', "siteDashboard");
replaceOnce('await claude.use("mcp")', "null");
replaceOnce("async function loadSched(){if(S.demo){return}", "async function loadSched(){return;");
replaceOnce("setTimeout(loadSched,1500);", "");
replaceOnce('top,cadence,chart,tbl', 'top,chart,tbl');
const start = page.indexOf('h("div",{class:"row"},h("button",{class:"btn sm",onclick:()=>schedAct');
const end = page.indexOf("\nS.schedErr?", start);
if (start < 0 || end < 0) throw new Error("The schedule controls changed");
page = page.slice(0, start)
  + 'h("p",{class:"help"},"Open Scheduled in Codex to manage recurring runs. This view shows the last saved status."),'
  + page.slice(end);
page = page.replaceAll(/\bClaude\b/g, "Codex");
replaceOnce("</script>", "\n" + importUi + "\n</script>");
new Script(page.slice(page.indexOf("<script>") + 8, page.indexOf("</script>")));
const source = await read("worker.mjs");
const manifest = await read(".openai/hosting.json");
await mkdir(new URL("dist/server/", root), { recursive: true });
await mkdir(new URL("dist/.openai/", root), { recursive: true });
await writeFile(new URL("dist/.openai/hosting.json", root), manifest);
await writeFile(new URL("dist/server/index.js", root),
  source + "\nexport default createWorker(" + JSON.stringify(page) + ");\n");
