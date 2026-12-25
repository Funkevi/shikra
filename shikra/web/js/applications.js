// Every application, by what it waits for.
import { ago, drop, html, plural, post, to, useAct, useLoad, useState, when } from "./core.js";
import { Button, Dialog, Empty, Failed, Icon, Note, Tag } from "./ui.js";

export function Applications({ beat, now }) {
  const { data, error, reload } = useLoad("/applications", beat);
  const [ticked, tick] = useState(null);
  const [asking, ask] = useState(false);
  const [busy, act] = useAct();
  if (error && !data) return html`<${Failed} error=${error} again=${reload} />`;
  if (!data) return null;
  const live = data.filter((a) => a.state !== "submitted" && (!a.closed || a.state === "unconfirmed")).sort((a, b) => b.score - a.score);
  const open = live.filter((a) => a.state === "filled" && a.open), shut = live.filter((a) => a.state === "filled" && !a.open), ready = live.filter((a) => a.ready && a.way === "send" && ["prepared", "stopped"].includes(a.state)), wait = live.filter((a) => a.state === "prepared" && !ready.includes(a) && a.waits), fill = live.filter((a) => a.state === "prepared" && !ready.includes(a) && !a.waits), unsure = live.filter((a) => a.state === "unconfirmed"), stopped = live.filter((a) => a.state === "stopped" && !ready.includes(a));
  const sent = data.filter((a) => a.state === "submitted"), closed = data.filter((a) => a.closed && a.state !== "submitted" && !unsure.includes(a));
  const chosen = ready.filter((a) => (ticked === null ? true : ticked.includes(a.id)));
  const flip = (id) => tick(chosen.some((a) => a.id === id) ? chosen.filter((a) => a.id !== id).map((a) => a.id) : [...chosen.map((a) => a.id), id]);
  const row = (a, box) => html`<div class="row" key=${a.id}>${box && html`<input type="checkbox" aria-label=${`Send ${a.title}`} checked=${chosen.includes(a)} onChange=${() => flip(a.id)} style="width:17px;height:17px" />`}
    <a class="grow" href=${to("jobs", a.job_id)} style="color:inherit;text-decoration:none"><p class="strong cut">${a.title}</p><p class="soft small cut">${a.company || "Company not named"}, ${a.location}${a.state === "submitted" ? `, sent ${when(a.submitted_at)}` : ""}</p>${a.why && a.state !== "prepared" && a.state !== "submitted" && html`<p class="small" style="margin-top:3px">${a.why}</p>`}</a>
    ${a.waits > 0 && a.state !== "submitted" && html`<${Tag} tone="eye">${plural(a.waits, "question")}</${Tag}>`}
    ${a.state === "submitted" ? html`<select class="in" style="width:auto;min-height:30px;padding:2px 24px 2px 8px" aria-label="Where it stands" value=${a.status} onChange=${(e) => act("status", () => post(`/jobs/${a.job_id}/status`, { status: e.target.value }), "Noted").then(reload)}><option value="applied">Waiting to hear</option><option value="interview">Interview</option><option value="offer">Offer</option><option value="rejected">Turned down</option></select>` : html`<span class="score">${a.score}</span><${Button} small kind="bare" icon="hide" aria-label="Remove this application" onClick=${() => act("drop", () => drop(`/applications/${a.id}`), "Removed").then(reload)} />`}</div>`;
  const part = (title, note, rows, extra) => rows.length > 0 && html`<section class="stack"><div class="row between wrap"><div><h2>${title}</h2>${note && html`<p class="soft small">${note}</p>`}</div>${extra}</div><div class="card list">${rows.map((a) => row(a, rows === ready))}</div></section>`;
  if (!data.length) return html`<div class="page"><h1>Applications</h1><${Empty} title="Nothing prepared yet"><p>Open a job and choose “Prepare application”, or let Shikra prepare the best five. Nothing is sent by that.</p><${Button} kind="main-act" busy=${busy === "best"} onClick=${() => act("best", () => post("/prepare", { best: 5 }), (r) => `Preparing ${plural(r.ids.length, "application")}`)}>Prepare the best 5</${Button}></${Empty}></div>`;
  return html`<div class="page"><header class="stack tight"><h1>Applications</h1><p class="soft num">${now ? `${now.today.sent} of at most ${now.today.cap} sent today.` : ""}</p></header>
    ${now?.engine.problem && html`<${Note} tone="no">${now.engine.problem}</${Note}>`}
    ${part("Ready to send", "Every required question is answered from your facts or by you.", ready, html`<${Button} kind="main-act" icon="sent" disabled=${!chosen.length} onClick=${() => ask(true)}>Send ${plural(chosen.length, "application")}</${Button}>`)}
    ${part("Open in the Shikra window", "Read them over and press Submit there. Shikra notices when the site confirms.", open)}
    ${part(shut.length === 1 ? "Did you send this one?" : "Did you send these?", shut.length === 1 ? "Its window was closed before the site confirmed. Open it here and say so, or fill it again." : "Their windows were closed before the site confirmed. Open one here and say whether you sent it, or fill it again.", shut)}
    ${part("May have gone through", "The site never said so. Check your email, then open it here and say whether it was sent.", unsure)}
    ${part("Waiting for your answers", "", wait, html`<a class="btn" href=${to("questions")}>Answer them all</a>`)}
    ${part("Ready to fill", "Shikra fills these and you press Submit.", fill)}
    ${part("Stopped", "", stopped)}
    ${part("Sent", "", sent)}
    ${closed.length > 0 && html`<details><summary>${plural(closed.length, "posting")} closed before you applied</summary><div class="card list" style="margin-top:10px">${closed.map((a) => row(a))}</div></details>`}
    ${asking && html`<${Dialog} title=${`Send ${plural(chosen.length, "application")}?`} close=${() => ask(false)}><div class="stack tight" style="max-height:40vh;overflow:auto">${chosen.map((a) => html`<p>${a.title}<br /><span class="soft small">${a.company}, ${a.location}</span></p>`)}</div>
      <p class="soft">Shikra fills each form, presses Submit, and keeps the site's confirmation with a picture. A form that asks something new, or shows a check for humans, stops and waits for you.</p>
      <div class="row"><${Button} kind="main-act" icon="sent" busy=${busy === "send"} onClick=${() => act("send", () => post("/send", { ids: chosen.map((a) => a.id) }), (r) => `${plural(r.asked.length, "application")} on the way${r.refused.length ? `. ${r.refused[0].why}` : ""}`).then(() => ask(false))}>Send ${chosen.length === 1 ? "it" : "them"}</${Button}><${Button} onClick=${() => ask(false)}>Not yet</${Button}></div></${Dialog}>`}
  </div>`;
}
