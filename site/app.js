"use strict";
const TABS = [["best", "Best today"], ["mine", "★ Mine"], ["fast", "Fast food"], ["delivery", "DoorDash"], ["grocery", "Groceries"], ["sit", "Restaurants"], ["next", "Coming up"]];
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const SHOWN = 4;
const $ = id => document.getElementById(id);
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

// Dates are plain days in Eastern time. The phone checks them too, so an old page never shows an ended deal.
const today = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
const utc = iso => new Date(iso + "T00:00:00Z");
const gap = iso => Math.round((utc(iso) - utc(today)) / 864e5);
const weekday = iso => (utc(iso).getUTCDay() + 6) % 7;
const pretty = iso => utc(iso).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: iso.slice(0, 4) !== today.slice(0, 4) && gap(iso) > 60 || gap(iso) < -330 ? "numeric" : undefined, timeZone: "UTC" });

const ended = o => o.end && gap(o.end) < 0;
const live = o => !ended(o) && (!o.start || gap(o.start) <= 0) && (!o.weekdays.length || o.weekdays.includes(weekday(today)));
function startsIn(o) {
  const wait = Math.max(0, o.start ? gap(o.start) : 0);
  if (!o.weekdays.length) return wait;
  for (let i = wait; i < wait + 7; i++) if (o.weekdays.includes((weekday(today) + i) % 7)) return i;
}
function when(o) {
  if (!live(o)) {
    if (o.weekdays.length) return [o.weekdays.map(d => DAYS[d] + "s").join(", ")];
    const n = gap(o.start);
    if (o.start === o.end) return [n === 1 ? "Tomorrow only, " + pretty(o.start) : "Only on " + pretty(o.start), n === 1];
    return ["Starts " + (n === 1 ? "tomorrow, " : "") + pretty(o.start), n === 1];
  }
  if (o.end && gap(o.end) === 0) return [o.start === o.end ? "Today only" : "Ends today", true];
  if (o.weekdays.length) return [DAYS[weekday(today)] + " deal, on today", true];
  if (!o.end) return ["No end date given"];
  return gap(o.end) === 1 ? ["Ends tomorrow", true] : ["Ends " + pretty(o.end), gap(o.end) <= 3];
}

let tab = "best", opened = new Set(), filter = null;

// Favorites and hidden deals stay on this phone only.
const load = key => { try { return new Set(JSON.parse(localStorage.getItem(key)) || []); } catch { return new Set(); } };
const save = (key, set) => { try { localStorage.setItem(key, JSON.stringify([...set])); } catch { /* private browsing: lasts until the page closes */ } };
const stars = load("stars"), hidden = load("hidden");
const keyOf = (place, o) => place.chain + "|" + o.text;

function price(o) {
  if (/with \$\d/i.test(o.text)) return null; // needs a bigger order first
  if (/¢/.test(o.text)) return 0.5;
  const found = [...o.text.matchAll(/\$(\d+(?:\.\d+)?)(?!\S*\s*(?:off|delivery))/gi)].map(m => +m[1]);
  return /\boff\b/i.test(o.text) || !found.length ? null : Math.min(...found);
}
const FILTERS = [
  ["Free", o => /\bfree\b/i.test(o.text) && !/get one free|bogo/i.test(o.text)],
  ["BOGO", o => /bogo|buy one,? get one/i.test(o.text + " " + (o.detail.length < 80 ? o.detail : ""))],
  ["Under $5", o => price(o) !== null && price(o) < 5],
  ["Ending soon", o => live(o) && o.end && gap(o.end) <= 2],
];
const passes = o => !filter || FILTERS.find(f => f[0] === filter)[1](o);

let toastTimer;
function toast(text, undo) {
  const b = make("button", "", "Undo"); b.type = "button";
  b.onclick = () => { undo(); $("toast").replaceChildren(); draw(); };
  $("toast").replaceChildren(make("span", "", text), b);
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $("toast").replaceChildren(), 6000);
}

const safe = url => typeof url === "string" && url.startsWith("https://");
function outside(cls, text, url) {
  const a = make("a", cls, text);
  a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
  return a;
}

