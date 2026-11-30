/* Erasmus institution network – dashboard (D3, static data in ./data) */
(() => {
"use strict";
const LAYERS = ["SMS", "SMT", "STA", "STT"];
const C = { SMS: "#2a6db0", SMT: "#f47230", STA: "#00b894", STT: "#f2a600" };
const LNAME = { SMS: "Students, studies", SMT: "Students, traineeships", STA: "Staff, teaching", STT: "Staff, training" };
const PE = "#285780", INK = "#17324d", MUTED = "#5e6e80", LINE = "#d9e1ea", LAND = "#e7ecf2", COAST = "#ffffff";
const fmt = d3.format(","), pct = d3.format(".0%"), pct1 = d3.format(".1%"), sgn = d3.format("+.0%");
const state = { year: null, layer: "SMS", tab: "network", hei: null, country: "HU", regMetric: "in", region: null, playing: null };
const D = {};
const tip = d3.select("#tip");
const showTip = (ev, html) => tip.html(html).style("opacity", 1)
  .style("left", Math.min(ev.clientX + 16, innerWidth - 340) + "px").style("top", (ev.clientY + 14) + "px");
const hideTip = () => tip.style("opacity", 0);
const short = y => y.slice(2);
const norm = s => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const shortName = s => { s = s || ""; return s.length > 34 ? s.slice(0, 32) + "…" : s; };
const tc = s => s && s === s.toUpperCase() ? s.toLowerCase().replace(/(^|[\s\-'(/])\p{L}/gu, m => m.toUpperCase()) : (s || "");

// ----------------------------------------------------------------- loading
async function load() {
  const names = ["summary", "heis_columns", "heis", "strength", "backbone", "country_flows", "focus", "multilayer", "regions"];
  const res = await Promise.all(names.map(n => d3.json(`data/${n}.json`).catch(() => null)));
  const [summary, cols, heis, strength, backbone, cflows, focus, multilayer, regions] = res;
  Object.assign(D, { summary, strength, backbone, cflows, focus, multilayer, regions });
  D.heis = heis.map(r => Object.fromEntries(cols.map((c, i) => [c, r[i]])));
  D.byId = new Map(D.heis.map(h => [h.node_id, h]));
  D.profiles = {};
  D.years = summary.years;
  state.year = D.years[D.years.length - 2];
  init();
}

// ----------------------------------------------------------------- generic helpers
function frame(el, h, m = { t: 12, r: 16, b: 28, l: 48 }) {
  const node = d3.select(el); node.selectAll("*").remove();
  const w = Math.max(260, node.node().clientWidth || 600);
  const svg = node.append("svg").attr("viewBox", `0 0 ${w} ${h}`).attr("width", "100%");
  return { svg, w, h, m, iw: w - m.l - m.r, ih: h - m.t - m.b, g: svg.append("g").attr("transform", `translate(${m.l},${m.t})`) };
}
function periodBands(f, x, years, id) {
  const step = x.step(), i14 = years.indexOf("2014/15"), i21 = years.indexOf("2021/22");
  if (i14 > 0) f.g.append("rect").attr("x", 0).attr("width", x(years[i14]) - step / 2).attr("height", f.ih).attr("fill", "#f1f4f8");
  if (i21 > 0) f.g.append("rect").attr("x", x(years[i21]) - step / 2).attr("width", f.iw - x(years[i21]) + step / 2).attr("height", f.ih).attr("fill", "#f1f4f8");
  const last = years[years.length - 1];
  if (last === "2024/25") {
    const pid = "hatch-" + id;
    const pat = f.svg.append("defs").append("pattern").attr("id", pid).attr("width", 5).attr("height", 5)
      .attr("patternUnits", "userSpaceOnUse").attr("patternTransform", "rotate(45)");
    pat.append("line").attr("y2", 5).attr("stroke", "#d3dbe4").attr("stroke-width", 2);
    f.g.append("rect").attr("x", x(last) - step / 2).attr("width", step).attr("height", f.ih).attr("fill", `url(#${pid})`);
  }
}
function lineChart(el, years, series, o = {}) {
  const f = frame(el, o.h || 260, o.m || { t: 12, r: 96, b: 28, l: 48 });
  const x = d3.scalePoint().domain(years).range([0, f.iw]).padding(0.3);
  const vals = series.flatMap(s => s.values.filter(v => v != null));
  const y = d3.scaleLinear().domain([o.ymin ?? 0, o.ymax ?? (d3.max(vals) || 1) * 1.08]).nice().range([f.ih, 0]);
  if (o.bands) periodBands(f, x, years, el.replace(/\W/g, ""));
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(4).tickSize(-f.iw).tickFormat(""));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4).tickFormat(o.yfmt || d3.format("~s")));
  const every = Math.max(1, Math.ceil(38 / x.step()));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`)
    .call(d3.axisBottom(x).tickValues(years.filter((_, i) => (years.length - 1 - i) % every === 0)).tickFormat(short).tickSizeOuter(0));
  if (o.mark && years.includes(o.mark)) f.g.append("line").attr("x1", x(o.mark)).attr("x2", x(o.mark)).attr("y1", 0).attr("y2", f.ih).attr("stroke", INK).attr("stroke-opacity", .25);
  const line = d3.line().defined(v => v[1] != null).x(v => x(v[0])).y(v => y(v[1])).curve(d3.curveMonotoneX);
  const labels = [];
  const partial = years[years.length - 1] === "2024/25";
  series.forEach(s => {
    const pts = years.map((yy, i) => [yy, s.values[i]]);
    const body = partial ? pts.slice(0, -1) : pts;
    f.g.append("path").attr("d", line(body)).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2).attr("stroke-dasharray", s.dash || null);
    if (partial) f.g.append("path").attr("d", d3.line().defined(v => v[1] != null).x(v => x(v[0])).y(v => y(v[1]))(pts.slice(-2)))
      .attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 1.5).attr("stroke-dasharray", "2,3").attr("stroke-opacity", .7);
    if (o.mark) { const p = pts.find(q => q[0] === o.mark); if (p && p[1] != null) f.g.append("circle").attr("cx", x(p[0])).attr("cy", y(p[1])).attr("r", 4.5).attr("fill", s.color).attr("stroke", "#fff").attr("stroke-width", 2); }
    const lp = pts.filter(p => p[1] != null).pop();
    if (lp && !o.nolabels) labels.push({ x: x(lp[0]) + 8, y: y(lp[1]) + 4, t: s.label, c: s.color });
  });
  labels.sort((a, b) => a.y - b.y);
  for (let i = 1; i < labels.length; i++) if (labels[i].y - labels[i - 1].y < 14) labels[i].y = labels[i - 1].y + 14;
  labels.forEach(l => f.g.append("text").attr("class", "lab").attr("x", l.x).attr("y", l.y).text(l.t));
  const hover = f.g.append("line").attr("y1", 0).attr("y2", f.ih).attr("stroke", MUTED).attr("stroke-dasharray", "3,3").style("opacity", 0);
  f.g.append("rect").attr("width", f.iw).attr("height", f.ih).attr("fill", "transparent")
    .on("mousemove", ev => {
      const [mx] = d3.pointer(ev);
      const i = Math.max(0, Math.min(years.length - 1, Math.round((mx - x(years[0])) / x.step())));
      hover.attr("x1", x(years[i])).attr("x2", x(years[i])).style("opacity", 1);
      showTip(ev, `<b>${years[i]}</b><br>` + series.map(s => `<span style="color:${s.color}">●</span> ${s.label}: <b>${s.values[i] == null ? "–" : (o.tfmt || fmt)(s.values[i])}</b>`).join("<br>"));
    })
    .on("mouseleave", () => { hover.style("opacity", 0); hideTip(); });
  return f;
}
function table(el, head, rows, numeric = []) {
  const t = d3.select(el).html("").append("table");
  t.append("thead").append("tr").selectAll("th").data(head).join("th").attr("class", (d, i) => numeric.includes(i) ? "num" : null).text(d => d);
  t.append("tbody").selectAll("tr").data(rows).join("tr").selectAll("td").data(r => r).join("td")
    .attr("class", (d, i) => numeric.includes(i) ? "num" : null).html(d => d);
  return t;
}
let world = null, nuts2 = null, nuts0 = null;
function europe(w, h) {
  return d3.geoConicConformal().parallels([38, 62]).rotate([-12, 0])
    .fitExtent([[8, 8], [w - 8, h - 8]], { type: "MultiPoint", coordinates: [[-10, 35.5], [31, 34.8], [33, 66], [-9, 62], [12, 70], [26, 71.4]] });
}

// ----------------------------------------------------------------- controls
function initControls() {
  const tr = d3.select("#track");
  tr.selectAll("button").data(D.years).join("button")
    .attr("aria-label", d => `Academic year ${d}`)
    .classed("lab", (d, i) => i === 0 || i === D.years.length - 1 || ["2014/15", "2020/21"].includes(d))
    .classed("part", d => d === "2024/25")
    .html(d => `<span>${short(d)}</span>`)
    .on("click", (ev, d) => { stopPlay(); setYear(d); });
  d3.select("#layer-ctl").selectAll("button").data(LAYERS).join("button")
    .attr("role", "radio").html(l => `<i style="background:${C[l]}"></i>${LNAME[l]}`)
    .on("click", (ev, l) => { state.layer = l; syncControls(); render(); });
  d3.select("#play").on("click", () => state.playing ? stopPlay() : startPlay());
  syncControls();
}
function syncControls() {
  d3.selectAll("#track button").classed("on", d => d === state.year).attr("aria-pressed", d => d === state.year);
  d3.selectAll("#layer-ctl button").classed("on", l => l === state.layer).attr("aria-checked", l => l === state.layer);
  d3.select("#year-out").text(state.year);
}
function setYear(y) { state.year = y; syncControls(); render(); }
function startPlay() {
  d3.select("#play").classed("running", true).attr("aria-label", "Pause").html('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 3h3v10H4zM9 3h3v10H9z"/></svg>');
  let i = D.years.indexOf(state.year); if (i >= D.years.length - 2) i = -1;
  state.playing = d3.interval(() => { i += 1; if (i >= D.years.length - 1) { stopPlay(); return; } setYear(D.years[i]); }, 1100);
}
function stopPlay() {
  if (state.playing) state.playing.stop();
  state.playing = null;
  d3.select("#play").classed("running", false).attr("aria-label", "Play the years").html('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5v11l9-5.5z"/></svg>');
}

// ----------------------------------------------------------------- network (hero)
function kpi(y, l) {
  const k = (D.summary.kpi[y] || {})[l] || {}, s = { participants: 0, senders: 0, receivers: 0, hei_edges: 0, short: 0 };
  Object.values(k).forEach(p => Object.keys(s).forEach(c => s[c] += p[c] || 0));
  return s;
}
function renderFacts() {
  const s = kpi(state.year, state.layer), bb = ((D.backbone[state.year] || {})[state.layer] || []).length;
  const facts = [["Participants", fmt(s.participants)], ["Sending institutions", fmt(s.senders)],
    ["Institution pairs", fmt(s.hei_edges)], ["Strongest channels shown", fmt(bb)]];
  d3.select("#facts").html(facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join(""));
  const cov = D.summary.coverage.find(r => r.academic_year === state.year && r.layer === state.layer);
  d3.select("#year-note").text(state.year === "2024/25" ? "2024/25 contains only mobility that started between June and December 2024." :
    (cov && cov.sending_missing > 0.05 ? `The source gives no organisation name for ${pct(cov.sending_missing)} of the senders in this year.` : ""));
}
async function renderMap() {
  if (!world) world = await d3.json("vendor/countries-50m.json");
  const el = d3.select("#map"); el.selectAll("*").remove();
  const w = el.node().clientWidth || 860, h = Math.max(520, Math.round(w * 0.72));
  const svg = el.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
  const proj = europe(w, h), path = d3.geoPath(proj);
  svg.append("rect").attr("width", w).attr("height", h).attr("fill", "#f9fbfd");
  const g = svg.append("g");
  g.append("path").datum(topojson.feature(world, world.objects.countries)).attr("d", path).attr("fill", LAND).attr("stroke", COAST).attr("stroke-width", .6);
  const yy = state.year, lay = state.layer;
  const edges = ((D.backbone[yy] || {})[lay] || []);
  const str = ((D.strength[yy] || {})[lay] || {});
  const pos = id => { const q = D.byId.get(id); return q && q.lat != null ? proj([q.lon, q.lat]) : null; };
  const wmax = d3.max(edges, e => e[2]) || 1;
  const eg = g.append("g").attr("fill", "none").attr("stroke", C[lay]).attr("stroke-linecap", "round");
  edges.slice().reverse().forEach(e => {
    const a = pos(e[0]), b = pos(e[1]); if (!a || !b) return;
    const mx = (a[0] + b[0]) / 2 - (b[1] - a[1]) * .14, my = (a[1] + b[1]) / 2 + (b[0] - a[0]) * .14;
    eg.append("path").attr("d", `M${a[0]},${a[1]}Q${mx},${my} ${b[0]},${b[1]}`)
      .attr("stroke-width", .35 + 2.6 * Math.sqrt(e[2] / wmax)).attr("stroke-opacity", .16 + .55 * e[2] / wmax);
  });
  const pts = Object.entries(str).map(([id, v]) => ({ id, i: v[0], o: v[1], p: pos(id) })).filter(d => d.p && d.i + d.o > 0).sort((a, b) => b.i - a.i);
  const r = d3.scaleSqrt().domain([0, d3.max(pts, d => d.i) || 1]).range([.8, 13]);
  g.append("g").selectAll("circle").data(pts).join("circle").attr("cx", d => d.p[0]).attr("cy", d => d.p[1]).attr("r", d => r(d.i))
    .attr("fill", PE).attr("fill-opacity", .55).attr("stroke", "#fff").attr("stroke-width", .6).style("cursor", "pointer")
    .on("mousemove", (ev, d) => { const q = D.byId.get(d.id); showTip(ev, `<b>${q.name}</b><br>${tc(q.city)}, ${q.country}<br>arriving <b>${fmt(d.i)}</b>, leaving <b>${fmt(d.o)}</b>`); })
    .on("mouseleave", hideTip).on("click", (ev, d) => { hideTip(); openHei(d.id); });
  const lab = g.append("g");
  pts.slice(0, 6).forEach(d => {
    const q = D.byId.get(d.id), t = shortName(q.name_en || q.name);
    lab.append("text").attr("x", d.p[0] + r(d.i) + 4).attr("y", d.p[1] + 4).attr("class", "lab").attr("stroke", "#fff").attr("stroke-width", 3).attr("paint-order", "stroke").text(t);
  });
  svg.call(d3.zoom().scaleExtent([1, 10]).on("zoom", ev => g.attr("transform", ev.transform)));
  d3.select("#map-cap").html(`${LNAME[lay]}, ${yy}: links between institutions that carry more participants than expected from the two institutions' totals (disparity filter). Circles show arriving participants. Scroll to zoom, click an institution for its profile.`);
}
function renderMultiples(el, years, getSeries, mark) {
  const box = d3.select(el).html("");
  LAYERS.forEach(l => {
    const card = box.append("div").attr("class", "mult");
    const s = getSeries(l);
    const iy = years.indexOf(mark);
    card.append("h4").html(`<i style="background:${C[l]}"></i>${LNAME[l]}`);
    card.append("div").attr("class", "v").html(`${s.main[iy] != null ? fmt(s.main[iy]) : "–"} <small>${mark}</small>`);
    const id = `${el.replace("#", "")}-${l}`;
    card.append("div").attr("id", id);
    lineChart("#" + id, years, s.series, { h: 150, bands: true, mark, nolabels: true, m: { t: 8, r: 16, b: 24, l: 40 } });
  });
}
function renderCompare() {
  const rows = [
    ["DG EAC raw records", "2014–2024", "all Key Action 1 mobility", "record; organisations as free text", "no"],
    ["UOE / Eurostat", "annual", "credit and degree mobility", "country", "no"],
    ["ETER / EHESO", "2011–2023", "arriving and leaving Erasmus students and staff", "institution-year counts, no partners", "yes"],
    ["Country networks (Breznik et al.; Batagelj)", "to 2024", "Erasmus students and staff", "country pairs", "no"],
    ["Väisänen et al. 2025", "2014–2023", "learners aged 18 or over, stays of 90 days or more", "LAU and NUTS 3 pairs", "no"],
    ["Kiss & Kosztyán 2026", "2014–2023", "Key Action 2 school-education partnerships", "record with NUTS 3", "by name and distance"],
    ["2020 release", "2008–2014", "LLP students, teachers, staff", "institution pairs", "Erasmus code, ETER, GRID"],
    ["This release", "2008–2025", "studies, traineeships, staff teaching and training; short stays included", "institution pairs by year, layer and field; NUTS 2021 and 2024", "Erasmus code, PIC, OID, ETER, ROR"]];
  const t = table("#compare", ["Data", "Period", "Mobility covered", "Unit", "Institutions identified"], rows);
  t.classed("compare", true).selectAll("tbody tr").classed("this", (d, i) => i === rows.length - 1);
}
function renderNetwork() {
  renderFacts(); renderMap();
  const T = D.summary.totals;
  renderMultiples("#multiples", D.years, l => ({ main: T[l], series: [{ label: LNAME[l], color: C[l], values: T[l].map(v => v || null) }] }), state.year);
}

// ----------------------------------------------------------------- regions
const regPairsCache = {};
async function renderRegions() {
  if (!D.regions) { d3.select("#reg-map").html('<p class="note" style="padding:20px">Regional data are not available in this build.</p>'); return; }
  if (!nuts2) [nuts2, nuts0] = await Promise.all([d3.json("vendor/nuts2_2021.json"), d3.json("vendor/nuts0_2021.json")]);
  const R = D.regions, cur = ((R.data[state.year] || {})[state.layer]) || {};
  const val = code => { const v = cur[code]; if (!v) return null;
    const [inn, out, , conc] = v;
    return state.regMetric === "in" ? inn : state.regMetric === "out" ? out : state.regMetric === "bal" ? ((inn + out) ? (inn - out) / (inn + out) : null) : conc; };
  const el = d3.select("#reg-map"); el.selectAll("*").remove();
  const w = el.node().clientWidth || 860, h = Math.max(600, Math.round(w * 0.8));
  const svg = el.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
  const proj = europe(w, h), path = d3.geoPath(proj);
  svg.append("rect").attr("width", w).attr("height", h).attr("fill", "#f9fbfd");
  if (!world) world = await d3.json("vendor/countries-50m.json");
  const g = svg.append("g");
  g.append("path").datum(topojson.feature(world, world.objects.countries)).attr("d", path).attr("fill", "#f3f5f8").attr("stroke", COAST).attr("stroke-width", .5);
  const vals = Object.keys(cur).map(val).filter(v => v != null && isFinite(v));
  let color, legend;
  if (state.regMetric === "bal") {
    const ramp = d3.interpolateRgbBasis(["#b3262a", "#ec8a7f", "#efefef", "#7fb0e6", "#1757ac"]);
    color = v => ramp((Math.max(-1, Math.min(1, v)) + 1) / 2);
    legend = { type: "div", lo: "more leaving", hi: "more arriving" };
  } else if (state.regMetric === "conc") {
    color = d3.scaleSequential([0, 1], d3.interpolateRgb("#fde6d8", "#a8410f"));
    legend = { type: "seq", fmt: pct, lo: 0, hi: 1, title: "share of arrivals at the largest institution" };
  } else {
    const max = d3.quantile(vals.sort(d3.ascending), .98) || 1;
    color = d3.scaleSequentialSqrt([0, max], d3.interpolateRgb("#e3eefb", "#0e3d7e")).clamp(true);
    legend = { type: "seq", fmt: d3.format(".2~s"), lo: 0, hi: max, title: state.regMetric === "in" ? "arriving participants" : "leaving participants" };
  }
  g.append("g").selectAll("path").data(nuts2.features).join("path").attr("d", path)
    .attr("fill", d => { const v = val(d.properties.id); return v == null || !isFinite(v) ? "#f7f8fa" : color(v); })
    .attr("stroke", d => d.properties.id === state.region ? INK : "#fff").attr("stroke-width", d => d.properties.id === state.region ? 1.6 : .5)
    .style("cursor", "pointer")
    .on("mousemove", (ev, d) => { const v = cur[d.properties.id];
      showTip(ev, `<b>${d.properties.na}</b> (${d.properties.id})<br>` + (v ? `arriving <b>${fmt(v[0])}</b>, leaving <b>${fmt(v[1])}</b><br>institutions active: ${fmt(v[2])}` : "no participants in this year and layer")); })
    .on("mouseleave", hideTip).on("click", (ev, d) => { state.region = d.properties.id; renderRegions(); });
  g.append("path").datum({ type: "FeatureCollection", features: nuts0.features }).attr("d", path).attr("fill", "none").attr("stroke", "#9fb0c2").attr("stroke-width", .7);
  svg.call(d3.zoom().scaleExtent([1, 10]).on("zoom", ev => g.attr("transform", ev.transform)));
  drawLegend("#reg-legend", color, legend);
  renderRegionSide(cur);
}
function drawLegend(el, color, lg) {
  const box = d3.select(el).html(""), w = 260, h = 34;
  const svg = box.append("svg").attr("viewBox", `0 0 ${w} ${h}`).attr("width", w);
  const id = "lg" + Math.random().toString(36).slice(2, 7);
  const grad = svg.append("defs").append("linearGradient").attr("id", id);
  d3.range(0, 1.01, .1).forEach(t => grad.append("stop").attr("offset", t).attr("stop-color",
    lg.type === "div" ? color(t * 2 - 1) : color(lg.lo + t * (lg.hi - lg.lo))));
  svg.append("rect").attr("x", 0).attr("y", 4).attr("width", w).attr("height", 10).attr("rx", 2).attr("fill", `url(#${id})`);
  const lo = lg.type === "div" ? lg.lo : lg.fmt(lg.lo), hi = lg.type === "div" ? lg.hi : lg.fmt(lg.hi);
  svg.append("text").attr("class", "lab2").attr("x", 0).attr("y", 28).text(lo);
  svg.append("text").attr("class", "lab2").attr("x", w).attr("y", 28).attr("text-anchor", "end").text(hi);
  if (lg.title) svg.append("text").attr("class", "lab2").attr("x", w / 2).attr("y", 28).attr("text-anchor", "middle").text(lg.title);
}
async function renderRegionSide(cur) {
  const side = d3.select("#reg-side");
  const code = state.region;
  if (!code) { side.html(`<h3>Choose a region</h3><p class="small-prose">The panel lists the partner regions and the institutions behind the regional totals. Regional figures include organisations that could not be linked to a register, placed at their city.</p>`); return; }
  const f = nuts2.features.find(d => d.properties.id === code), v = cur[code];
  const name = f ? f.properties.na : code;
  if (!regPairsCache[state.year]) regPairsCache[state.year] = await d3.json(`data/regpairs/${state.year.replace("/", "-")}.json`).catch(() => ({}));
  const pairs = (((regPairsCache[state.year] || {})[state.layer] || {})[code]) || { o: [], i: [] };
  const OUTER = { ES70: "Canarias", FRY1: "Guadeloupe", FRY2: "Martinique", FRY3: "Guyane", FRY4: "La Réunion", FRY5: "Mayotte" };
  const nm = c => { const q = nuts2.features.find(d => d.properties.id === c); return q ? q.properties.na : (OUTER[c] || c); };
  const bars = (list, title) => { if (!list.length) return ""; const mx = d3.max(list, d => d[1]);
    return `<h3 style="margin-top:16px;font-size:15px">${title}</h3><div class="bars">` + list.map(([c, n]) =>
      `<div><span>${nm(c)}<span class="b" style="width:${(100 * n / mx).toFixed(1)}%"></span></span><b style="text-align:right">${fmt(n)}</b></div>`).join("") + "</div>"; };
  const str = ((D.strength[state.year] || {})[state.layer]) || {};
  const inst = D.heis.filter(h => h.nuts2_2021 === code).map(h => ({ h, s: str[h.node_id] || [0, 0] })).filter(d => d.s[0] + d.s[1] > 0)
    .sort((a, b) => (b.s[0] + b.s[1]) - (a.s[0] + a.s[1])).slice(0, 8);
  side.html(`<h3>${name}</h3><div class="meta">${code}, ${LNAME[state.layer]}, ${state.year}</div>` +
    (v ? `<dl class="facts"><div><dt>Arriving</dt><dd>${fmt(v[0])}</dd></div><div><dt>Leaving</dt><dd>${fmt(v[1])}</dd></div></dl>` : `<p class="small-prose">No participants in this year and layer.</p>`) +
    bars(pairs.i, "Where arrivals come from") + bars(pairs.o, "Where participants go") +
    (inst.length ? `<h3 style="margin-top:16px;font-size:15px">Institutions</h3><div class="bars">` + inst.map(d =>
      `<div><a href="#" data-id="${d.h.node_id}">${shortName(d.h.name_en || d.h.name)}</a><b style="text-align:right">${fmt(d.s[0] + d.s[1])}</b></div>`).join("") + "</div>" : ""));
  side.selectAll("a[data-id]").on("click", function (ev) { ev.preventDefault(); openHei(this.dataset.id); });
}

// ----------------------------------------------------------------- layers
function renderLayers() {
  const M = D.multilayer; if (!M) return;
  const ly = M.lead.map(r => r.academic_year), last = M.lead[M.lead.length - 1];
  d3.select("#tx-lead").html(`For institution pairs with no student flow in the previous two years, a staff exchange in the previous year made a new student link <b>${d3.format(".0f")(last.lift)} times</b> as likely in ${last.academic_year}; <b>${pct(last.share_new_links_after_staff_link)}</b> of the new student links followed a staff exchange. The association does not by itself prove that staff visits cause student flows.`);
  lineChart("#ch-lead", ly, [{ label: "times as likely", color: C.STA, values: M.lead.map(r => r.lift) }], { h: 230, yfmt: d3.format(".0f"), tfmt: d3.format(".1f"), m: { t: 12, r: 104, b: 28, l: 40 }, mark: ly.includes(state.year) ? state.year : null });
  const py = M.persistence.map(r => r.academic_year), lp = M.persistence[M.persistence.length - 1];
  d3.select("#tx-persist").html(`Share of student links still active in the following year. In ${lp.academic_year}, <b>${pct(lp.persist_with_staff)}</b> of the links with a parallel staff link continued, against <b>${pct(lp.persist_without_staff)}</b> without one.`);
  lineChart("#ch-persist2", py, [{ label: "with staff link", color: C.STA, values: M.persistence.map(r => r.persist_with_staff) },
    { label: "student link only", color: C.SMS, values: M.persistence.map(r => r.persist_without_staff), dash: "5,3" }],
    { h: 230, ymin: .3, ymax: .85, yfmt: pct, tfmt: pct1, m: { t: 12, r: 120, b: 28, l: 44 }, mark: py.includes(state.year) ? state.year : null });
  // overlap heat strip
  const ov = M.overlap, pairs = [...new Set(ov.map(r => r.layer_a + "–" + r.layer_b))], oy = [...new Set(ov.map(r => r.academic_year))];
  const f = frame("#ch-overlap", 34 + pairs.length * 26, { t: 6, r: 8, b: 26, l: 74 });
  const x = d3.scaleBand().domain(oy).range([0, f.iw]).padding(.06), y = d3.scaleBand().domain(pairs).range([0, f.ih]).padding(.1);
  const col = d3.scaleSequential([0, d3.max(ov, r => r.jaccard)], d3.interpolateRgb("#eef4fb", "#0f4a96"));
  f.g.selectAll("rect").data(ov).join("rect").attr("x", r => x(r.academic_year)).attr("y", r => y(r.layer_a + "–" + r.layer_b))
    .attr("width", x.bandwidth()).attr("height", y.bandwidth()).attr("rx", 2).attr("fill", r => col(r.jaccard))
    .attr("stroke", r => r.academic_year === state.year ? INK : null)
    .on("mousemove", (ev, r) => showTip(ev, `<b>${r.layer_a} and ${r.layer_b}</b>, ${r.academic_year}<br>${fmt(r.pairs_both)} pairs in both layers<br>Jaccard <b>${r.jaccard.toFixed(3)}</b>`)).on("mouseleave", hideTip);
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).tickSize(0)).select(".domain").remove();
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickValues(oy.filter((_, i) => i % 3 === 0)).tickFormat(short).tickSize(0)).select(".domain").remove();
  // participation scatter
  const P = (M.participation[state.year] || M.participation[M.years[M.years.length - 1]]) || [];
  const share = P.length ? P.filter(d => d[2] >= .5).length / P.length : 0;
  d3.select("#tx-part").html(`Multiplex participation is 0 for an institution active in one layer only and 1 when its participants are spread evenly over the four. In ${state.year}, <b>${pct(share)}</b> of the institutions with at least 20 participants scored 0.5 or more.`);
  const g2 = frame("#ch-part", 260, { t: 12, r: 16, b: 34, l: 44 });
  const xs = d3.scaleLog().domain([20, d3.max(P, d => d[1]) || 100]).range([0, g2.iw]).nice(), ys = d3.scaleLinear().domain([0, 1]).range([g2.ih, 0]);
  g2.g.append("g").attr("class", "grid").call(d3.axisLeft(ys).ticks(4).tickSize(-g2.iw).tickFormat(""));
  g2.g.append("g").attr("class", "axis").call(d3.axisLeft(ys).ticks(4));
  g2.g.append("g").attr("class", "axis").attr("transform", `translate(0,${g2.ih})`).call(d3.axisBottom(xs).ticks(5, "~s"));
  g2.g.append("text").attr("class", "lab2").attr("x", g2.iw).attr("y", g2.ih + 30).attr("text-anchor", "end").text("participants (all layers, log scale)");
  g2.g.append("g").selectAll("circle").data(P).join("circle").attr("cx", d => xs(Math.max(20, d[1]))).attr("cy", d => ys(d[2])).attr("r", 2.6)
    .attr("fill", PE).attr("fill-opacity", .45).style("cursor", "pointer")
    .on("mousemove", (ev, d) => { const q = D.byId.get(d[0]); showTip(ev, `<b>${q ? q.name : d[0]}</b><br>${fmt(d[1])} participants<br>participation ${d[2].toFixed(2)}`); })
    .on("mouseleave", hideTip).on("click", (ev, d) => { if (D.byId.get(d[0])) openHei(d[0]); });
}

