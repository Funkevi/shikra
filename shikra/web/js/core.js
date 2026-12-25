// Talking to Shikra, and the little that every page shares.
import { h, html, render, Component, createContext, useCallback, useEffect, useMemo, useRef, useState } from "../vendor/preact-htm.js";
export { h, html, render, Component, createContext, useCallback, useEffect, useMemo, useRef, useState };

const TOKEN = document.querySelector('meta[name="shikra-token"]').content;
export const VERSION = document.querySelector('meta[name="shikra-version"]').content;

export async function call(method, path, body) {
  let answer;
  try {
    answer = await fetch(`/api${path}`, { method, headers: { "X-Shikra": TOKEN, ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error("Shikra is not running. Start it again, then reload this page.");
  }
  const said = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(typeof said.detail === "string" ? said.detail : "That did not work."), { code: answer.status });
  return said;
}
export const get = (path) => call("GET", path), post = (path, body = {}) => call("POST", path, body), put = (path, body) => call("PUT", path, body), drop = (path) => call("DELETE", path);

// ---------------------------------------------------------------- how things stand, asked for again and again
let now = null, timer = 0, lost = "";
const ears = new Set();
const tell = () => ears.forEach((f) => f());
// Changes whenever something finished that a page may want to show.
export const beat = () => (now ? JSON.stringify([Object.values(now.tasks).map((t) => [t.name, t.finished_at, t.name === "prepare" ? t.done : 0]), now.engine.now?.id, now.engine.open.map((o) => o.id), now.applications]) : "");
async function poll() {
  clearTimeout(timer);
  try {
    now = await get("/state");
    lost = "";
  } catch (error) {
    // Shikra was started anew, so this page has an old pass: load it again, but not over and over.
    if (error.code === 403 && Date.now() - Number(sessionStorage.fresh || 0) > 10000) { sessionStorage.fresh = Date.now(); return location.reload(); }
    lost = error.message;
  }
  tell();
  const busy = now && (now.engine.now || now.engine.line.length || Object.values(now.tasks).some((t) => t.state === "running"));
  timer = setTimeout(poll, document.hidden ? 15000 : lost ? 4000 : busy ? 900 : now?.engine.open.length ? 2000 : 4000);
}
export const poke = () => poll();
document.addEventListener("visibilitychange", () => !document.hidden && poll());
export function useNow() {
  const [, draw] = useState(0);
  useEffect(() => { const f = () => draw((n) => n + 1); ears.add(f); f(); return () => ears.delete(f); }, []); // the first answer can be faster than this
  return [now, lost];
}
export const running = (name) => now?.tasks[name]?.state === "running";

// Loads something, keeps showing the old while the new comes, and loads again when the key changes.
export function useLoad(path, key = "") {
  const [state, set] = useState({ data: null, error: "", path: null });
  const latest = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const mine = ++latest.current;
    try {
      const data = await get(path);
      if (mine === latest.current) set({ data, error: "", path });
    } catch (error) {
      if (mine === latest.current) set((old) => ({ data: old.path === path ? old.data : null, error: error.message, path }));
    }
  }, [path]);
  useEffect(() => { load(); }, [load, key]);
  return { ...state, reload: load, set: (data) => set({ data, error: "", path }) };
}

// ---------------------------------------------------------------- light or dark
const page = document.documentElement, night = matchMedia("(prefers-color-scheme: dark)");
export const look = () => page.dataset.theme; // light, dark, or auto for what the computer has. The page comes with your choice in it.
export const dark = () => (look() === "auto" ? night.matches : look() === "dark");
function dress() {
  document.querySelector('meta[name="theme-color"]').content = getComputedStyle(document.body).backgroundColor;
  desk()?.dark(dark());
  tell();
}
export function wear(theme) {
  page.dataset.theme = theme;
  dress();
  return put("/settings", { change: { look: { theme } } }).catch((error) => toast(error.message, true));
}
night.addEventListener("change", dress);
addEventListener("pywebviewready", dress);

// ---------------------------------------------------------------- where you are
const parse = () => location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
export function useRoute() {
  const [at, set] = useState(parse());
  useEffect(() => { const f = () => set(parse()); addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  return at;
}
export const go = (...parts) => { location.hash = "#/" + parts.map(encodeURIComponent).join("/"); };
export const to = (...parts) => "#/" + parts.map(encodeURIComponent).join("/");

// ---------------------------------------------------------------- words about the state of an action
let toasts = [];
export function toast(text, bad = false) {
  const one = { text: cap(text), bad, id: Math.random() };
  toasts = [...toasts, one].slice(-3);
  tell();
  setTimeout(() => { toasts = toasts.filter((t) => t !== one); tell(); }, bad ? 9000 : 4200);
}
export const Toasts = ({ stays }) => html`<div class="toasts" role="status" aria-live="polite">${stays && html`<div class="toast bad">${stays}</div>`}${toasts.map((t) => html`<div class=${"toast" + (t.bad ? " bad" : "")} key=${t.id}>${t.text}</div>`)}</div>`;

// Runs an action once at a time and says what went wrong.
export function useAct() {
  const [busy, set] = useState("");
  const act = async (name, work, done) => {
    if (busy) return;
    set(name);
    try {
      const said = await work();
      if (done) toast(typeof done === "function" ? done(said) : done);
      poke();
      return said;
    } catch (error) {
      toast(error.message, true);
    } finally {
      set("");
    }
  };
  return [busy, act];
}

// ---------------------------------------------------------------- how things are written
export const cap = (words) => (words ? words[0].toUpperCase() + words.slice(1) : ""); // what stands on its own starts with a capital
export const plural = (n, one, many = one + "s") => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
export function ago(iso) {
  if (!iso) return "";
  const days = (Date.now() - new Date(iso)) / 864e5;
  if (days < 0.04) return "just now";
  if (days < 1) return `${Math.round(days * 24)} h ago`;
  if (days < 1.5) return "yesterday";
  if (days < 30) return `${Math.round(days)} days ago`;
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
export const short = (iso) => { const d = (Date.now() - new Date(iso)) / 864e5; return !iso ? "" : d < 1 ? "Today" : d < 30 ? `${Math.round(d)}d` : `${Math.round(d / 30)}mo`; };
export const when = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "");
export const WAYS = { send: "Shikra can send it", fill: "You press Submit", hand: "You apply by hand" };
export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied");
  } catch {
    toast("The browser did not allow copying. Select the text and press Ctrl+C.", true);
  }
}
// In the desktop app's own window a file opens in the program Windows has for it.
export const desk = () => window.pywebview?.api;
document.addEventListener("click", (e) => {
  const link = e.target.closest?.('a[target="_blank"][href^="/api/"]');
  if (link && desk()) { e.preventDefault(); desk().open(link.getAttribute("href")).then((done) => done || toast("That file is not there any more.", true)); }
});
dress();
poll();
