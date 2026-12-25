// The list of jobs, and everything about the one you opened.
import { WAYS, ago, cap, copy, drop, get, go, html, plural, post, put, running, short, to, toast, useAct, useEffect, useLoad, useMemo, useNow, useRef, useState, when } from "./core.js";
import { AnswerBox, Bars, Button, Dialog, Empty, Icon, Note, Tabs, Tag } from "./ui.js";

const LISTS = [["fit", "Fits you"], ["unread", "Not read yet"], ["saved", "Saved"], ["stretch", "A stretch"], ["weak", "Weak fits"], ["hidden", "Hidden"], ["closed", "Closed"]];
const START = { show: "fit", q: "", role: "", level: "", place: "", how: "", sort: "score" };
let kept = { ...START }; // the filters stay while you move between pages

export function Jobs({ id, beat, now }) {
  const [f, setF] = useState(kept);
  const [pages, setPages] = useState(1);
  const [adding, setAdding] = useState(false);
  const [busy, act] = useAct();
  const change = (part) => { kept = { ...f, ...part }; setF(kept); setPages(1); };
  const query = new URLSearchParams({ ...f, size: String(40 * pages) }).toString();
  const { data, error } = useLoad(`/jobs?${query}`, beat);
  const searching = running("search");
  const none = !now?.last_search;
  return html`<div class=${"two" + (id ? " open" : "")}>
    <section class="side" aria-label="Jobs">
      <header>
        <div class="row between"><h1 style="font-size:20px">Jobs</h1><div class="row" style="gap:4px"><${Button} small kind="bare" icon="link" onClick=${() => setAdding(true)}>Add a link</${Button}><${Button} small icon="again" busy=${busy === "search" || searching} onClick=${() => act("search", () => post("/search"), "Searching. This takes about two minutes.")}>${searching ? "Searching" : "Search"}</${Button}></div></div>
        <div class="search"><${Icon} name="search" /><input class="in" type="search" placeholder="Title, company or city" aria-label="Filter the list" value=${f.q} onInput=${(e) => change({ q: e.target.value })} /></div>
        <div class="filters">
          <select class="in" aria-label="List" value=${f.show} onChange=${(e) => change({ show: e.target.value })}>${LISTS.map(([k, l]) => html`<option value=${k}>${l}</option>`)}</select>
          <select class="in" aria-label="Kind of work" value=${f.role} onChange=${(e) => change({ role: e.target.value })}><option value="">Any work</option>${(data?.roles || []).map((r) => html`<option>${r}</option>`)}</select>
          <select class="in" aria-label="Level" value=${f.level} onChange=${(e) => change({ level: e.target.value })}><option value="">Any level</option>${(data?.levels || []).map((r) => html`<option>${r}</option>`)}</select>
          <select class="in" aria-label="Place" value=${f.place} onChange=${(e) => change({ place: e.target.value })}><option value="">Anywhere</option><option>India</option><option>Remote</option></select>
          <select class="in" aria-label="How to apply" value=${f.how} onChange=${(e) => change({ how: e.target.value })}><option value="">Any form</option>${Object.entries(WAYS).map(([k, l]) => html`<option value=${k}>${l}</option>`)}</select>
          <select class="in" aria-label="Order" value=${f.sort} onChange=${(e) => change({ sort: e.target.value })}><option value="score">Best first</option><option value="newest">Newest first</option></select>
        </div>
        <div class="row between small soft"><span class="num">${data ? plural(data.total, "job") : "Loading"}</span>${f.show === "fit" && data?.total > 0 && html`<${Button} small kind="bare" busy=${busy === "best"} onClick=${() => act("best", () => post("/prepare", { best: 5 }), (r) => `Preparing ${plural(r.ids.length, "application")}`)}>Prepare the best 5</${Button}>`}</div>
      </header>
      <div class="scroll">
        ${error && html`<div style="padding:14px"><${Note} tone="no">${error}</${Note}></div>`}
        ${data?.items.map((j) => html`<${Row} j=${j} on=${j.id === id || j.also.some((o) => o.id === id)} key=${j.id} />`)}
        ${data && data.page < data.pages && html`<div style="padding:14px;text-align:center"><${Button} small onClick=${() => setPages(pages + 1)}>Show more</${Button}></div>`}
        ${data && !data.total && (none ? html`<${Empty} title="No jobs yet"><p>Shikra looks through an open index of about five million postings and the job boards of companies you name. The first search takes about two minutes.</p><${Button} kind="main-act" busy=${searching} onClick=${() => act("search", () => post("/search"))}>Search for jobs</${Button}></${Empty}>` : html`<${Empty} title="Nothing here"><p>No job matches these filters.</p><${Button} onClick=${() => change(START)}>Clear the filters</${Button}></${Empty}>`)}
      </div>
    </section>
    <section class="detail" aria-label="Job">${id ? html`<${Job} id=${id} beat=${beat} now=${now} key=${id} />` : html`<${Empty} title="Choose a job"><p>You will see why it fits, which of your projects to show, and what its form asks.</p></${Empty}>`}</section>
    ${adding && html`<${AddLink} close=${() => setAdding(false)} />`}
  </div>`;
}

