import {renderNetwork} from "./network.js";
import {renderHost} from "./host.js";
import {renderTools, tools, symbol} from "./workbench.js";

const $ = id => document.getElementById(id);
const token = location.hash.slice(1);
history.replaceState(null, "", "/");

const resources = [
  ["Processor", ["cpu"], "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"],
  ["Memory", ["memory"], "M2 6h20v11H2z M6 9v5m4-5v5m4-5v5m4-5v5M6 17v3m6-3v3m6-3v3"],
  ["Storage", ["storage"], "M5 4h14l3 10v6H2v-6z M2 14h20 M5 17h3"],
  ["Disk activity", ["read", "write"], "M3 4h18v16H3z M6 12h3l2-5 3 10 2-5h2"],
  ["Network", ["rx", "tx"], "M9 3h6v6H9z M12 9v4M5 16v-3h14v3M2 16h6v5H2z M16 16h6v5h-6z"],
  ["Battery", ["battery"], "M2 6h18v12H2z M22 10v4 M6 10v4m4-4v4"],
  ["GPU peak", ["gpu"], "M2 5h20v13H2z M6 18v3m4-3v3M5 9h6v5H5z M15 9h4m-4 4h4"],
];
const series = {
  gpu: "Busiest GPU",
  cpu: "Host load", memory: "Estimated used", storage: "Used or reserved",
  read: "Read", write: "Write", rx: "Received", tx: "Sent", battery: "Charge",
};
const rate = key => ["read", "write", "rx", "tx"].includes(key);
const valid = value => Number.isFinite(value) && value >= 0;
const percent = value => valid(value) && value <= 100 ? value.toFixed(1) + "%" : "–";
const time = stamp => new Date(stamp * 1000).toLocaleTimeString();
const canvas = document.querySelector(".plot canvas");
let frame, selected = 0, duration = 300, paused = false, pointer = null;
let markedTime = null;

function format(key, value) {
  if (!valid(value)) return "–";
  if (!rate(key)) return percent(value);
  const units = ["B/s", "kB/s", "MB/s", "GB/s", "TB/s"];
  let index = 0;
  while (value >= 1000 && index < units.length - 1) {
    index++;
    value /= 1000;
  }
  return value.toFixed(index ? 1 : 0) + " " + units[index];
}

function size(value) {
  return valid(value) ? (value / 2 ** 30).toFixed(2) + " GiB" : "–";
}

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function details() {
  const power = frame.plugged === true ? "Plugged in" : frame.plugged === false
    ? "On battery" : "Power source unavailable";
  return [
    "Total utilization across logical processors.",
    [size(frame.available) + " available", size(frame.ram) + " physical", size(frame.swap) + " swap used"].join(" · "),
    size(frame.free) + " free of " + size(frame.total) + " on the system volume. Includes reserved space in occupancy.",
    "Combined disk counters. The scale follows the largest visible rate.",
    "Interface totals can include virtual and local traffic. Rates do not measure internet capacity.",
    power + " · Charge level does not indicate battery health.",
    "Highest load among reporting GPUs at each sample. See System for individual devices.",
  ][selected];
}

const buttons = resources.map(([name, keys, path], index) => {
  const button = document.createElement("button");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const icon = document.createElementNS(svg.namespaceURI, "path");
  icon.setAttribute("d", path);
  svg.append(icon);
  const mini = element("canvas", "");
  mini.setAttribute("aria-hidden", "true");
  mini.onpointermove = hover;
  mini.onpointerleave = leave;
  button.append(svg, element("span", name), mini, element("b", "–"));
  button.addEventListener("click", () => {
    selected = index;
    markedTime = null;
    if (compact) navigate("overview");
    draw();
    if (matchMedia("(max-width: 875px)").matches) {
      $("metric").focus({preventScroll: true});
      $("metric").closest("section").scrollIntoView({block: "nearest"});
    }
  });
  $("resources").append(button);
  return button;
});

