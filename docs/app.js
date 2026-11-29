/* Erasmus mobility network dashboard - plain D3, data in ./data */
(() => {
const C = { SMS: "#2a6db0", SMT: "#f47230", STA: "#00b894", STT: "#f2a600" };
const LNAME = { SMS: "Student mobility for studies", SMT: "Student traineeships", STA: "Staff teaching", STT: "Staff training" };
const PE = "#285780";
const fmt = d3.format(","), pct = d3.format(".0%"), pct1 = d3.format(".1%");
const state = { year: null, layer: "SMS", dim: "all", tab: "overview", hei: null, country: "HU" };
const D = {};
const tip = d3.select("#tip");
const showTip = (ev, html) => { tip.html(html).style("opacity", 1).style("left", Math.min(ev.clientX + 14, innerWidth - 330) + "px").style("top", (ev.clientY + 12) + "px"); };
const hideTip = () => tip.style("opacity", 0);
const short = y => y.slice(2);
const norm = s => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

async function load() {
  const [summary, cols, heis, strength, backbone, cflows, focus] = await Promise.all(
    ["summary", "heis_columns", "heis", "strength", "backbone", "country_flows", "focus"].map(n => d3.json(`data/${n}.json`)));
  Object.assign(D, { summary, strength, backbone, cflows, focus });
  D.heis = heis.map(r => Object.fromEntries(cols.map((c, i) => [c, r[i]])));
  D.byId = new Map(D.heis.map(h => [h.node_id, h]));
  D.profiles = {};
  D.years = summary.years;
  state.year = D.years[D.years.length - 2];
  init();
}

// ------------------------------------------------------------------ helpers
function frame(el, h, m = { t: 14, r: 120, b: 30, l: 56 }) {
  const node = d3.select(el); node.selectAll("*").remove();
  const w = Math.max(320, node.node().clientWidth || 600);
  const svg = node.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
  return { svg, w, h, m, iw: w - m.l - m.r, ih: h - m.t - m.b, g: svg.append("g").attr("transform", `translate(${m.l},${m.t})`) };
}

function lineChart(el, years, series, o = {}) {
  const f = frame(el, o.h || 320, o.m);
  const x = d3.scalePoint().domain(years).range([0, f.iw]).padding(0.3);
  const ymax = d3.max(series, s => d3.max(s.values, v => v == null ? 0 : v)) || 1;
  const y = (o.ylog ? d3.scaleLinear() : d3.scaleLinear()).domain([o.ymin ?? 0, o.ymax ?? ymax * 1.08]).nice().range([f.ih, 0]);
  if (o.bands) {
    const i14 = years.indexOf("2014/15"), i21 = years.indexOf("2021/22"), step = x.step();
    if (i14 > 0) f.g.append("rect").attr("x", 0).attr("width", x(years[i14]) - step / 2).attr("height", f.ih).attr("fill", "#f3f6fa");
    if (i21 > 0) f.g.append("rect").attr("x", x(years[i21]) - step / 2).attr("width", f.iw - x(years[i21]) + step / 2).attr("height", f.ih).attr("fill", "#f3f6fa");
    const last = years[years.length - 1];
    const pat = f.svg.append("defs").append("pattern").attr("id", "hatch" + el.replace("#", "")).attr("width", 6).attr("height", 6).attr("patternUnits", "userSpaceOnUse").attr("patternTransform", "rotate(45)");
    pat.append("line").attr("x1", 0).attr("y1", 0).attr("x2", 0).attr("y2", 6).attr("stroke", "#d5dbe2").attr("stroke-width", 2);
    f.g.append("rect").attr("x", x(last) - step / 2).attr("width", step).attr("height", f.ih).attr("fill", `url(#hatch${el.replace("#", "")})`);
  }
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(o.yfmt || d3.format("~s")));
  const every = Math.ceil(36 / x.step());
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`)
    .call(d3.axisBottom(x).tickValues(years.filter((_, i) => i % every === 0 || i === years.length - 1)).tickFormat(short));
  const labels = [];
  const line = d3.line().defined(v => v[1] != null).x(v => x(v[0])).y(v => y(v[1]));
  series.forEach(s => {
    const pts = years.map((yy, i) => [yy, s.values[i]]);
    f.g.append("path").attr("d", line(pts)).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2).attr("stroke-dasharray", s.dash || null);
    f.g.selectAll(null).data(pts.filter(p => p[1] != null)).join("circle").attr("cx", p => x(p[0])).attr("cy", p => y(p[1])).attr("r", 3).attr("fill", s.color).attr("stroke", "#fff").attr("stroke-width", 1);
    const lastp = pts.filter(p => p[1] != null).pop();
    if (lastp && !o.nolabels) labels.push({ x: x(lastp[0]) + 8, y: y(lastp[1]) + 4, t: s.label });
  });
  labels.sort((a, b) => a.y - b.y);
  for (let i = 1; i < labels.length; i++) if (labels[i].y - labels[i - 1].y < 13) labels[i].y = labels[i - 1].y + 13;
  labels.forEach(l => f.g.append("text").attr("class", "lab").attr("x", l.x).attr("y", l.y).text(l.t));
  if (o.marks) o.marks.forEach(([yy, t], k) => {
    if (!years.includes(yy)) return;
    const top = 6 + k * 14;
    f.g.append("line").attr("x1", x(yy)).attr("x2", x(yy)).attr("y1", top + 4).attr("y2", f.ih).attr("stroke", "#c3cad2").attr("stroke-dasharray", "2,3");
    f.g.append("text").attr("class", "lab2").attr("x", x(yy) - 4).attr("y", top).attr("text-anchor", "end").text(t);
  });
  // crosshair + tooltip
  const hover = f.g.append("line").attr("y1", 0).attr("y2", f.ih).attr("stroke", "#9aa4ae").attr("stroke-dasharray", "3,3").style("opacity", 0);
  f.g.append("rect").attr("width", f.iw).attr("height", f.ih).attr("fill", "transparent")
    .on("mousemove", ev => {
      const [mx] = d3.pointer(ev); const i = Math.max(0, Math.min(years.length - 1, Math.round((mx - x(years[0])) / x.step())));
      hover.attr("x1", x(years[i])).attr("x2", x(years[i])).style("opacity", 1);
      showTip(ev, `<b>${years[i]}</b><br>` + series.map(s => `<span style="color:${s.color}">●</span> ${s.label}: <b>${s.values[i] == null ? "–" : (o.tfmt || fmt)(s.values[i])}</b>`).join("<br>"));
    })
    .on("mouseleave", () => { hover.style("opacity", 0); hideTip(); });
  return f;
}

function table(el, head, rows) {
  const t = d3.select(el).html("").append("table");
  t.append("thead").append("tr").selectAll("th").data(head).join("th").text(d => d);
  t.append("tbody").selectAll("tr").data(rows).join("tr").selectAll("td").data(r => r).join("td").html(d => d);
}

// ------------------------------------------------------------------ KPI tiles & filters
function kpiFor(y, l, dim) {
  const k = (D.summary.kpi[y] || {})[l] || {};
  const parts = dim === "all" ? Object.values(k) : (k[dim] ? [k[dim]] : []);
  const s = { participants: 0, senders: 0, receivers: 0, hei_edges: 0, female: 0, short: 0 };
  parts.forEach(p => Object.keys(s).forEach(c => s[c] += p[c]));
  return s;
}
function renderKPIs() {
  const s = kpiFor(state.year, state.layer, state.dim);
  const cov = D.summary.coverage.find(r => r.academic_year === state.year && r.layer === state.layer);
  const tiles = [[fmt(s.participants), `participants · ${state.layer} · ${state.year}`],
    [fmt(s.senders), "sending institutions (resolved)"], [fmt(s.receivers), "receiving institutions (resolved)"],
    [fmt(s.hei_edges), "institution pairs with flow"],
    [cov ? pct(cov.sending_resolved) : "–", "senders resolved to an institution"]];
  d3.select("#kpis").html(tiles.map(([v, l]) => `<div class="kpi"><div class="v">${v}</div><div class="l">${l}</div></div>`).join(""));
  const note = state.year === D.years[D.years.length - 1] ? "2024/25 is incomplete: only mobility starting June–December 2024 is in the source." :
    (cov && cov.sending_missing > 0.05 ? `Organisation names are missing for ${pct(cov.sending_missing)} of senders in this year.` : "");
  d3.select("#f-note").text(note);
}

// ------------------------------------------------------------------ overview
function renderOverview() {
  const Y = D.years, T = D.summary.totals;
  lineChart("#ch-totals", Y, Object.keys(C).map(k => ({ label: LNAME[k], color: C[k], values: T[k].map(v => v || null) })),
    { bands: true, h: 340, m: { t: 14, r: 210, b: 30, l: 56 }, marks: [["2020/21", "COVID-19"], ["2022/23", "UK exit"], ["2023/24", "KEKVA measure"]] });
  table("#tb-totals", ["Academic year", ...Object.keys(C), "International", "Short SMS"],
    Y.map((y, i) => [y, ...Object.keys(C).map(k => fmt(T[k][i])), pct1(D.summary.international_share[i]), pct1(D.summary.sms_short_share[i])]));
  lineChart("#ch-short", Y, [{ label: "SMS < 60 days", color: C.SMS, values: D.summary.sms_short_share }],
    { h: 250, yfmt: pct, tfmt: pct1, m: { t: 14, r: 110, b: 30, l: 48 } });
  renderMetric();
}
function renderMetric() {
  const m = d3.select("#f-metric").property("value");
  const lay = state.layer;
  const rows = D.summary.metrics.filter(r => r.layer === lay);
  const vals = D.years.map(y => { const r = rows.find(q => q.academic_year === y); return r ? r[m] : null; });
  const isPct = ["weighted_reciprocity"].includes(m);
  lineChart("#ch-metric", D.years, [{ label: lay, color: C[lay], values: vals }],
    { h: 250, ymin: d3.min(vals.filter(v => v != null)) * 0.9, yfmt: isPct ? pct : d3.format("~r"), tfmt: d3.format(",.3~f"), m: { t: 14, r: 60, b: 30, l: 56 } });
}

// ------------------------------------------------------------------ map
let world = null;
async function renderMap() {
  if (!world) world = await d3.json("vendor/countries-50m.json");
  const el = d3.select("#map"); el.selectAll("*").remove();
  const w = el.node().clientWidth || 900, h = Math.round(w * 0.62);
  const svg = el.append("svg").attr("viewBox", `0 0 ${w} ${h}`);
  const proj = d3.geoConicConformal().parallels([38, 62]).rotate([-12, 0])
    .fitExtent([[10, 10], [w - 10, h - 10]], { type: "Polygon", coordinates: [[[-11, 35], [33, 35], [33, 66], [-11, 66], [-11, 35]]] });
  const path = d3.geoPath(proj);
  const g = svg.append("g");
  g.append("path").datum(topojson.feature(world, world.objects.countries)).attr("d", path).attr("fill", "#eef1f4").attr("stroke", "#cfd6dd").attr("stroke-width", 0.5);
  const yy = state.year, lay = state.layer;
  const edges = ((D.backbone[yy] || {})[lay] || []);
  const str = ((D.strength[yy] || {})[lay] || {});
  const pos = id => { const h0 = D.byId.get(id); return h0 && h0.lat != null ? proj([h0.lon, h0.lat]) : null; };
  const wmax = d3.max(edges, e => e[2]) || 1;
  const eg = g.append("g").attr("fill", "none");
  edges.slice().reverse().forEach(e => {
    const a = pos(e[0]), b = pos(e[1]); if (!a || !b) return;
    const mx = (a[0] + b[0]) / 2 - (b[1] - a[1]) * 0.12, my = (a[1] + b[1]) / 2 + (b[0] - a[0]) * 0.12;
    eg.append("path").attr("d", `M${a[0]},${a[1]} Q${mx},${my} ${b[0]},${b[1]}`).attr("stroke", C[lay])
      .attr("stroke-width", 0.3 + 2.4 * Math.sqrt(e[2] / wmax)).attr("stroke-opacity", 0.18 + 0.5 * e[2] / wmax);
  });
  const pts = Object.entries(str).map(([id, v]) => ({ id, i: v[0], o: v[1], p: pos(id) })).filter(d => d.p && d.i + d.o > 0);
  const rmax = d3.max(pts, d => d.i) || 1;
  const r = d3.scaleSqrt().domain([0, rmax]).range([0.8, 14]);
  g.append("g").selectAll("circle").data(pts.sort((a, b) => b.i - a.i)).join("circle")
    .attr("cx", d => d.p[0]).attr("cy", d => d.p[1]).attr("r", d => r(d.i)).attr("fill", PE).attr("fill-opacity", 0.6).attr("stroke", "#fff").attr("stroke-width", 0.5)
    .style("cursor", "pointer")
    .on("mousemove", (ev, d) => { const h0 = D.byId.get(d.id); showTip(ev, `<b>${h0.name}</b><br>${h0.city || ""} (${h0.country})<br>incoming: <b>${fmt(d.i)}</b> · outgoing: <b>${fmt(d.o)}</b>`); })
    .on("mouseleave", hideTip).on("click", (ev, d) => { hideTip(); openHei(d.id); });
  svg.call(d3.zoom().scaleExtent([1, 8]).on("zoom", ev => g.attr("transform", ev.transform)));
  d3.select("#map-legend").html(`${fmt(edges.length)} backbone edges shown · ${fmt(pts.length)} institutions · scroll to zoom, drag to pan · <span style="color:${C[lay]}">■</span> ${LNAME[lay]}`);
}

// ------------------------------------------------------------------ countries
function countryFlows() { return ((D.cflows[state.year] || {})[state.layer] || []); }
function renderCountries() {
  const fl = countryFlows();
  const tot = d3.rollup(fl, v => d3.sum(v, d => d[2]), d => d[0]);
  const totr = d3.rollup(fl, v => d3.sum(v, d => d[2]), d => d[1]);
  const all = new Map(); tot.forEach((v, k) => all.set(k, (all.get(k) || 0) + v)); totr.forEach((v, k) => all.set(k, (all.get(k) || 0) + v));
  const top = [...all.entries()].sort((a, b) => b[1] - a[1]).slice(0, 24).map(d => d[0]);
  const m = new Map(fl.map(d => [d[0] + ">" + d[1], d[2]]));
  const f = frame("#ch-matrix", 560, { t: 30, r: 10, b: 10, l: 40 });
  const cs = Math.min(f.iw, f.ih) / top.length;
  const vmax = d3.max(top.flatMap(a => top.map(b => a === b ? 0 : (m.get(a + ">" + b) || 0)))) || 1;
  const col = d3.scaleSequentialLog([1, vmax], t => d3.interpolateRgb("#eaf1f9", "#0f4a96")(t));
  top.forEach((a, i) => {
    f.g.append("text").attr("class", "lab2").attr("x", -6).attr("y", i * cs + cs / 2 + 4).attr("text-anchor", "end").text(a);
    f.g.append("text").attr("class", "lab2").attr("x", i * cs + cs / 2).attr("y", -8).attr("text-anchor", "middle").text(top[i]);
    top.forEach((b, j) => {
      const v = m.get(a + ">" + b) || 0;
      f.g.append("rect").attr("x", j * cs + 1).attr("y", i * cs + 1).attr("width", cs - 2).attr("height", cs - 2).attr("rx", 2)
        .attr("fill", a === b ? "#f7f7f7" : (v ? col(Math.max(1, v)) : "#fbfbfb"))
        .on("mousemove", ev => showTip(ev, `<b>${a} → ${b}</b><br>${fmt(v)} participants`)).on("mouseleave", hideTip);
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
  const cc = state.country, lay = state.layer;
  const out = [], inn = [];
  D.years.forEach(y => {
    const fl = ((D.cflows[y] || {})[lay] || []);
    out.push(d3.sum(fl.filter(d => d[0] === cc), d => d[2]) || null);
    inn.push(d3.sum(fl.filter(d => d[1] === cc), d => d[2]) || null);
  });
  lineChart("#ch-country", D.years, [{ label: "outgoing", color: C[lay], values: out }, { label: "incoming", color: "#6b7785", values: inn, dash: "5,3" }],
    { h: 260, bands: true, m: { t: 14, r: 80, b: 30, l: 56 } });
}

// ------------------------------------------------------------------ institutions
async function profile(id) {
  const h = D.byId.get(id); if (!h) return null;
  if (!D.profiles[h.country]) D.profiles[h.country] = await d3.json(`data/hei/${h.country}.json`);
  return D.profiles[h.country][id];
}
function openHei(id) { state.hei = id; switchTab("institutions"); }
async function renderHei() {
  const id = state.hei;
  const h = D.byId.get(id), p = await profile(id);
  if (id !== state.hei) return;
  if (!h || !p) return;
  const a = p.a || {};
  const tags = [a.code ? `Erasmus code ${a.code}` : null, a.eter ? `ETER ${a.eter}` : null,
    a.ror ? `<a href="${a.ror}" target="_blank" rel="noopener">ROR</a>` : null, a.nuts3 ? `NUTS3 ${a.nuts3}` : null,
    a.web ? `<a href="${/^http/.test(a.web) ? a.web : "https://" + a.web}" target="_blank" rel="noopener">website</a>` : null].filter(Boolean);
  d3.select("#hei-head").html(`<h3>${h.name}</h3><div class="meta">${h.name_en && h.name_en !== h.name ? `<span>${h.name_en}</span>` : ""}<span>${h.city || ""}, ${h.country}</span>${tags.map(t => `<span>${t}</span>`).join("")}
    ${a.alliance ? `<span class="tag">Alliance: ${a.alliance}</span>` : ""}${a.kekva ? `<span class="tag k">KEKVA (Council Implementing Decision 2022/2506)</span>` : ""}</div>
    ${p.poi && Object.keys(p.poi).length ? `<div class="small" style="margin-top:6px">Places within 1 km (Overture): ${["food", "bar", "culture", "green"].map(k => `${k} ${p.poi[k + "_1000m"] ?? "–"}`).join(" · ")}</div>` : ""}`);
  const lay = state.layer, s = p.s[lay] || { out: D.years.map(() => 0), in: D.years.map(() => 0) };
  lineChart("#ch-hei", D.years, [{ label: "outgoing", color: C[lay], values: s.out }, { label: "incoming", color: "#6b7785", values: s.in, dash: "5,3" }],
    { h: 260, bands: true, m: { t: 14, r: 80, b: 30, l: 48 } });
  table("#tb-partners", ["Partner", "Country", "Sent", "Received"],
    p.p.filter(([pid]) => !pid.startsWith("UNK:")).map(([pid, v]) => {
      const q = D.byId.get(pid);
      if (q) return [`<a href="#" data-id="${pid}">${q.name}</a>`, q.country, fmt(v[0]), fmt(v[1])];
      const [cc, city, nm] = pid.replace(/^U:/, "").split("|");
      return [`${nm} <span class="small">(${city.toLowerCase()}, not linked to a register)</span>`, cc, fmt(v[0]), fmt(v[1])];
    }));
  d3.selectAll("#tb-partners a[data-id]").on("click", function (ev) { ev.preventDefault(); openHei(this.dataset.id); });
}
function initSearch() {
  const q = d3.select("#q"), ul = d3.select("#q-res");
  const idx = D.heis.map(h => ({ h, k: norm([h.name, h.name_en, h.city, h.erasmus_code, h.eter_id].join(" ")) }));
  q.on("input", () => {
    const t = norm(q.property("value")).trim();
    if (t.length < 2) { ul.style("display", "none"); return; }
    const parts = t.split(/\s+/);
    const res = idx.filter(r => parts.every(p => r.k.includes(p))).sort((a, b) => b.h.tot - a.h.tot).slice(0, 14);
    ul.style("display", res.length ? "block" : "none").selectAll("li").data(res).join("li")
      .html(r => `${r.h.name} <small>${r.h.city || ""}, ${r.h.country} · ${fmt(r.h.tot)}</small>`)
      .on("click", (ev, r) => { ul.style("display", "none"); q.property("value", r.h.name); openHei(r.h.node_id); });
  });
}

// ------------------------------------------------------------------ what changed
function eventChart(el, series, o) {
  const f = frame(el, 270, { t: 14, r: 170, b: 34, l: 56 });
  const xs = [...new Set(series.flatMap(s => s.pts.map(p => p[0])))].sort((a, b) => a - b);
  const x = d3.scalePoint().domain(xs).range([0, f.iw]).padding(0.4);
  const all = series.flatMap(s => s.pts.flatMap(p => [p[1], p[2], p[3]]));
  const y = d3.scaleLinear().domain([Math.max(-1, d3.min(all)), Math.min(o.ymax || 3, d3.max(all))]).nice().range([f.ih, 0]);
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(5).tickSize(-f.iw).tickFormat(""));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5).tickFormat(d3.format("+.0%")));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickFormat(o.xfmt || (d => d)));
  f.g.append("line").attr("x1", 0).attr("x2", f.iw).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", "#8a949e");
  series.forEach((s, si) => {
    const off = (si - (series.length - 1) / 2) * 5;
    s.pts.forEach(p => {
      f.g.append("line").attr("x1", x(p[0]) + off).attr("x2", x(p[0]) + off).attr("y1", y(Math.max(y.domain()[0], p[2]))).attr("y2", y(Math.min(y.domain()[1], p[3]))).attr("stroke", s.color).attr("stroke-width", 1.5);
      f.g.append("circle").attr("cx", x(p[0]) + off).attr("cy", y(Math.min(y.domain()[1], p[1]))).attr("r", 4).attr("fill", s.color).attr("stroke", "#fff")
        .on("mousemove", ev => showTip(ev, `<b>${s.label}</b> · ${o.xfmt ? o.xfmt(p[0]) : p[0]}<br>effect: <b>${d3.format("+.0%")(p[1])}</b><br>95% CI: ${d3.format("+.0%")(p[2])} … ${d3.format("+.0%")(p[3])}`)).on("mouseleave", hideTip);
    });
    const lp = s.pts[s.pts.length - 1];
    f.g.append("text").attr("class", "lab").attr("x", f.iw + 6).attr("y", 14 + si * 16).attr("fill", s.color).text("● ").append("tspan").attr("fill", "#1d232b").text(s.label);
  });
  if (o.vline != null) f.g.append("line").attr("x1", x(o.vline) + x.step() / 2).attr("x2", x(o.vline) + x.step() / 2).attr("y1", 0).attr("y2", f.ih).attr("stroke", "#9aa4ae").attr("stroke-dasharray", "3,3");
}
const ci = (b, se) => [Math.exp(b) - 1, Math.exp(b - 1.96 * se) - 1, Math.exp(b + 1.96 * se) - 1];
function renderChanges() {
  const F = D.focus;
  // persistence
  const per = F.persistence.filter(r => D.years.indexOf(r.y2) === D.years.indexOf(r.y1) + 1);
  const f = frame("#ch-persist", 250, { t: 14, r: 20, b: 34, l: 48 });
  const x = d3.scaleBand().domain(per.map(r => r.y2)).range([0, f.iw]).padding(0.25);
  const y = d3.scaleLinear().domain([0, 0.6]).range([f.ih, 0]);
  f.g.append("g").attr("class", "grid").call(d3.axisLeft(y).ticks(4).tickSize(-f.iw).tickFormat(""));
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickValues(per.map(r => r.y2).filter((_, i) => i % 2 === 0)).tickFormat(short));
  f.g.selectAll(null).data(per).join("path").attr("fill", r => ["2020/21", "2021/22"].includes(r.y2) ? "#ec4647" : (r.y2 === "2014/15" ? "#f2a600" : C.SMS))
    .attr("d", r => { const x0 = x(r.y2), w = x.bandwidth(), y0 = y(r.jaccard), rr = Math.min(4, w / 2); return `M${x0},${f.ih}V${y0 + rr}Q${x0},${y0} ${x0 + rr},${y0}H${x0 + w - rr}Q${x0 + w},${y0} ${x0 + w},${y0 + rr}V${f.ih}Z`; })
    .on("mousemove", (ev, r) => showTip(ev, `<b>${r.y1} → ${r.y2}</b><br>Jaccard ${r.jaccard.toFixed(3)}<br>pairs kept: ${pct(r.share_y1_edges_kept)}<br>weight on kept pairs: ${pct(r.share_y1_weight_on_kept)}`)).on("mouseleave", hideTip);
  const cv = F.covid;
  d3.select("#tx-covid").html(`2020/21 vs. 2018/19: SMS <b>${pct(cv.SMS.drop_2020_21_vs_2018_19)}</b>, staff teaching <b>${pct(cv.STA.drop_2020_21_vs_2018_19)}</b>.<br>2023/24 vs. 2018/19: SMS <b>${d3.format("+.0%")(cv.SMS.change_2023_24_vs_2018_19)}</b>, staff training <b>${d3.format("+.0%")(cv.STT.change_2023_24_vs_2018_19)}</b>.`);
  // destinations
  const de = F.destinations, ys = de.academic_year;
  lineChart("#ch-dest", ys, [["UK", C.SMS], ["IE", C.STA], ["NL", C.SMT], ["MT", C.STT]].map(([k, c]) => ({ label: k, color: c, values: de[k] })),
    { h: 250, yfmt: d3.format(".0%"), tfmt: pct1, m: { t: 14, r: 50, b: 30, l: 48 } });
  // alliances
  const al = F.alliances;
  eventChart("#ch-alli", ["SMS", "STA"].map(l => ({ label: l === "SMS" ? "students (SMS)" : "teaching staff (STA)", color: C[l],
    pts: [[-1, 0, 0, 0], ...Object.entries(al[l].event).map(([k, v]) => [+k, ...ci(v[0], v[1])])].sort((a, b) => a[0] - b[0]) })),
    { xfmt: d => (d > 0 ? "+" : "") + d, vline: -1, ymax: 7 });
  d3.select("#tx-alli").html(`Average effect after joining: students <b>${d3.format("+.0%")(Math.exp(al.SMS.beta) - 1)}</b>, teaching staff <b>${d3.format("+.0%")(Math.exp(al.STA.beta) - 1)}</b> (${fmt(al.SMS.same_alliance_pairs)} same-alliance pairs among ${fmt(al.members)} member HEIs).`);
  // KEKVA
  const kk = F.kekva;
  eventChart("#ch-kekva", [["SMS_out", "outgoing students", C.SMS], ["STA_out", "outgoing teaching staff", C.STA], ["SMS_in", "incoming students", C.SMT]].map(([k, lab, c]) => ({
    label: lab, color: c, pts: [[2022, 0, 0, 0], ...Object.entries(kk[k].event).map(([yy, v]) => [+yy, ...ci(v[0], v[1])])].sort((a, b) => a[0] - b[0]) })),
    { xfmt: d => `${String(d).slice(2)}/${String(d + 1).slice(2)}`, vline: 2022, ymax: 1.2 });
}