function Row({ j, on }) {
  const at = useRef();
  useEffect(() => { if (on) at.current.scrollIntoView({ block: "nearest" }); }, [on]); // opened from another page, it may be far down
  return html`<a class="job" ref=${at} href=${to("jobs", j.id)} aria-current=${on ? "true" : undefined}>
    <div><div class="score">${j.score ?? "–"}</div><${Bars} n=${j.score || 0} verdict=${j.verdict} /></div>
    <div class="grow"><div class="title"><span class="when num">${short(j.posted_at || j.first_seen)}</span>${j.title}</div>
      <div class="soft cut">${j.company || "Company not named"}, ${j.location || j.region || "place not named"}${j.also.length ? ` and ${plural(j.also.length, "more place")}` : ""}</div>
      <div class="row wrap" style="gap:5px;margin-top:5px">${j.app && html`<${StateTag} state=${j.app.state} />`}<${Tag}>${j.level === "Not stated" ? "Level not stated" : j.level}</${Tag}>${j.way === "send" && html`<${Tag}>Shikra can send it</${Tag}>`}${j.way === "hand" && html`<${Tag}>By hand</${Tag}>`}</div></div></a>`;
}

export const StateTag = ({ state }) => {
  const [tone, words] = { prepared: ["blue", "Prepared"], filled: ["eye", "Filled"], submitted: ["ok", "Sent"], unconfirmed: ["eye", "Not confirmed"], stopped: ["no", "Stopped"] }[state] || ["", state];
  return html`<${Tag} tone=${tone}>${words}</${Tag}>`;
};

function AddLink({ close }) {
  const [url, set] = useState("");
  const [busy, act] = useAct();
  const add = () => act("add", () => post("/jobs/add", { url })).then((r) => { if (r) { close(); go("jobs", r.id); } });
  return html`<${Dialog} title="Add a posting you found" close=${close}><p class="soft">Paste the address of the job on the company's own page. Shikra reads it, scores it and can fill its form.</p>
    <input class="in" type="url" placeholder="https://jobs.lever.co/company/…" aria-label="Address of the posting" autofocus value=${url} onInput=${(e) => set(e.target.value)} onKeyDown=${(e) => e.key === "Enter" && add()} />
    <div class="row"><${Button} kind="main-act" busy=${busy} disabled=${!url.trim()} onClick=${add}>Add job</${Button}></div></${Dialog}>`;
}

// ------------------------------------------------------------------------------------------------ one job
const PART = { skills: ["Skills", 45], level: ["Level", 20], role: ["Kind of work", 20], place: ["Place", 10], fresh: ["How new it is", 5] };