function chart(canvas, rows, keys, start, end, marker) {
  const context = canvas.getContext("2d");
  const small = canvas.parentElement.tagName === "BUTTON";
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const scale = Math.min(devicePixelRatio, 2);
  if (canvas.width !== Math.round(width * scale)) canvas.width = Math.round(width * scale);
  if (canvas.height !== Math.round(height * scale)) canvas.height = Math.round(height * scale);
  context.setTransform(scale, 0, 0, scale, 0, 0);
  context.clearRect(0, 0, width, height);
  context.setLineDash([]);
  const colors = getComputedStyle(document.documentElement);
  const color = key => colors.getPropertyValue("--" + key);
  const x = row => 5 + (width - 10) * (row.ts - start) / (end - start);
  let peak = 0;
  if (rate(keys[0])) {
    for (const row of rows) for (const key of keys) peak = Math.max(peak, row[key] ?? 0);
  }
  const ceiling = rate(keys[0]) ? peak || 1 : 100;
  const y = value => height - 5 - (height - 10) * value / ceiling;

  context.strokeStyle = color("edge");
  context.lineWidth = 1;
  context.beginPath();
  for (let i = 0; i <= 4; i++) {
    const level = y(ceiling * i / 4);
    const at = 5 + (width - 10) * i / 4;
    context.moveTo(small ? at : 0, small ? 0 : level);
    context.lineTo(small ? at : width, small ? height : level);
  }
  context.stroke();
  keys.forEach((key, index) => {
    context.strokeStyle = color(index ? "second" : "signal");
    context.fillStyle = context.strokeStyle;
    context.lineWidth = small ? 1.6 : 2;
    context.setLineDash(index ? [5, 3] : []);
    const fill = new Path2D();
    context.beginPath();
    let previous = null;
    for (const row of rows) {
      if (!valid(row[key])) {
        if (previous) fill.lineTo(x(previous), height - 5);
        previous = null;
        continue;
      }
      if (!previous || row.ts - previous.ts > 8) {
        if (previous) fill.lineTo(x(previous), height - 5);
        fill.moveTo(x(row), height - 5);
        context.moveTo(x(row), y(row[key]));
        context.fillRect(x(row) - 2, y(row[key]) - 2, 4, 4);
      } else {
        context.lineTo(x(row), y(row[key]));
      }
      fill.lineTo(x(row), y(row[key]));
      previous = row;
    }
    context.stroke();
    if (keys.length === 1 && previous) {
      fill.lineTo(x(previous), height - 5);
      const wash = context.createLinearGradient(0, 0, 0, height);
      wash.addColorStop(0, color("signal").trim() + "50");
      wash.addColorStop(1, color("signal").trim() + "04");
      context.save();
      context.fillStyle = wash;
      context.fill(fill);
      context.restore();
    }
    if (valid(marker[key])) {
      context.beginPath();
      context.arc(x(marker), y(marker[key]), small ? 2.8 : 4, 0, Math.PI * 2);
      context.fill();
    }
  });
  context.fillStyle = color("muted");
  context.fillRect(Math.min(width - 1, x(marker)), 0, 1, height);
  if (small) return;
  $("start").textContent = $("from").textContent = time(start);
  $("end").textContent = $("to").textContent = time(end);
  canvas.setAttribute("aria-label", "Chart ceiling " + format(keys[0], ceiling));
  return ceiling;
}

