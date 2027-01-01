import { renderEvidence } from "./network.js";
export const tools = {
  downloads: "Downloads", queue: "Queue", inference: "Inference",
  assistance: "Local assistance", iot: "Sensors & IoT", radio: "Radio",
};

const symbols = {
  overview: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  map: "M3 9h6v6H3z M15 3h6v6h-6z M15 15h6v6h-6z M9 11l6-5 M9 13l6 5",
  signals: "M3 12h4l3-9 4 18 3-9h4",
  history: "M3 5v6h6 M3 11a9 9 0 1 1 2 7 M12 7v5l4 2",
  jobs: "M3 6h2m4 0h12 M3 12h2m4 0h12 M3 18h2m4 0h12",
  priorities: "M3 6h5m4 0h9 M3 12h11m4 0h3 M3 18h4m4 0h10 M9 4v4m6 2v4m-7 2v4",
  system: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  ram: "M2 6h20v11H2z M6 9v5m4-5v5m4-5v5m4-5v5M6 17v3m6-3v3m6-3v3",
  storage: "M5 4h14l3 10v6H2v-6z M2 14h20 M5 17h3",
  network: "M9 3h6v6H9z M12 9v4M5 16v-3h14v3M2 16h6v5H2z M16 16h6v5h-6z",
  continuity: "M12 2l8 4v6q0 6-8 10-8-4-8-10V6z M8 12l3 3 5-6",
  downloads: "M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5",
  queue: "M3 6h9M3 12h6M3 18h9M13 9l5 3-5 3z",
  inference: "M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10",
  assistance: "M5 5h14v12h-8l-5 4v-4H5zM8 11h2l2-3 2 6 2-3",
  iot: "M3 17l6-9 6 8 6-10M3 21h18M8 4h2m4 16h2",
  radio: "M12 18V9m-4 6a6 6 0 0 1 0-9m8 0a6 6 0 0 1 0 9M5 18A10 10 0 0 1 5 3m14 0a10 10 0 0 1 0 15M9 21h6",
};

const when = t => new Date(t * 1000).toLocaleString();
function bytes(value) {
  if (!Number.isFinite(value)) return "–";
  const scale = Math.min(4, Math.floor(Math.log10(Math.max(1, value)) / 3));
  return (value / 1000 ** scale).toFixed(scale ? 2 : 0) + " " + ["B", "kB", "MB", "GB", "TB"][scale];
}

function el(tag, value = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}

export function symbol(view) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", symbols[view]);
  svg.append(path);
  return svg;
}

function setup(area, view) {
  const card = el("section");
  card.className = "panel";
  card.dataset.view = view;
  const bar = el("div");
  bar.className = "tool-heading";
  const title = el("h2");
  const stamp = el("small");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Filter records";
  search.setAttribute("aria-label", "Filter " + tools[view]);
  search.hidden = true;
  const heading = el("div");
  heading.append(title, stamp);
  bar.append(symbol(view), heading, search);
  const body = el("div");
  const list = el("div");
  list.className = "facts";
  const empty = el("p", "No matching records.");
  const filter = () => {
    const term = search.value.trim().toLowerCase();
    let matches = 0;
    for (const row of list.children) {
      row.hidden = !!term && !row.textContent.toLowerCase().includes(term);
      if (!row.hidden) matches++;
    }
    empty.hidden = !term || matches > 0;
  };
  search.oninput = filter;
  card.append(bar, body, list, empty);
  area.replaceChildren(card);
  return {view, title, stamp, search, body, list, filter};
}