function Job({ id, beat, now }) {
  const { data: j, error, reload, set } = useLoad(`/jobs/${id}`, beat);
  const [tab, setTab] = useState("fit");
  const [busy, act] = useAct();
  const tried = useRef(false);
  useEffect(() => { // one that is known by its title only is read when you open it
    if (j && j.read_state === "title" && !tried.current) { tried.current = true; act("read", () => post(`/jobs/${id}/read`)).then((r) => r && set(r)); }
  }, [j?.id]);
  if (!j) return error ? html`<div class="inside"><${Note} tone="no">${error}</${Note}></div>` : null;
  const app = j.app, waits = app?.readiness.waits.length || 0;
  const status = (s, said) => act(s, () => post(`/jobs/${id}/status`, { status: s }), said).then(reload);
  const questions = (app?.answers || []).filter((a) => a.kind !== "file");
  return html`<div class="inside">
    <a class="btn bare small back" href=${to("jobs")}><${Icon} name="back" />All jobs</a>
    <header>
      <div class="stack tight"><h1>${j.title}</h1><p class="soft">${j.company || "Company not named"}, ${j.location || j.region || "place not named"}${j.posted_at ? `, posted ${ago(j.posted_at)}` : ""}</p></div>
      <${Actions} j=${j} now=${now} setTab=${setTab} reload=${reload} set=${set} />
      <div class="row wrap" style="gap:6px"><a class="btn small" href=${j.url} target="_blank" rel="noreferrer noopener"><${Icon} name="open" />Open the posting</a>
        ${j.status === "saved" ? html`<${Button} small icon="heart" onClick=${() => status("new")}>Saved</${Button}>` : ["new", "hidden"].includes(j.status) && html`<${Button} small icon="heart" onClick=${() => status("saved", "Saved")}>Save</${Button}>`}
        ${j.status === "hidden" ? html`<${Button} small onClick=${() => status("new")}>Show again</${Button}>` : j.status !== "applied" && html`<${Button} small kind="bare" icon="hide" onClick=${() => status("hidden", "Hidden. Find it under Hidden.")}>Hide</${Button}>`}
        <${Button} small kind="bare" icon="again" busy=${busy === "read"} onClick=${() => act("read", () => post(`/jobs/${id}/read`), "Read again").then((r) => r && set(r))}>${busy === "read" ? "Reading" : "Read it again"}</${Button}></div>
    </header>
    <${Tabs} at=${tab} set=${setTab} items=${[["fit", "Fit"], ["cv", "CV and projects"], ["questions", "Questions", waits], ["letter", "Letter"], ["posting", "Posting"], (j.practice || app?.evidence.filled || app?.evidence.sent) && ["proof", "Pictures"]]} />
    ${tab === "fit" && html`<${Fit} j=${j} />`}
    ${tab === "cv" && html`<${Cv} j=${j} app=${app} reload=${reload} />`}
    ${tab === "questions" && html`<${Questions} j=${j} app=${app} rows=${questions} set=${(a) => set({ ...j, app: { ...j.app, ...a } })} />`}
    ${tab === "letter" && html`<${Letter} app=${app} set=${(a) => set({ ...j, app: { ...j.app, ...a } })} />`}
    ${tab === "posting" && html`<${Posting} j=${j} />`}
    ${tab === "proof" && html`<${Proof} j=${j} />`}
  </div>`;
}

