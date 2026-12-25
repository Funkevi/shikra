// What to look for, how to apply, and what Shikra may use.
import { ago, call, cap, desk, drop, html, look, plural, post, put, running, useAct, useEffect, useLoad, useState, wear } from "./core.js";
import { GitHub } from "./projects.js";
import { Button, Failed, Icon, Note, Switch, Tag } from "./ui.js";

const KEYS = { adzuna_id: ["Adzuna app ID", "https://developer.adzuna.com"], adzuna_key: ["Adzuna app key", "https://developer.adzuna.com"], rapidapi: ["JSearch key from RapidAPI", "https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch"] };

export function Settings({ beat, now }) {
  const { data, error, reload, set } = useLoad("/settings");
  const [, act] = useAct();
  if (error && !data) return html`<${Failed} error=${error} again=${reload} />`;
  if (!data) return null;
  const s = data.settings, save = (section, change, said = "Saved") => act("save", () => put("/settings", { change: { [section]: change } }), said).then((r) => (r ? set(r) : reload()));
  const flip = (list, x) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x]);
  return html`<div class="page narrow"><h1>Settings</h1>
    <section class="stack"><h2>What to look for</h2><div class="card stack">
      <div class="q"><p class="ask">Kinds of work</p><div class="picks">${data.roles.map((r) => html`<label class="pick"><input type="checkbox" checked=${s.search.roles.includes(r)} onChange=${() => save("search", { roles: flip(s.search.roles, r) })} />${r}</label>`)}</div></div>
      <div class="q"><p class="ask">Levels</p><div class="picks">${data.levels.map((r) => html`<label class="pick"><input type="checkbox" checked=${s.search.levels.includes(r)} onChange=${() => save("search", { levels: flip(s.search.levels, r) })} />${r}</label>`)}</div></div>
      <div class="grid2"><${Num} label="Most years of experience asked for" value=${s.search.max_years} save=${(v) => save("search", { max_years: v })} /><${Num} label="Posted in the last days" value=${s.search.days} save=${(v) => save("search", { days: v })} /><${Text} label="Country" value=${s.search.country} save=${(v) => save("search", { country: v })} /><${List} label="Cities, best first" hint="Empty means anywhere in the country" value=${s.search.cities} save=${(v) => save("search", { cities: v })} /><${List} label="Never show these companies" value=${s.search.skip_companies} save=${(v) => save("search", { skip_companies: v })} /><${List} label="Never show titles with" value=${s.search.skip_words} save=${(v) => save("search", { skip_words: v })} /></div>
      <${Switch} on=${s.search.remote} set=${(v) => save("search", { remote: v })} title="Remote jobs too">Only those that are open to your country, as far as the posting says.</${Switch}>
      <label class="field" style="max-width:300px"><span>Search again by itself</span><select class="in" value=${s.search.every_hours} onChange=${(e) => save("search", { every_hours: Number(e.target.value) })}><option value="0">Only when I ask</option><option value="6">Every 6 hours</option><option value="12">Every 12 hours</option><option value="24">Once a day</option></select><span class="soft small">While Shikra is open</span></label></div></section>

    <section class="stack"><h2>Where to look</h2><div class="card stack">
      <${Switch} on=${s.sources.index} set=${(v) => save("sources", { index: v })} title="The open index">About five million postings, renewed daily. The first search downloads 100 to 200 MB, later ones a few MB.</${Switch}>
      <${Switch} on=${s.sources.boards} set=${(v) => save("sources", { boards: v })} title="Company job boards">Greenhouse, Lever, Ashby and SmartRecruiters boards of the companies in the list that comes with Shikra.</${Switch}>
      <${Switch} on=${s.sources.remote_boards} set=${(v) => save("sources", { remote_boards: v })} title="Boards for remote work">RemoteOK, Remotive, We Work Remotely, Himalayas and Jobicy.</${Switch}>
      <${Switch} on=${s.sources.adzuna} set=${(v) => save("sources", { adzuna: v })} title="Adzuna">Free with your own key.</${Switch}>
      <${Switch} on=${s.sources.jsearch} set=${(v) => save("sources", { jsearch: v })} title="JSearch">Google's job results, with your own RapidAPI key.</${Switch}>
      <div class="grid2">${Object.entries(KEYS).map(([k, [label, link]]) => html`<${Key} name=${k} label=${label} link=${link} there=${data.keys[k]} key=${k} done=${reload} />`)}</div></div></section>

    <section class="stack"><h2>How to apply</h2><div class="card stack">
      <div class="grid2"><${Num} label="Most applications a day" value=${s.apply.daily_cap} save=${(v) => save("apply", { daily_cap: v })} /><${Num} label="Most to one company in 90 days" value=${s.apply.per_company} save=${(v) => save("apply", { per_company: v })} /><${Num} label="Prepare only jobs that score at least" value=${s.apply.min_score} save=${(v) => save("apply", { min_score: v })} /></div>
      <${Switch} on=${s.apply.tick_consents} set=${(v) => save("apply", { tick_consents: v })} title="Agree to privacy notices for me">Only the plain “I have read the privacy notice” kind that a form cannot be sent without. Anything else still waits for you.</${Switch}>
      <${Auto} s=${s.apply} save=${(c, w) => save("apply", c, w)} /></div></section>

    <section class="stack"><h2>Your CVs</h2><div class="card stack">
      ${data.cvs.length > 0 ? html`<div class="stack tight">${data.cvs.map((c) => html`<div class="row between"><div class="grow"><p class="strong">${cap(c.name)}</p><p class="soft small cut" title=${c.path}>${c.path}</p></div><${Tag}>${plural(c.projects, "project")}</${Tag}></div>`)}</div>` : html`<p class="soft">None yet. Shikra makes each CV from your own LaTeX file, in your layout.</p>`}
      <${FindCvs} have=${s.cv.sources} save=${(v) => save("cv", { sources: v }, "Your CVs are set")} />
      <div class="grid2"><${Num} label="Projects on a CV" hint="One more when the page has room for it" value=${s.cv.projects} save=${(v) => save("cv", { projects: v })} /></div>
      <${Switch} on=${s.apply.photo_on_cv} set=${(v) => save("apply", { photo_on_cv: v })} title="Keep the photo">If your LaTeX file has one. Some employers abroad would rather not see it.</${Switch}></div></section>

    <section class="stack"><h2>Drafts by Claude</h2><div class="card stack">
      <${Switch} on=${s.ai.on} set=${(v) => save("ai", { on: v })} title="Let Claude draft open questions and letters">Needs your own Claude API account, which is billed for each draft. Claude gets the posting, the questions and what your CV says, without your name, contact details or pay. Every draft waits until you have read it.</${Switch}>
      ${s.ai.on && html`<${Claude} s=${s.ai} models=${data.models} there=${data.keys.anthropic} save=${(c) => save("ai", c)} done=${reload} />`}</div></section>

    <section class="stack"><h2>Light or dark</h2><div class="card"><div class="picks" role="radiogroup" aria-label="Light or dark">${[["auto", "Same as this computer", "screen"], ["light", "Light", "sun"], ["dark", "Dark", "moon"]].map(([key, name, icon]) => html`<label class="pick"><input type="radio" name="look" checked=${look() === key} onChange=${() => wear(key)} /><${Icon} name=${icon} />${name}</label>`)}</div></div></section>
    <${Phone} />
    <section class="stack"><h2>GitHub</h2><div class="card stack"><${GitHub} user=${data.github} busy=${running("github")} done=${reload} /><${Switch} on=${s.github.include_private} set=${(v) => save("github", { include_private: v }, "Saved. Read your projects again to apply it.")} title="Use private projects too">Their code is read on this computer only. Their names may then stand on a CV.</${Switch}></div></section>
    <p class="soft small">Shikra ${document.querySelector('meta[name="shikra-version"]').content}. Everything is kept in ${data.data}, and keys in Windows Credential Manager.</p>
  </div>`;
}

