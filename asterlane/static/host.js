import { renderEvidence } from "./network.js";
const titles = {
  system: "Hardware inventory", jobs: "Live processes", map: "Process ancestry", priorities: "Scheduling evidence",
  ram: "Memory and workload history", continuity: "Memory planner", signals: "Measurement evidence", storage: "Copy planner", history: "Resource timeline",
};
const keys = {
  cpu: "CPU", gpu: "GPU peak", memory: "Memory", storage: "Storage", battery: "Battery",
  rx: "Received", tx: "Sent", read: "Read", write: "Written",
};
const missing = "–";
const gib = 2 ** 30;
const size = n => Number.isFinite(n) ? (n / gib).toFixed(2) + " GiB" : missing;
const percent = n => Number.isFinite(n) ? n.toFixed(1) + "%" : missing;
const time = n => Number.isFinite(n) ? new Date(n * 1000).toLocaleString() : missing;
const format = (key, n) => !Number.isFinite(n) ? missing
  : ["rx", "tx", "read", "write"].includes(key) ? (n / 1e6).toFixed(2) + " MB/s" : percent(n);

function el(tag, text, name) {
  const node = document.createElement(tag);
  if (name) node.className = name;
  if (text !== undefined) node.textContent = text ?? missing;
  return node;
}

function cards(parent, rows) {
  const group = el("div", undefined, "host-cards");
  for (const [label, value, note] of rows) {
    const item = el("div");
    item.append(el("small", label), el("b", value ?? missing));
    if (note) item.append(el("span", note));
    group.append(item);
  }
  parent.append(group);
}

function table(parent, headers, rows) {
  const wrap = el("div", undefined, "host-data");
  wrap.dataset.table = headers.join("/");
  wrap.setAttribute("aria-label", headers.join(", "));
  wrap.setAttribute("role", "region");
  const grid = el("table");
  const head = grid.createTHead().insertRow();
  for (const label of headers) {
    const cell = el("th", label);
    cell.scope = "col";
    head.append(cell);
  }
  const body = grid.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of row) tr.append(el("td", value ?? missing));
  }
  if (!rows.length) {
    const blank = body.insertRow().insertCell();
    blank.colSpan = headers.length;
    blank.textContent = "No observations in this window.";
  }
  wrap.append(grid);
  parent.append(wrap);
}

function field(parent, name, kind, options) {
  const label = el("label", name);
  const input = el(options ? "select" : "input");
  if (options) {
    for (const [value, caption] of Object.entries(options)) {
      input.append(new Option(caption, value));
    }
  } else {
    input.type = kind;
    if (kind === "number") {
      input.min = 0;
      input.step = "any";
      input.value = "0";
    }
  }
  label.append(input);
  parent.append(label);
  return input;
}

function volumes(frame) {
  return [...new Set([...Object.keys(frame), ...frame.errors].filter(k => k.startsWith("volume:")))].sort();
}

function disks(content, frame) {
  const names = volumes(frame);
  if (names.length) {
    content.append(el("h3", "Mounted filesystems"), el("p", "Shared capacity can overlap. Mount availability expires after 30 seconds."));
    table(content, ["Label", "Filesystem", "Available", "Total", "Measured"], names.map(name => {
      const row = frame[name];
      return [name.slice(7), row?.fs ?? "Unavailable", size(row?.free), size(row?.total), time(row?.ts)];
    }));
  } else content.append(el("p", "Use --volume LABEL=MOUNT to include a mounted filesystem."));
  if (frame.disks) {
    content.append(el("h3", "Disk activity"), el("p", "Up to 128 OS counters. Device traffic may span several filesystems."));
    table(content, ["Device", "Read", "Write"], frame.disks.map(row =>
      [row.name, format("read", row.read), format("write", row.write)]));
  } else content.append(el("p", "Use --disk-devices to include per-device activity."));
}