// What to do next, by how the application stands.
function Actions({ j, now, setTab, reload, set }) {
  const [busy, act] = useAct();
  const app = j.app, id = app?.id, ready = app?.readiness;
  const preparing = running("prepare") && now.tasks.prepare.job === j.id;
  const live = now?.engine.now?.job_id === j.id ? now.engine.now : null;
  const open = now?.engine.open.find((o) => o.id === id);
  const inLine = now?.engine.line.some((o) => o.job_id === j.id);
  const run = (mode, said) => act(mode, () => post(`/applications/${id}/go`, { mode }), said);
  const prepare = (again) => act("prepare", () => post("/prepare", { ids: [j.id], again }), "Preparing the application");
  const mark = (state, said) => act("mark", () => post(`/applications/${id}/mark`, { state }), said).then(reload);
  const tried = j.practice && html`<p class="small soft">Practice run ${ago(j.practice.updated_at)}: ${j.practice.why || "it did not get through."} <a href="#" onClick=${(e) => { e.preventDefault(); setTab("proof"); }}>See the picture</a></p>`;
  const practice = html`<${Button} icon="play" busy=${busy === "practice"} onClick=${() => run("practice", "Practice run started. Nothing will be sent.")}>Practice run</${Button}>`;
  const fill = (main) => html`<${Button} kind=${main ? "main-act" : ""} icon="window" busy=${busy === "fill"} onClick=${() => run("fill", "Opening the form in the Shikra window")}>Fill it for me</${Button}>`;

  if (preparing) return html`<${Note} tone="blue" icon="info"><p class="strong">${now.tasks.prepare.words || "Preparing"}</p><p class="soft small">The CV, the projects and the answers, all from your own facts. About ten seconds.</p></${Note}>`;
  if (live) return html`<${Note} tone="blue"><p class="strong">${live.words}</p><p class="soft small">${live.mode === "practice" ? "A practice run: nothing can leave the page." : "In the Shikra window."}</p></${Note}>`;
  if (inLine) return html`<${Note} tone="blue"><p class="strong">${now.engine.now ? "Waiting its turn" : "Starting"}</p>${now.engine.now && html`<p class="soft small">One form is filled at a time.</p>`}</${Note}>`;
  if (app?.state === "submitted") return html`<${Note} tone="ok"><p class="strong">Sent ${when(app.submitted_at)}</p>${app.evidence.words && html`<blockquote>${cap(app.evidence.words)}</blockquote>`}
    <div class="row wrap" style="margin-top:9px"><label class="row small">Where it stands <select class="in" style="width:auto;min-height:30px;padding:2px 24px 2px 8px" value=${j.status} onChange=${(e) => act("status", () => post(`/jobs/${j.id}/status`, { status: e.target.value }), "Noted").then(reload)}><option value="applied">Waiting to hear</option><option value="interview">Interview</option><option value="offer">Offer</option><option value="rejected">Turned down</option></select></label>${app.evidence.by !== undefined && html`<${Button} small kind="bare" onClick=${() => mark("prepared", "Taken back")}>It was not sent after all</${Button}>`}</div></${Note}>`;
  if (app?.state === "unconfirmed") return html`<${Note} tone="eye"><p class="strong">This one may have gone through</p><p>${app.why}</p><div class="row wrap" style="margin-top:9px"><${Button} small onClick=${() => mark("submitted", "Marked as sent")}>It was sent</${Button}><${Button} small onClick=${() => mark("prepared", "You can send it again")}>It was not sent</${Button}>${open && html`<${Button} small kind="bare" onClick=${() => act("close", () => post(`/applications/${id}/close`))}>Close its window</${Button}>`}</div></${Note}>`;
  if (j.read_state === "closed") return html`<${Note} tone="no"><p class="strong">This posting is closed</p><p class="soft small">Last looked at ${ago(j.read_at)}.</p></${Note}>`;
  if (j.way === "hand") return html`<${Note} tone="eye"><p class="strong">Apply to this one yourself</p><p>This site forbids programs and bans accounts for using them, so Shikra never opens it. Prepare the application here, then copy your answers across.</p><div class="row wrap" style="margin-top:9px">${app ? html`<${Button} onClick=${() => setTab("questions")}>See the answers</${Button}><${Button} onClick=${() => mark("submitted", "Marked as sent")}>I applied</${Button}>` : html`<${Button} kind="main-act" busy=${busy === "prepare"} onClick=${() => prepare(false)}>Prepare application</${Button}>`}</div></${Note}>`;
  if (!app) return html`<div class="stack tight">${j.sent_before.length > 0 && html`<${Note} tone="eye">You ${j.sent_before[0].sure ? "applied" : "may have applied"} to ${j.company} ${ago(j.sent_before[0].at)}, for ${j.sent_before[0].title}.</${Note}>`}<div class="row wrap"><${Button} kind="main-act" busy=${busy === "prepare"} onClick=${() => prepare(false)}>Prepare application</${Button}><span class="soft small">Picks your projects, makes the CV and answers the questions. Nothing is sent.</span></div></div>`;
  if (open) return html`<${Note} tone="eye" icon="window"><p class="strong">Its form is open in the Shikra window</p><p>${open.words}</p><div class="row wrap" style="margin-top:9px"><${Button} small busy=${busy === "refill"} onClick=${() => act("refill", () => post(`/applications/${id}/refill`), "Filling the page that is open")}>Fill this page</${Button}><${Button} small onClick=${() => mark("submitted", "Marked as sent")}>I sent it</${Button}><${Button} small kind="bare" onClick=${() => act("close", () => post(`/applications/${id}/close`))}>Close it</${Button}></div></${Note}>`;
  const story = app.why && app.state !== "prepared" && html`<${Note} tone="no"><p>${app.why}</p></${Note}>`;
  const sent = app.state !== "prepared" && html`<${Button} kind="bare" onClick=${() => mark("submitted", "Marked as sent")}>It was sent</${Button}>`;
  if (!ready.cv) return html`<div class="stack tight"><${Note} tone="no"><p class="strong">The CV could not be made</p><p>${app.cv.problem || app.why}</p></${Note}><div class="row"><${Button} kind="main-act" busy=${busy === "prepare"} onClick=${() => prepare(true)}>Try again</${Button}></div></div>`;
  if (ready.waits.length) return html`<div class="stack tight">${story}<div class="row wrap"><${Button} kind="main-act" onClick=${() => setTab("questions")}>Answer ${plural(ready.waits.length, "question")}</${Button}>${fill()}${practice}${sent}</div><p class="soft small">These need you: your own words, a fact Shikra does not know, or something to agree to. You can also fill the form now and answer them there.</p>${tried}</div>`;
  if (ready.ready && j.way === "send") return html`<div class="stack tight">${story}<div class="row wrap"><${Button} kind="main-act" icon="sent" busy=${busy === "send"} onClick=${() => run("send", "Sending. The proof will be kept.")}>Send it</${Button}>${fill()}${practice}${sent}</div><p class="soft small">Every required question is answered. “Send it” fills the form, presses Submit and keeps the site's confirmation.</p>${tried}</div>`;
  return html`<div class="stack tight">${story}<div class="row wrap">${fill(true)}${practice}${sent}</div><p class="soft small">${ready.known ? "This form has several steps or its own rules, so you press Submit yourself." : "Its questions only show once the form is open. Shikra fills what it knows and leaves the rest, and Submit, to you."}</p>${tried}</div>`;
}

