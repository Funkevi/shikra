// What your forms still ask. One answer serves every form that asks the same.
import { cap, html, plural, post, to, useAct, useLoad, useState } from "./core.js";
import { AnswerBox, Button, Empty, Failed, Note } from "./ui.js";

const PARTS = [["needs", "These need you", "A fact Shikra does not know, or your own words."], ["draft", "Drafts to check", "Shikra is not sure of these. Correct them or say they are right."], ["consent", "To agree to", "Read the company's text on its form first. Shikra never agrees for you."]];

export function Questions({ beat }) {
  const { data, error, reload } = useLoad("/questions", beat);
  if (error && !data) return html`<${Failed} error=${error} again=${reload} />`;
  if (!data) return null;
  return html`<div class="page narrow"><header class="stack tight"><h1>Questions</h1><p class="soft">${data.length ? "Answer once, and every form that asks the same gets it, now and later." : ""}</p></header>
    ${!data.length && html`<${Empty} title="Nothing waits for you"><p>When a form asks something that Shikra cannot answer from your facts, the question comes here.</p><a class="btn" href=${to("jobs")}>Find a job to apply to</a></${Empty}>`}
    ${PARTS.map(([state, title, note]) => { const rows = data.filter((q) => q.state === state); return rows.length > 0 && html`<section class="stack" key=${state}><div><h2>${title}</h2><p class="soft small">${note}</p></div><div class="card list">${rows.map((q) => html`<${One} q=${q} key=${q.key} done=${reload} />`)}</div></section>`; })}
  </div>`;
}

function One({ q, done }) {
  const [value, set] = useState(q.value);
  const [busy, act] = useAct();
  const empty = value === "" || value == null || (Array.isArray(value) && !value.length);
  const send = (v = value) => act("send", () => post("/questions", { key: q.key, value: v }), "Saved").then(done);
  const asked = [...new Set(q.asked.map((a) => a.company || a.title))];
  return html`<div class="q"><p class="ask">${q.label}</p>
    <p class="from">Asked by ${q.asked.slice(0, 3).map((a, i) => html`${i ? ", " : ""}<a href=${to("jobs", a.job)}>${a.company || a.title}</a>`)}${asked.length > 3 ? ` and ${plural(asked.length - 3, "other")}` : ""}${q.source ? html`. ${cap(q.source)}` : ""}</p>
    <${AnswerBox} q=${{ ...q, value }} id=${q.key} set=${set} />
    <div class="row"><${Button} small kind=${empty ? "" : "main-act"} busy=${busy} disabled=${empty} onClick=${() => send()}>${q.state === "draft" && JSON.stringify(value) === JSON.stringify(q.value) ? "This is right" : "Save"}</${Button}>${q.own && q.state !== "consent" && html`<span class="soft small">Used for this company only</span>`}</div></div>`;
}
