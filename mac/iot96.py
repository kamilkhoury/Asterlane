"""Local service announcements and one session-scoped Home Assistant connection."""

import http.client
import ipaddress
import json
import queue
import re
import socket
import ssl
import threading
import time
import urllib.parse
import uuid
from evidence93 import query

KINDS = {
    "_home-assistant._tcp": "Home Assistant",
    "_hap._tcp": "HomeKit",
    "_matter._tcp": "Matter",
    "_matterc._udp": "Matter setup",
    "_esphomelib._tcp": "ESPHome",
    "_hue._tcp": "Hue",
    "_mqtt._tcp": "MQTT",
}


def browse(stop, ask=query):
    items = []
    for kind, label in KINDS.items():
        if stop.is_set():
            break
        data = ask("-B", kind, "local")
        for line in data.splitlines():
            match = re.search(
                r"\s(Add|Rmv)\s+\S+\s+(\d+)\s+local\.\s+" + re.escape(kind) + r"\.\s+(.+)$",
                line,
                re.I,
            )
            if not match:
                continue
            op, idx, name = match.groups()
            name = "".join(c for c in name if c.isprintable()).strip()[:90]
            row = [label, name, idx]
            if row in items:
                items.remove(row)
            if op.lower() == "add" and name and len(items) < 128:
                items.append(row)
    return sorted(items)


def lan(ip):
    return any(
        ipaddress.ip_address(ip) in ipaddress.ip_network(c)
        for c in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12", "fc00::/7")
    )


class Hub:
    def __init__(self, url, token):
        u = urllib.parse.urlsplit(url)
        if (
            u.scheme != "https"
            or u.username != None
            or u.path not in ("", "/")
            or u.query
            or u.fragment
            or not u.hostname
            or not re.fullmatch("[a-zA-Z0-9.:-]{1,253}", u.hostname)
            or u.port == 0
        ):
            raise ValueError
        if not re.fullmatch(r"[A-Za-z0-9_.-]{16,4096}", token):
            raise ValueError
        self.host = u.hostname
        self.port = u.port or 443
        self.token = token
        ips = {a[4][0] for a in socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)}
        if not ips or not all(map(lan, ips)):
            raise ValueError
        self.ip = sorted(ips)[0]
        self.ctx = ssl.create_default_context(cafile="/etc/ssl/cert.pem")

    def call(self, path, body=None):
        h = http.client.HTTPSConnection(self.host, self.port, timeout=4, context=self.ctx)
        try:
            # Connect to the checked address without re-resolving it. TLS verifies the entered host.
            with socket.create_connection((self.ip, self.port), timeout=4) as sock:
                h.sock = self.ctx.wrap_socket(sock, server_hostname=self.host)
                h.auto_open = False
                h.request(
                    "GET" if body is None else "POST",
                    "/api/" + path,
                    None if body is None else json.dumps(body),
                    {
                        "Authorization": "Bearer " + self.token,
                        "Content-Type": "application/json",
                        "Connection": "close",
                    },
                )
                r = h.getresponse()
                if r.status in (401, 403):
                    raise PermissionError
                if r.status != 200:
                    raise ValueError
                raw = r.read(4194305)
                if len(raw) > 4194304:
                    raise ValueError
                return json.loads(raw)
        finally:
            h.close()

    def read(self):
        states = self.call("states")
        out = {}
        if not isinstance(states, list):
            raise ValueError
        for row in states:
            k = row["entity_id"]
            if not re.fullmatch(
                r"(?:sensor|binary_sensor|light|switch|fan|climate|cover|lock|alarm_control_panel)\.[a-z0-9_]{1,128}",
                k,
            ):
                continue
            if k in out or len(out) >= 2048:
                raise ValueError
            attr = row.get("attributes") or {}
            out[k] = [
                str(row["state"])[:64],
                str(attr.get("unit_of_measurement", ""))[:12],
                bool("entity_id" in attr or attr.get("is_group")),
            ]
        return out

    def change(self, k, old, action):
        if (
            not re.fullmatch(r"light\.[a-z0-9_]{1,128}", k)
            or k == "light.all"
            or (old, action) not in [("on", "off"), ("off", "on")]
        ):
            raise ValueError

        def get():
            r = self.call("states/" + k)
            attrs = r.get("attributes") or {}
            if r.get("entity_id") != k or "entity_id" in attrs or attrs.get("is_group"):
                raise ValueError
            return r["state"]

        if get() != old:
            return "State changed before confirmation. Nothing sent."
        self.call("services/light/turn_" + action, {"entity_id": k})
        for delay in (0, 0.4, 1):
            time.sleep(delay)
            if get() == action:
                return "Hub confirmed " + k + " · " + action
        return "No matching readback. Check the light before retrying."


class Manager:
    def __init__(self):
        self.hub = None
        self.rows = {}
        self.inbox = queue.Queue(1)
        self.view = {}
        self.ads = {}
        self.busy = False
        self.lock = threading.Lock()

    def start(self, stop):
        def discover():
            while not stop.is_set():
                try:
                    self.ads = dict(services=browse(stop), at=int(time.time()))
                except Exception:
                    self.ads = dict(error=True)
                stop.wait(120)

        def worker():
            while not stop.is_set():
                try:
                    a = self.inbox.get(timeout=1)
                except queue.Empty:
                    if self.hub and time.time() - self.view.get("attempt", 0) > 20:
                        self.handle({})
                    continue
                try:
                    self.handle(a)
                finally:
                    with self.lock:
                        self.busy = False

        for f in (discover, worker):
            threading.Thread(target=f, daemon=True).start()

    def submit(self, a):
        with self.lock:
            if self.busy:
                return False
            self.busy = True
            self.inbox.put_nowait(a)
            return True

    def snapshot(self):
        return dict(self.view, ads=self.ads, busy=self.busy)

    def handle(self, a):
        op = a.get("op")
        note = self.view.get("note", "")
        try:
            if op == "forget96":
                self.hub = None
                self.rows = {}
                self.view = dict(note="Disconnected. Session credentials cleared.")
                return
            if op == "connect96":
                self.hub = None
                self.rows = {}
                self.view = {}
                hub = Hub(a["url"], a.pop("token"))
                rows = hub.read()
                self.hub = hub
                note = "Connected for this session"
            elif self.hub:
                if op == "light96":
                    v = a["value"].split("|")
                    if (
                        len(v) != 4
                        or not self.view.get("online")
                        or v[0] != self.view.get("session")
                        or not 0 <= time.time() - self.view["ts"] <= 45
                        or self.rows.get(v[1]) != [v[2], "", False]
                    ):
                        raise ValueError
                    note = self.hub.change(*v[1:])
                rows = self.hub.read()
            else:
                return
            self.rows = rows
            now = int(time.time())
            self.view = dict(
                host=self.hub.host,
                ip=self.hub.ip,
                session=self.view.get("session") or uuid.uuid4().hex,
                online=True,
                ts=now,
                attempt=now,
                note=note,
                entities=[[k, *v] for k, v in sorted(rows.items())],
            )
        except Exception as e:
            if isinstance(e, PermissionError):
                self.hub = None
                self.rows = {}
                self.view = {}
            reason = (
                "Access denied. Reconnect with a valid token."
                if isinstance(e, PermissionError)
                else "Command unconfirmed. Check the device before retrying."
                if op == "light96"
                else "Check local HTTPS, certificate, access and response size."
            )
            self.view = dict(self.view, attempt=int(time.time()), online=False, note=reason)
