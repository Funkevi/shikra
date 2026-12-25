// Reads a page the way a person does: every box to fill, the words beside it, whether it is needed, and what can be chosen.
// Each box gets a data-shikra mark, so that it can be found again. Nothing on the page is changed otherwise.
() => {
  const clean = (t) => (t || "").replace(/[\u200b\u00a0]/g, " ").replace(/\s+/g, " ").trim();
  const roots = [];
  (function walk(root) {
    roots.push(root);
    root.querySelectorAll("*").forEach((e) => e.shadowRoot && walk(e.shadowRoot));
  })(document);
  const all = (sel) => roots.flatMap((r) => [...r.querySelectorAll(sel)]);
  all("[data-shikra]").forEach((e) => e.removeAttribute("data-shikra"));

  const up = (e) => e.parentElement || (e.getRootNode() && e.getRootNode().host) || null;
  const seen = (e) => {
    if (!e || !e.isConnected) return false;
    const r = e.getBoundingClientRect();
    const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && r.right + scrollX > 0 && r.bottom + scrollY > 0;
  };
  const NOISE = "input,select,textarea,button,option,svg,script,style,noscript,[role=listbox],[role=option],[role=alert],.select__control,.error,[class*=error-message]";
  // The words a reader sees in an element: without the boxes in it, and without what is hidden.
  const BLOCK = /^(?:P|DIV|LI|BR|H[1-6]|LABEL|LEGEND|TR|TD|UL|OL|SECTION)$/;
  const words = (node) => {
    let said = "";
    (function walk(x, top) {
      if (x.nodeType === 3) said += x.nodeValue;
      else if (x.nodeType === 1 && (top || !x.matches(NOISE))) {
        if (!top && getComputedStyle(x).display === "none") return;
        const apart = BLOCK.test(x.tagName);
        if (apart) said += " ";
        x.childNodes.forEach((c) => walk(c, false));
        if (apart) said += " ";
      }
    })(node || document.createTextNode(""), true);
    return clean(said);
  };
  const byId = (e, id) => {
    const root = e.getRootNode();
    return (root.getElementById && root.getElementById(id)) || document.getElementById(id);
  };
  const FIELD = "input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=image]):not([type=reset]),select,textarea";
  const named = (e) => {
    const zoho = e.closest("[cx-prop-label]"); // Zoho writes the name of a field on the element round it, and nowhere near the box
    if (zoho) return [clean(zoho.getAttribute("cx-prop-label")), [zoho]];
    const ids = (e.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean).map((i) => byId(e, i)).filter(Boolean);
    const said = clean(ids.map(words).join(" "));
    if (said) return [said, ids];
    if (e.labels && e.labels.length) {
      const mine = [...e.labels].filter((l) => !/^(?:radio|checkbox)$/.test(e.type) || l.querySelectorAll("input[type=radio],input[type=checkbox]").length < 2); // a label round the whole question names none of its choices
      const own = mine.map(words).filter(Boolean);
      if (own.length) return [own[0], mine];
    }
    if (e.id) {
      const root = e.getRootNode();
      const l = root.querySelector && root.querySelector(`label[for="${CSS.escape(e.id)}"]`);
      if (l && words(l)) return [words(l), [l]];
    }
    const wrap = e.closest("label");
    if (wrap && words(wrap)) return [words(wrap), [wrap]];
    let aria = clean(e.getAttribute("aria-label"));
    const shown = e.matches("button,[role=combobox]:not(input)") ? clean(e.textContent) : "";
    if (shown && aria.endsWith(shown)) aria = aria.slice(0, -shown.length).trim(); // some name a list by its label and its value together
    if (aria) return [aria, []];
    return ["", []];
  };
  // The nearest words before a box that no other box owns.
  const above = (e, levels = 6, tidy = (t) => t) => {
    let node = e;
    for (let i = 0; i < levels && node && node !== document.body; i++) {
      let prev = node.previousElementSibling;
      while (prev) {
        if (prev.matches(FIELD) || prev.querySelector(FIELD)) return ["", null];
        const t = tidy(words(prev));
        if (t) return [t, prev];
        prev = prev.previousElementSibling;
      }
      node = up(node);
    }
    return ["", null];
  };
  const starred = (nodes) => nodes.some((x) => x && (/[*✱]\s*(?:required)?\s*$|^\s*[*✱]|\(required\)|[*✱]\s/i.test(x.textContent || "") || x.hasAttribute("cx-prop-label") && x.querySelector(".mandatoryField,.cxGroupMandatoryField") || /(?:^|[\s_-])(?:is-?)?required(?:$|[\s_-])/i.test(String(x.className || "")) || getComputedStyle(x, "::after").content.includes("*")));
  const near = (e) => (e.matches(FIELD) && up(e) || e).closest("fieldset,[role=group],[role=radiogroup],.field,[class*=field-wrapper],.application-question,[class*=fieldEntry],[class*=field-entry],[class*=form-group],[class*=formField],[class*=question]");
  const help = (e) => {
    const ids = (e.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean).map((i) => byId(e, i)).filter(Boolean);
    return clean(ids.filter((x) => !/error/i.test(x.id + x.className)).map(words).join(" ")).slice(0, 400);
  };
  // A box hidden from readers is a decoy, or drawn over by another. A whole form hidden so only stands behind a dialog, such as one about cookies.
  const decoy = (e) => {
    const veil = e.closest("[aria-hidden=true]");
    return !!veil && [...veil.querySelectorAll(FIELD)].filter(seen).length < 4;
  };
  const SKIP = /captcha|honeypot|^_gotcha$|csrf|token$/i;
  const out = [];
  const used = new Set();
  let n = 0;
  const add = (how, e, more) => {
    const [label, nodes] = more.label !== undefined ? [more.label, more.nodes || []] : named(e);
    let text = label, from = nodes;
    if (!text) {
      const [t, node] = above(e);
      text = t;
      from = node ? [node] : [];
    }
    text = text || clean(e.getAttribute("placeholder")) || clean(e.getAttribute("name")) || clean(e.id);
    const box = near(e);
    const r = e.getBoundingClientRect();
    out.push({
      n, how, id: e.id || "", name: e.getAttribute("name") || "", type: (e.getAttribute("type") || "").toLowerCase(), label: text.slice(0, 1200), help: help(e),
      required: !!(e.required || e.getAttribute("aria-required") === "true" || starred(from) || (box && box.getAttribute("aria-required") === "true") || more.required),
      options: more.options || [], value: more.value !== undefined ? more.value : e.value || "", shown: more.shown !== undefined ? more.shown : seen(e), auto: e.getAttribute("autocomplete") || "",
      placeholder: clean(e.getAttribute("placeholder")), accept: e.getAttribute("accept") || "", invalid: e.getAttribute("aria-invalid") === "true", top: Math.round(r.top + scrollY), many: !!more.many, off: !!e.disabled, only: !!e.readOnly, picker: !!e._flatpickr,
    });
    n += 1;
  };

  // Yes and No as two buttons beside each other.
  for (const yes of all("button,[role=button]")) {
    if (clean(yes.textContent).toLowerCase() !== "yes" || used.has(yes)) continue;
    const row = up(yes);
    const no = row && [...row.querySelectorAll("button,[role=button]")].find((b) => clean(b.textContent).toLowerCase() === "no");
    if (!no || !seen(yes)) continue;
    used.add(yes).add(no);
    const hidden = row.querySelector("input[type=checkbox],input[type=hidden]");
    if (hidden) used.add(hidden);
    yes.setAttribute("data-shikra", `${n}-0`);
    no.setAttribute("data-shikra", `${n}-1`);
    const box = near(row) || up(row);
    const own = box && [...box.querySelectorAll("label,legend,[class*=label],[class*=question-title]")].find((l) => words(l) && !l.contains(yes));
    const [t, node] = own ? [words(own), own] : above(row);
    const on = (b) => b.getAttribute("aria-pressed") === "true" || b.getAttribute("aria-checked") === "true" || /active|selected|checked/i.test(String(b.className));
    add("buttons", yes, { label: t, nodes: node ? [node] : [], options: ["Yes", "No"], value: on(yes) ? "Yes" : on(no) ? "No" : "" });
    out[out.length - 1].name = (hidden && hidden.name) || "";
    out[out.length - 1].id = (hidden && hidden.id) || (own && own.getAttribute("for")) || "";
  }

  // Round and square buttons, taken as one question.
  const groups = new Map();
  for (const e of all("input[type=radio],input[type=checkbox],[role=radio],[role=checkbox]")) {
    if (used.has(e) || SKIP.test(e.name || "") || (e.getAttribute("role") && e.querySelector("input"))) continue;
    const kind = e.type === "radio" || e.getAttribute("role") === "radio" ? "radio" : "checks";
    let home = e.closest("fieldset,[role=radiogroup],[role=group]");
    if (home && kind === "checks" && home.querySelectorAll(FIELD).length > home.querySelectorAll("input[type=checkbox]").length + 1) home = null; // the whole form, not one question
    let row = near(e);
    if (kind === "checks" && (named(e)[0] || words(up(e))).length > 120) home = row = null; // a statement to agree with stands for itself
    const key = kind === "radio" ? (e.name ? `r:${e.name}` : home || row || e) : e.name && all(`input[type=checkbox][name="${CSS.escape(e.name)}"]`).length > 1 ? `c:${e.name}` : home && home.querySelectorAll("input[type=checkbox],[role=checkbox]").length > 1 ? home : row && row.querySelectorAll("input[type=checkbox],[role=checkbox]").length > 1 && !row.querySelector("input[type=text],textarea,select") ? row : e;
    if (!groups.has(key)) groups.set(key, { kind, items: [] });
    groups.get(key).items.push(e);
  }
  for (const { kind, items } of groups.values()) {
    items.forEach((e) => used.add(e));
    const first = items[0];
    // Words that stand beside a button without being tied to it, up to the next one.
    const beside = (e) => {
      let said = "";
      for (let x = e.nextSibling; x && !(x.nodeType === 1 && (x.matches(FIELD) || x.querySelector(FIELD))); x = x.nextSibling) said += x.nodeType === 3 ? x.nodeValue : x.nodeType === 1 && seen(x) ? " " + words(x) : "";
      return clean(said) || (up(e) && up(e).querySelectorAll(FIELD).length === 1 ? words(up(e)) : "");
    };
    const labels = items.map((e) => named(e)[0] || beside(e) || clean(e.getAttribute("value")) || words(e) || words(up(e)));
    const can = items.some((e) => seen(e) || (e.labels && [...e.labels].some(seen)) || seen(up(e)));
    if (kind === "checks" && items.length === 1) {
      first.setAttribute("data-shikra", `${n}`);
      let own = named(first);
      if (/^\W*(?:yes|no|ok|true|(?:yes,? )?(?:i )?(?:agree|accept|understand|confirm|acknowledge|consent)d?)\W*$/i.test(own[0] || labels[0])) { // "Yes" to what? The words before it say so
        const [asked, node] = above(first);
        if (asked) own = [asked, [...own[1], node]];
      }
      add("check", first, { label: own[0] || labels[0], nodes: own[1], value: first.checked || first.getAttribute("aria-checked") === "true" ? "Yes" : "", shown: can });
      continue;
    }
    items.forEach((e, i) => e.setAttribute("data-shikra", `${n}-${i}`));
    // The words of the question: a legend, what the group is labelled by, or what stands before the first choice.
    let common = up(first);
    while (common && !items.every((e) => common.contains(e))) common = up(common);
    let title = "", nodes = [];
    for (let box = common, i = 0; box && i < 4 && !title; box = up(box), i++) {
      const legend = [...box.children].find((c) => c.tagName === "LEGEND");
      const ids = (box.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean).map((x) => byId(box, x)).filter(Boolean);
      if (legend && words(legend)) [title, nodes] = [words(legend), [legend, box]];
      else if (ids.length) [title, nodes] = [clean(ids.map(words).join(" ")), ids];
      else if (box.getAttribute("aria-label")) title = clean(box.getAttribute("aria-label"));
      else {
        const lead = [...box.querySelectorAll("label,legend,h3,h4,h5,p,span,div")].find((x) => !x.querySelector("input,[role=radio],[role=checkbox]") && !items.some((e) => x.contains(e) || (e.labels && [...e.labels].some((l) => l === x || l.contains(x)))) && words(x) && x.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING);
        if (lead && !labels.includes(words(lead))) [title, nodes] = [words(lead), [lead]];
      }
      if (box.querySelectorAll(FIELD).length > items.length + 1) break;
    }
    if (!title) {
      const [t, node] = above(common || first);
      title = t;
      nodes = node ? [node] : [];
    }
    const on = items.map((e, i) => (e.checked || e.getAttribute("aria-checked") === "true" ? labels[i] : "")).filter(Boolean);
    add(kind, first, { label: title, nodes, options: labels, value: on.join("\n"), shown: can, many: kind === "checks", required: items.some((e) => e.required) });
  }

  for (const e of all(FIELD + ",button[aria-haspopup=listbox],[role=combobox]:not(input):not(select)")) {
    if (used.has(e) || SKIP.test(e.name || "") || SKIP.test(e.id || "") || e.closest("[class*=captcha i]") || (e.tagName !== "SELECT" && e.type !== "file" && decoy(e))) continue;
    if (e.getAttribute("role") === "combobox" && !e.matches("input") && e.querySelector("input:not([type=hidden])")) continue; // the box inside is the one to type in
    if (!e.matches("input") && e.closest("[class*=datepicker i],[class*=calendar i]")) continue; // the month and the year of an open calendar
    if (e.closest(".select2-container,.iti,.react-tel-input,.PhoneInput [class*=Country]") && e.type !== "tel" || (e.type === "search" && e.getAttribute("role") !== "combobox")) continue; // drawn over a list that is read itself, or the flag beside a phone number that is typed whole; and a search is no question
    used.add(e);
    e.setAttribute("data-shikra", `${n}`);
    const type = (e.getAttribute("type") || "").toLowerCase();
    if (type === "file") {
      const box = near(e) || up(e);
      const own = named(e);
      const group = e.closest("[role=group][aria-labelledby],fieldset[aria-labelledby]");
      const title = group && clean(group.getAttribute("aria-labelledby").split(/\s+/).map((i) => byId(e, i)).filter(Boolean).map(words).join(" "));
      const bare = (t) => t.replace(/\s*(?:attach|upload|drop)\b.*$/i, "").replace(/^(?:file[- ]?(?:input|upload)?|input|document)$/i, "").trim();
      const plainly = title ? [title, [byId(e, group.getAttribute("aria-labelledby").split(/\s+/)[0]), group]] : own[0] && bare(own[0]) && !/^(?:choose|browse|select|drag)\b/i.test(own[0]) ? [bare(own[0]), own[1]] : (([t, node]) => [t || (box && words(box)) || own[0], [node, box]])(above(e, 7, (t) => t.replace(/\S+\.(?:pdf|docx?|rtf|txt|png|jpe?g)\b(?:\s*\(?[\d.]+ ?[km]?b\)?)?|no file (?:selected|chosen)|(?:choose|select|browse|attach|upload|drag|drop)\b.*$/gi, "").replace(/^\W+$/, "").trim()));
      const parts = box ? words(box) + " " + words(up(box) || box) : "";
      if (/auto-?fill/i.test(parts) && !/resume|cv|cover/i.test(e.id + e.name)) { // it reads a CV to fill the form, and does not send it
        e.removeAttribute("data-shikra");
        continue;
      }
      add("file", e, { label: plainly[0], nodes: plainly[1].filter(Boolean), value: e.files && e.files.length ? e.files[0].name : "", shown: seen(e) || seen(up(e)) || seen(box) });
    } else if (e.tagName === "SELECT") {
      const options = [...e.options].filter((o) => o.value !== "" && !o.disabled && !/^(?:select|choose|please select)\b|^\W*$|^-+ ?(?:no answer|none|select|choose|please)\b/i.test(clean(o.textContent))).map((o) => clean(o.textContent));
      const picked = [...e.selectedOptions].filter((o) => o.value !== "").map((o) => clean(o.textContent));
      const said = named(e);
      const drawn = [e.selectedIndex, 0].map((i) => e.options[i] && clean(e.options[i].textContent)).find((t) => t && said[0].length > t.length + 2 && said[0].endsWith(t));
      const bare = drawn ? { label: said[0].slice(0, -drawn.length).trim(), nodes: said[1] } : {}; // some labels hold the drawn list too
      add("select", e, { ...bare, options, value: options.includes(picked[0]) ? picked.join("\n") : "", many: e.multiple });
    } else if (e.getAttribute("role") === "combobox" || e.getAttribute("aria-haspopup") === "listbox" || e.getAttribute("aria-autocomplete") === "list") {
      const control = e.closest(".select__control,[class*=control]");
      const picked = control ? [...control.querySelectorAll("[class*=single-value],[class*=singleValue],[class*=multi-value__label],[class*=multiValue]")].map((x) => clean(x.textContent)).filter(Boolean) : [];
      const held = e.matches("input") ? "" : clean(e.textContent);
      add("combo", e, { value: picked.join("\n") || e.value || (/^\W*(?:select|choose|please|pick)\b|^\W*$|^-+ ?none ?-+$/i.test(held) ? "" : held), many: !!(control && control.querySelector("[class*=multi]")), shown: seen(e) || seen(control) });
      if (!e.matches("input")) out[out.length - 1].placeholder = clean(e.textContent);
    } else if (e.readOnly && e.value && !e._flatpickr && !/date|calendar/i.test(e.className + e.name + e.id + e.placeholder)) e.removeAttribute("data-shikra"); // a link to copy, and the like
    else add(e.tagName === "TEXTAREA" ? "area" : "input", e, { shown: seen(e) && getComputedStyle(e).opacity !== "0" });
  }
  out.sort((a, b) => a.top - b.top || a.n - b.n);
  const text = clean(document.body ? document.body.innerText : "");
  return {
    fields: out, url: location.href, title: document.title, text: text.slice(0, 30000), password: all("input[type=password]").some(seen),
    errors: [...new Set(all("[role=alert],[class*=error],[aria-invalid=true] ~ *").filter(seen).map((e) => clean(e.innerText)).filter((t) => t && t.length < 200))].slice(0, 12),
  };
}