function offerRow(place, o, seen, canHide = true) {
  const row = make("div", "offer");
  const go = [place.link, o.url].find(safe), title = make("h3", "", go ? null : o.text);
  if (go) title.append(outside("", o.text, go));
  row.append(title);
  if (o.detail && (o.detail.length < 80 || !seen.has(o.detail))) { seen.add(o.detail); row.append(make("p", "", o.detail)); }
  if (o.unconfirmed) row.append(make("p", "warn", "Old code, last checked " + pretty(o.posted) + ". It may not work."));
  const meta = make("div", "meta"), [text, soon] = when(o);
  if (o.code) {
    const b = make("button", "code", o.code);
    b.type = "button"; b.setAttribute("aria-label", "Copy code " + o.code);
    b.onclick = async () => { try { await navigator.clipboard.writeText(o.code); b.textContent = "Copied"; } catch { b.textContent = "Couldn't copy"; } setTimeout(() => b.textContent = o.code, 1400); };
    meta.append(b);
  }
  meta.append(make("span", soon ? "when soon" : "when", text));
  const acts = make("div", "acts");
  if (safe(place.link)) acts.append(outside("go", "Go to " + place.chain, place.link));
  if (safe(o.url)) acts.append(outside("info", "Details", o.url));
  if (canHide) {
    const h = make("button", "hide", "Hide"); h.type = "button"; h.setAttribute("aria-label", "Hide " + o.text);
    h.onclick = () => { const k = keyOf(place, o); hidden.add(k); save("hidden", hidden); draw(); toast("Deal hidden", () => { hidden.delete(k); save("hidden", hidden); }); };
    acts.append(h);
  }
  row.append(meta, acts);
  return row;
}

function card(place, offers) {
  const box = make("section", "place"), seen = new Set(), all = opened.has(tab + place.chain);
  const head = make("div", "head"), star = make("button", "star", stars.has(place.chain) ? "★" : "☆");
  star.type = "button"; star.setAttribute("aria-pressed", String(stars.has(place.chain))); star.setAttribute("aria-label", "Favorite " + place.chain);
  star.onclick = () => {
    stars.has(place.chain) ? stars.delete(place.chain) : stars.add(place.chain);
    save("stars", stars); draw();
    [...document.querySelectorAll(".star")].find(b => b.getAttribute("aria-label") === "Favorite " + place.chain)?.focus({ preventScroll: true });
  };
  head.append(make("h2", "", place.chain), star); box.append(head);
  offers.slice(0, all ? undefined : SHOWN).forEach(o => box.append(offerRow(place, o, seen)));
  if (!all && offers.length > SHOWN) {
    const b = make("button", "more", `Show ${offers.length - SHOWN} more from ${place.chain}`);
    b.type = "button"; b.onclick = () => { opened.add(tab + place.chain); draw(); };
    box.append(b);
  }
  return box;
}

function draw() {
  const q = $("q").value.trim().toLowerCase(), list = $("list");
  let places = DEALS.chains.filter(c => c.near || $("far").checked);
  const shown = (c, o) => !hidden.has(keyOf(c, o)) && passes(o);
  const pick = test => places.map(c => [c, c.offers.filter(o => shown(c, o) && test(o))]).filter(([, o]) => o.length);
  let rows;
  if (q) rows = places.map(c => [c, c.offers.filter(o => shown(c, o) && !ended(o) && (c.chain + " " + o.text).toLowerCase().includes(q))]).filter(([, o]) => o.length);
  else if (tab === "mine") rows = pick(o => !ended(o)).filter(([c]) => stars.has(c.chain)).map(([c, o]) => [c, o.sort((a, b) => live(b) - live(a))]);
  else if (tab === "best" && filter) rows = pick(o => live(o) && !o.unconfirmed);
  else if (tab === "best") rows = pick(o => live(o) && !o.unconfirmed && o.score >= 40).map(([c, o]) => [c, o.slice(0, c.kind === "grocery" ? 2 : 1)]).sort((a, b) => b[1][0].score - a[1][0].score).slice(0, 20);
  else if (tab === "next") rows = pick(o => !ended(o) && !live(o)).sort((a, b) => Math.min(...a[1].map(startsIn)) - Math.min(...b[1].map(startsIn)));
  else rows = pick(live).filter(([c]) => c.kind === tab);
  list.replaceChildren(...rows.map(([c, o]) => card(c, o)));
  if (!rows.length) list.append(make("p", "empty", q ? `Nothing for “${q}” right now.` : filter ? `No “${filter}” deals in this tab today.` : tab === "mine" ? (stars.size ? "Your favorites have no deals right now." : "Tap the star next to a place to keep its deals here.") : "No deals here today."));
  document.querySelectorAll("#filters button").forEach(b => b.setAttribute("aria-pressed", String(b.textContent === filter)));
  const gone = DEALS.chains.reduce((n, c) => n + c.offers.filter(o => !ended(o) && hidden.has(keyOf(c, o))).length, 0);
  $("unhide").hidden = !gone; $("unhide").textContent = `Bring back ${gone} hidden deal${gone === 1 ? "" : "s"}`;
  document.querySelectorAll("#tabs button").forEach(b => b.setAttribute("aria-pressed", String(!q && b.dataset.tab === tab)));
}