function Fit({ j }) {
  const f = j.fit;
  if (!f.points) return html`<p class="soft">Not scored yet.</p>`;
  return html`<div class="stack loose">
    <div class="card row wrap" style="gap:28px;align-items:center"><div style="text-align:center"><div class="big">${j.score}</div><div class="soft small" style="margin-top:4px">Out of 100</div></div>
      <div class="parts grow" style="min-width:240px">${Object.entries(PART).map(([k, [name, most]]) => html`<span>${name}</span><${Bars} wide n=${(100 * f.points[k]) / most} verdict=${j.verdict} /><span class="num soft">${Math.round(f.points[k])} of ${most}</span>`)}</div></div>
    ${f.gates.map((g) => html`<${Note} tone="no"><p class="strong">${g.text}</p>${g.quote && html`<blockquote>${cap(g.quote)}</blockquote>`}</${Note}>`)}
    ${f.warnings.map((g) => html`<${Note} tone="eye"><p>${g.text}</p>${g.quote && html`<blockquote>${cap(g.quote)}</blockquote>`}</${Note}>`)}
    ${f.reasons.length > 0 && html`<div class="stack tight"><h2>Why it fits</h2>${f.reasons.map((r) => html`<p>${r}</p>`)}</div>`}
    ${f.have.length + f.near.length + f.missing.length > 0 && html`<div class="stack"><h2>The skills it names</h2>
      ${f.have.length > 0 && html`<div class="skills">${f.have.map((s) => html`<span class="skill" title=${cap(s.where)}>${s.name}</span>`)}</div>`}
      ${f.near.length > 0 && html`<div class="stack tight"><p class="soft small">You know something close</p><div class="skills">${f.near.map((s) => html`<span class="skill near" title=${`Close to ${s.close}`}>${s.name}, you know ${s.close}</span>`)}</div></div>`}
      ${f.missing.length > 0 && html`<div class="stack tight"><p class="soft small">Not on your CV or in your code</p><div class="skills">${f.missing.map((s) => html`<span class="skill none">${s.name}</span>`)}</div></div>`}</div>`}
    ${j.also.length > 0 && html`<p class="soft">The same job in ${j.also.map((a, i) => html`${i ? ", " : ""}<a href=${to("jobs", a.id)}>${a.location || "another place"}</a>`)}.</p>`}
    <${NotesBox} j=${j} />
  </div>`;
}

function NotesBox({ j }) {
  const [text, set] = useState(j.notes);
  return html`<label class="field"><span>Your notes</span><textarea class="in" rows="2" value=${text} placeholder="A contact, a deadline, what to ask" onInput=${(e) => set(e.target.value)} onBlur=${() => text !== j.notes && put(`/jobs/${j.id}/notes`, { notes: text }).then(() => { j.notes = text; toast("Noted"); }, (e) => toast(e.message, true))}></textarea></label>`;
}