function draw() {
  const [name, keys] = resources[selected];
  $("metric").textContent = name;
  buttons.forEach((button, i) => button.setAttribute("aria-pressed", String(i === selected)));
  if (!frame || $("overviewArea").hidden || compact || document.hidden) return;
  $("context").textContent = details();
  const end = frame.ts;
  const rows = frame.history.filter(row => row.ts >= end - duration);
  // A new session can be shorter than the selected time range.
  const start = Math.min(rows[0].ts, end - 2);
  const target = pointer === null ? markedTime ?? end : start + (end - start) * pointer;
  const marker = rows.reduce((a, b) => Math.abs(a.ts - target) < Math.abs(b.ts - target) ? a : b);
  const limit = chart(canvas, rows, keys, start, end, marker);
  buttons.forEach((button, index) => {
    if (button.hidden) return;
    chart(button.querySelector("canvas"), rows, resources[index][1], start, end, marker);
  });
  $("tracking").textContent = "Inspect " + time(marker.ts);
  const validCount = rows.filter(row => keys.every(key => valid(row[key]))).length;
  const span = Math.round(end - rows[0].ts);
  $("coverage").textContent = (span >= 60 ? Math.floor(span / 60) + "m " : "") + span % 60 +
    "s observed · " + name + " · " + validCount + " of " + rows.length + " points available";
  const cursor = $("cursor");
  cursor.disabled = rows.length < 2;
  cursor.max = rows.length - 1;
  cursor.value = rows.indexOf(marker);
  const labels = keys.map(key => series[key] + " " + format(key, marker[key]));
  cursor.setAttribute("aria-valuetext", [time(marker.ts), ...labels].join(", "));
  $("legend").replaceChildren(
    ...labels.map(text => element("strong", text)),
    element("time", time(marker.ts)),
  );
  const reference = [frame.sequence, selected, duration].join("-");
  if ($("stats").dataset.frame === reference) return;
  $("stats").dataset.frame = reference;
  $("stats").replaceChildren();
  for (const field of ["median", "p95", "peak"]) {
    const cell = element("div", "");
    cell.append(element("dt", field === "p95" ? "P95" : field === "peak" ? "Peak" : "Median"));
    for (const key of keys) {
      const value = element("dd", format(key, frame.baseline[key]?.[field]));
      value.setAttribute("aria-label", series[key] + " " + value.textContent);
      cell.append(value);
    }
    $("stats").append(cell);
  }
  $("count").textContent = keys.map(key => frame.baseline[key]?.count ?? 0).join(" / ") + " prior samples";
  const forming = keys.some(key => (frame.baseline[key]?.count ?? 0) < 20);
  $("basis").textContent = (forming ? "Baseline forming. " : "") + "Chart scale 0 to " + format(keys[0], limit) +
    ". Prior observations span up to 30 minutes" +
    (keys.length > 1 ? " in " + keys.map(key => series[key]).join(" / ") + " order." : ".");
}

function processes() {
  if (!frame || $("overviewArea").hidden) return;
  $("sort").hidden = !frame.jobs.length;
  document.querySelector("#overviewArea table").hidden = !frame.jobs.length;
  $("scope").textContent = !frame.processes ? "Process names are private by default." :
    !frame.jobs.length ? "No process readings available." :
    "Top CPU sample. One logical processor equals 100%. RSS is resident memory.";
  const field = $("sort").value;
  const jobs = [...frame.jobs].sort((a, b) => (b[field] ?? -1) - (a[field] ?? -1));
  document.querySelector("#overviewArea tbody").replaceChildren(...jobs.map(job => {
    const row = document.createElement("tr");
    const cpu = valid(job.cpu) ? job.cpu.toFixed(1) + "%" : "–";
    for (const value of [job.name, job.pid, cpu, size(job.rss)]) row.append(element("td", value));
    return row;
  }));
}

document.querySelector(".skip").onclick = event => {
  event.preventDefault();
  $("view").focus();
};

const groups = {
  Monitor: ["overview", "map", "signals", "assistance", "history"],
  Workloads: ["jobs", "inference", "downloads", "queue", "priorities"],
  Machine: ["system", "ram", "storage", "network", "iot", "radio", "continuity"],
};
const views = {
  ...tools, overview: "Overview", map: "System map", continuity: "Continuity", signals: "Alerts",
  network: "Network", jobs: "Processes", priorities: "Priorities", system: "Hardware",
  ram: "Memory", storage: "Storage", history: "History",
};
const nav = new Map();
const filter = $("findView");
for (const [group, ids] of Object.entries(groups)) {
  const block = element("div", "");
  const options = element("optgroup", "");
  options.label = group;
  block.append(element("h2", group));
  for (const id of ids) {
    const button = element("button", "");
    button.append(symbol(id), element("span", views[id]));
    button.onclick = () => navigate(id);
    if (id === "signals") {
      const badge = element("b", "");
      badge.id = "unread";
      badge.hidden = true;
      button.append(badge);
    }
    nav.set(id, button);
    block.append(button);
    options.append(new Option(views[id], id));
  }
  $("rail").append(block);
  $("view").append(options);
}
filter.oninput = () => {
  const query = filter.value.trim().toLowerCase();
  for (const [id, button] of nav) {
    button.hidden = !(views[id] + " " + id).toLowerCase().includes(query);
  }
  for (const block of $("rail").querySelectorAll("div")) {
    block.hidden = !block.querySelector("button:not([hidden])");
  }
  $("noViews").hidden = !!$("rail").querySelector("button:not([hidden])");
};
filter.onkeydown = event => {
  if (event.key === "Escape") {
    filter.value = "";
    filter.oninput();
  } else if (event.key === "Enter") $("rail").querySelector("button:not([hidden])")?.click();
};

