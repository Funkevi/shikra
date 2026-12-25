// What needs you now, and how it is going.
import { ago, cap, go, html, plural, post, running, to, useAct, useLoad, useState } from "./core.js";
import { Bars, Button, Icon, Note } from "./ui.js";

// A shikra over orange hills: under the sun in light colours, under moon and stars in dark ones. The phone app draws the same, lib/sky.dart.
const Scene = () => html`<svg class="scene" viewBox="0 0 560 160" aria-hidden="true">
  <g class="stars">${[[96, 30, 2.6], [168, 74, 1.7], [226, 22, 1.9], [118, 112, 2.2], [404, 24, 3], [546, 74, 2.4], [540, 28, 1.8], [40, 92, 1.8]].map(([x, y, r]) => html`<path d=${`M${x} ${y - 2 * r}L${x + r / 2} ${y - r / 2}L${x + 2 * r} ${y}L${x + r / 2} ${y + r / 2}L${x} ${y + 2 * r}L${x - r / 2} ${y + r / 2}L${x - 2 * r} ${y}L${x - r / 2} ${y - r / 2}Z`} />`)}</g>
  <circle class="glow" cx="468" cy="58" r="48" /><circle class="sun" cx="468" cy="58" r="33" /><path class="moon" d="M465.600 25.100A33 33 0 1 0 498.700 70.200A28 28 0 0 1 465.600 25.100Z" />
  ${[["cloud far", 500, 100, .8], ["cloud far", 190, 112, .7], ["cloud", 366, 84, 1]].map(([kind, x, y, k]) => html`<g class=${kind} transform=${`translate(${x} ${y}) scale(${k})`}><circle cx="17" cy="31" r="17" /><circle cx="42" cy="20" r="27" /><circle cx="70" cy="28" r="20" /><circle cx="90" cy="34" r="14" /><rect y="31" width="104" height="60" /></g>`)}
  <path class="hill rear" d="M0 160C80 157 130 124 214 121C298 118 352 146 430 128C508 110 530 106 560 105L560 160Z" /><path class="hill" d="M96 160C190 155 246 134 322 134C398 134 436 153 500 145C526 141 546 135 560 131L560 160Z" />
  <g transform="translate(312 66) rotate(-14)"><g class="hawk"><path class="wings" d="M-5 -8C-13 -13 -28 -18 -45 -16C-57 -14.500 -66 -8 -72 0C-64 -4 -58 -4 -53 -2C-57 1 -59 4 -60 8C-53 3 -47 2 -42 4C-44 7 -45 10 -45 14C-36 7 -22 8 -9 14C-8 22 -8 30 -11 42L0 37L11 42C8 30 8 22 9 14C22 8 36 7 45 14C45 10 44 7 42 4C47 2 53 3 60 8C59 4 57 1 53 -2C58 -4 64 -4 72 0C66 -8 57 -14.500 45 -16C28 -18 13 -13 5 -8Z" /><path class="tail" d="M-7 23.500H7M-8 30H8" /><path class="beak" d="M-3.200 -17L0 -24.500L3.200 -17Z" /><ellipse class="head" cx="0" cy="-10.500" rx="7" ry="8.500" /></g></g>
</svg>`;

