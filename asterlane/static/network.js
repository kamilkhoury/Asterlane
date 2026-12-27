function node(tag, text) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  return element;
}

function rate(bytes) {
  if (!Number.isFinite(bytes)) return "–";
  if (bytes < 1000) return bytes + " B/s";
  if (bytes < 1e6) return (bytes / 1000).toFixed(1) + " kB/s";
  return (bytes / 1e6).toFixed(2) + " MB/s";
}

function item(title, detail, note) {
  const row = node("li");
  row.append(node("strong", title), node("span", detail));
  if (note) row.append(node("small", note));
  return row;
}

function inventory(band, counts) {
  const clients = band.clients ?? [];
  const label = band.name || "Unnamed band";
  const unique = clients.filter(client => counts.get(client.ip) === 1).length;
  const rows = clients.map(client => {
    const conflict = counts.get(client.ip) > 1;
    return item(
      client.name || client.vendor || "Unnamed client",
      client.ip || "No address reported",
      [client.name && client.vendor, conflict && "Address conflict"].filter(Boolean).join(" · "),
    );
  });
  const note = band.count === clients.length
    ? "Client records can lack a usable address."
    : "The reported total differs from the number of records supplied.";
  return [label, band.count + " reported · " + clients.length + " listed · " + unique + " unique addresses", rows, note];
}

function links(rows) {
  const active = rows.filter(row => row.up).length;
  const cards = [...rows].sort((a, b) => Number(b.up) - Number(a.up)).map(row => {
    const state = row.up == null ? "Unknown" : row.up ? "Up" : "Down";
    const speed = row.speed ? " · " + row.speed + " Mbps" : "";
    return item(
      row.name + " · " + state + speed,
      "↓ " + rate(row.rx) + "   ↑ " + rate(row.tx),
      row.addresses?.join(" · "),
    );
  });
  return ["Interfaces", active + " up · " + cards.length + " listed", cards,
    "Received and sent on this computer. Virtual interfaces can overlap."];
}

function printerName(row) {
  return /^(?:EPSON )?CW-C6500/i.test(row.name) ? "ColorWorks · " + row.name : row.name || "Printer";
}

function radio(name) {
  return /(?:wi-?fi|wireless|(?:2[.]4|5|6|60) *ghz)/i.test(name || "");
}

function printerMap(rows, bands, counts, view) {
  const byAddress = new Map();
  for (const band of bands) {
    for (const client of band.clients ?? []) {
      if (client.ip && counts.get(client.ip) === 1) byAddress.set(client.ip, band.name);
    }
  }
  const fresh = stamp => Number.isFinite(stamp) && stamp <= view.ts && view.ts - stamp <= 90;
  const printers = new Map();
  for (const row of rows) {
    const match = fresh(view.routerAt) && fresh(row.ts) && byAddress.get(row.ip);
    const source = row.wireless === "operator" ? "Operator confirmed"
      : row.wireless === "router" && fresh(row.wirelessAt) ? "Router reported" : "";
    const route = match ? "Address match · " + match : "Band unconfirmed";
    const detail = [source, route, source && match && !radio(match) && "Review path"].filter(Boolean).join(" · ");
    printers.set(row.ip, { row, detail, wireless: source || radio(match) });
  }
  return printers;
}

function printers(records) {
  const cards = [...records.values()].map(({ row, detail }) => {
    const card = item(printerName(row),
      [row.host, row.ip, row.port && "Port " + row.port].filter(Boolean).join(" · ") || "No address supplied",
      [detail, row.configured ? "Configured queue" : "Advertised service",
       Number.isFinite(row.ts) && new Date(row.ts * 1000).toLocaleTimeString()].filter(Boolean).join(" · "));
    card.tabIndex = -1;
    card.dataset.printer = row.ip;
    return card;
  });
  return ["Printers", cards.length + " records", cards,
    "Service advertisements identify endpoints. A shared IP may point to a wireless bridge."];
}

function wireless(records, bands, counts, map) {
  const cards = [];
  for (const { row, detail, wireless } of records.values()) {
    if (!wireless) continue;
    const card = item("", row.ip, detail);
    const button = node("button", printerName(row) + " ↗");
    button.dataset.printer = row.ip;
    button.addEventListener("click", () => {
      const section = map.querySelector('[data-branch="printers"]');
      section.open = true;
      const target = [...section.querySelectorAll("li")].find(el => el.dataset.printer === row.ip);
      target?.focus();
    });
    card.firstChild.append(button);
    cards.push(card);
  }
  const printerCount = cards.length;
  for (const band of bands.filter(b => radio(b.name))) {
    for (const client of band.clients ?? []) {
      const unique = counts.get(client.ip) === 1;
      if (unique && records.get(client.ip)?.wireless) continue;
      cards.push(item(client.name || client.vendor || "Unnamed client", client.ip || "Address unknown",
        [band.name, !unique && "Unresolved"].filter(Boolean).join(" · ")));
    }
  }
  return ["Wireless devices", printerCount + " printer links", cards,
    "Printer links and reported client records may overlap. Radio totals below come only from the router."];
}

