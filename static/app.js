/* TraceDeck UI. Recorded agent content is UNTRUSTED data: every value that
   came from a stored event is passed through esc() before it touches HTML. */
"use strict";

function esc(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function fmtMs(ms) {
  if (!ms) return "0 ms";
  if (ms < 1000) return ms + " ms";
  if (ms < 60000) return (ms / 1000).toFixed(1) + " s";
  return (ms / 60000).toFixed(1) + " min";
}
function fmtCost(c) { return "$" + Number(c || 0).toFixed(4); }
function pretty(value) {
  if (value === null || value === undefined) return "(none)";
  try { return JSON.stringify(value, null, 2); } catch (e) { return String(value); }
}
async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error("Request failed: " + res.status);
  return res.json();
}

const state = { sessions: [], current: null, playbackStep: 0 };

/* ------------------------------------------------------------ stats */
async function renderStats() {
  const s = await api("/api/stats");
  const items = [
    [s.sessions, "Sessions recorded"],
    [s.events, "Events on tape"],
    [s.errors, "Error events"],
    [fmtCost(s.estimated_cost), "Est. total cost"],
    [s.simulated_sessions, "Simulated sessions"],
  ];
  document.getElementById("kpis").innerHTML = items.map(function (pair) {
    return '<div class="kpi"><div class="value">' + esc(pair[0]) + '</div>' +
      '<div class="label">' + esc(pair[1]) + "</div></div>";
  }).join("");
}

/* ------------------------------------------------------------ sessions */
function statusBadge(session) {
  let out = '<span class="badge ' + esc(session.status) + '">' + esc(session.status) + "</span> ";
  if (session.simulated) out += '<span class="badge sim">SIMULATED</span>';
  return out;
}

async function renderSessions() {
  const q = document.getElementById("searchInput").value;
  const status = document.getElementById("statusFilter").value;
  const agent = document.getElementById("agentFilter").value;
  const sort = document.getElementById("sortSelect").value;
  const params = new URLSearchParams({ q: q, status: status, agent: agent, sort: sort });
  state.sessions = await api("/api/sessions?" + params.toString());

  const agents = Array.from(new Set(state.sessions.map(function (s) { return s.agent; }))).sort();
  const agentFilter = document.getElementById("agentFilter");
  const keep = agentFilter.value;
  agentFilter.innerHTML = '<option value="">All agents</option>' + agents.map(function (a) {
    return '<option' + (a === keep ? " selected" : "") + ">" + esc(a) + "</option>";
  }).join("");

  const list = document.getElementById("sessionList");
  if (!state.sessions.length) {
    list.innerHTML = '<p class="hint">No sessions yet. Load the demo data or record events through the API.</p>';
    return;
  }
  list.innerHTML = state.sessions.map(function (s) {
    const m = s.metrics;
    return '<button class="session-card st-' + esc(s.status) + '" data-open="' + esc(s.id) + '">' +
      "<span><span class='task'>" + esc(s.task || "(untitled task)") + "</span><br>" +
      "<span class='meta'>" + esc(s.agent) + " · " + esc(m.event_count) + " events · " +
      esc(m.errors) + " errors · " + esc(m.total_tokens) + " tokens · " + esc(fmtCost(m.cost)) +
      " est. · " + esc(fmtMs(m.duration_ms)) + "</span></span>" +
      "<span>" + statusBadge(s) + '<span class="score-chip" title="Execution efficiency score (not task success)">' +
      esc(s.efficiency) + "/100</span></span></button>";
  }).join("");
  list.querySelectorAll("[data-open]").forEach(function (el) {
    el.addEventListener("click", function () { openSession(el.getAttribute("data-open")); });
  });
}

/* ------------------------------------------------------------ detail */
function eventClass(e) {
  if (e.type === "error" || e.status === "error" || e.status === "failed") return "err";
  if (e.status === "timeout") return "warn";
  if (e.type === "human_approval" || e.type === "session_start" || e.type === "session_end") return "info";
  return "ok";
}