function hardware(content, frame) {
  const { machine, cores } = frame.host;
  cards(content, [
    ["Platform", machine.platform, machine.architecture],
    ["CPU", machine.physical, "Physical cores"],
    ["Threads", machine.logical, "Logical processors"],
    ["Memory", size(frame.ram), "Physical capacity"],
    ["Booted", time(machine.booted)],
    ["Supply", frame.plugged === true ? "External" : frame.plugged === false ? "Battery" : missing,
      Number.isFinite(frame.batterySeconds) ? Math.floor(frame.batterySeconds / 60) + " min estimated" : ""],
  ]);
  content.append(el("h3", "Graphics processors"));
  if (frame.graphics?.devices.length) {
    content.append(el("p", "Device counters · " + time(frame.graphics.ts) + " · OS registry order"));
    table(content, ["Device","Reported cores","Device load","Renderer","Tiler"],
      frame.graphics.devices.map((device, index) => ["GPU " + index, device.cores ?? missing,
        percent(device.load),percent(device.renderer),percent(device.tiler)]));
  } else content.append(el("p", "No accelerator counters. On macOS, enable --graphics at launch."));
  disks(content, frame);
  content.append(el("h3", "Processor activity"), el("p", "Up to 30 recent samples per logical processor. Missing values are excluded."));
  table(content, ["Core", "Current", "Mean", "Peak", "Samples"], cores.map(row =>
    ["CPU " + row.index, percent(frame.cores[row.index]), percent(row.mean), percent(row.peak), row.samples]));
}

function events(content, frame) {
  content.append(el("h3", "Session incidents"),
    el("p", "Cleared means fresh evidence no longer met the condition. Unknown or a gap leaves the outcome unresolved."));
  if (!frame.host.events.length) {
    content.append(el("p", "No recorded incidents in this session."));
    return;
  }
  table(content, ["Observation", "First warning", "State", "End of evidence"],
    frame.host.events.map(item => [item.message, time(item.start), item.state, time(item.end)]));
}

function signals(content, frame) {
  events(content, frame);
  cards(content, [
    ["Warnings", frame.alerts.length],
    ["Collector gaps", frame.errors.length, frame.errors.join(", ")],
    ["Observation", time(frame.ts)],
  ]);
  content.append(el("h3", "Local advisory thresholds"),
    el("p", "CPU or busiest reporting GPU ≥95% for 30 s · estimated memory ≥95% for 20 s · storage ≥95% for 10 s · unplugged battery ≤15% immediately. These policies do not control workloads."));
  table(content, ["Resource", "Median", "P95", "Peak", "Prior points"], Object.entries(keys).map(([key, name]) => {
    const sample = frame.baseline[key];
    return [name, ...["median", "p95", "peak"].map(k => format(key, sample?.[k])), sample?.count ?? 0];
  }));
  if (Object.keys(frame.capacity || {}).length) {
    content.append(el("h3","Configured throughput · warning at 95% for 30 seconds"));
    table(content,["Counter","Reference","Current share"],Object.entries(frame.capacity).map(([metric,limit])=>{
      const n=frame.history.at(-1)?.[metric];
      return [keys[metric],format(metric,limit),Number.isFinite(n)?percent(100*n/limit):missing];
    }));
  }
  if (frame.incidents?.length) {
    content.append(el("h3","Saved incidents · latest 100"),el("p","Unconfirmed means a prior session ended without a recorded outcome."));
    table(content, ["Resource","First warning","Evidence","End"],frame.incidents.map(e=>[keys[e.metric] ?? e.metric,time(e.start),e.state,time(e.end)]));
  }
}