function sockets(rows) {
  const cards = rows.map(row => item(
    row.protocol + " · " + row.port + " · " + row.state,
    row.address || "Address unavailable",
    row.pid == null ? "Owner unavailable" : "PID " + row.pid,
  ));
  return ["Local sockets", cards.length + " listed", cards,
    "Local bindings do not establish exposure outside this computer."];
}

// Preserve disclosure state and keyboard focus when only the readings change.
function branch(root, key, [name, detail, cards, note], expanded) {
  const previous = root.querySelector('[data-branch="' + key + '"]');
  const section = node("details");
  section.dataset.branch = key;
  section.open = previous?.open ?? expanded;
  const label = node("summary");
  label.append(node("strong", name), node("span", detail));
  const list = node("ul");
  list.append(...cards);
  section.append(label, node("p", note), list);
  return section;
}

function evidenceCard(row, kind) {
  const fields = [];
  const add = (key, unit) => {
    if (Number.isFinite(row[key])) fields.push(row[key] + " " + unit);
  };
  const pair = (a, b) => a + " → " + b;
  let title;
  switch (kind) {
    case "links":
      title = row.device + " ↔ " + row.switch;
      fields.push(row.medium, "Port " + row.port);
      add("speed", "Mbps");
      break;
    case "flows":
      title = pair(row.client, row.server);
      fields.push(row.service, "Port " + row.port);
      if (row.pid) fields.push("PID " + row.pid);
      break;
    case "writes":
      title = pair(row.client, row.server);
      fields.push(row.volume, row.actor, row.object);
      add("bytes", "B");
      break;
    case "profiles":
      title = row.device + " · " + row.model;
      add("cpu", "CPU cores");
      add("gpu", "GPU cores");
      if (row.memory != null) fields.push((row.memory / 2**30).toFixed(2) + " GiB RAM");
      if (row.generation) fields.push("PCIe Gen " + row.generation);
      add("lanes", "lanes");
      add("temperature", "°C");
      if (row.pid) fields.push("PID " + row.pid + " · " + row.load + "% GPU");
      break;
    case "volumes":
      title = row.device + " · " + row.volume;
      fields.push(row.disk, (row.free / 1e9).toFixed(2) + " GB free of " + (row.total / 1e9).toFixed(2),
        "Read " + rate(row.rx), "Write " + rate(row.tx));
      add("temperature", "°C");
      break;
    case "radio":
      title = pair(row.station, row.receiver);
      fields.push(row.band, row.signal + " dBm");
      break;
    case "sensors":
      title = row.device + " · " + row.sensor;
      fields.push(row.value + " " + row.unit);
      break;
  }
  return item(title, fields.join(" · "), row.source + " · " + new Date(row.ts * 1000).toLocaleString());
}

const sections = {
  links: "Physical connections", flows: "Service paths", writes: "Storage writes",
  profiles: "Device profiles", volumes: "Remote storage", radio: "Radio paths",
  sensors: "External sensors", history: "Session observations",
};

export function renderEvidence(container, frame, view = "network", previous = container) {
  const feeds = frame.network?.fabric;
  if (!feeds) return;
  const kinds = {
    network: Object.keys(sections), system: ["profiles"], storage: ["volumes", "writes"],
    radio: ["radio", "history"], sensors: ["sensors", "history"],
  }[view];
  const map = node("div");
  map.className = "network-map";
  const now = Date.now() / 1000;
  for (const kind of kinds) {
    const past = kind === "history";
    const rows = (feeds[kind] || []).filter(row => past
      ? view === "network" || row.kind === view : row.ts <= now && now - row.ts <= 90);
    if (!rows.length) continue;
    const cards = rows.map(row => evidenceCard(row, past ? row.kind : kind));
    const note = past ? "Earlier samples from this session. Limited to 128 across all feeds."
      : "Collector reported within 90 s. Verify the source before acting.";
    const prior = previous.querySelector('[data-branch="evidence-' + kind + '"]');
    const next = branch(previous, "evidence-" + kind,
      [sections[kind], rows.length + " records", cards, note], !past);
    map.append(next);
    if (prior && view !== "network") {
      const y = prior.querySelector("ul").scrollTop;
      const focused = prior.contains(document.activeElement);
      queueMicrotask(() => {
        next.querySelector("ul").scrollTop = y;
        if (focused && document.activeElement === document.body) {
          next.querySelector("summary").focus({preventScroll: true});
        }
      });
    }
  }
  if (feeds.rejected) map.append(node("p", feeds.rejected + " invalid, conflicting or stale observations excluded."));
  if (map.childElementCount) container.append(map);
}