// ----------------------------------------------------------------- institutions
async function profile(id) {
  const h = D.byId.get(id); if (!h) return null;
  if (!D.profiles[h.country]) D.profiles[h.country] = await d3.json(`data/hei/${h.country}.json`);
  return D.profiles[h.country][id];
}
function openHei(id) { state.hei = id; switchTab("institutions"); }
async function renderHei() {
  const id = state.hei, h = D.byId.get(id), p = await profile(id);
  if (id !== state.hei || !h || !p) return;
  const a = p.a || {};
  const ids = [a.code ? `Erasmus code ${a.code}` : null, a.eter ? `ETER ${a.eter}` : null,
    a.ror ? `<a href="${a.ror}" target="_blank" rel="noopener">ROR</a>` : null, h.nuts2_2021 ? `NUTS 2 ${h.nuts2_2021}` : null,
    a.web ? `<a href="${/^http/.test(a.web) ? a.web : "https://" + a.web}" target="_blank" rel="noopener">Website</a>` : null].filter(Boolean);
  d3.select("#hei-head").html(`<h3>${h.name}</h3><div class="meta">${h.name_en && h.name_en !== h.name ? `<span>${h.name_en}</span>` : ""}<span>${tc(h.city)}, ${h.country}</span>${ids.map(t => `<span>${t}</span>`).join("")}
    ${a.alliance ? `<span class="tag">European Universities alliance: ${a.alliance}</span>` : ""}${a.kekva ? `<span class="tag">KEKVA university</span>` : ""}</div>`);
  const empty = D.years.map(() => 0);
  const box = d3.select("#hei-mult").html("");
  d3.select("#hei-key").html(`<svg width="26" height="8"><line x1="0" x2="26" y1="4" y2="4" stroke="${MUTED}" stroke-width="2"/></svg> leaving <svg width="26" height="8" style="margin-left:14px"><line x1="0" x2="26" y1="4" y2="4" stroke="${MUTED}" stroke-width="2" stroke-dasharray="4,3"/></svg> arriving`);
  LAYERS.forEach(l => {
    const s = p.s[l] || { out: empty, in: empty };
    const card = box.append("div").attr("class", "mult");
    card.append("h4").html(`<i style="background:${C[l]}"></i>${LNAME[l]}`);
    const idd = "hm-" + l; card.append("div").attr("id", idd);
    lineChart("#" + idd, D.years, [{ label: "leaving", color: C[l], values: s.out }, { label: "arriving", color: MUTED, values: s.in, dash: "4,3" }],
      { h: 140, bands: true, mark: state.year, nolabels: true, m: { t: 8, r: 16, b: 24, l: 36 } });
  });
  table("#tb-partners", ["Partner", "Country", "Sent", "Received"],
    p.p.filter(([pid]) => !pid.startsWith("UNK:")).map(([pid, v]) => {
      const q = D.byId.get(pid);
      if (q) return [`<a href="#" data-id="${pid}">${q.name}</a>`, q.country, fmt(v[0]), fmt(v[1])];
      const [cc, city, nm] = pid.replace(/^U:/, "").split("|");
      return [`${nm} <span class="lab2">(${(city || "").toLowerCase()}, not in a register)</span>`, cc, fmt(v[0]), fmt(v[1])];
    }), [2, 3]);
  d3.selectAll("#tb-partners a[data-id]").on("click", function (ev) { ev.preventDefault(); openHei(this.dataset.id); });
}
function initSearch() {
  const q = d3.select("#q"), ul = d3.select("#q-res");
  const idx = D.heis.map(h => ({ h, k: norm([h.name, h.name_en, h.city, h.erasmus_code, h.eter_id].join(" ")) }));
  let res = [], sel = -1;
  const pick = r => { ul.style("display", "none"); q.property("value", r.h.name); openHei(r.h.node_id); };
  q.on("input", () => {
    const t = norm(q.property("value")).trim(); sel = -1;
    if (t.length < 2) { ul.style("display", "none"); return; }
    const parts = t.split(/\s+/);
    res = idx.filter(r => parts.every(p => r.k.includes(p))).sort((a, b) => b.h.tot - a.h.tot).slice(0, 12);
    ul.style("display", res.length ? "block" : "none").selectAll("li").data(res).join("li").attr("role", "option")
      .html(r => `${r.h.name}<small>${tc(r.h.city)}, ${r.h.country}, ${fmt(r.h.tot)} participants</small>`).on("click", (ev, r) => pick(r));
  }).on("keydown", ev => {
    if (!res.length) return;
    if (ev.key === "ArrowDown") sel = Math.min(res.length - 1, sel + 1); else if (ev.key === "ArrowUp") sel = Math.max(0, sel - 1);
    else if (ev.key === "Enter" && sel >= 0) { pick(res[sel]); return; } else return;
    ev.preventDefault(); ul.selectAll("li").classed("on", (d, i) => i === sel);
  });
}

