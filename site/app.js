"use strict";
const TABS = [["best", "Best today"], ["fast", "Fast food"], ["delivery", "DoorDash"], ["grocery", "Groceries"], ["sit", "Restaurants"], ["next", "Coming up"]];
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

let tab = "best", opened = new Set();

function offerRow(o, seen) {
  const row = make("div", "offer");
  row.append(make("h3", "", o.text));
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
  if (o.url.startsWith("https://")) { const a = make("a", "", "Details at " + o.source); a.href = o.url; a.target = "_blank"; a.rel = "noopener noreferrer"; meta.append(a); }
  row.append(meta);
  return row;
}

function card(place, offers) {
  const box = make("section", "place"), seen = new Set(), all = opened.has(tab + place.chain);
  box.append(make("h2", "", place.chain));
  offers.slice(0, all ? undefined : SHOWN).forEach(o => box.append(offerRow(o, seen)));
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
  const pick = test => places.map(c => [c, c.offers.filter(test)]).filter(([, o]) => o.length);
  let rows;
  if (q) rows = places.map(c => [c, c.offers.filter(o => !ended(o) && (c.chain + " " + o.text).toLowerCase().includes(q))]).filter(([, o]) => o.length);
  else if (tab === "best") rows = pick(o => live(o) && !o.unconfirmed && o.score >= 40).map(([c, o]) => [c, o.slice(0, c.kind === "grocery" ? 2 : 1)]).sort((a, b) => b[1][0].score - a[1][0].score).slice(0, 20);
  else if (tab === "next") rows = pick(o => !ended(o) && !live(o)).sort((a, b) => Math.min(...a[1].map(startsIn)) - Math.min(...b[1].map(startsIn)));
  else rows = pick(live).filter(([c]) => c.kind === tab);
  list.replaceChildren(...rows.map(([c, o]) => card(c, o)));
  if (!rows.length) list.append(make("p", "empty", q ? `Nothing for “${q}” right now.` : "No deals here today."));
  document.querySelectorAll("#tabs button").forEach(b => b.setAttribute("aria-pressed", String(!q && b.dataset.tab === tab)));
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
  $("q").oninput = draw; $("far").onchange = draw;
  draw();
}

const data = make("script");
data.src = "deals.js?" + Math.floor(Date.now() / 6e5);
data.onload = start;
data.onerror = () => { $("updated").textContent = "Couldn't load today's deals. Check your connection and reload."; };
document.body.append(data);