export function renderNetwork(container, frame) {
  const view = frame.network;
  if (!view) {
    const setup = node("section");
    setup.className = "panel";
    const failed = frame.errors.includes("network");
    setup.append(node("h2", failed ? "Network readings unavailable" : "Network details are off"),
      node("p", failed ? "No valid interface report is available. Check the local monitor in the launching terminal."
        : "Opt in at launch to compare each interface’s received and sent traffic. This also exposes local addresses in the private dashboard."),
      node("code", "asterlane --network"),
      node("p", "Optional sources include --listeners for local endpoints, --printers for macOS printer services and --router-report FILE for a supplied inventory."),
      node("p", "Check interface names and the observation time after launch. Omit these options to return to aggregate monitoring."));
    container.replaceChildren(setup);
    return;
  }
  const timestamp = value => Number.isFinite(value)
    ? new Date(value * 1000).toLocaleTimeString() : "Time unavailable";
  const selected = document.activeElement?.closest("#networkArea [data-branch]")?.dataset.branch;
  const focused = document.activeElement?.dataset.printer;
  const positions = new Map([...container.querySelectorAll("details")].map(section =>
    [section.dataset.branch, section.querySelector("ul").scrollTop]));
  const map = node("div");
  map.className = "network-map";
  const heading = node("div");
  heading.append(node("strong", "This computer"), node("small", timestamp(view.ts)));
  map.append(heading);
  const bands = view.bands ?? [];
  const counts = new Map();
  const summary = node("div");
  summary.className = "link-overview";
  const interfaces = view.interfaces ?? [];
  const up = interfaces.filter(link => link.up).length;
  const provider = bands.length ? bands.length + " bands reported" : "No router report";
  const feed = view.fabric?.links?.length ? "See reported links" : "Physical path unknown";
  for (const [title, value] of [
    ["Host interfaces", up + " up · " + interfaces.length + " listed"],
    ["Router inventory", provider], ["Switch ports", feed],
  ]) {
    const cell = node("div");
    cell.append(node("small", title), node("strong", value));
    summary.append(cell);
  }
  map.append(summary);
  for (const band of bands) {
    for (const client of band.clients ?? []) {
      if (client.ip) counts.set(client.ip, (counts.get(client.ip) ?? 0) + 1);
    }
  }
  const records = printerMap(view.printers ?? [], bands, counts, view);
  const devices = wireless(records, bands, counts, map);
  if (devices[2].length) map.append(branch(container, "wireless", devices, true));
  if (view.printers?.some(row => row.linksUnavailable)) map.append(node("p", "Private printer links unavailable."));
  if (records.size) map.append(branch(container, "printers", printers(records), true));
  map.append(branch(container, "links", links(view.interfaces ?? []), !bands.length));
  if (view.sockets?.length) map.append(branch(container, "sockets", sockets(view.sockets), false));
  map.append(node("h3", bands.length ? "Router snapshot · " + timestamp(view.routerAt) : "No router inventory supplied"));
  bands.forEach((band, index) => {
    const key = Array.from(band.name ?? "", c => c.codePointAt(0)).join("-");
    const unique = bands.filter(other => other.name === band.name).length === 1;
    map.append(branch(container, unique ? "band-" + key : "unresolved-" + index, inventory(band, counts), true));
  });
  for (const reason of view.errors ?? []) map.append(node("p", reason));
  renderEvidence(map, frame, "network", container);
  container.replaceChildren(map);
  let restored = false;
  for (const section of map.querySelectorAll("details")) {
    section.querySelector("ul").scrollTop = positions.get(section.dataset.branch) ?? 0;
    if (section.dataset.branch === selected && !selected.startsWith("unresolved-")) {
      restored = true;
      const target = focused && [...section.querySelectorAll("[data-printer]")].find(el => el.dataset.printer === focused);
      (target || section.querySelector("summary")).focus({ preventScroll: true });
    }
  }
  if (selected && !restored) {
    heading.tabIndex = -1;
    heading.focus({preventScroll: true});
  }
}