// ----------------------------------------------------------------- countries
function renderCountries() {
  const fl = ((D.cflows[state.year] || {})[state.layer] || []);
  const all = new Map(); fl.forEach(d => { all.set(d[0], (all.get(d[0]) || 0) + d[2]); all.set(d[1], (all.get(d[1]) || 0) + d[2]); });
  const top = [...all.entries()].filter(d => d[0] !== "??").sort((a, b) => b[1] - a[1]).slice(0, 24).map(d => d[0]);
  const m = new Map(fl.map(d => [d[0] + ">" + d[1], d[2]]));
  const f = frame("#ch-matrix", 600, { t: 30, r: 8, b: 8, l: 34 });
  const cs = Math.min(f.iw, f.ih) / top.length;
  const vmax = d3.max(top.flatMap(a => top.map(b => a === b ? 0 : (m.get(a + ">" + b) || 0)))) || 1;
  const col = d3.scaleSequentialLog([1, vmax], d3.interpolateRgb("#e8f0fa", "#0e3d7e"));
  top.forEach((a, i) => {
    f.g.append("text").attr("class", "lab2").attr("x", -6).attr("y", i * cs + cs / 2 + 4).attr("text-anchor", "end").text(a);
    f.g.append("text").attr("class", "lab2").attr("x", i * cs + cs / 2).attr("y", -8).attr("text-anchor", "middle").text(a);
    top.forEach((b, j) => {
      const v = m.get(a + ">" + b) || 0;
      f.g.append("rect").attr("x", j * cs + 1).attr("y", i * cs + 1).attr("width", cs - 2).attr("height", cs - 2).attr("rx", 2)
        .attr("fill", a === b ? "#f3f5f8" : (v ? col(Math.max(1, v)) : "#fafbfc"))
        .on("mousemove", ev => showTip(ev, `<b>${a} to ${b}</b><br>${fmt(v)} participants`)).on("mouseleave", hideTip);
    });
  });
  const sel = d3.select("#f-country");
  if (!sel.selectAll("option").size()) {
    const cc = [...new Set(D.heis.map(h => h.country))].sort();
    sel.selectAll("option").data(cc).join("option").attr("value", d => d).text(d => d);
    sel.property("value", state.country).on("change", () => { state.country = sel.property("value"); renderCountry(); });
  }
  renderCountry();
}
function renderCountry() {
  const cc = state.country, l = state.layer, out = [], inn = [];
  D.years.forEach(y => { const fl = ((D.cflows[y] || {})[l] || []);
    out.push(d3.sum(fl.filter(d => d[0] === cc), d => d[2]) || null); inn.push(d3.sum(fl.filter(d => d[1] === cc), d => d[2]) || null); });
  lineChart("#ch-country", D.years, [{ label: "leaving", color: C[l], values: out }, { label: "arriving", color: MUTED, values: inn, dash: "5,3" }],
    { h: 260, bands: true, mark: state.year, m: { t: 12, r: 70, b: 28, l: 48 } });
}