function graphSvg(events) {
  const w = Math.max(640, events.length * 92);
  const h = 92;
  let parts = ['<svg width="' + w + '" height="' + h + '" role="img" aria-label="Workflow graph">'];
  events.forEach(function (e, i) {
    const x = 46 + i * 92;
    if (i > 0) {
      parts.push('<line x1="' + (x - 92 + 16) + '" y1="36" x2="' + (x - 16) + '" y2="36" stroke="#ffb000" stroke-width="2"/>');
    }
    const color = eventClass(e) === "err" ? "#ff4444" : eventClass(e) === "warn" ? "#ff6b1a"
      : eventClass(e) === "info" ? "#4da3ff" : "#35d07f";
    parts.push('<circle cx="' + x + '" cy="36" r="15" fill="#14171c" stroke="' + color + '" stroke-width="3" data-node="' + esc(e.seq) + '" style="cursor:pointer"/>');
    parts.push('<text x="' + x + '" y="40" fill="#e8e4da" font-size="10" text-anchor="middle" font-family="monospace">' + esc(e.seq) + "</text>");
    const label = (e.name || e.type).slice(0, 12);
    parts.push('<text x="' + x + '" y="70" fill="#9a958a" font-size="9" text-anchor="middle" font-family="monospace">' + esc(label) + "</text>");
  });
  parts.push("</svg>");
  return parts.join("");
}

function findingsHtml(findings) {
  if (!findings.length) return '<p class="hint">No findings.</p>';
  return findings.map(function (f) {
    return '<div class="finding ' + esc(f.level.toLowerCase()) + '">' +
      '<span class="lvl">' + esc(f.level) + "</span> <strong>" + esc(f.title) + "</strong>" +
      "<p>" + esc(f.detail) + "</p>" +
      (f.events && f.events.length ? '<p class="ev">Evidence: events ' + esc(f.events.join(", ")) + "</p>" : "") +
      "</div>";
  }).join("");
}