function history(content, frame, fields) {
  const key = fields.metric.value;
  const archive = fields.span.value === "archive";
  const points = archive ? frame.archive : frame.history;
  const pageCount = Math.max(1, Math.ceil((points?.length || 0) / 50));
  if (fields.page.options.length !== pageCount) {
    const index = Math.min(Number(fields.page.value), pageCount - 1);
    fields.page.replaceChildren(...Array.from({length: pageCount},
      (_, i) => new Option("Page " + (i + 1), String(i))));
    fields.page.value = String(index);
  }
  fields.page.disabled = pageCount === 1;
  if (!points) {
    content.append(el("p", "Start with --history to retain aggregate observations between sessions."));
    return;
  }
  content.append(el("p", archive ? "Up to seven days of hourly observations." : "Up to 30 minutes of session samples. A dash marks a missing measurement."));
  const values = points.map(row => row[key]).filter(Number.isFinite);
  cards(content, [
    ["Available samples", values.length],
    ["Mean", format(key, values.reduce((sum, x) => sum + x, 0) / values.length)],
    ["Highest", format(key, values.length ? Math.max(...values) : null)],
  ]);
  // Use timestamps for spacing. Long collection gaps break the trace.
  if (values.length && points.length > 1) {
    const plot = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    plot.classList.add("history-line");
    plot.setAttribute("viewBox", "0 0 800 100");
    plot.setAttribute("preserveAspectRatio", "none");
    plot.setAttribute("role", "img");
    const start = points[0].ts;
    const span = points.at(-1).ts - start;
    const ceiling = ["rx","tx","read","write"].includes(key) ? Math.max(...values) || 1 : 100;
    let previous, path = "";
    for (const row of points) {
      if (!Number.isFinite(row[key])) {
        previous = null;
        continue;
      }
      const x = 3 + 794 * (row.ts - start) / (span || 1);
      const y = 96 - row[key] * 92 / ceiling;
      path += previous && row.ts - previous <= (archive ? 3600 : 8) ? "L" : "M";
      path += x + "," + y + "h.1";
      previous = row.ts;
    }
    const line = document.createElementNS(plot.namespaceURI, "path");
    line.setAttribute("d", path);
    plot.append(line);
    const summary = keys[key] + " · 0 to " + format(key, ceiling) + " · " + time(start) + " – " + time(points.at(-1).ts);
    plot.setAttribute("aria-label", summary);
    content.append(plot, el("small", summary));
  }
  const offset = Number(fields.page.value) * 50;
  table(content, ["Time", keys[key]], points.slice().reverse().slice(offset, offset + 50)
    .map(row => [time(row.ts), format(key, row[key])]));
}

function capacity(content, frame, fields, memory) {
  let target = frame;
  if (!memory) {
    const picker = fields.volume;
    for (const key of volumes(frame)) {
      if (![...picker.options].some(option => option.value === key)) {
        picker.add(new Option(key.slice(7), key));
      }
    }
    if (picker.value !== "system") target = frame[picker.value];
  }
  const free = memory ? frame.available : target?.free;
  const total = memory ? frame.ram : target?.total;
  const [request, reserve] = [fields.request.valueAsNumber, fields.reserve.valueAsNumber];
  const valid = [request, reserve].every(n => Number.isFinite(n) && n >= 0 && n * gib <= Number.MAX_SAFE_INTEGER);
  const balance = valid && Number.isFinite(free) && free >= 0 && total > 0 && free <= total ? free - (request + reserve) * gib : null;
  const measured = Number.isFinite(free) && free >= 0 && total > 0 && free <= total;
  if (measured) {
    const bar = el("div", undefined, "capacity");
    const used = total - free;
    const segments = [["Occupied", used]];
    if (valid) {
      segments.push(["Reserve", Math.min(free, reserve * gib)]);
      segments.push(["Request", Math.max(0, Math.min(free - reserve * gib, request * gib))]);
    }
    const key = el("div", undefined, "capacity-key");
    for (const [name, amount] of segments) {
      const fill = el("span");
      fill.style.width = (100 * amount / total) + "%";
      bar.append(fill);
      key.append(el("span", name + " " + size(amount)));
    }
    const left = valid ? Math.max(0, balance) : free;
    key.append(el("span", "Remaining " + size(left)));
    content.append(bar, key);
  }
  cards(content, [
    ["Capacity", size(total)], ["Available", size(free)], ["After request and reserve", size(balance)],
  ]);
  const status = !valid ? "Enter two non-negative sizes." : balance === null
    ? "No current capacity reading." : balance < 0 ? "Shortfall · " + size(-balance) : "Within estimated headroom";
  content.append(el("h3", status),
    el("p", "Estimate only. No space is reserved and no job is started. Recheck availability before proceeding."));
  if (memory) {
    const source = frame.plugged == null ? "Power source unknown" : frame.plugged ? "External power" : "On battery";
    cards(content, [["Charge", percent(frame.battery), source], ["Swap used", size(frame.swap)], ["Processor", percent(frame.cpu)]]);
    events(content, frame);
  } else {
    cards(content, [["Host read", format("read", frame.read)], ["Host write", format("write", frame.write)]]);
    disks(content, frame);
  }
}