// ----------------------------------------------------------------- changes
function eventChart(el, series, o) {
  const f = frame(el, 260, { t: 12, r: 150, b: 30, l: 50 });
  const xs = [...new Set(series.flatMap(s => s.pts.map(p => p[0])))].sort((a, b) => a - b);
  const x = d3.scalePoint().domain(xs).range([0, f.iw]).padding(.4);
  const all = series.flatMap(s => s.pts.flatMap(p => [p[1], p[2], p[3]]));
  const y = d3.scaleLinear().domain([Math.max(-1, d3.min(all)), Math.min(o.ymax || 3, d3.max(all))]).nice().range([f.ih, 0]);
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(sgn));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickFormat(o.xfmt || (d => d)));
  f.g.append("line").attr("x2", f.iw).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", MUTED);
  series.forEach((s, si) => {
    const off = (si - (series.length - 1) / 2) * 5;
    s.pts.forEach(p => {
      f.g.append("line").attr("x1", x(p[0]) + off).attr("x2", x(p[0]) + off).attr("y1", y(Math.max(y.domain()[0], p[2]))).attr("y2", y(Math.min(y.domain()[1], p[3]))).attr("stroke", s.color).attr("stroke-width", 1.5);
      f.g.append("circle").attr("cx", x(p[0]) + off).attr("cy", y(Math.min(y.domain()[1], p[1]))).attr("r", 4).attr("fill", s.color).attr("stroke", "#fff")
        .on("mousemove", ev => showTip(ev, `<b>${s.label}</b>, ${o.xfmt ? o.xfmt(p[0]) : p[0]}<br>change <b>${sgn(p[1])}</b><br>95% interval ${sgn(p[2])} to ${sgn(p[3])}`)).on("mouseleave", hideTip);
    });
    f.g.append("circle").attr("cx", f.iw + 12).attr("cy", 10 + si * 18).attr("r", 4).attr("fill", s.color);
    f.g.append("text").attr("class", "lab").attr("x", f.iw + 20).attr("y", 14 + si * 18).text(s.label);
  });
  if (o.vline != null) f.g.append("line").attr("x1", x(o.vline) + x.step() / 2).attr("x2", x(o.vline) + x.step() / 2).attr("y2", f.ih).attr("stroke", MUTED).attr("stroke-dasharray", "3,3");
}
const ci = (b, se) => [Math.exp(b) - 1, Math.exp(b - 1.96 * se) - 1, Math.exp(b + 1.96 * se) - 1];
function renderChanges() {
  const F = D.focus;
  const per = F.persistence.filter(r => D.years.indexOf(r.y2) === D.years.indexOf(r.y1) + 1);
  const f = frame("#ch-persist", 240, { t: 12, r: 12, b: 30, l: 44 });
  const x = d3.scaleBand().domain(per.map(r => r.y2)).range([0, f.iw]).padding(.25), y = d3.scaleLinear().domain([0, .6]).range([f.ih, 0]);
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(4).tickSize(-f.iw).tickFormat(""));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickValues(per.map(r => r.y2).filter((_, i) => i % 2 === 0)).tickFormat(short));
  f.g.selectAll(null).data(per).join("rect").attr("x", r => x(r.y2)).attr("width", x.bandwidth()).attr("y", r => y(r.jaccard)).attr("height", r => f.ih - y(r.jaccard)).attr("rx", 2)
    .attr("fill", r => ["2020/21", "2021/22"].includes(r.y2) ? "#c8553d" : (r.y2 === "2014/15" ? C.STT : C.SMS))
    .on("mousemove", (ev, r) => showTip(ev, `<b>${r.y1} to ${r.y2}</b><br>Jaccard ${r.jaccard.toFixed(3)}<br>pairs kept ${pct(r.share_y1_edges_kept)}`)).on("mouseleave", hideTip);
  const cv = F.covid;
  d3.select("#tx-covid").html(`2020/21 against 2018/19: students (studies) <b>${pct(cv.SMS.drop_2020_21_vs_2018_19)}</b>, staff teaching <b>${pct(cv.STA.drop_2020_21_vs_2018_19)}</b>. 2023/24 against 2018/19: students <b>${sgn(cv.SMS.change_2023_24_vs_2018_19)}</b>, staff training <b>${sgn(cv.STT.change_2023_24_vs_2018_19)}</b>.`);
  const de = F.destinations;
  lineChart("#ch-dest", de.academic_year, [["UK", C.SMS], ["IE", C.STA], ["NL", C.SMT], ["MT", C.STT]].map(([k, c]) => ({ label: k, color: c, values: de[k] })),
    { h: 240, yfmt: d3.format(".0%"), tfmt: pct1, m: { t: 12, r: 44, b: 28, l: 44 } });
  const al = F.alliances;
  eventChart("#ch-alli", ["SMS", "STA"].map(l => ({ label: l === "SMS" ? "students" : "teaching staff", color: C[l],
    pts: [[-1, 0, 0, 0], ...Object.entries(al[l].event).map(([k, v]) => [+k, ...ci(v[0], v[1])])].sort((a, b) => a[0] - b[0]) })), { xfmt: d => (d > 0 ? "+" : "") + d, vline: -1, ymax: 7 });
  d3.select("#tx-alli").html(`Years relative to joining. Average change after joining: students <b>${sgn(Math.exp(al.SMS.beta) - 1)}</b>, teaching staff <b>${sgn(Math.exp(al.STA.beta) - 1)}</b>, for ${fmt(al.SMS.same_alliance_pairs)} same-alliance pairs.`);
  const kk = F.kekva;
  eventChart("#ch-kekva", [["SMS_out", "students leaving", C.SMS], ["STA_out", "teaching staff leaving", C.STA], ["SMS_in", "students arriving", C.SMT]].map(([k, lab, c]) => ({
    label: lab, color: c, pts: [[2022, 0, 0, 0], ...Object.entries(kk[k].event).map(([yy, v]) => [+yy, ...ci(v[0], v[1])])].sort((a, b) => a[0] - b[0]) })),
    { xfmt: d => `${String(d).slice(2)}/${String(d + 1).slice(2)}`, vline: 2022, ymax: 1.2 });
}