async function openSession(id) {
  const payload = await api("/api/sessions/" + encodeURIComponent(id));
  state.current = payload;
  state.playbackStep = payload.events.length;
  const s = payload.session, m = payload.metrics, eff = payload.efficiency;
  const detail = document.getElementById("detail");
  detail.classList.remove("hidden");
  document.getElementById("sessionList").classList.add("hidden");

  const breakdown = eff.breakdown.length
    ? eff.breakdown.map(function (b) {
        return "<div><span>" + esc(b.label) + "</span><span>" + esc(b.points) + "</span></div>";
      }).join("")
    : "<div><span>No deductions</span><span>0</span></div>";

  detail.innerHTML =
    '<div class="detail-head"><div><button class="btn" id="backBtn">← All sessions</button>' +
    "<h2>" + esc(s.task || "(untitled task)") + "</h2>" +
    '<div class="meta" style="font-family:var(--mono);font-size:.75rem;color:var(--muted)">' +
    esc(s.agent) + " · session " + esc(s.id) + "</div></div>" +
    "<div>" + statusBadge(s) + "</div></div>" +

    '<div class="metrics-row">' +
    [["Events", m.event_count], ["Tool calls", m.tool_calls], ["Errors", m.errors],
     ["Wall time", fmtMs(m.duration_ms)], ["Tokens", m.total_tokens],
     ["Est. cost", fmtCost(m.cost)]].map(function (pair) {
      return '<div class="metric"><div class="v">' + esc(pair[1]) + '</div><div class="k">' + esc(pair[0]) + "</div></div>";
    }).join("") + "</div>" +

    '<div class="panel"><h3>Efficiency Score — execution efficiency, NOT task success</h3>' +
    '<div class="score-wrap"><div class="score-big">' + esc(eff.score) + "</div>" +
    '<div class="score-breakdown">' + breakdown + "</div></div>" +
    '<p class="formula">Formula: start at 100. Failed session −25, stalled −20, unfinished −10. ' +
    "Error penalty −30 × error rate. Repeated actions −5 each beyond the first (cap −25). " +
    "No-progress stretches −5 each (cap −10). Heavy token use −5 or −10. Slow average steps −5 or −10.</p></div>" +

    '<div class="panel"><h3>Workflow Graph</h3><div class="graph-wrap">' + graphSvg(payload.events) + "</div></div>" +

    '<div class="panel"><h3>Black Box Investigator</h3><div id="findingsBox">' +
    findingsHtml(payload.findings) + "</div>" +
    '<div id="narrativeBox"></div></div>' +

    '<div class="panel"><h3>Execution Time Machine</h3>' +
    '<p class="formula">Playback is read-only. It inspects recorded events and never re-executes a tool call, transaction, or any external action.</p>' +
    '<div class="tm-controls"><button class="btn" id="tmPrev">◀ Step back</button>' +
    '<input type="range" id="tmSlider" min="0" max="' + esc(payload.events.length) + '" value="' + esc(payload.events.length) + '">' +
    '<button class="btn" id="tmNext">Step forward ▶</button></div>' +
    '<div class="tm-state" id="tmState"></div></div>' +

    '<div class="panel"><h3>Execution Timeline</h3><div class="timeline">' +
    payload.events.map(function (e) {
      return '<button class="tl-row ' + eventClass(e) + '" data-ev="' + esc(e.seq) + '">' +
        '<span class="seq">' + esc(e.seq) + '</span>' +
        '<span class="type">' + esc(e.type) + '</span>' +
        '<span>' + esc(e.name || "") + (e.agent ? ' <span style="color:var(--muted)">@' + esc(e.agent) + "</span>" : "") +
        (e.error ? ' — <span style="color:var(--red)">' + esc(e.error) + "</span>" : "") + "</span>" +
        '<span class="dur">' + esc(fmtMs(e.duration_ms)) + '</span>' +
        '<span class="dur">' + esc(e.tokens_in + e.tokens_out) + " tok</span></button>" +
        '<div class="tl-detail hidden" id="evdetail-' + esc(e.seq) + '"></div>';
    }).join("") + "</div></div>" +

    '<div class="toolbar">' +
    '<a class="btn" href="/api/sessions/' + esc(s.id) + '/report" target="_blank">Incident report (HTML)</a>' +
    '<a class="btn" href="/api/sessions/' + esc(s.id) + '/report.md">Incident report (Markdown)</a>' +
    '<a class="btn" href="/api/sessions/' + esc(s.id) + '/export.json">Export JSON</a>' +
    '<a class="btn" href="/api/sessions/' + esc(s.id) + '/export.jsonl">Export JSONL</a></div>';

  document.getElementById("backBtn").addEventListener("click", closeDetail);
  detail.querySelectorAll("[data-ev]").forEach(function (el) {
    el.addEventListener("click", function () { toggleEvent(Number(el.getAttribute("data-ev"))); });
  });
  detail.querySelectorAll("[data-node]").forEach(function (el) {
    el.addEventListener("click", function () {
      const seq = Number(el.getAttribute("data-node"));
      const target = document.getElementById("evdetail-" + seq);
      if (target) { toggleEvent(seq); target.scrollIntoView({ behavior: "smooth", block: "center" }); }
    });
  });
  const slider = document.getElementById("tmSlider");
  slider.addEventListener("input", function () { setPlayback(Number(slider.value)); });
  document.getElementById("tmPrev").addEventListener("click", function () { setPlayback(state.playbackStep - 1); });
  document.getElementById("tmNext").addEventListener("click", function () { setPlayback(state.playbackStep + 1); });
  renderPlayback();
  loadNarrative(s.id);
  detail.scrollIntoView({ behavior: "smooth" });
}

function toggleEvent(seq) {
  const box = document.getElementById("evdetail-" + seq);
  if (!box) return;
  if (!box.classList.contains("hidden")) { box.classList.add("hidden"); return; }
  const e = state.current.events.find(function (ev) { return ev.seq === seq; });
  if (!e) return;
  box.innerHTML =
    "<strong>Input</strong><pre>" + esc(pretty(e.input)) + "</pre>" +
    "<strong>Output</strong><pre>" + esc(pretty(e.output)) + "</pre>" +
    '<div class="formula">Status: ' + esc(e.status) + " · Duration: " + esc(fmtMs(e.duration_ms)) +
    " · Model: " + esc(e.model || "(none)") + " · Tokens in/out: " + esc(e.tokens_in) + "/" + esc(e.tokens_out) +
    " · Est. cost: " + esc(fmtCost(e.cost)) +
    (e.error ? " · Error: " + esc(e.error) : "") + "</div>";
  box.classList.remove("hidden");
}

async function loadNarrative(id) {
  try {
    const data = await api("/api/sessions/" + encodeURIComponent(id) + "/narrative");
    if (data.available && data.narrative) {
      document.getElementById("narrativeBox").innerHTML =
        '<div class="finding recommendation"><span class="lvl">AI NARRATIVE (optional provider)</span><p>' +
        esc(data.narrative) + "</p></div>";
    }
  } catch (e) { /* narrative is optional */ }
}

