// Your GitHub: what each project proves, and the words that may stand on a CV.
import { ago, cap, drop, get, html, plural, post, put, running, toast, useAct, useLoad, useState } from "./core.js";
import { Button, Empty, Failed, Icon, Note, Tag } from "./ui.js";

export function Projects({ beat, now }) {
  const { data, error, reload } = useLoad("/projects", beat);
  const [busy, act] = useAct();
  const [q, setQ] = useState("");
  if (error && !data) return html`<${Failed} error=${error} again=${reload} />`;
  if (!data) return null;
  const reading = running("github"), sync = (again) => act("sync", () => post("/projects/sync", { again }), "Reading your GitHub");
  const fits = (p) => !q || `${p.name} ${p.title} ${p.description} ${p.skills.map((s) => s.name).join(" ")}`.toLowerCase().includes(q.toLowerCase());
  const drafts = data.items.filter((p) => p.draft?.state === "draft" && !p.hidden), rest = data.items.filter((p) => !drafts.includes(p) && !p.hidden), hidden = data.items.filter((p) => p.hidden);
  if (!data.items.length) return html`<div class="page narrow"><h1>Projects</h1><${Connect} busy=${reading || busy === "sync"} sync=${sync} /></div>`;
  return html`<div class="page narrow"><header class="row between wrap"><div class="stack tight"><h1>Projects</h1><p class="soft">${plural(data.items.length, "project")} of ${data.user} on GitHub, read ${ago(data.synced_at)}. For each job, Shikra picks the ones whose code proves what it asks for.</p></div>
      <${Button} icon="again" busy=${reading || busy === "sync"} onClick=${() => sync(false)}>${reading ? `Reading ${now?.tasks.github?.done || 0} of ${now?.tasks.github?.of || "…"}` : "Read again"}</${Button}></header>
    <div class="card"><${GitHub} user=${data.user} busy=${reading} done=${reload} /></div>
    ${drafts.length > 0 && html`<section class="stack"><div><h2>Descriptions to check</h2><p class="soft small">Written from each README. Once you approve one, that project can stand on a CV.</p></div><div class="card list">${drafts.map((p) => html`<${One} p=${p} reload=${reload} open key=${p.name} />`)}</div></section>`}
    <section class="stack"><div class="row between wrap"><h2>All projects</h2><div class="search" style="width:240px"><${Icon} name="search" /><input class="in" type="search" placeholder="Name or skill" aria-label="Find a project" value=${q} onInput=${(e) => setQ(e.target.value)} /></div></div>
      <div class="card list">${rest.filter(fits).map((p) => html`<${One} p=${p} reload=${reload} key=${p.name} />`)}</div></section>
    ${hidden.length > 0 && html`<details><summary>${plural(hidden.length, "project")} you hid</summary><div class="card list" style="margin-top:10px">${hidden.map((p) => html`<${One} p=${p} reload=${reload} key=${p.name} />`)}</div></details>`}
    ${data.skipped.length > 0 && html`<details><summary>${plural(data.skipped.length, "repository", "repositories")} left out</summary><table style="margin-top:10px"><tbody>${data.skipped.map((s) => html`<tr><td>${s.name}</td><td class="soft">${cap(s.why)}</td></tr>`)}</tbody></table></details>`}
  </div>`;
}

function Connect({ busy, sync }) {
  const { data: link } = useLoad("/github");
  if (!link) return html`<p class="soft">Looking for your GitHub sign-in.</p>`;
  return html`<div class="card stack"><div class="stack tight"><h2>Connect your GitHub</h2><p class="soft">Shikra only reads: names, READMEs and enough of the code to see what each project uses.${link.signed_in ? ` The GitHub CLI on this computer is signed in as ${link.signed_in}.` : ""}</p></div>
    <${GitHub} user=${link.user} busy=${busy} />
    ${link.user && html`<div><${Button} kind="main-act" busy=${busy} onClick=${() => sync(false)}>Read my projects</${Button}></div>`}</div>`;
}

/** Whose projects to use: an ID or a link. Saving it reads them at once. */
export function GitHub({ user = "", busy, done }) {
  const [said, set] = useState(null);
  const [saving, act] = useAct();
  const text = said ?? user, same = !text.trim() || text.trim().toLowerCase() === user.toLowerCase();
  const save = (e) => { e.preventDefault(); if (!same) act("account", () => put("/github", { account: text }), (r) => `Reading ${plural(r.public, "public repository", "public repositories")} of ${r.user}`).then((r) => { if (r) { set(r.user); done?.(); } }); };
  return html`<form onSubmit=${save}><label class="field"><span>GitHub ID or link</span><div class="row"><input class="in" value=${text} placeholder="github.com/your-id" autocomplete="off" spellcheck=${false} onInput=${(e) => set(e.target.value)} /><${Button} type="submit" busy=${busy || saving} disabled=${same}>Use it</${Button}></div><span class="soft small">Its public projects are read, and forms that ask for your GitHub get this link.</span></label></form>`;
}