function Cv({ j, app, reload }) {
  const [picking, setPicking] = useState(false);
  const [busy, act] = useAct();
  if (!app?.cv.there) return html`<div class="stack"><p class="soft">${app?.cv.problem || "Prepare the application and the CV for this job is made here, in your own layout and your own words."}</p><${Ideas} j=${j} /></div>`;
  const cv = app.cv;
  return html`<div class="cv">
    <div class="stack tight"><a class="sheet" href=${`/api/applications/${app.id}/cv.pdf`} target="_blank" title="Open the PDF"><img src=${`/api/applications/${app.id}/cv.png?v=${encodeURIComponent(cv.made_at || "")}`} alt="The first page of the CV for this job" /></a><p class="soft small">${plural(cv.pages || 1, "page")}, made from your ${cv.base} CV. <a href=${`/api/applications/${app.id}/cv.pdf`} target="_blank">Open the PDF</a></p></div>
    <div class="stack loose">
      <div class="stack"><div class="row between"><h2>Projects on it</h2>${app.state !== "submitted" && html`<${Button} small icon="pin" onClick=${() => setPicking(true)}>Change</${Button}>`}</div>
        ${cv.projects.map((p) => html`<div><p class="strong">${p.title}</p><p class="soft small">${p.why}</p></div>`)}
        ${cv.dropped?.length > 0 && html`<p class="soft small">No room for ${cv.dropped.join(", ")}.</p>`}</div>
      ${cv.suggested?.length > 0 && html`<div class="stack tight"><h2>Your code shows these too</h2><p class="soft small">The job asks for them and your CVs do not name them. Add the ones you would defend in an interview.</p>${cv.suggested.map((s) => html`<div class="row between"><span>${s.name} <span class="soft small">In ${s.projects.join(", ")}</span></span><${Button} small onClick=${() => act(s.name, () => get("/profile").then((p) => put("/profile", { change: { extra_skills: [...p.skills.extra, s.name] } })), `${s.name} added. Make the CV again to use it.`)}>Add to my skills</${Button}></div>`)}</div>`}
      <div class="stack tight"><h2>Checked in the finished PDF</h2>${cv.checks?.map((c) => html`<p class="row small" style="gap:7px"><span style=${`color:var(--${c.ok ? "ok" : "no"})`}><${Icon} name=${c.ok ? "check" : "warn"} /></span>${c.text}</p>`)}</div>
      ${app.state !== "submitted" && html`<div><${Button} small icon="again" busy=${busy === "again"} onClick=${() => act("again", () => post("/prepare", { ids: [j.id], again: true }), "Making it again").then(reload)}>Make it again</${Button}></div>`}
    </div>
    ${picking && html`<${Pick} j=${j} cv=${cv} close=${() => setPicking(false)} />`}
  </div>`;
}

// Before anything is prepared: which projects would be shown.
function Ideas({ j }) {
  const { data } = useLoad(`/jobs/${j.id}/projects`, j.read_at);
  if (!data) return null;
  return html`<div class="stack"><h2>Projects Shikra would show</h2>${data.chosen.map((p) => html`<div><p class="strong">${p.title}</p><p class="soft small">${p.why}</p></div>`)}</div>`;
}

function Pick({ j, cv, close }) {
  const { data } = useLoad(`/jobs/${j.id}/projects`);
  const [pinned, set] = useState(cv.pinned || []);
  const [busy, act] = useAct();
  const all = data ? [...data.chosen, ...data.others].sort((a, b) => (b.words === "cv") - (a.words === "cv")) : [];
  const now = (cv.projects || []).map((p) => p.repo);
  const flip = (r) => set(pinned.includes(r) ? pinned.filter((x) => x !== r) : [...pinned, r].slice(-6));
  return html`<${Dialog} title="Projects on this CV" close=${close}><p class="soft">Pin the ones that must be on it. Shikra fills the rest of the page with what suits the job best.</p>
    <div class="stack tight" style="max-height:46vh;overflow:auto">${all.map((p) => html`<label class="pick tall" key=${p.repo}><input type="checkbox" checked=${pinned.includes(p.repo)} disabled=${p.words !== "cv"} onChange=${() => flip(p.repo)} /><span><span class="strong">${p.title}</span> ${now.includes(p.repo) && html`<${Tag} tone="ok">On it now</${Tag}>`}<br /><span class="small" style="font-weight:400">${p.words === "cv" ? p.why : "It has no approved description yet. Write one under Projects."}</span></span></label>`)}</div>
    <div class="row"><${Button} kind="main-act" busy=${busy} onClick=${() => act("pin", () => post("/prepare", { ids: [j.id], again: true, pinned }), "Making the CV again").then((r) => r && close())}>Make the CV</${Button}></div></${Dialog}>`;
}