function actionPlan(content, fields, frame, query) {
  if (!fields.action.value) return;
  const row = frame.workloads.find(job => String(job.pid) === query);
  const age = Date.now() / 1000 - frame.ts;
  if (!row || !Number.isSafeInteger(row.pid) || row.pid <= 1 || !(row.born > 0) ||
      !Number.isFinite(row.born) || !(age >= 0 && age < 10)) {
    content.append(el("p", "Enter one exact PID from a fresh sample to prepare a terminal command."));
    return;
  }
  const identity = row.pid + "/" + row.born;
  fields.identity ??= identity;
  if (fields.identity !== identity) {
    content.append(el("p", "Identity changed. Review the PID and select an action again."));
    return;
  }
  const action = fields.action.value;
  if (!["inspect","watch","pause","resume","stop","force","restart","force-restart"].includes(action)) return;
  content.append(el("h3", row.name + " · started " + time(row.born)),
    el("p", "Run in the installed environment. Changes require terminal confirmation and can interrupt work. Restart applies only to eligible Mac apps."),
    el("code", "python -m asterlane.control " + row.pid + " " + action + " --born " + row.born));
}

function processMap(content, rows, matches) {
  const known = new Map(rows.map(row => [row.pid, row]));
  content.append(el("p", "Observed parent relationships, ordered from ancestor to child. An omitted parent is outside the visible sample. A relationship alone does not establish causation."));
  for (const job of matches.slice(0, 16)) {
    const path = el("div", undefined, "host-path");
    const chain = [], seen = new Set();
    let row = job;
    while (row && !seen.has(row.pid) && chain.length < 12) {
      seen.add(row.pid);
      chain.unshift(row);
      row = known.get(row.parent);
    }
    if (chain[0].parent) path.append(el("span", "…"));
    for (const item of chain) {
      path.append(el("span", item.name + " · " + item.pid + " · " + percent(item.cpu) + " CPU · " + size(item.rss)));
    }
    path.append(el("strong", (job.status || missing) + " · priority " + (job.priority ?? missing)));
    content.append(path);
  }
  if (matches.length > 16) content.append(el("p", "Showing the first 16 matching paths. Filter by name or PID for a specific process."));
}

function workloads(content, frame, fields, view) {
  if (!frame.processes) {
    const available = {
      map: "Follow observed parent and child links. A parent alone cannot establish why a job started.",
      priorities: "Compare reported scheduling priorities across visible jobs.",
      jobs: "Filter by process name or PID and compare CPU load and resident memory.",
    };
    content.append(el("h3", "Process visibility is off"), el("p", available[view]),
      el("code", "asterlane --processes"),
      el("p", "Opt in at launch to show names, IDs, parent links and priorities in this private session. Omit the option to return to aggregate monitoring."));
    return;
  }
  const query = fields.find.value.trim().toLowerCase();
  const metric = fields.order.value;
  const matches = frame.workloads.filter(row => row.name.toLowerCase().includes(query) || String(row.pid).includes(query));
  const direction = metric === "priority" ? 1 : -1;
  matches.sort((a, b) => Number.isFinite(a[metric]) && Number.isFinite(b[metric])
    ? direction * (a[metric] - b[metric]) : Number(Number.isFinite(b[metric])) - Number(Number.isFinite(a[metric])));
  actionPlan(content, fields, frame, query);
  cards(content, [["Observed", frame.observed], ["Current sample", frame.workloads.length, "Up to 256 by CPU"], ["Matches", matches.length]]);
  if (!matches.length) {
    content.append(el("p", frame.errors.includes("processes") ? "Process enumeration unavailable." : "No matching process in the sample."));
    return;
  }
  if (view === "map") return processMap(content, frame.workloads, matches);
  content.append(el("p", view === "priorities"
    ? "Reported OS priority. Lower nice values represent higher scheduling preference on Unix. No changes are made."
    : "100% represents one logical processor. Resident memory can be shared between processes."));
  table(content, ["Process", "PID", "Parent", "CPU", "Resident", "Priority", "State"],
    matches.map(row => [row.name, row.pid, row.parent, percent(row.cpu), size(row.rss), row.priority, row.status]));
}

const sessions = new WeakMap();