function Auto({ s, save }) {
  return html`<div class="stack tight"><${Switch} on=${s.auto} set=${(v) => save({ auto: v }, v ? "Shikra applies on its own after each search" : "Switched off")} title="Apply on its own after a search">For jobs that score at least ${s.auto_score}, on sites where Shikra may press Submit, and only when every required answer is one of your facts or your own reply. Drafts, new questions and checks for humans still stop and wait for you. Your daily limit holds.</${Switch}>
    ${s.auto && html`<div class="row wrap" style="padding-left:48px"><${Num} label="Score at least" value=${s.auto_score} save=${(v) => save({ auto_score: v })} /></div>`}</div>`;
}

function Claude({ s, models, there, save, done }) {
  const [busy, act] = useAct();
  return html`<div class="stack"><div class="grid2"><${Key} name="anthropic" label="Claude API key" link="https://platform.claude.com/docs/en/get-api-key" there=${there} done=${done} />
    <label class="field"><span>Model</span><select class="in" value=${s.model} onChange=${(e) => save({ model: e.target.value })}>${Object.entries(models).map(([k, name]) => html`<option value=${k}>${name}</option>`)}</select></label></div>
    <div class="row wrap"><${Button} busy=${busy} onClick=${() => act("check", () => post("/ai/check"), (r) => `${r.model} is ready`)}>Try the key</${Button}><span class="soft small">Free. A sign-in with <code>ant auth login</code> works too, without a key.</span></div></div>`;
}