let spun = new Set(), spinning;
function spin() {
  const pool = DEALS.chains.filter(c => (c.kind === "fast" || c.kind === "sit") && (c.near || $("far").checked))
    .flatMap(c => c.offers.filter(o => live(o) && passes(o) && !hidden.has(keyOf(c, o))).map(o => [c, o]));
  clearInterval(spinning);
  if (!pool.length) { $("picked").replaceChildren(make("p", "empty", filter ? `No “${filter}” meals to pick from. Turn that filter off and try again.` : "Nothing to pick from right now.")); return; }
  // Pick the place first so one with many deals doesn't win more often, and go through every place before repeating.
  const places = [...new Set(pool.map(([c]) => c))];
  let left = places.filter(c => !spun.has(c.chain));
  if (!left.length) { spun.clear(); left = places; }
  const any = list => list[Math.floor(Math.random() * list.length)];
  const place = any(left), offer = any(pool.filter(([c]) => c === place))[1];
  spun.add(place.chain);
  const show = () => $("picked").replaceChildren(make("p", "winner", place.chain), offerRow(place, offer, new Set(), false));
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || places.length < 2) return show();
  let ticks = 0; $("again").disabled = true;
  const reel = make("p", "winner reel"); reel.setAttribute("aria-hidden", "true"); $("picked").replaceChildren(reel);
  spinning = setInterval(() => { reel.textContent = any(places).chain; if (++ticks > 11) { clearInterval(spinning); $("again").disabled = false; show(); } }, 80);
}

function start() {
  const hours = (Date.now() - new Date(DEALS.updated)) / 36e5;
  $("updated").textContent = "Updated " + new Date(DEALS.updated).toLocaleString("en-US", { weekday: "long", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
  $("area").textContent = DEALS.area;
  const down = DEALS.sources.filter(s => !s.ok), notes = [];
  if (hours > 36) notes.push("The daily update has been missed. New deals may not be here.");
  if (down.length) notes.push("Couldn't reach " + down.map(s => s.name).join(", ") + " today, so some deals may be missing.");
  $("notice").hidden = !notes.length; $("notice").textContent = notes.join(" ");
  $("sources").replaceChildren(...DEALS.sources.map(s => make("li", s.ok ? "" : "warn", `${s.name}: ${s.ok ? s.count + " deals" : "not reachable, last read " + (s.last_good || "never")}`)));
  TABS.forEach(([id, name]) => { const b = make("button", "", name); b.type = "button"; b.dataset.tab = id; b.onclick = () => { tab = id; $("q").value = ""; draw(); scrollTo(0, 0); }; $("tabs").append(b); });
  FILTERS.forEach(([name]) => { const b = make("button", "", name); b.type = "button"; b.onclick = () => { filter = filter === name ? null : name; draw(); }; $("filters").append(b); });
  $("unhide").onclick = () => { hidden.clear(); save("hidden", hidden); draw(); };
  $("pick").onclick = () => { $("picker").showModal(); spin(); };
  $("again").onclick = spin; $("done").onclick = () => $("picker").close();
  $("picker").onclose = () => { clearInterval(spinning); $("again").disabled = false; };
  $("picker").onclick = e => { if (e.target === $("picker")) $("picker").close(); };
  $("q").oninput = draw; $("far").onchange = draw;
  draw();
}

const data = make("script");
data.src = "deals.js?" + Math.floor(Date.now() / 6e5);
data.onload = start;
data.onerror = () => { $("updated").textContent = "Couldn't load today's deals. Check your connection and reload."; };
document.body.append(data);
