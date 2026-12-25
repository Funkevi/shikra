// Your facts, once. Forms are answered from these and nothing is guessed.
import { ago, cap, html, plural, post, put, useAct, useLoad, useState } from "./core.js";
import { Button, Failed, Note, Tag } from "./ui.js";

export function You({ beat }) {
  const { data, error, reload, set } = useLoad("/profile");
  const { data: kept, reload: again } = useLoad("/answers", beat);
  const [, act] = useAct();
  if (error && !data) return html`<${Failed} error=${error} again=${reload} />`;
  if (!data) return null;
  const save = (change, said = "Saved") => act("save", () => put("/profile", { change }), said).then((r) => r && set(r));
  const s = data.skills;
  return html`<div class="page narrow"><header class="stack tight"><h1>You</h1><p class="soft">${data.headline ? `${data.headline}. ` : ""}Forms are answered from these facts. What is empty here is never guessed: the form waits for you.</p></header>
    ${data.missing.length > 0 && html`<${Note} tone="eye"><p class="strong">${plural(data.missing.length, "fact")} that forms often need ${data.missing.length === 1 ? "is" : "are"} empty</p><p class="small">${data.missing.join(", ")}</p></${Note}>`}
    ${data.groups.map((g) => html`<section class="stack" key=${g.name}><h2>${g.name}</h2><div class="card grid2">${g.fields.map((f) => html`<${Fact} f=${f} save=${save} key=${f.key} />`)}</div></section>`)}
    <section class="stack"><div><h2>Skills your code shows</h2><p class="soft small">Your CVs do not name these. Add the ones you would defend in an interview: they count in scores and may stand on a CV.</p></div>
      ${s.maybe.length > 0 ? html`<div class="card list">${s.maybe.slice(0, 14).map((m) => html`<div class="row between" key=${m.name}><span><span class="strong">${m.name}</span> <span class="soft small">In ${m.projects.join(", ")}</span></span><span class="row" style="gap:4px"><${Button} small onClick=${() => save({ extra_skills: [...s.extra, m.name] }, `${m.name} added`)}>Add</${Button}><${Button} small kind="bare" onClick=${() => save({ not_my_skills: [...s.never, m.name] }, "Left out")}>Not mine</${Button}></span></div>`)}</div>` : html`<p class="soft">None left to look at.</p>`}
      ${(s.extra.length > 0 || s.never.length > 0) && html`<div class="stack tight">${s.extra.length > 0 && html`<div class="skills">${s.extra.map((n) => html`<button type="button" class="skill" style="border:0;cursor:pointer" title="Take it out" onClick=${() => save({ extra_skills: s.extra.filter((x) => x !== n) }, `${n} taken out`)}>${n} ×</button>`)}</div>`}${s.never.length > 0 && html`<p class="small soft">Never claimed: ${s.never.map((n, i) => html`${i ? ", " : ""}<a href="#" onClick=${(e) => { e.preventDefault(); save({ not_my_skills: s.never.filter((x) => x !== n) }, `${n} can be shown again`); }}>${n}</a>`)}</p>`}</div>`}</section>
    <section class="stack"><div><h2>Answers Shikra remembers</h2><p class="soft small">From your own replies. Each is used wherever the same question comes up.</p></div>
      ${kept?.length ? html`<div class="card list">${kept.map((a) => html`<${Kept} a=${a} key=${a.key + a.company} done=${again} />`)}</div>` : html`<p class="soft">None yet.</p>`}</section>
  </div>`;
}

function Fact({ f, save }) {
  const [value, set] = useState(f.value);
  const keep = (v) => v !== f.value && save({ [f.key]: v });
  const empty = !f.value && !f.optional;
  return html`<label class="field"><span class="row between">${f.label}${empty ? html`<${Tag} tone="eye">Empty</${Tag}>` : f.optional && !f.value ? html`<span class="faint small" style="font-weight:400">Optional</span>` : ""}</span>
    ${f.kind === "choice" ? html`<select class="in" value=${value} onChange=${(e) => { set(e.target.value); keep(e.target.value); }}><option value="">${f.optional ? "Rather not say" : "Choose"}</option>${f.options.map((o) => html`<option>${o}</option>`)}</select>` : html`<input class="in" type=${{ month: "month", date: "date", url: "url" }[f.kind] || "text"} value=${value} onInput=${(e) => set(e.target.value)} onBlur=${() => keep(value)} onKeyDown=${(e) => e.key === "Enter" && e.target.blur()} />`}
    ${(f.why || f.from_cv) && html`<span class="soft small">${f.why || "From your CV"}</span>`}</label>`;
}

function Kept({ a, done }) {
  const [text, set] = useState(a.answer);
  const [, act] = useAct();
  return html`<div class="q"><div class="row between top"><p class="ask">${a.question}</p><${Button} small kind="bare" onClick=${() => act("forget", () => post("/answers/forget", { key: a.key, company: a.company }), "Forgotten").then(done)}>Forget</${Button}></div>
    <textarea class="in" rows=${Math.min(8, Math.ceil(text.length / 90) || 1)} style="min-height:38px" value=${text} onInput=${(e) => set(e.target.value)} onBlur=${() => text !== a.answer && act("save", () => put("/answers", { key: a.key, company: a.company, answer: text }), "Saved").then(done)}></textarea>
    <p class="from">${cap((a.company ? `For ${a.company} only, ` : "") + ago(a.updated_at))}</p></div>`;
}