async function setPlayback(step) {
  const total = state.current.events.length;
  state.playbackStep = Math.max(0, Math.min(total, step));
  document.getElementById("tmSlider").value = state.playbackStep;
  renderPlayback();
}

async function renderPlayback() {
  const id = state.current.session.id;
  const data = await api("/api/sessions/" + encodeURIComponent(id) + "/playback?step=" + state.playbackStep);
  const cur = data.current_event;
  document.getElementById("tmState").innerHTML =
    "<div>Step " + esc(data.step) + " of " + esc(data.total_steps) + "</div>" +
    (cur
      ? "<div>Current: [" + esc(cur.type) + "] " + esc(cur.name || "") + " — " + esc(cur.status) +
        (cur.error ? " — " + esc(cur.error) : "") + "</div>"
      : "<div>Current: (before the first event)</div>") +
    "<div>Totals so far: " + esc(data.totals.tokens) + " tokens · " + esc(fmtCost(data.totals.cost)) +
    " est. · " + esc(data.totals.errors) + " errors · " + esc(fmtMs(data.totals.recorded_duration_ms)) +
    " recorded duration</div>";
}

function closeDetail() {
  document.getElementById("detail").classList.add("hidden");
  document.getElementById("sessionList").classList.remove("hidden");
  state.current = null;
}

/* ------------------------------------------------------------ compare */
async function fillCompareSelects() {
  const sessions = await api("/api/sessions");
  const options = sessions.map(function (s) {
    return '<option value="' + esc(s.id) + '">' + esc(s.agent) + " — " + esc((s.task || "").slice(0, 48)) +
      " (" + esc(s.status) + (s.simulated ? ", SIMULATED" : "") + ")</option>";
  }).join("");
  document.getElementById("compareA").innerHTML = options;
  document.getElementById("compareB").innerHTML = options;
  if (sessions.length > 1) document.getElementById("compareB").selectedIndex = 1;
}

async function runCompare() {
  const a = document.getElementById("compareA").value;
  const b = document.getElementById("compareB").value;
  if (!a || !b || a === b) {
    document.getElementById("compareResult").innerHTML = '<p class="hint">Pick two different sessions.</p>';
    return;
  }
  const data = await api("/api/compare?a=" + encodeURIComponent(a) + "&b=" + encodeURIComponent(b));
  function cell(side, key) {
    const m = side.metrics;
    const values = {
      Status: side.status + (side.simulated ? " (SIMULATED)" : ""),
      Agent: side.agent, Events: m.event_count, "Tool calls": m.tool_calls, Errors: m.errors,
      "Wall time": fmtMs(m.duration_ms), Tokens: m.total_tokens, "Est. cost": fmtCost(m.cost),
      "Loop findings": side.loop_findings, "Efficiency": side.efficiency + "/100",
    };
    return values[key];
  }
  const rows = ["Status", "Agent", "Events", "Tool calls", "Errors", "Wall time", "Tokens",
    "Est. cost", "Loop findings", "Efficiency"];
  document.getElementById("compareResult").innerHTML =
    '<table class="cmp"><tr><th>Measure</th><th>Session A</th><th>Session B</th></tr>' +
    rows.map(function (row) {
      return "<tr><td>" + esc(row) + "</td><td>" + esc(cell(data.a, row)) + "</td><td>" +
        esc(cell(data.b, row)) + "</td></tr>";
    }).join("") + "</table>" +
    '<p class="hint">Delta (B minus A): events ' + esc(data.delta_b_minus_a.event_count) +
    ", errors " + esc(data.delta_b_minus_a.errors) + ", tokens " + esc(data.delta_b_minus_a.total_tokens) +
    ", est. cost " + esc(fmtCost(data.delta_b_minus_a.cost)) + ", efficiency " +
    esc(data.delta_b_minus_a.efficiency) + " points.</p>";
}

/* ------------------------------------------------------------ heatmap */
function heatRows(buckets) {
  const entries = Object.entries(buckets).sort(function (x, y) { return y[1].failures - x[1].failures; });
  const max = Math.max(1, ...entries.map(function (e) { return e[1].failures; }));
  if (!entries.length) return '<p class="hint">No data yet.</p>';
  return '<div class="heat-grid">' + entries.map(function (pair) {
    const name = pair[0], b = pair[1];
    const width = Math.max(2, Math.round((b.failures / max) * 100));
    const color = b.failures === 0 ? "#35d07f" : b.failure_rate >= 0.5 ? "#ff4444" : "#ff6b1a";
    return '<div class="heat-row"><span>' + esc(name) + '</span>' +
      '<span class="heat-bar" style="width:' + width + "%;background:" + color + '"></span>' +
      "<span>" + esc(b.failures) + " failures / " + esc(b.calls) + " calls (" +
      esc(Math.round(b.failure_rate * 100)) + "%)</span></div>";
  }).join("") + "</div>";
}