// ------------------------------------------------------------------ data & method
function renderData() {
  const rows = D.summary.coverage.filter(r => r.layer === state.layer);
  const f = frame("#ch-cov", 250, { t: 14, r: 120, b: 30, l: 48 });
  const x = d3.scaleBand().domain(rows.map(r => r.academic_year)).range([0, f.iw]).padding(0.2);
  const y = d3.scaleLinear().domain([0, 1]).range([f.ih, 0]);
  const keys = [["sending_resolved", PE, "resolved"], ["sending_unresolved", "#9cc0e8", "name not resolved"], ["sending_missing", "#d9d9d9", "name missing"]];
  rows.forEach(r => { let acc = 0; keys.forEach(([k, c]) => { const v = r[k] || 0; f.g.append("rect").attr("x", x(r.academic_year)).attr("width", x.bandwidth()).attr("y", y(acc + v) + 1).attr("height", Math.max(0, y(acc) - y(acc + v) - 1)).attr("fill", c)
    .on("mousemove", ev => showTip(ev, `<b>${r.academic_year}</b><br>${keys.map(([kk, cc, l]) => `${l}: ${pct1(r[kk] || 0)}`).join("<br>")}`)).on("mouseleave", hideTip); acc += v; }); });
  f.g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(4).tickFormat(pct));
  f.g.append("g").attr("class", "axis").attr("transform", `translate(0,${f.ih})`).call(d3.axisBottom(x).tickFormat(short));
  keys.forEach(([k, c, l], i) => { f.g.append("rect").attr("x", f.iw + 10).attr("y", i * 18).attr("width", 10).attr("height", 10).attr("fill", c); f.g.append("text").attr("class", "lab2").attr("x", f.iw + 26).attr("y", i * 18 + 9).text(l); });
  const v = D.summary.validation.filter(r => r.years === "all");
  const lab = { out_SMS: "Outgoing students (SMS)", in_SMS: "Incoming students (SMS)", out_staff: "Outgoing staff", in_staff: "Incoming staff", out_SMT: "Outgoing trainees" };
  table("#tb-val", ["Measure", "HEI-years", "Pearson (log)", "Spearman", "Median ratio", "±20%"],
    v.map(r => [lab[r.ours] || r.ours, fmt(r.n), r.pearson_log?.toFixed(2), r.spearman?.toFixed(2), r.median_ratio_ge10?.toFixed(2), pct(r.share_within_20pct_ge10 || 0)]));
}