const FROM = { fact: "", saved: "Your answer", decline: "Not said, as you chose" };

function Questions({ j, app, rows, set }) {
  const [busy, act] = useAct();
  if (!app) return html`<p class="soft">${j.asks ? `Its form asks ${plural(j.asks, "question")}. Prepare the application to see the answers.` : "Prepare the application to see its questions and your answers."}</p>`;
  if (!rows.length) return html`<p class="soft">This site does not publish its questions. They are listed here after the form has been filled once, in a practice run too.</p>`;
  const save = (a, value) => act(a.id, () => put(`/applications/${app.id}/answers`, { answers: [{ id: a.id, value }] })).then((r) => r && set(r));
  const needs = rows.filter((a) => a.required && ["needs", "consent"].includes(a.state)), drafts = rows.filter((a) => a.state === "draft"), done = rows.filter((a) => ["fact", "saved", "decline"].includes(a.state)), rest = rows.filter((a) => !needs.includes(a) && !drafts.includes(a) && !done.includes(a));
  const card = (a) => html`<div class="q" key=${a.id}><p class="ask">${a.label}</p>${a.source && a.state !== "saved" && html`<p class="from">${cap(a.source)}</p>`}<${AnswerBox} q=${a} id=${`${app.id}-${a.id}`} set=${(v) => save(a, v)} />${a.state === "draft" && html`<div class="row"><${Button} small icon="check" busy=${busy === a.id} onClick=${() => save(a, a.value)}>This is right</${Button}></div>`}</div>`;
  if (app.state === "submitted") return html`<div class="card list">${rows.map((a) => html`<div class="answered"><span>${a.label}</span><span>${shown(a.value) || "Left empty"}</span></div>`)}</div>`;
  return html`<div class="stack loose">
    ${needs.length > 0 && html`<div class="stack"><div class="row between"><h2>These need you</h2>${app.draftable > 0 && html`<${Button} small busy=${busy === "draft"} onClick=${() => act("draft", () => post(`/applications/${app.id}/draft`), (r) => (r.written ? `${plural(r.written, "draft")} to check` : "Claude found nothing in your facts for these")).then((r) => r && set(r))}>Draft ${app.draftable} with Claude</${Button}>`}</div>${app.no_ai && html`<${Note}>They want answers without AI, so Claude writes none here: “${app.no_ai}”</${Note}>`}<div class="card list">${needs.map(card)}</div></div>`}
    ${drafts.length > 0 && html`<div class="stack"><div><h2>Drafts to check</h2><p class="soft small">Shikra is not sure of these. Nothing here is sent until you say it is right.</p></div><div class="card list">${drafts.map(card)}</div></div>`}
    ${done.length > 0 && html`<details open=${!needs.length && !drafts.length}><summary>${plural(done.length, "answer")} from your facts</summary><div class="card list" style="margin-top:10px">${done.map((a) => html`<${Done} a=${a} key=${a.id} save=${save} appId=${app.id} />`)}</div></details>`}
    ${rest.length > 0 && html`<details><summary>${plural(rest.length, "optional question")} left empty</summary><div class="card list" style="margin-top:10px">${rest.map(card)}</div></details>`}
  </div>`;
}
const shown = (v) => (Array.isArray(v) ? v.join(", ") : v === "cv" ? "The CV for this job" : v === "letter" ? "Your letter" : String(v ?? ""));

function Done({ a, save, appId }) {
  const [edit, set] = useState(false);
  if (edit) return html`<div class="q"><p class="ask">${a.label}</p><${AnswerBox} q=${a} id=${`${appId}-${a.id}`} set=${(v) => { save(a, v); set(false); }} /></div>`;
  return html`<div class="answered"><span>${a.label}</span><span class="row top between"><span>${shown(a.value)}${FROM[a.state] ? html` <span class="faint small">${FROM[a.state]}</span>` : ""}${a.note ? html`<br /><span class="soft small">${cap(a.note)}</span>` : ""}</span><span class="row" style="gap:2px"><${Button} small kind="bare" icon="copy" aria-label="Copy" onClick=${() => copy(shown(a.value))} /><${Button} small kind="bare" onClick=${() => set(true)}>Change</${Button}></span></span></div>`;
}