const LEVEL = { 3: ["ok", "In the code"], 2: ["", "Declared in the project"], 1: ["", "Named in the README"] };

function One({ p, reload, open: start = false }) {
  const [open, set] = useState(start);
  const [title, setTitle] = useState(p.draft?.title || p.title);
  const [text, setText] = useState((p.draft?.bullets || []).join("\n"));
  const [busy, act] = useAct();
  const strong = p.skills.filter((s) => s.level === 3);
  const save = (approve) => act(approve ? "approve" : "save", () => put(`/projects/${encodeURIComponent(p.name)}/words`, { title, bullets: text.split("\n"), approve }), approve ? "Approved. It can stand on a CV now." : "Kept as a draft").then(reload);
  return html`<div class="project"><div class="row between top"><div class="grow"><p class="row wrap" style="gap:7px"><a class="strong" style="color:inherit" href=${p.url} target="_blank" rel="noreferrer">${p.title}</a>${p.private && html`<${Tag}>Private</${Tag}>`}${p.versions.length > 0 && html`<${Tag} tone="ok">On your CV</${Tag}>`}${p.draft?.state === "approved" && html`<${Tag} tone="ok">Approved</${Tag}>`}${p.draft?.state === "draft" && html`<${Tag} tone="eye">Draft</${Tag}>`}</p><p class="soft small">${p.description || "No description on GitHub"}</p></div>
      <${Button} small kind="bare" aria-expanded=${open} onClick=${() => set(!open)}>${open ? "Less" : "More"}</${Button}></div>
    ${!open && strong.length > 0 && html`<p class="small soft cut">${strong.slice(0, 9).map((s) => s.name).join(", ")}</p>`}
    ${open && html`<div class="stack">
      <div class="skills">${p.skills.slice(0, 26).map((s) => html`<span class=${`skill ${s.level === 3 ? "" : "none"}`} title=${`${LEVEL[s.level][1]}: ${s.where.join(", ")}`}>${s.name}</span>`)}</div>
      <p class="small soft">The filled ones are in its code. The others are only declared or named, and count less.</p>
      ${p.versions.map((v) => html`<div><p class="small soft">On your ${v.from} CV</p><p class="strong">${v.title}</p><ul style="margin:4px 0 0;padding-left:18px">${v.bullets.map((b) => html`<li>${b}</li>`)}</ul></div>`)}
      ${(p.draft || !p.versions.length) && html`<div class="stack tight"><label class="field"><span>Title on a CV</span><input class="in" value=${title} onInput=${(e) => setTitle(e.target.value)} /></label>
        <label class="field"><span>Lines on a CV <span class="soft small" style="font-weight:400">One below the other, **bold** between stars</span></span><textarea class="in" rows="5" value=${text} placeholder="What you built, with what, and what came of it" onInput=${(e) => setText(e.target.value)}></textarea></label>
        ${p.draft?.problems.length > 0 && html`<${Note} tone="eye">Not found in the README or the code: ${p.draft.problems.join(", ")}. Keep it only if it is true.</${Note}>`}
        <div class="row wrap"><${Button} kind="main-act" small icon="check" busy=${busy === "approve"} disabled=${!text.trim()} onClick=${() => save(true)}>Approve</${Button}><${Button} small busy=${busy === "save"} disabled=${!text.trim()} onClick=${() => save(false)}>Keep as a draft</${Button}>${p.draft && html`<${Button} small kind="bare" onClick=${() => act("drop", () => drop(`/projects/${encodeURIComponent(p.name)}/words`), "Removed").then(reload)}>Remove</${Button}>`}</div></div>`}
      <div class="row between"><p class="small soft">Stands out for ${p.quality_why.join(", ") || "nothing yet"}.</p><${Button} small kind="bare" onClick=${() => act("hide", () => put(`/projects/${encodeURIComponent(p.name)}`, { hidden: !p.hidden }), p.hidden ? "Used again" : "Hidden. It will not be chosen.").then(reload)}>${p.hidden ? "Use it again" : "Never use it"}</${Button}></div>
    </div>`}</div>`;
}