// One panel retains only the preceding frame. Never infer activity from an open worker.
function transferMeter(panel, key, label, done, total, ts, active, name = "") {
  if (!Number.isSafeInteger(done) || !Number.isSafeInteger(total) || done < 0 || total <= 0 || done > total) {
    return el("small", "Exact byte count unavailable");
  }
  const previous = key ? panel.previous.get(key) : null;
  if (previous?.summary === document.activeElement) panel.focus = previous.summary;
  const age = Date.now() / 1000 - ts;
  const elapsed = ts - previous?.ts;
  const moving = active && done < total && age >= 0 && age < 10 && (
    (elapsed > 0 && elapsed <= 10 && done > previous.done) ||
    (elapsed === 0 && done === previous.done && previous.moving)
  );
  const details = previous?.details ?? el("details");
  details.className = "transfer";
  const percent = (done === total ? 100 : Math.min(99.99, Math.floor(done / total * 10000) / 100)) + "%";
  const summary = previous?.summary ?? el("summary");
  summary.textContent = label + " · " + bytes(done) + " · " + percent;
  details.dataset.counter = label;
  const track = el("span");
  const title = name ? name + " · " + label : label;
  summary.setAttribute("aria-label", title + " · " + percent);
  summary.title = "Inspect exact byte counts";
  track.className = "transfer-track";
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", title);
  track.setAttribute("aria-valuenow", done);
  track.setAttribute("aria-valuemax", total);
  const fill = el("i");
  fill.style.width = done / total * 100 + "%";
  if (moving) {
    fill.classList.add("advancing");
    setTimeout(() => fill.classList.remove("advancing"), (10 - age) * 1000);
  }
  track.append(fill);
  summary.append(track);
  summary.onkeydown = event => {
    if (event.key === "Escape") details.open = false;
  };
  const count = value => value.toLocaleString() + " B";
  details.replaceChildren(summary, el("small", count(done) + " of " + count(total) + " · " +
    count(total - done) + " remaining · " + when(ts)));
  if (key) panel.meters.set(key, {details, summary, ts, done, moving});
  return details;
}

// Reports arrive in update order. Keep unique transfers in first-observed order.
function orderedTransfers(panel, rows) {
  const keys = rows.map(r => JSON.stringify([r.title, r.destination, r.app, r.revision, r.total, r.files]));
  const previous = panel.order ?? [];
  const next = previous.filter(key => keys.includes(key));
  for (const key of keys) if (!next.includes(key)) next.push(key);
  panel.order = next;
  return rows.map((report, i) => ({
    report, rank: next.indexOf(keys[i]),
    id: keys.indexOf(keys[i]) === keys.lastIndexOf(keys[i]) ? keys[i] : null,
  })).sort((a,b) => a.rank - b.rank);
}

const panels = new WeakMap();