function Letter({ app, set }) {
  const [text, keep] = useState(app?.letter || "");
  const [note, say] = useState("");
  const [now] = useNow();
  const [busy, act] = useAct();
  useEffect(() => keep(app?.letter || ""), [app?.letter]);
  if (!app) return html`<p class="soft">Prepare the application first.</p>`;
  const path = `/applications/${app.id}/letter`;
  const save = () => act("save", () => put(path, { letter: text }), "Letter saved").then((r) => r && (set(r), say("")));
  const write = (claude) => act(claude ? "claude" : "write", () => post(path, { claude })).then((r) => r && (set(r), say(r.letter_note || "")));
  return html`<div class="stack"><p class="soft">Used where a form asks for a cover letter. It says only what your CV and projects show.</p>
    ${note && html`<${Note} tone="eye">${note} Read it, then save it.</${Note}>`}
    <textarea class="in" rows="14" value=${text} placeholder="No letter yet" onInput=${(e) => keep(e.target.value)}></textarea>
    <div class="row wrap">${(text !== (app.letter || "") || note) && html`<${Button} kind="main-act" busy=${busy === "save"} onClick=${save}>Save letter</${Button}>`}<${Button} kind=${app.letter || text ? "" : "main-act"} busy=${busy === "write"} onClick=${() => write(false)}>${app.letter ? "Write it anew" : "Write one from my facts"}</${Button}>${now?.ai && !app.no_ai && app.state !== "submitted" && html`<${Button} busy=${busy === "claude"} onClick=${() => write(true)}>Write it with Claude</${Button}>`}${text && html`<${Button} kind="bare" icon="copy" onClick=${() => copy(text)}>Copy</${Button}>`}</div></div>`;
}

// Plain text back into headings, paragraphs and lists.
function Posting({ j }) {
  const blocks = useMemo(() => {
    const out = [];
    for (const raw of (j.description || "").split("\n")) {
      const line = raw.trim();
      if (!line) continue;
      const item = line.match(/^(?:[•·▪◦‣*–-]|\d+[.)])\s+(.*)/);
      if (item) { const last = out[out.length - 1]; last?.kind === "list" ? last.items.push(item[1]) : out.push({ kind: "list", items: [item[1]] }); }
      else out.push({ kind: line.length < 70 && (/:$/.test(line) || /^[A-Z][^.!?]*$/.test(line)) ? "head" : "text", text: line.replace(/:$/, "") });
    }
    return out;
  }, [j.description]);
  if (!blocks.length) return html`<div class="stack"><p class="soft">${j.read_state === "unreadable" ? "The site did not let a program read this posting." : "The description has not been read yet."}</p></div>`;
  return html`<div class="posting">${blocks.map((b) => (b.kind === "list" ? html`<ul>${b.items.map((i) => html`<li>${i}</li>`)}</ul>` : b.kind === "head" ? html`<h4>${b.text}</h4>` : html`<p>${b.text}</p>`))}</div>`;
}

function Proof({ j }) {
  const open = (a) => a.in === false && a.required;
  const one = (app, title, note) => app && html`<div class="stack"><div><h2>${title}</h2>${note && html`<p class="soft">${note}</p>`}</div>
    ${app.evidence.sent && html`<div class="stack tight"><p class="small soft">After Submit</p><div class="shot"><img src=${`/api/applications/${app.id}/evidence/${app.evidence.sent}`} alt="The site's page after sending" /></div></div>`}
    ${app.evidence.filled && html`<div class="stack tight"><p class="small soft">The filled form</p><div class="shot"><img src=${`/api/applications/${app.id}/evidence/${app.evidence.filled}?v=${encodeURIComponent(app.updated_at)}`} alt="The form as it was filled" onLoad=${(e) => { e.target.parentNode.scrollTop = Math.max(0, (app.evidence.form_at || 0) * e.target.clientHeight - 60); }} /></div></div>`}
    ${app.state === "practice" && app.answers.some(open) && html`<div class="stack tight"><p class="small soft">Left open</p><div class="card list">${app.answers.filter(open).map((a) => html`<div class="answered"><span>${a.label}</span><span>${cap(a.note) || "Waits for you"}</span></div>`)}</div></div>`}</div>`;
  const real = j.app && (j.app.evidence.sent || j.app.evidence.filled) ? j.app : null;
  return html`<div class="stack loose">${one(real, real?.state === "submitted" ? "Proof" : "The last time it was filled", real?.evidence.words)}${one(j.practice, "Practice run", j.practice && `${j.practice.why} Nothing was sent.`)}</div>`;
}