async function renderHeatmap() {
  const data = await api("/api/heatmap");
  document.getElementById("heatmapTools").innerHTML = heatRows(data.tools);
  document.getElementById("heatmapAgents").innerHTML = heatRows(data.agents);
}

/* ------------------------------------------------------------ live */
function liveItem(html) {
  const feed = document.getElementById("liveFeed");
  const div = document.createElement("div");
  div.className = "live-item";
  div.innerHTML = html;
  feed.prepend(div);
  while (feed.children.length > 60) feed.removeChild(feed.lastChild);
}

function connectStream() {
  const source = new EventSource("/api/stream");
  const status = document.getElementById("liveStatus");
  source.onopen = function () { status.textContent = "● LIVE — listening for events"; };
  source.onerror = function () { status.textContent = "○ Reconnecting…"; };
  source.onmessage = function (message) {
    let data;
    try { data = JSON.parse(message.data); } catch (e) { return; }
    if (data.kind === "event") {
      const e = data.event;
      liveItem("<strong>Event</strong> [" + esc(e.type) + "] " + esc(e.name || "") + " — " +
        esc(e.status) + " · session " + esc(data.session_id) +
        (e.error ? ' · <span style="color:var(--red)">' + esc(e.error) + "</span>" : ""));
    } else if (data.kind === "session") {
      liveItem("<strong>Session</strong> " + esc(data.session.agent) + " — " + esc(data.session.task) +
        " (" + esc(data.session.status) + (data.session.simulated ? ", SIMULATED" : "") + ")");
      renderStats();
      if (!state.current) renderSessions();
    }
  };
}

/* ------------------------------------------------------------ wiring */
document.querySelectorAll(".tab").forEach(function (tab) {
  tab.addEventListener("click", function () {
    document.querySelectorAll(".tab").forEach(function (t) { t.classList.remove("active"); });
    document.querySelectorAll(".view").forEach(function (v) { v.classList.remove("active"); });
    tab.classList.add("active");
    const view = tab.getAttribute("data-view");
    document.getElementById("view-" + view).classList.add("active");
    if (view === "heatmap") renderHeatmap();
    if (view === "compare") fillCompareSelects();
  });
});
["searchInput", "statusFilter", "agentFilter", "sortSelect"].forEach(function (id) {
  document.getElementById(id).addEventListener("input", renderSessions);
  document.getElementById(id).addEventListener("change", renderSessions);
});
document.getElementById("compareBtn").addEventListener("click", runCompare);
document.getElementById("seedBtn").addEventListener("click", async function () {
  await api("/api/demo/seed", { method: "POST" });
  await renderStats(); await renderSessions();
});
document.getElementById("liveDemoBtn").addEventListener("click", async function () {
  await api("/api/demo/stream", { method: "POST" });
  liveItem("<strong>SIMULATED</strong> live session started — watch the events arrive.");
});
document.getElementById("importFile").addEventListener("change", async function (event) {
  const file = event.target.files[0];
  if (!file) return;
  const text = await file.text();
  const format = file.name.endsWith(".jsonl") ? "jsonl" : "json";
  const res = await fetch("/api/import/text?format=" + format, {
    method: "POST", headers: { "Content-Type": "text/plain" }, body: text,
  });
  if (res.ok) { await renderStats(); await renderSessions(); alert("Trace imported."); }
  else { alert("Import failed. Check the file format."); }
  event.target.value = "";
});
const themeBtn = document.getElementById("themeBtn");
function applyTheme(light) {
  document.body.classList.toggle("light", light);
  themeBtn.textContent = light ? "Dark mode" : "Light mode";
}
applyTheme(localStorage.getItem("tracedeck-theme") === "light");
themeBtn.addEventListener("click", function () {
  const light = !document.body.classList.contains("light");
  localStorage.setItem("tracedeck-theme", light ? "light" : "dark");
  applyTheme(light);
});

renderStats();
renderSessions();
connectStream();
