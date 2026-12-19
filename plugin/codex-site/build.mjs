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
// Telegram runs only inside the Claude scheduled hunt; Codex has no Telegram mode, so its panel shows neither the
// card nor the switch.
replaceOnce('if(settings){const t=SETTINGS_SECTIONS.findIndex(x=>x[0]==="Telegram");groups.splice(t+1,0,telegramCard());groups.push(alwaysCard())}', "if(settings){groups.push(alwaysCard())}");
replaceOnce('["Telegram",["telegramMode"]],', "");
replaceOnce(`["telegramMode","Telegram: send each run's summary and new drafts to your linked bot",["on","off"]],`, "");
const start = page.indexOf('h("div",{class:"row"},h("button",{class:"btn sm",onclick:()=>schedAct');
const end = page.indexOf("\nS.schedErr?", start);
if (start < 0 || end < 0) throw new Error("The schedule controls changed");
page = page.slice(0, start)
  + 'h("p",{class:"help"},"Manage the task in Codex Scheduled. This view shows the last saved status."),'
  + `h("div", {class:"row"},
    h("label", {for:"codex-run-mode"}, "Scheduled mode"),
    h("select", {id:"codex-run-mode", onchange: async event => {
      const mode = event.target.value;
      const previous = S.sched.mode || "dry";
      if (mode === "live" && !window.confirm("Allow this scheduled task to submit applications on your enabled boards?")) {
        event.target.value = previous;
        return;
      }
      if (await save("schedule", "main", {...S.sched, mode}, false)) {
        S.sched.mode = mode;
        render();
      } else {
        event.target.value = previous;
      }
    }},
    h("option", {value:"dry", selected:S.sched.mode !== "live"}, "Dry run"),
    h("option", {value:"live", selected:S.sched.mode === "live"}, "Live applications"))
  ),`
  + page.slice(end);
page = page.replaceAll(/\bClaude\b/g, "Codex");
replaceOnce("</script>", "\n" + importUi + "\n</script>");
replaceOnce('m.draftStatus==="approved"||m.draftStatus==="sent"', '["approved","sending","sent"].includes(m.draftStatus)');
replaceOnce('if(!t){toast("Write a reply first");return}save("inbox"',
  'if(!t){toast("Write a reply first");return}if(!m.messageId||!m.fromAddress){toast("Refresh this message from Gmail before approving");return}if(!window.confirm("Approve this exact reply to "+m.fromAddress+"?"))return;save("inbox"');
new Script(page.slice(page.indexOf("<script>") + 8, page.indexOf("</script>")));
const source = await read("worker.mjs");
const manifest = await read(".openai/hosting.json");
await mkdir(new URL("dist/server/", root), { recursive: true });
await mkdir(new URL("dist/.openai/", root), { recursive: true });
await writeFile(new URL("dist/.openai/hosting.json", root), manifest);
await writeFile(new URL("dist/server/index.js", root),
  source + "\nexport default createWorker(" + JSON.stringify(page) + ");\n");
