"""Local evidence only. No active port probes or device control."""

import collections
import hashlib
import hmac
import json
import os
import re
import stat
import subprocess
import time
from links82 import label
from asterlane_core import arp
from asterlane_core.topology import arp_output
from collector90 import private


def neighbors(raw):
    return {
        ip: bytes.fromhex(next(iter(macs)).replace(":", ""))
        for ip, macs in arp.by_address(raw).items()
        if private(ip) and len(macs) == 1 and None not in macs
    }


def fingerprint(secret, gw, mac):
    return hmac.new(secret, gw + mac, hashlib.sha256).hexdigest()


def query(*args):
    try:
        subprocess.run(
            ["/usr/bin/dns-sd", *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=1.6,
        )
    except subprocess.TimeoutExpired as e:
        return (e.stdout or b"")[:65536].decode(errors="replace")
    return ""


def model(txt):
    for line in txt.splitlines():
        if "bytes: " not in line:
            continue
        try:
            data = bytes.fromhex(line.split("bytes: ")[1])
        except ValueError:
            continue
        m = re.search(rb"model=([A-Za-z]+[0-9]+,[0-9]+)", data)
        if m:
            return m[1].decode()
    return ""


def discover(stop, ask=query):
    result = {}
    for kind in ("_companion-link._tcp", "_nut._tcp", "_smb._tcp", "_airplay._tcp", "_ipp._tcp"):
        if stop.is_set():
            break
        raw = ask("-B", kind, "local")
        names = list(
            dict.fromkeys(
                m.group(1).strip()
                for m in re.finditer(
                    r" Add .*?local\.\s+" + re.escape(kind) + r"\.\s+([^\n]+)", raw
                )
            )
        )
        for name in names[:12]:
            if stop.is_set():
                break
            if not name or name.startswith("-") or len(name) > 70:
                continue
            reply = ask("-L", name, kind, "local")
            hosts = set(
                re.findall(r"can be reached at ([A-Za-z0-9][A-Za-z0-9-]*\.local\.):\d+", reply)
            )
            if len(hosts) != 1:
                continue
            host = hosts.pop()
            ips = set(re.findall(r"\s(\d+\.\d+\.\d+\.\d+)\s+\d+\s*$", ask("-G", "v4", host), re.M))
            ident = (
                model(ask("-Q", name + "._device-info._tcp.local.", "TXT"))
                if kind == "_companion-link._tcp"
                else ""
            )
            for ip in ips:
                if not private(ip):
                    continue
                r = result.setdefault(ip, dict(host=host, services=[], title=name, model=ident))
                if r["host"] != host:
                    r["conflict"] = True
                r["services"].append(kind.split(".")[0][1:])
    return result


def poll(owner, stop):
    while not stop.is_set():
        try:
            start = int(time.time())
            before = neighbors(
                arp_output(lambda: subprocess.check_output(["/usr/sbin/arp", "-an"], timeout=4, text=True))
            )
            data = discover(stop)
            owner.discovery93 = (start, before, data)
        except Exception:
            owner.discovery93 = (0, {}, {})
        stop.wait(90)


def ports(v, source, raw=""):
    cache = neighbors(raw)
    reverse = collections.defaultdict(list)
    for ip, mac in cache.items():
        reverse[mac.hex()].append(ip)
    active = []
    by = collections.defaultdict(list)
    if abs(v["ts"] - (source[0].get("ts") or 0)) <= 35:
        for sw in source[3]:
            if not -3 <= v["ts"] - sw["ts"] <= 120:
                continue
            for p in sw["ports"]:
                peers = []
                for value in p["clients"]:
                    if private(value):
                        peers.append(value)
                    elif re.fullmatch(r"[0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5}", value):
                        peers.extend(reverse[re.sub("[:-]", "", value).lower()])
                role = p.get("role")
                direct = (
                    role == "access"
                    and p.get("direct")
                    and p["learned"] == 1
                    and len(peers) == 1
                    and private(p["clients"][0])
                    and p["oper"] == "up"
                )
                item = dict(
                    cable=p.get("cable", ""),
                    errors=p.get("errors"),
                    rx=p.get("rx"),
                    tx=p.get("tx"),
                    poe=p.get("poe"),
                    admin=p.get("admin"),
                    switch=sw["name"],
                    port=p["id"],
                    state=p["oper"],
                    speed=p["speed"],
                    peer=p["peer"],
                    vlan=p["vlan"],
                    source=sw["source"],
                    ts=sw["ts"],
                    role="Direct access"
                    if direct
                    else "AP uplink"
                    if role == "ap-uplink"
                    else "Trunk"
                    if role == "trunk"
                    else "Observed",
                    clients=peers,
                    learned=p["learned"],
                )
                active.append(item)
                for ip in peers:
                    by[ip].append(item)
    for n in v["rows"]:
        hits = by[n["ip"]]
        if hits:
            n["ports93"] = hits[:12]
            if sum(x["role"] == "Direct access" for x in hits) > 1 or (
                "GHz" in n.get("radio91", {}).get("medium", "")
                and any(x["role"] == "Direct access" for x in hits)
            ):
                n["portConflict"] = True
                v["alerts"].append([n["ip"], "Conflicting switch evidence"])
    v["switches93"] = active[:1024]


class Registry:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        db.execute(
            "create table if not exists identities93 (id text primary key, first integer,last integer, ip text,title text,model text)"
        )
        db.execute("create table if not exists moved93(id text primary key, previous text)")
        p = root / "identity93.key"
        if not p.exists():
            with os.fdopen(os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
                f.write(os.urandom(32))
        if (
            not stat.S_ISREG(p.lstat().st_mode)
            or p.stat().st_mode & 0o077
            or p.stat().st_size != 32
        ):
            raise ValueError()
        self.secret = p.read_bytes()

    def enrich(self, v, raw, discovery):
        t = v["ts"]
        cache = neighbors(raw)
        gw = cache.get(v["gateway"])
        ts, before, found = discovery
        rules = {}
        p = self.root / "labels93.json"
        if p.exists():
            try:
                if (
                    not stat.S_ISREG(p.lstat().st_mode)
                    or p.stat().st_size > 131072
                    or p.stat().st_mode & 0o077
                ):
                    raise ValueError()
                rules = json.loads(p.read_text())
                if type(rules) != dict:
                    raise ValueError()
            except Exception:
                rules = {}
                v["alerts"].append(["", "Local identity labels unavailable"])
        for n in v["rows"]:
            ip = n["ip"]
            mac = cache.get(ip)
            r = n.get("radio91", {})
            if ip == "Unattributed":
                continue
            local = ip in v["profiles92"].get("interfaces", {})
            live = local or bool(r or n["sessions"])
            ad = (
                found.get(ip, {})
                if live
                and mac
                and before.get(ip) == mac
                and gw
                and before.get(v["gateway"]) == gw
                and 0 <= t - ts <= 210
                else {}
            )
            key = fingerprint(self.secret, gw, mac) if live and gw and mac else None
            rule = rules.get(key, {})
            if not isinstance(rule, dict):
                rule = {}
            known = bool(r and "name" in rule and rule["name"] == r.get("name"))
            evidence = []
            title = ""
            modelID = ad.get("model", "")
            rank = 0
            if r:
                evidence.append("Router association")
                rank = 1
            if ad:
                evidence.append("Bonjour · " + ad["host"])
                rank = 2
                title = ad["title"]
            if known:
                title = label(rule.get("title"))
                evidence.append(label(rule.get("source")) or "Local inventory")
                rank = 3 if rule["name"] else 2
            if local or ip == v["gateway"] or "NAS endpoint" in n["via"]:
                rank = 3
                evidence.append(
                    "Local interface"
                    if local
                    else "Default route"
                    if ip == v["gateway"]
                    else "NAS session feed"
                )
            if ad.get("conflict") or (
                known and rule.get("model") and modelID and rule["model"] != modelID
            ):
                rank = 0
                title = modelID = ""
                evidence = ["Conflicting device records"]
                v["alerts"].append([ip, evidence[0]])
                key = None
            jobs = set()
            for side, app, port, who, count, *_ in n["sessions"]:
                if side == "Mac" and who == "Process":
                    jobs.add("Local process · " + app)
                elif side == "Mac" and who == "Local":
                    jobs.add("Incoming " + app + " × " + str(count))
                elif side == "NAS":
                    jobs.add("NAS · " + app + " / " + port.split()[0])
            first = None
            previous = ""
            if key:
                rec = self.db.execute(
                    "select first,ip,title,model from identities93 where id=?", (key,)
                ).fetchone()
                first = rec[0] if rec else t
                if rec and rec[1] != ip:
                    self.db.execute("insert or replace into moved93 values(?,?)", (key, rec[1]))
                previous = (
                    self.db.execute("select previous from moved93 where id=?", (key,)).fetchone()
                    or [""]
                )[0]
                if rec and not title and rec[2] and rank < 2:
                    evidence.append("Previously seen as " + rec[2])
                self.db.execute(
                    "insert or replace into identities93 values(?,?,?,?,?,?)",
                    (
                        key,
                        first,
                        t,
                        ip,
                        title or (rec[2] if rec else ""),
                        modelID or (rec[3] if rec else ""),
                    ),
                )
            n["identity93"] = dict(
                title=title,
                model=modelID,
                rank=rank,
                evidence=evidence,
                services=ad.get("services", []),
                jobs=sorted(jobs)[:16],
                first=first,
                previous=previous,
            )
        self.db.execute("delete from identities93 where last<?", (t - 90 * 86400,))
        self.db.execute(
            "delete from identities93 where id in (select id from identities93 order by last desc limit -1 offset 4096)"
        )
        self.db.execute("delete from moved93 where id not in (select id from identities93)")
        v["registry93"] = self.db.execute("select count(*) from identities93").fetchone()[0]
        v["bonjour93"] = ts if 0 <= t - ts <= 210 else None


def transaction_db(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS transactions93(id text primary key,stamp integer,data text)"
    )
    db.execute("CREATE INDEX IF NOT EXISTS transaction_time93 ON transactions93(stamp)")


def transactions(db, t, files, requests):
    # Each log source repeats a rolling window. Preserve multiplicity within a second.
    items = collections.Counter()
    for event in files:
        at = event["ts"]
        if type(at) != int or not t - 604800 <= at <= t + 3:
            continue
        items[
            (
                at,
                "File",
                private(event.get("ip")) or "",
                label(event.get("account")),
                str(event.get("file") or "")[:480],
                event.get("bytes"),
                label(event.get("service")) or "UGOS Files",
            )
        ] += 1
    for at, ip, client, status, count in requests:
        if (
            type(at) != int
            or not t - 604800 <= at <= t + 3
            or not private(ip)
            or type(count) != int
            or not 0 < count <= 10000
            or type(status) != int
            or not 100 <= status <= 599
        ):
            continue
        items[(at, "Request", ip, label(client), "", status, "UGOS")] += count
    for row, num in items.items():
        data = json.dumps(row)
        db.execute(
            "insert or ignore into transactions93 values(?,?,?)",
            (hashlib.sha256(data.encode()).hexdigest(), row[0], json.dumps([*row, num])),
        )
    db.execute("delete from transactions93 where stamp<?", (t - 604800,))
    db.execute(
        "delete from transactions93 where id in (select id from transactions93 order by stamp desc limit -1 offset 25000)"
    )


def ledger(db, t):
    return [
        json.loads(r[0])
        for r in db.execute(
            "select data from transactions93 where stamp between ? and ? order by stamp desc,id limit 500",
            (t - 604800, t),
        )
    ]


def web_reports(folder, t, read):
    batches = []
    for src in ("http0", "http1"):
        try:
            p = max(folder.glob(src + "-??????????.json"))
            data = read(p)
            if (
                data["source"] != src
                or type(data["ts"]) != int
                or not -3 <= t - data["ts"] <= 100
                or p.name != src + "-" + str(data["ts"]) + ".json"
            ):
                continue
            rows = [
                (x["ts"], x["ip"], x["client"], x["status"], 1)
                for x in data["events"][:180]
                if type(x["ts"]) == int and -3 <= t - x["ts"] <= 400
            ]
            batches.append((data["ts"], rows, bool(data["limited"])))
        except Exception:
            continue
    return batches


def import_once(root, db, read):
    path = root / "import93.json"
    if not path.exists():
        return
    if path.stat().st_mode & 0o077 or path.is_symlink():
        raise ValueError()
    data = read(path)
    with db:
        transactions(db, int(time.time()), data["files"], data["requests"])
    path.unlink()
