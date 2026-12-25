// The pieces that pages are made of.
import { html, useEffect, useRef, useState } from "./core.js";

const PATHS = {
  today: "M4 11l8-7 8 7M6 10v9h12v-9M10 19v-5h4v5", jobs: "M4 8h16v11H4zM9 8V5h6v3M4 13h16", sent: "M4 12l16-8-6 16-3-7-7-1z", ask: "M5 5h14v10h-8l-4 4v-4H5zM9.500 9h5M9.500 11.800h3", code: "M9 7l-5 5 5 5M15 7l5 5-5 5", you: "M12 12a4 4 0 100-8 4 4 0 000 8zM4.500 20c1-3.600 4-5.500 7.500-5.500s6.500 1.900 7.500 5.500",
  gear: "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l1.700-1-1.500-3-2 .4-1.500-1.300L15 5h-3.500L10 7.100 8.500 8.400l-2-.4L5 11l1.700 1L5 13l1.500 3 2-.4 1.500 1.300.8 2.100H14.500l.8-2.100 1.500-1.300 2 .4 1.500-3z", search: "M11 18a7 7 0 100-14 7 7 0 000 14zM16 16l4 4", link: "M10 14l4-4M8.500 11.500l-2 2a3.200 3.200 0 004.500 4.500l2-2M15.500 12.500l2-2A3.200 3.200 0 0013 6l-2 2", eye: "M3 12c2.500-4.300 5.500-6 9-6s6.500 1.700 9 6c-2.500 4.300-5.500 6-9 6s-6.500-1.700-9-6zM12 14.500a2.500 2.500 0 100-5 2.500 2.500 0 000 5z",
  sun: "M12 16.200a4.200 4.200 0 100-8.400 4.200 4.200 0 000 8.400zM12 2.800v2M12 19.200v2M2.800 12h2M19.200 12h2M5.500 5.500l1.400 1.400M17.100 17.100l1.400 1.400M18.500 5.500l-1.400 1.400M6.900 17.100l-1.400 1.400", moon: "M19.800 14.300A8.200 8.200 0 019.700 4.200a8.200 8.200 0 1010.100 10.100z", screen: "M4 5h16v11H4zM9 20h6M12 16v4",
  check: "M5 12.500l4.500 4.500L19 7.500", warn: "M12 4l9 16H3zM12 10v4.500M12 17.200v.1", stop: "M12 21a9 9 0 100-18 9 9 0 000 18zM8 12h8", info: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v5M12 8v.1", back: "M14 6l-6 6 6 6", open: "M13 5h6v6M19 5l-9 9M17 14v5H5V7h5", heart: "M6 4h12v16l-6-4-6 4z", hide: "M6 6l12 12M18 6L6 18", more: "M12 5v14M5 12h14", copy: "M9 9h10v11H9zM15 9V4H5v11h4", phone: "M8 3h8v18H8zM11 18h2", play: "M8 5l11 7-11 7z", again: "M19 12a7 7 0 11-2-5M19 4v4h-4", window: "M4 5h16v14H4zM4 9h16", pin: "M9 4h6l-1 6 3 3H7l3-3zM12 13v7",
};
export const Icon = ({ name }) => html`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d=${PATHS[name]} /></svg>`;