export function renderTools(area, frame, view) {
  let panel = panels.get(area);
  if (panel?.view !== view) {
    panel = setup(area, view);
    panels.set(area, panel);
  }
  panel.previous = panel.meters ?? new Map();
  panel.meters = new Map();
  panel.focus = null;
  const meterFocused = area.contains(document.activeElement) && document.activeElement.matches(".transfer summary");
  const {title, stamp, search, body, list, filter} = panel;
  const content = document.createDocumentFragment();
  const cards = document.createDocumentFragment();
  const note = message => content.append(el("p", message));
  const heading = (label, ts) => {
    title.textContent = label;
    stamp.textContent = ts ? when(ts) : "No current report";
  };
  const setupHint = (name, option, message) => {
    heading(name);
    const source = {downloads: "downloads", inference: "model", iot: "instruments",
      radio: "instruments", queue: "queue"}[view];
    const failed = frame.errors.includes(source) || (view === "downloads" && frame.errors.includes("modelTransfers"));
    stamp.textContent = failed ? "Report unavailable" : "Optional source";
    if (failed) note("Waiting for a valid local report. Check the source and access in the launching terminal.");
    content.append(el("p", message), el("code", "asterlane " + option));
    note("Launch option only. Omit it next time to stop sharing this source with the dashboard.");
  };
  function item(label, value, detail, state) {
    const box = el("article");
    if (state) box.dataset.state = state;
    box.append(el("small", label), el("strong", value), el("span", detail));
    cards.append(box);
  }
  if (view === "downloads") {
    const reports = frame.modelTransfers;
    if (reports?.errors) note("Some transfer reports could not be read.");
    const rows = reports?.rows ?? [];
    for (const {report: r, id} of orderedTransfers(panel, rows)) {
      const age = Date.now() / 1000 - r.ts;
      const fresh = age >= 0 && age < 10;
      const phase = {receiving:"Receiving", readback:"Verifying", complete:"Worker complete",
        paused:"Paused", failed:"Failed"}[r.phase];
      const label = !fresh && !r.complete ? "Last report · " + phase : phase;
      item(r.title, label, [r.destination, r.app, bytes(r.total), when(r.ts)].join(" · "),
        r.phase === "failed" ? "review" : "");
      const card = cards.lastChild;
      card.classList.add("report");
      const meter = (title, done, state) => transferMeter(panel, id && id + state, title,
        done, r.total, r.ts, Boolean(id && fresh && r.phase === state), r.title);
      card.append(meter("Received", r.received, "receiving"),
        meter("Verified", r.verified, "readback"),
        el("small", r.checked + " of " + r.files + " files checked by worker · Revision " + r.revision));
      if (!id) card.append(el("p", "Duplicate identity. Activity tracking unavailable."));
      if (!r.complete && !fresh) card.append(el("p", "Report outside the 10 s window. Activity unconfirmed."));
    }
    const data = frame.downloads;
    if (!data) {
      if (rows.length) heading("Model transfers", Math.max(...rows.map(r => r.ts)));
      else if (reports) {
        heading("Model transfers");
        note("No transfer records in the selected report directory.");
      } else {
        setupHint("Folder activity", "--downloads DIRECTORY", "Observe regular files in one local folder and compare SHA-256 fingerprints.");
        note("For managed downloads, read progress and verified bytes from a private report directory.");
        content.append(el("code", "asterlane --model-transfers DIRECTORY"));
      }
    } else {
      const growing = data.rows.filter(row => row.state === "Growing").length;
      const pending = data.rows.filter(row => ["Awaiting baseline", "Changed"].includes(row.state)).length;
      const unavailable = data.rows.filter(row => row.state === "Verification unavailable").length;
      const review = data.missing.length + data.rows.filter(row => row.state === "Digest mismatch").length;
      heading(data.rows.length + " files · " + growing + " growing · " + pending + " pending · " + unavailable + " unavailable · " + review + " to review", data.ts);
      note("SHA-256 uses the selected ledger or the first stable observation this session. A steady size does not confirm completion.");
      if (data.limited) note("Showing the first 512 entries. Missing-file checks suspended.");
      for (const name of data.missing) item(name, "Missing", "Previously observed this session", "review");
      for (const row of data.rows) {
        const rate = Number.isFinite(row.rate) ? bytes(row.rate) + "/s" : "Rate unknown";
        const changed = row.state === "Digest mismatch" || row.state === "Verification unavailable";
        item(row.name, row.state, bytes(row.size) + " · " + rate + "\n" + (row.updated == null ? "Time unavailable" : when(row.updated)) + (row.checked == null ? "" : " · Hashed " + bytes(row.checked)) + (row.event != null ? " · Record " + row.event + " · " + row.decision : ""),
          changed ? "review" : row.state === "Growing" ? "active" : "");
      }
    }
  } else if (view === "iot" || view === "radio") {
    const rows = frame.instruments?.[view === "iot" ? "sensors" : "radio"]?.slice();
    if (!rows) {
      setupHint(view === "iot" ? "External sensor readings" : "Receiver observations", "--instruments FILE",
        view === "iot" ? "Use a local report or --node PROFILE for a paired controller. Check the device, unit and observation time."
          : "Supply receiver observations with source, value and units. A reported signal alone cannot identify a connected device.");
    } else {
      heading(rows.length + (rows.length === 1 ? " reading" : " readings"), frame.instruments.ts);
      note(!rows.length ? "The latest report contains no readings for this view." :
        view === "iot" ? "Values and units come from the reporting instrument. Monitoring only."
          : "Grouped by receiver. A sighting does not imply network membership.");
      if (view === "radio") rows.sort((a,b) => a.source.localeCompare(b.source));
      for (const row of rows) item(row.name, row.value + " " + row.unit, row.source);
    }
  } else if (view === "queue") {
    const queue = frame.queue;
    if (!queue) {
      setupHint("Copy worker", "--queue-report DIRECTORY", "Select the private directory where the copy worker writes its status.");
    } else {
      const old = Date.now() / 1000 - queue.ts > 30;
      heading("File " + queue.index + " of " + queue.count + " · " + queue.phase, queue.ts);
      if (old) note("Historical report. Current activity is unconfirmed.");
      if (queue.retries) {
        const state = !old && queue.phase === "retrying" ? "Retry delay · " + queue.delay + " s" : "Recovery history";
        item(state, String(queue.retries), "Retries recorded by this worker");
      }
      for (const step of (queue.transitions ?? []).slice(-4).reverse()) {
        item(step.phase, bytes(step.done), when(step.ts));
      }
      if (queue.total) {
        const key = JSON.stringify([queue.index, queue.count, queue.phase, queue.total, queue.retries,
          queue.transitions?.at(-1)?.ts]);
        const active = ["copying", "resuming", "verifying"].includes(queue.phase);
        content.append(transferMeter(panel, key, "Phase progress", queue.done, queue.total, queue.ts, active));
      } else note("Empty file");
      if (queue.sha256) item("SHA-256 · verified file", queue.sha256, "Reported by the copy worker", "digest");
      else item("Last reported rate", queue.rate > 0 ? bytes(queue.rate) + "/s" : "–", "A completed phase alone cannot confirm integrity.");
    }
  } else if (view === "assistance") {
    const alerts = frame.alerts ?? [];
    heading(alerts.length ? "Local recommendations" : "No current recommendations", frame.ts);
    note("Local rules evaluate available evidence. No prompts or readings are sent to a model.");
    const guard = frame.response;
    if (guard) {
      const fresh = guard.fresh && Date.now()/1000 - guard.ts <= 8 && Date.now()/1000 >= guard.ts;
      item("Admission guard", fresh ? guard.holds.length + " holds" : "Evidence unavailable",
        "New work only · enrolled supervisors · " + when(guard.ts));
      if (fresh) for (const hold of guard.holds) {
        item(hold.metric, hold.received ? "Admission deferred" : "Awaiting confirmation",
          "Up to " + hold.seconds + " s remaining at observation", "review");
      }
      for (const event of guard.history) item(event.metric, event.outcome, when(event.ts));
    } else if (!frame.errors.includes("response")) {
      note("Use --guard with the same private directory on the monitor and supervisor to defer new work.");
    }
    for (const alert of alerts) item(alert.metric, alert.level, alert.message, "review");
    item("Model endpoint", frame.model?.restricted ? "Inventory requires authorization" :
      frame.model ? "Responding" : "No current report", "Open Inference for service checks.");
    note("For a separate CPU consultation, select a trusted local endpoint. Append --model-key FILE when authentication is required.");
    content.append(el("code", "python -m asterlane.advice --port PORT cpu"));
  } else {
    const model = frame.model;
    if (model) {
      heading(model.restricted ? "Inventory requires authorization" : "Local endpoint responding", model.ts);
      item("Health and inventory", model.ms + " ms", "Round trip for both checks");
      for (const name of model.names) item("Advertised model", name, "Generation untested");
    } else {
      setupHint("Local model service", "--model-port PORT", "Check the health and inventory of a compatible loopback service.");
    }
  }
  if (view === "radio" || view === "iot") renderEvidence(content,frame,view === "iot" ? "sensors" : view,body);
  if (view === "inference" || view === "assistance") {
    const usage = frame.usage;
    if (usage) {
      const rate = n => Number.isFinite(n) ? n.toFixed(2) + " tokens/s" : "–";
      item("Server output", usage.output ?? "–", "Input · " + (usage.input ?? "–") + " tokens since server reset");
      item("Generation average",rate(usage.average),"Total output divided by reported decode time");
      item("Latest interval",rate(usage.rate),"Peak interval · " + rate(usage.peak));
      item("Requests in progress",usage.running ?? "–", "Server scope · " + when(usage.ts));
    } else note("Token counters unavailable. Enable --model-metrics with a compatible local endpoint.");
  }
  body.replaceChildren(content);
  list.replaceChildren(cards);
  search.hidden = !search.value && search !== document.activeElement && list.childElementCount < 5;
  filter();
  if (panel.focus?.getClientRects().length) panel.focus.focus({preventScroll: true});
  else if (meterFocused) {
    title.tabIndex = -1;
    title.focus({preventScroll: true});
  }
  panel.previous = null;
}
