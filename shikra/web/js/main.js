// The frame round the pages: the menu, what is running, and which page is open.
import { Toasts, beat, dark, html, plural, poke, post, render, to, useAct, useNow, useRoute, wear } from "./core.js";
import { Button, Icon } from "./ui.js";
import { Applications } from "./applications.js";
import { Jobs } from "./jobs.js";
import { Projects } from "./projects.js";
import { Questions } from "./questions.js";
import { Settings } from "./settings.js";
import { Today } from "./today.js";
import { You } from "./you.js";

const PAGES = { today: ["Today", "today", Today], jobs: ["Jobs", "jobs", Jobs], applications: ["Applications", "sent", Applications], questions: ["Questions", "ask", Questions], projects: ["Projects", "code", Projects], you: ["You", "you", You], settings: ["Settings", "gear", Settings] };
const WORK = { search: "Searching for jobs", prepare: "Preparing", github: "Reading GitHub", auto: "Applying on its own", rescore: "Scoring jobs again", refresh: "Filling in new answers" };

function Doing({ now }) {
  const [, act] = useAct();
  const tasks = Object.values(now.tasks).filter((t) => t.state === "running"), e = now.engine;
  return html`<div aria-live="polite">${tasks.map((t) => html`<div class="doing" key=${t.name}><b>${WORK[t.name] || t.name}</b><span class="soft cut" title=${t.stage}>${t.stage}</span><div class=${"track" + (t.of ? "" : " free")}><i style=${t.of ? `width:${(100 * t.done) / t.of}%` : ""}></i></div></div>`)}
    ${e.now && html`<div class="doing"><b>${{ practice: "Practice run", fill: "Filling a form", send: "Applying" }[e.now.mode]}</b><span class="cut" title=${e.now.title}>${e.now.title}</span><span class="soft">${e.now.words}</span>${e.line.length > 0 && html`<div class="row between"><span class="soft">${plural(e.line.length, "more")} in line</span><${Button} small onClick=${() => act("halt", () => post("/halt"), "The line is empty now. The form being filled is finished first.")}>Stop</${Button}></div>`}</div>`}</div>`;
}

const Modes = () => html`<div class="modes" role="group" aria-label="Light or dark">${[["light", "Light", "sun"], ["dark", "Dark", "moon"]].map(([key, name, icon]) => html`<button type="button" key=${key} aria-pressed=${String(dark() === (key === "dark"))} title=${`${name} colours`} onClick=${() => wear(key)}><${Icon} name=${icon} /><span class="word">${name}</span></button>`)}</div>`;

function App() {
  const [now, lost] = useNow();
  const [page = "today", ...rest] = useRoute();
  const key = PAGES[page] ? page : "today", [title, , Page] = PAGES[key];
  document.title = key === "today" ? "Shikra" : `${title}, Shikra`;
  const count = { questions: now?.applications.questions, applications: now?.applications.ready }, quiet = { jobs: now?.jobs.fit };
  return html`<div class="frame"><nav class="nav" aria-label="Pages"><a class="brand" href=${to("today")}><img src="/web/icon.svg" alt="" /><span>Shikra</span>${now?.demo && html`<span class="tag eye" style="font:500 12px var(--text);margin-left:auto" title="The applicant is made up, so nothing can be sent">Demo</span>`}</a>
      ${Object.entries(PAGES).map(([k, [name, icon]]) => html`<a class="go" href=${to(k)} aria-current=${k === key ? "page" : undefined} title=${name}><${Icon} name=${icon} /><span class="word">${name}</span>${count[k] ? html`<span class="count num">${count[k]}</span>` : quiet[k] ? html`<span class="count quiet num">${quiet[k]}</span>` : ""}</a>`)}
      <span class="gap"></span>${now && html`<${Doing} now=${now} />`}<${Modes} /></nav>
    <main class="main" key=${key === "jobs" ? "jobs" : key}><${Page} id=${rest[0]} now=${now} beat=${beat()} /></main><${Toasts} stays=${lost} /></div>`;
}
render(html`<${App} />`, document.getElementById("app"));