// ------------------------------------------------------------------ wiring
function switchTab(t) {
  state.tab = t;
  d3.selectAll(".tabs button").classed("on", function () { return this.dataset.tab === t; });
  d3.selectAll(".panel").classed("on", false); d3.select("#tab-" + t).classed("on", true);
  render();
}
function render() {
  renderKPIs();
  if (state.tab === "overview") renderOverview();
  if (state.tab === "map") renderMap();
  if (state.tab === "countries") renderCountries();
  if (state.tab === "institutions" && state.hei) renderHei();
  if (state.tab === "changes") renderChanges();
  if (state.tab === "data") renderData();
}
function init() {
  d3.select("#f-year").selectAll("option").data(D.years).join("option").attr("value", d => d).text(d => d);
  d3.select("#f-year").property("value", state.year).on("change", function () { state.year = this.value; render(); });
  d3.select("#f-layer").on("change", function () { state.layer = this.value; render(); });
  d3.select("#f-dim").on("change", function () { state.dim = this.value; render(); });
  d3.select("#f-metric").on("change", renderMetric);
  d3.selectAll(".tabs button").on("click", function () { switchTab(this.dataset.tab); });
  initSearch();
  const pe = D.heis.find(h => h.erasmus_code === "HU VESZPRE01");
  state.hei = pe ? pe.node_id : D.heis[0].node_id;
  let t; addEventListener("resize", () => { clearTimeout(t); t = setTimeout(render, 200); });
  render();
}
load();
})();