export function Today({ now, beat }) {
  const { data: setup } = useLoad("/setup", beat);
  const { data: stats } = useLoad("/stats", beat);
  const { data: best } = useLoad("/jobs?show=fit&size=6", beat);
  const [busy, act] = useAct();
  if (!now) return null;
  const a = now.applications, open = (setup || []).filter((s) => !s.done);
  const needs = [
    now.engine.open.length && [now.engine.open.length, now.engine.open.length === 1 ? "Form is open in the Shikra window" : "Forms are open in the Shikra window", "Read it over and press Submit there.", html`<a class="btn" href=${to("jobs", "")} onClick=${(e) => { e.preventDefault(); go("applications"); }}>Show</a>`],
    a.ready && [a.ready, a.ready === 1 ? "Application is ready to go" : "Applications are ready to go", "Every required question is answered.", html`<a class="btn main-act" href=${to("applications")}>Review and send</a>`, true],
    a.questions && [a.questions, a.questions === 1 ? "Question waits for you" : "Questions wait for you", `${plural(a.waiting, "application")} ${a.waiting === 1 ? "needs" : "need"} them. One answer serves every form that asks.`, html`<a class=${a.ready ? "btn" : "btn main-act"} href=${to("questions")}>Answer</a>`, !a.ready],
    a.fill && [a.fill, a.fill === 1 ? "Application is ready to fill" : "Applications are ready to fill", "Shikra fills the form and you press Submit.", html`<a class="btn" href=${to("applications")}>Open</a>`],
    a.stopped && [a.stopped, a.stopped === 1 ? "Application stopped" : "Applications stopped", "Each says why.", html`<a class="btn" href=${to("applications")}>Look</a>`],
    a.shut && [a.shut, a.shut === 1 ? "Form was filled, and its window is closed" : "Forms were filled, and their windows are closed", "Say whether you sent it, or fill it again.", html`<a class="btn" href=${to("applications")}>Look</a>`],
    a.unconfirmed && [a.unconfirmed, "May have gone through", "The site never said so. Check your email.", html`<a class="btn" href=${to("applications")}>Look</a>`],
    now.jobs.strong && [now.jobs.strong, now.jobs.strong === 1 ? "Strong fit is new" : "Strong fits are open", now.last_search ? `Last searched ${ago(now.last_search)}.` : "", html`<${Button} busy=${busy === "best"} onClick=${() => act("best", () => post("/prepare", { best: 5 }), (r) => `Preparing ${plural(r.ids.length, "application")}`)}>Prepare the best 5</${Button}>`],
  ].filter(Boolean);
  const hour = new Date().getHours();
  return html`<div class="page">
    <header class="sky"><${Scene} /><div class="stack tight"><h1>${hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening"}${now.person ? `, ${now.person}` : ""}</h1><p class="soft">${now.today.sent ? `${plural(now.today.sent, "application")} sent today, of at most ${now.today.cap}.` : "Nothing sent today yet."}</p></div>
      <${Button} kind=${needs.some((n) => n[4]) ? "" : "main-act"} icon="search" busy=${busy === "search" || running("search")} onClick=${() => act("search", () => post("/search"), "Searching. This takes about two minutes.")}>${running("search") ? "Searching" : "Search for new jobs"}</${Button}></header>
    ${needs.length > 0 && html`<section class="card list" aria-label="What needs you">${needs.map(([n, what, more, act_, first]) => html`<div class=${first ? "need first" : "need"}><span class="n">${n.toLocaleString("en-IN")}</span><div><p class="strong">${what}</p><p class="soft small">${more}</p></div>${act_}</div>`)}</section>`}
    ${now.missed && !running("search") && html`<${Note} tone="eye"><p class="strong">${now.missed}</p><p class="soft small">Check the internet connection, then search again.</p></${Note}>`}
    ${open.length > 0 && html`<section class="stack"><h2>${open.length > 3 ? "Set it up" : "Still to set up"}</h2><div class="card list">${open.map((s) => html`<div class="row between"><div class="row top"><span style="color:var(--eye);margin-top:2px"><${Icon} name="info" /></span><div><p class="strong">${s.title}</p><p class="soft small">${s.words}</p></div></div><a class="btn small" href=${to(s.to)}>${s.key === "search" ? "Search" : "Open"}</a></div>`)}</div></section>`}
    ${best?.items.length > 0 && html`<section class="stack"><div class="row between"><h2>Best for you now</h2><a class="small" href=${to("jobs")}>All ${best.total.toLocaleString("en-IN")}</a></div><div class="card list">${best.items.map((j) => html`<a class="row best" href=${to("jobs", j.id)} key=${j.id}><span class="score">${j.score}</span><${Bars} n=${j.score} verdict=${j.verdict} /><span class="grow"><span class="strong">${j.title}</span><br /><span class="soft small">${j.company || "Company not named"}, ${j.location || j.region}</span></span><span class="faint small">${cap(ago(j.posted_at || j.first_seen))}</span></a>`)}</div></section>`}
    ${stats?.sent > 0 && html`<div class="grid2" style="grid-template-columns:repeat(auto-fit,minmax(300px,1fr))"><${Weeks} stats=${stats} /><${Outcome} stats=${stats} /></div>`}
    ${stats?.sources.length > 0 && html`<${Sources} stats=${stats} now=${now} />`}
  </div>`;
}

function Weeks({ stats }) {
  const most = Math.max(1, ...stats.weeks);
  const [over, set] = useState(null);
  const name = (i) => (i === 7 ? "This week" : i === 6 ? "Last week" : `${7 - i} weeks ago`);
  return html`<section class="card stack"><div class="row between"><h2>Sent each week</h2><span class="soft small num">${over === null ? `${stats.sent} in all` : `${name(over)}: ${stats.weeks[over]}`}</span></div>
    <div><div class="chart" role="img" aria-label=${`Applications sent in each of the last eight weeks: ${stats.weeks.join(", ")}`} onMouseLeave=${() => set(null)}>${stats.weeks.map((n, i) => html`<div onMouseEnter=${() => set(i)}><i style=${`height:${(84 * n) / most}%`}></i>${n > 0 && (i === 7 || n === most) && html`<b class="num" style=${`bottom:calc(${(84 * n) / most}% + 2px)`}>${n}</b>`}</div>`)}</div>
      <div class="axis">${stats.weeks.map((_, i) => html`<span>${i === 7 ? "Now" : i % 2 ? `-${7 - i}w` : ""}</span>`)}</div></div></section>`;
}

const Outcome = ({ stats }) => html`<section class="card stack"><h2>What became of them</h2><table><tbody>${[["applied", "Waiting to hear"], ["interview", "Interview"], ["offer", "Offer"], ["rejected", "Turned down"]].map(([k, l]) => html`<tr><td>${l}</td><td class="num strong">${stats.outcome[k]}</td></tr>`)}</tbody></table></section>`;

const Sources = ({ stats, now }) => html`<details><summary>The last search: ${plural(now.found, "posting")} matched your titles, ${plural(now.new, "job")} new</summary>
  <table style="margin-top:10px"><thead><tr><th>Source</th><th class="num">Found</th><th>Note</th></tr></thead><tbody>${stats.sources.map((s) => html`<tr><td>${s.source}</td><td class="num">${s.found.toLocaleString("en-IN")}</td><td class="soft">${[s.note, s.errors?.[0]].filter(Boolean).map(cap).join(". ")}</td></tr>`)}</tbody></table></details>`;