function setup(container, view) {
  const panel = el("section", undefined, "panel host-panel");
  const controls = el("div", undefined, "host-controls");
  const content = el("div");
  const fields = {};
  if (view === "signals") {
    fields.preview = field(controls,"Preview resource",null,keys);
    const button = el("button","Preview warning");
    const sample = el("output");
    sample.setAttribute("aria-live","polite");
    let timer;
    button.onclick = () => {
      clearTimeout(timer);
      sample.textContent = "Preview only · " + keys[fields.preview.value] + " warning";
      sample.className = "warning-sample";
      timer=setTimeout(()=>{ sample.textContent=""; sample.className=""; },7200);
    };
    controls.append(button,sample);
  } else if (view === "history" || view === "ram") {
    fields.metric = view === "ram" ? {value: "memory"} : field(controls, "Metric", null, keys);
    fields.span = field(controls, "Window", null, {session:"Session", archive:"Hourly archive"});
    fields.page = field(controls, "Newest first", null, {0: "Page 1"});
    fields.span.onchange = () => { fields.page.value = "0"; };
  } else if (["jobs", "priorities", "map"].includes(view)) {
    fields.find = field(controls, "Name or PID", "search");
    fields.order = field(controls, "Rank by", null, {cpu:"CPU", rss:"Memory", born:"Newest", priority:"Lowest nice"});
    fields.action = field(controls, "Terminal plan · exact PID", null, {
      "":"None", inspect:"Inspect", watch:"Watch exit", pause:"Pause for 10 s", resume:"Resume",
      stop:"Terminate", force:"Force terminate", restart:"Restart", "force-restart":"Force restart",
    });
    fields.action.onchange = () => { fields.identity = null; };
  } else if (["storage", "continuity"].includes(view)) {
    if (view === "storage") fields.volume = field(controls, "Destination", null, {system:"System"});
    fields.request = field(controls, view === "storage" ? "Copy size · GiB" : "Planned memory · GiB", "number");
    fields.reserve = field(controls, "Reserve · GiB", "number");
  }
  panel.append(el("h2", titles[view]), controls, content);
  container.replaceChildren(panel);
  const state = {view, fields, content, controls};
  controls.oninput = () => renderHost(container, state.frame, view);
  controls.onchange = controls.oninput;
  sessions.set(container, state);
  return state;
}

export function renderHost(container, frame, view) {
  let state = sessions.get(container);
  if (state?.view !== view || !container.contains(state.content)) state = setup(container, view);
  const { fields, content } = state;
  state.frame = frame;
  state.controls.hidden = Boolean(fields.find && !frame?.processes);
  const focusedTable = document.activeElement?.dataset.table;
  const scroll = new Map([...content.querySelectorAll(".host-data")]
    .map(node => [node.dataset.table, [node.scrollLeft, node.scrollTop]]));
  const next = document.createDocumentFragment();
  if (!frame?.host) next.append(el("p", "Waiting for measurements."));
  else if (view === "system") hardware(next, frame);
  else if (view === "signals") signals(next, frame);
  else if (view === "ram") {
    const ram = Number.isFinite(frame.ram) && frame.ram > 0 ? frame.ram : null;
    const used = ram !== null && Number.isFinite(frame.available) && frame.available >= 0
      && frame.available <= ram ? ram - frame.available : null;
    cards(next, [["Estimated used", size(used), "Physical RAM " + size(ram)],
      ["Available", size(used === null ? null : frame.available), "Includes reclaimable pages"],
      ["Swap used", size(frame.swap >= 0 ? frame.swap : null), "Separate from resident memory"]]);
    next.append(el("h3", "Largest resident sets in the process sample"));
    if (frame.processes && frame.workloads?.length) {
      const rows = frame.workloads.filter(row => Number.isFinite(row.rss) && row.rss >= 0)
        .sort((a,b) => b.rss - a.rss).slice(0,10);
      if (!rows.length) next.append(el("p", "Resident sizes unavailable."));
      else table(next, ["Workload", "PID", "Resident"], rows.map(row => [row.name, row.pid, size(row.rss)]));
    } else next.append(el("p", "No process sample available. Process names are private by default."));
    next.append(el("p", "Shared pages can appear in multiple processes. The desktop handles batch controls. Open Continuity to plan a new allocation."),
      el("h3", "Estimated memory use over time"));
    history(next, frame, fields);
  } else if (view === "history") history(next, frame, fields);
  else if (view === "storage" || view === "continuity") capacity(next, frame, fields, view === "continuity");
  else workloads(next, frame, fields, view);
  if (frame && ["storage","system"].includes(view)) renderEvidence(next, frame, view, content);
  content.replaceChildren(next);
  content.querySelectorAll(".host-data").forEach(node => {
    if (node.scrollWidth > node.clientWidth || node.scrollHeight > node.clientHeight) {
      node.tabIndex = 0;
      if (node.dataset.table === focusedTable) node.focus({preventScroll: true});
    }
    if (scroll.has(node.dataset.table)) node.scrollTo(...scroll.get(node.dataset.table));
  });
}