// ----------------------------------------------------------------- data
function renderData() {
  const rows = D.summary.coverage.filter(r => r.layer === state.layer);
  const f = frame("#ch-cov", 240, { t: 12, r: 140, b: 28, l: 44 });
  const x = d3.scaleBand().domain(rows.map(r => r.academic_year)).range([0, f.iw]).padding(.18), y = d3.scaleLinear().domain([0, 1]).range([f.ih, 0]);
  const keys = [["sending_resolved", PE, "linked to an institution"], ["sending_unresolved", "#9cc0e8", "name not linked"], ["sending_missing", "#d6dde5", "name missing"]];
  rows.forEach(r => { let acc = 0; keys.forEach(([k, c]) => { const v = r[k] || 0;
    f.g.append("rect").attr("x", x(r.academic_year)).attr("width", x.bandwidth()).attr("y", y(acc + v) + 1).attr("height", Math.max(0, y(acc) - y(acc + v) - 1)).attr("fill", c)
      .on("mousemove", ev => showTip(ev, `<b>${r.academic_year}</b><br>${keys.map(([kk, , l]) => `${l}: ${pct1(r[kk] || 0)}`).join("<br>")}`)).on("mouseleave", hideTip);
    acc += v; }); });
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4).tickFormat(pct));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickValues(rows.map(r => r.academic_year).filter((_, i) => i % 2 === 0)).tickFormat(short));
  keys.forEach(([, c, l], i) => { f.g.append("rect").attr("x", f.iw + 12).attr("y", i * 18).attr("width", 10).attr("height", 10).attr("rx", 2).attr("fill", c);
    f.g.append("text").attr("class", "lab2").attr("x", f.iw + 28).attr("y", i * 18 + 9).text(l); });
  const lab = { out_SMS: "Students leaving (studies)", in_SMS: "Students arriving (studies)", out_staff: "Staff leaving", in_staff: "Staff arriving", out_SMT: "Trainees leaving" };
  table("#tb-val", ["Measure", "Institution-years", "Pearson (log)", "Spearman", "Median ratio", "Within ±20%"],
    D.summary.validation.filter(r => r.years === "all").map(r => [lab[r.ours] || r.ours, fmt(r.n), r.pearson_log?.toFixed(2), r.spearman?.toFixed(2), r.median_ratio_ge10?.toFixed(2), pct(r.share_within_20pct_ge10 || 0)]), [1, 2, 3, 4, 5]);
  if (D.summary.doi) d3.select("#doi-link").attr("href", "https://doi.org/" + D.summary.doi).text("Zenodo, doi:" + D.summary.doi);
}