const Text = ({ label, value, save, hint }) => { const [v, set] = useState(value); return html`<label class="field"><span>${label}</span><input class="in" value=${v} onInput=${(e) => set(e.target.value)} onBlur=${() => v.trim() !== value && save(v.trim())} />${hint && html`<span class="soft small">${hint}</span>`}</label>`; };
const Num = ({ label, value, save, hint }) => { const [v, set] = useState(value); return html`<label class="field"><span>${label}</span><input class="in num" style="max-width:120px" type="number" min="0" value=${v} onInput=${(e) => set(e.target.value)} onBlur=${() => v !== "" && Number(v) !== value && save(Math.round(Number(v)))} />${hint && html`<span class="soft small">${hint}</span>`}</label>`; };
const List = ({ label, value, save, hint }) => { const [v, set] = useState(value.join(", ")); return html`<label class="field"><span>${label}</span><input class="in" value=${v} placeholder="Separated by commas" onInput=${(e) => set(e.target.value)} onBlur=${() => v !== value.join(", ") && save(v.split(",").map((x) => x.trim()).filter(Boolean))} />${hint && html`<span class="soft small">${hint}</span>`}</label>`; };

export function Key({ name, label, link, there, done }) {
  const [v, set] = useState("");
  const [busy, act] = useAct();
  const save = (value) => act("key", () => put("/keys", { name, value }), value ? "Key saved on this computer" : "Key removed").then((r) => { if (r) { set(""); done(); } });
  return html`<div class="field"><span class="row between small strong">${label}${there && html`<${Tag} tone="ok">Set</${Tag}>`}</span><div class="row" style="gap:6px"><input class="in" type="password" autocomplete="off" aria-label=${label} placeholder=${there ? "Replace it" : "Paste it here"} value=${v} onInput=${(e) => set(e.target.value)} />${v ? html`<${Button} busy=${busy} onClick=${() => save(v)}>Save</${Button}>` : there && html`<${Button} kind="bare" onClick=${() => save("")}>Remove</${Button}>`}</div><a class="small" href=${link} target="_blank" rel="noreferrer">Where to get it</a></div>`;
}

function FindCvs({ have, save }) {
  const [folder, set] = useState("");
  const [found, show] = useState(null);
  const [busy, act] = useAct();
  const look = (where) => act("find", () => post("/cvs/find", { folder: where })).then((r) => r && show(r.found));
  return html`<div class="stack tight"><label class="field"><span>Folder with your LaTeX CVs, or one .tex file</span><div class="row"><input class="in" value=${folder} placeholder="D:\\resume" onInput=${(e) => set(e.target.value)} />${desk() && html`<${Button} onClick=${() => desk().folder().then((f) => { if (f) { set(f); look(f); } })}>Choose</${Button}>`}<${Button} busy=${busy} disabled=${!folder.trim()} onClick=${() => look(folder)}>Look</${Button}></div></label>
    ${found && html`<div class="stack tight">${found.map((p) => html`<p class="small">${p}</p>`)}<div><${Button} kind="main-act" small onClick=${() => { save(found); show(null); set(""); }}>Use ${found.length === 1 ? "this one" : `these ${found.length}`}</${Button}></div></div>`}</div>`;
}

function Phone() {
  const { data, set, reload } = useLoad("/phone");
  const [code, show] = useState(null);
  const [left, tick] = useState(0);
  const [busy, act] = useAct();
  useEffect(() => { if (!code) return; const t = setInterval(() => { tick((n) => { if (n <= 1) show(null); return n - 1; }); reload(); }, 1000); return () => clearInterval(t); }, [code]);
  const paired = data?.devices.length;
  useEffect(() => { if (code && paired > code.had) show(null); }, [paired]);
  if (!data) return null;
  return html`<section class="stack"><h2>Your phone</h2><div class="card stack">
    <${Switch} on=${data.on} set=${(v) => act("on", () => post("/phone", { on: v })).then((r) => { if (r) set(r); show(null); })} title="Let my phone in">The Shikra app on your phone shows jobs, takes your answers and approves applications. This computer does the work, so it must be on and on the same network. The link is encrypted and only opens for phones you pair. Windows may ask once whether to allow it.</${Switch}>
    ${data.problem && html`<${Note} tone="no">${data.problem}</${Note}>`}
    ${data.on && html`<div class="stack">${data.devices.map((d) => html`<div class="row between"><span class="row"><${Icon} name="phone" /><span>${d.name} <span class="soft small">Paired ${ago(d.at)}</span></span></span><${Button} small kind="bare" onClick=${() => act("off", () => drop(`/phone/${d.id}`), "Unpaired").then((r) => r && set(r))}>Unpair</${Button}></div>`)}
      ${code ? html`<div class="row wrap top" style="gap:22px"><div class="qr" dangerouslySetInnerHTML=${{ __html: code.picture }}></div><div class="stack" style="max-width:300px"><p>Open Shikra on your phone and scan this. Or type it in:</p><div><p class="soft small">Address</p><p class="code" style="font-size:18px">${code.address}:${code.port}</p></div><div><p class="soft small">Code</p><p class="code">${code.code}</p></div><p class="soft small num">Good for ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")} more</p></div></div>`
        : html`<div><${Button} icon="phone" busy=${busy === "code"} onClick=${() => act("code", () => post("/phone/code")).then((r) => { if (r) { show({ ...r, had: data.devices.length }); tick(r.seconds); } })}>Pair a phone</${Button}></div>`}</div>`}</div></section>`;
}