let compact = false;
const scroll = new Map();
function showView() {
  const view = compact ? "overview" : $("view").value;
  const area = view === "overview" ? "overviewArea" : view === "network" ? "networkArea"
    : Object.hasOwn(tools, view) ? "toolsArea" : "hostArea";
  for (const id of ["overviewArea","networkArea","hostArea","toolsArea"]) $(id).hidden = id !== area;
  if (!frame || document.hidden || compact) return;
  if (area === "networkArea") renderNetwork($(area),frame);
  else if (area === "hostArea") renderHost($(area),frame,view);
  else if (area === "toolsArea") renderTools($(area),frame,view);
  else { processes(); draw(); }
}

let route = "overview";
function navigate(id, mini = false) {
  scroll.set(route, window.scrollY);
  route = mini ? "compact" : id;
  compact = mini;
  pointer = null;
  $("view").value = id;
  document.body.classList.toggle("compact", mini);
  $("compact").setAttribute("aria-pressed", String(mini));
  $("compact").textContent = mini ? "Expand" : "Compact";
  $("title").textContent = views[id];
  $("group").textContent = nav.get(id).parentElement.firstChild.textContent;
  document.title = "Asterlane · " + (mini ? "Compact" : views[id]);
  for (const [key, button] of nav) {
    if (key === id) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  if (filter.value) {
    filter.value = "";
    filter.oninput();
  }
  showView();
  window.scrollTo(0, scroll.get(route) ?? 0);
}
$("view").onchange = () => navigate($("view").value);
$("compact").onclick = () => navigate($("view").value, !compact);
navigate("overview");

// Keep acknowledgments local to one live episode in this tab.
const seen = new Set();
function renderIncidents() {
  const live = (frame.host?.events ?? []).filter(event => event.state === "active");
  const key = event => [event.metric, event.id, event.start].join("/");
  for (const id of seen) if (!live.some(event => key(event) === id)) seen.delete(id);
  buttons.forEach((button, index) => {
    const event = live.find(event => resources[index][1].includes(event.metric));
    button.classList.toggle("warning", Boolean(event));
    button.classList.toggle("unread", Boolean(event && !seen.has(key(event))));
  });
  const panel = $("alerts");
  const signature = JSON.stringify([live, frame.errors]);
  if (panel.dataset.signature !== signature) {
    const prior = panel.contains(document.activeElement) ? document.activeElement.dataset.alert : null;
    panel.dataset.signature = signature;
    panel.replaceChildren();
    for (const event of live) {
      const id = key(event);
      const line = element("p", "");
      line.append(element("span", event.message + " Since " + time(event.start)));
      const review = element("button", "Inspect");
      review.dataset.alert = "inspect-" + id;
      review.onclick = () => {
        $("view").value = {cpu:"jobs", memory:"ram", gpu:"system", storage:"storage"}[event.metric] ?? "overview";
        $("view").onchange();
        const index = resources.findIndex(([,keys]) => keys.includes(event.metric));
        if ($("view").value === "overview" && index >= 0) buttons[index].click();
        $("view").focus();
      };
      const ack = element("button", "");
      ack.dataset.alert = "ack-" + id;
      function label() {
        line.classList.toggle("reviewed", seen.has(id));
        ack.textContent = seen.has(id) ? "Reopen" : "Acknowledge";
        ack.setAttribute("aria-pressed", String(seen.has(id)));
      }
      ack.onclick = () => {
        if (seen.has(id)) seen.delete(id);
        else seen.add(id);
        label();
        renderIncidents();
      };
      label();
      line.append(review, ack);
      panel.append(line);
    }
    if (frame.errors.length) panel.append(element("p", "Unavailable · " + frame.errors.join(", ")));
    if (prior) {
      const next = [...panel.querySelectorAll("button")].find(button => button.dataset.alert === prior);
      (next || $("view")).focus({preventScroll: true});
    }
  }
  const unread = live.filter(event => !seen.has(key(event))).length;
  $("unread").hidden = !unread;
  $("unread").textContent = unread;
  document.querySelector('#view option[value="signals"]').textContent = unread ? "Alerts · " + unread : "Alerts";
}

function updateReadings(latest) {
  buttons.forEach((button, index) => {
    const keys = resources[index][1];
    const values = keys.map(key => latest[key]);
    const reading = values.every(valid) ? values.reduce((a, b) => a + b) : null;
    const description = keys.length === 2 ? "Combined throughput" : series[keys[0]];
    button.title = description;
    button.lastChild.textContent = format(keys[0], reading);
  });
}

function render() {
  $("version").textContent = frame.version;
  $("version").title = "Browser companion · build " + frame.build;
  $("stamp").textContent = time(frame.ts);
  // The menu bar consumes the latest reading even while a past sample is selected.
  updateReadings(frame.history.at(-1));
  const cores = frame.cores;
  $("coreCount").textContent = cores.length ? cores.length + " reported" : "Unavailable";
  $("cores").replaceChildren(...cores.map((value, index) => {
    const cell = element("div", "CPU " + index);
    cell.append(element("b", percent(value)));
    if (valid(value)) {
      const bar = document.createElement("progress");
      bar.max = 100;
      bar.value = value;
      bar.setAttribute("aria-label", "CPU " + index);
      cell.append(bar);
    }
    return cell;
  }));
  buttons.at(-1).hidden = !frame.graphics && !frame.baseline.gpu && selected !== buttons.length - 1;
  renderIncidents();
  showView();
}

function status(label, notice = "") {
  if ($("state").textContent !== label) $("state").textContent = label;
  document.body.classList.toggle("receiving", label === "Live");
  $("state").classList.toggle("live", label === "Live");
  $("notice").hidden = !notice;
  if ($("notice").textContent !== notice) $("notice").textContent = notice;
}

let timer, pending = false;
async function refresh() {
  if (pending) return;
  pending = true;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetch("/api/snapshot", {
      headers: { Authorization: "Bearer " + token },
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
    });
    if ([401, 403].includes(response.status)) {
      $("pause").disabled = true;
      // Stop presenting local readings when the private session expires.
      frame = null;
      document.querySelector(".shell").hidden = true;
      document.querySelector(".brand small").textContent = "";
      $("stamp").textContent = "";
      document.querySelector("header").after($("notice"));
      for (const area of ["hostArea", "networkArea", "toolsArea", "alerts", "cores"]) $(area).replaceChildren();
      for (const button of buttons) button.lastChild.textContent = "–";
      status("Locked", "Reopen the session link from the launcher.");
      return;
    }
    if (!response.ok) throw Error();
    const next = await response.json();
    if (!paused) {
      frame = next;
      render();
      if (next.age <= 8) status("Live");
      else status("Stale", "Showing the last sample. Waiting for the collector.");
    }
  } catch {
    if (!paused) status("Offline", "Waiting for the local collector. Retrying automatically.");
  } finally {
    clearTimeout(timeout);
    pending = false;
  }
  if (!paused) timer = setTimeout(refresh, 2000);
}