// ----------------------------------------------------------------- wiring
function switchTab(t) {
  state.tab = t;
  d3.selectAll(".tabs button").classed("on", function () { return this.dataset.tab === t; }).attr("aria-current", function () { return this.dataset.tab === t ? "page" : null; });
  d3.selectAll(".panel").classed("on", false); d3.select("#tab-" + t).classed("on", true);
  if (location.hash !== "#" + t) history.replaceState(null, "", "#" + t);
  render();
}
function render() {
  hideTip();
  if (state.tab === "network") renderNetwork();
  if (state.tab === "regions") renderRegions();
  if (state.tab === "layers") renderLayers();
  if (state.tab === "institutions" && state.hei) renderHei();
  if (state.tab === "countries") renderCountries();
  if (state.tab === "changes") renderChanges();
  if (state.tab === "data") renderData();
}
function init() {
  initControls(); initSearch(); renderCompare();
  d3.selectAll(".tabs button").on("click", function () { switchTab(this.dataset.tab); });
  d3.selectAll("#reg-metric button").on("click", function () { state.regMetric = this.dataset.m; d3.selectAll("#reg-metric button").classed("on", function () { return this.dataset.m === state.regMetric; }); renderRegions(); });
  const pe = D.heis.find(h => h.erasmus_code === "HU VESZPRE01");
  state.hei = pe ? pe.node_id : D.heis[0].node_id;
  let t; addEventListener("resize", () => { clearTimeout(t); t = setTimeout(render, 200); });
  const TABS = ["network", "regions", "layers", "institutions", "countries", "changes", "data"];
  addEventListener("hashchange", () => { const k = location.hash.replace("#", ""); if (TABS.includes(k) && k !== state.tab) switchTab(k); });
  const h = location.hash.replace("#", "");
  switchTab(TABS.includes(h) ? h : "network");
}
load();
})();