export const Button = ({ kind = "", icon, busy, small, disabled, children, class: more = "", ...rest }) => html`<button type="button" class=${`btn ${kind} ${small ? "small" : ""} ${busy ? "spin" : ""} ${more}`} disabled=${!!busy || disabled} ...${rest}>${icon && !busy && html`<${Icon} name=${icon} />`}${children}</button>`;
export const Bars = ({ n, verdict = "", wide }) => html`<span class=${`bars ${verdict} ${wide ? "wide" : ""}`} style=${`--n:${n}`} aria-hidden="true"></span>`;
export const Tag = ({ tone = "", children, title }) => html`<span class=${`tag ${tone}`} title=${title}>${children}</span>`;
export const Note = ({ tone = "", icon = { ok: "check", eye: "warn", no: "stop", blue: "window" }[tone] || "info", children }) => html`<div class=${`note ${tone}`}><${Icon} name=${icon} /><div>${children}</div></div>`;
export const Empty = ({ title, children }) => html`<div class="empty"><h2>${title}</h2>${children}</div>`;
export const Tabs = ({ items, at, set }) => html`<div class="tabs" role="tablist">${items.filter(Boolean).map(([key, label, count]) => html`<button role="tab" type="button" aria-selected=${at === key} onClick=${() => set(key)}>${label}${count ? html`<span class="count num">${count}</span>` : ""}</button>`)}</div>`;
export const Switch = ({ on, set, title, children }) => html`<label class="switch"><input type="checkbox" role="switch" checked=${on} onChange=${(e) => set(e.target.checked)} /><span class="stack tight" style="gap:1px"><span class="strong">${title}</span>${children && html`<span class="soft small">${children}</span>`}</span></label>`;
export const Failed = ({ error, again }) => html`<div class="page"><${Note} tone="no"><p>${error}</p><p style="margin-top:8px"><${Button} small onClick=${again}>Try again</${Button}></p></${Note}></div>`;

export function Dialog({ title, close, children }) {
  const box = useRef(null);
  useEffect(() => { box.current.showModal(); }, []);
  return html`<dialog ref=${box} onClose=${close} onClick=${(e) => e.target === box.current && close()} aria-label=${title}><div class="stack"><div class="row between"><h2>${title}</h2><${Button} kind="bare" small icon="hide" aria-label="Close" onClick=${close} /></div>${children}</div></dialog>`;
}

// One box for one question, by what kind of answer it takes. `set` is called when the answer is complete.
export function AnswerBox({ q, set, id }) {
  const [value, keep] = useState(q.value);
  useEffect(() => keep(q.value), [JSON.stringify(q.value)]);
  const save = (v) => { keep(v); if (JSON.stringify(v) !== JSON.stringify(q.value)) set(v); };
  const options = q.options?.length ? q.options : q.kind === "yesno" ? ["Yes", "No"] : [];
  if (q.kind === "file") return html`<p class="soft">${q.value === "cv" ? "The CV made for this job." : q.value === "letter" ? "Your letter for this job, as a PDF." : "Add this file yourself in the window when the form is filled."}</p>`;
  if (q.kind === "tick") return html`<label class="pick"><input type="checkbox" checked=${value === true || value === "Yes"} onChange=${(e) => save(e.target.checked ? "Yes" : "")} />I agree</label>`;
  if (q.kind === "many" && options.length) {
    const have = Array.isArray(value) ? value : value ? [value] : [];
    return html`<div class="picks">${options.map((o) => html`<label class="pick"><input type="checkbox" checked=${have.includes(o)} onChange=${(e) => save(e.target.checked ? [...have, o] : have.filter((x) => x !== o))} />${o}</label>`)}</div>`;
  }
  if (options.length && options.length <= 7) return html`<div class="picks" role="radiogroup">${options.map((o) => html`<label class="pick"><input type="radio" name=${id} checked=${value === o} onChange=${() => save(o)} />${o}</label>`)}</div>`;
  if (options.length) return html`<select class="in" value=${value || ""} onChange=${(e) => save(e.target.value)}><option value="">Choose one</option>${options.map((o) => html`<option value=${o}>${o}</option>`)}</select>`;
  if (q.kind === "long") return html`<textarea class="in" rows=${Math.min(12, Math.max(3, String(value || "").length / 80 + 1))} value=${value || ""} onInput=${(e) => keep(e.target.value)} onBlur=${() => save(value)}></textarea>`;
  return html`<input class="in" type=${{ email: "email", phone: "tel", url: "url", date: "date" }[q.kind] || "text"} inputmode=${q.kind === "number" ? "decimal" : undefined} value=${value || ""} onInput=${(e) => keep(e.target.value)} onBlur=${() => save(value)} onKeyDown=${(e) => e.key === "Enter" && save(value)} />`;
}