$("ranges").addEventListener("click", event => {
  if (!event.target.value) return;
  duration = Number(event.target.value);
  for (const button of $("ranges").children) {
    button.setAttribute("aria-pressed", String(button === event.target));
  }
  markedTime = null;
  draw();
});
let pendingDraw;
function hover(event) {
  if (event.pointerType === "touch") return;
  pointer = Math.max(0, Math.min(1, (event.offsetX - 5) / (event.currentTarget.clientWidth - 10)));
  cancelAnimationFrame(pendingDraw);
  pendingDraw = requestAnimationFrame(draw);
};
function leave() { pointer = null; draw(); }
$("cursor").onpointermove = hover;
$("cursor").onpointerleave = leave;
$("cursor").oninput = event => {
  pointer = null;
  markedTime = frame.history.filter(row => row.ts >= frame.ts - duration)[event.target.value].ts;
  draw();
};
$("cursor").onblur = () => { markedTime = null; draw(); };
$("sort").onchange = processes;
$("pause").onclick = () => {
  paused = !paused;
  $("pause").textContent = paused ? "Resume view" : "Pause view";
  clearTimeout(timer);
  if (paused) status("Paused", "Only this view is paused. Collection continues.");
  else refresh();
};
function theme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("theme").textContent = dark ? "Light" : "Dark";
  draw();
}
$("theme").onclick = () => theme(!document.documentElement.classList.contains("dark"));
theme(matchMedia("(prefers-color-scheme: dark)").matches);
new ResizeObserver(draw).observe(canvas);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && frame) render();
});
if (/^[A-Za-z0-9_-]{43}$/.test(token)) {
  $("pause").disabled = false;
  refresh();
} else {
  status("Locked", "Open the session link from the launcher.");
}
