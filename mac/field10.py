"""Private device registry, bounded sensor history, direct transport and state checks."""

import collections
import concurrent.futures
import hashlib
import ipaddress
import json
import os
import queue
import re
import sqlite3
import ssl
import stat
import threading
import time
import tempfile
from pathlib import Path
import iot96
import streams10
from asterlane_core.transport_events import DeviceConnection


def safe(s):
    return isinstance(s, str) and bool(re.fullmatch("[A-Za-z0-9_-]{1,40}", s))


def real(n):
    return type(n) in (int, float) and -1e15 < n < 1e15


def uid(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:20]


def validate(p):
    if type(p) != dict or not safe(p.get("id")):
        raise ValueError
    kind = p["kind"]
    if kind != "node" and "ip" in p:
        raise ValueError
    if kind == "node":
        if (
            not iot96.lan(str(ipaddress.IPv4Address(p["ip"])))
            or type(p["port"]) != int
            or not 1024 <= p["port"] <= 65535
        ):
            raise ValueError
        if not re.fullmatch("[a-f0-9]{64}", p["token"]) or type(p.get("control", False)) != bool:
            raise ValueError
        ssl.PEM_cert_to_DER_cert(p["cert"])
    elif kind == "serial":
        if not re.fullmatch("/dev/cu[.]usb(?:serial|modem)[a-zA-Z0-9_-]+", p["port"]):
            raise ValueError
    elif kind == "mqtt":
        if (
            not re.fullmatch("[a-f0-9]{64}", p["token"])
            or type(p["port"]) != int
            or not 1024 <= p["port"] <= 65535
        ):
            raise ValueError
    elif kind != "file":
        raise ValueError
    if not isinstance(p.get("zone", ""), str) or len(p.get("zone", "")) > 50:
        raise ValueError
    for k, r in p.get("rules", {}).items():
        if (
            not safe(k)
            or not all(real(r[x]) for x in ("low", "high", "hysteresis"))
            or not 0 <= 2 * r["hysteresis"] < r["high"] - r["low"]
        ):
            raise ValueError
        if not isinstance(r.get("unit"), str):
            raise ValueError
    return p


def call(p, old=None):
    # Pairing profile is the explicit trust anchor. No DNS, redirects or proxies.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cadata=p["cert"])
    c = DeviceConnection(p["ip"], p["port"], context=ctx, timeout=3)
    try:
        c.connect()
        c.auto_open = False
        if c.sock.getpeercert(True) != ssl.PEM_cert_to_DER_cert(p["cert"]):
            raise ValueError
        c.request(
            "GET" if old is None else "POST",
            "/state",
            None if old is None else json.dumps({"old": old}),
            {"Authorization": "Bearer " + p["token"]},
        )
        r = c.getresponse()
        if r.status != 200:
            raise ValueError
        b = r.read(131073)
        if len(b) > 131072:
            raise ValueError
        v = json.loads(b)
        if v["id"] != p["id"]:
            raise ValueError
        return v
    finally:
        c.close()


def readfile(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError
    with path.open("rb") as f:
        b = f.read(65537)
    if len(b) > 65536:
        raise ValueError
    return json.loads(b)


def normalize(doc, now):
    t = doc["ts"]
    seen = set()
    rows = []
    if (
        not real(t)
        or not 0 < t <= now + 5
        or not isinstance(doc["rows"], list)
        or len(doc["rows"]) > 128
    ):
        raise ValueError
    for row in doc["rows"]:
        k = row["id"]
        v = row["value"]
        unit = row.get("unit", "")
        bus = row.get("bus", "Unspecified")
        ttl = row.get("ttl", 60)
        if (
            not safe(k)
            or k in seen
            or not real(v)
            or not isinstance(bus, str)
            or len(bus) > 56
            or not isinstance(unit, str)
            or len(unit) > 18
            or type(ttl) != int
            or not 1 <= ttl <= 86400
        ):
            raise ValueError
        bus.encode()
        unit.encode()
        seen.add(k)
        rows.append(dict(id=k, value=v, unit=unit, bus=bus, ttl=ttl, ts=t))
    return rows


def evaluate(r, rule, prior, now):
    if now - r["ts"] > r["ttl"]:
        return "Stale"
    if not rule:
        return "Observed"
    if rule["unit"] != r["unit"]:
        return "Unit conflict"
    x = r["value"]
    h = rule["hysteresis"]
    if x > rule["high"] or prior == "High" and x > rule["high"] - h:
        return "High"
    if x < rule["low"] or prior == "Low" and x < rule["low"] + h:
        return "Low"
    return "In range"


class Expired(Exception):
    pass


def current(p, doc, now, minimum=0):
    if not isinstance(doc, dict) or doc.get("id") != p["id"]:
        raise ValueError("Device identity changed")
    stamp = doc.get("ts")
    if not real(stamp) or not -2 <= now - stamp <= 20 or stamp < minimum:
        raise Expired("Stale device state")
    normalize(doc, now)
    return stamp


def trim(db, now):
    for identity, days in db.execute("select d,days from retention"):
        cutoff = now - days * 86400
        db.execute("delete from sample where d=? and t<?", (identity, cutoff))
        db.execute("delete from events where d=? and t<?", ("uid:" + identity, cutoff))
        db.execute("delete from incident where dev=? and cleared<?", (identity, cutoff))


def erase(db, identity, confirmation):
    if not re.fullmatch("[a-f0-9]{20}", identity) or confirmation != "ERASE " + identity:
        raise ValueError("Confirmation required")
    with db:
        db.execute("delete from sample where d=?", (identity,))
        db.execute("delete from events where d=?", ("uid:" + identity,))
        db.execute("delete from incident where dev=? and cleared is not null", (identity,))
        db.execute("delete from retention where d=?", (identity,))


class Field:
    def __init__(self, root):
        self.root = root / "Field10"
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.commands = queue.Queue(8)
        self.snap = {}
        self.profiles = {}
        self.frames = {}
        self.sources = {}
        self.note = ""
        self.waiting = {}
        self.untrusted = set()

    def start(self, stop):
        threading.Thread(target=self.loop, args=(stop,), daemon=True).start()

    def submit(self, a):
        try:
            self.commands.put_nowait(a)
        except queue.Full:
            self.note = "Request queue busy"

    def pair(self, p):
        validate(p)
        key = p["id"]
        if key in self.profiles or len(self.profiles) >= 32:
            raise ValueError
        if p["kind"] == "node":
            current(p, call(p), time.time())
        if p["kind"] == "serial":
            streams10.check101(p["port"])
        if p["kind"] == "serial" and not Path(p["port"]).exists():
            raise ValueError
        if p["kind"] in ("serial", "mqtt") and any(
            other["kind"] == p["kind"] and other["port"] == p["port"]
            for other in self.profiles.values()
        ):
            raise ValueError
        target = self.root / (key + ".pair")
        with tempfile.NamedTemporaryFile(dir=self.root, mode="w", delete=False) as f:
            json.dump(p, f)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(f.name, target)
        finally:
            os.unlink(f.name)
        self.db.execute("delete from trust_hold where d=?", (uid(p),))
        self.profiles[key] = p
        self.log(key, "Enrolled · " + p["kind"])

    def remove(self, k):
        if k not in self.profiles:
            raise KeyError(k)
        (self.root / (k + ".pair")).unlink()
        del self.profiles[k]
        self.frames.pop(k, None)
        self.untrusted.discard(k)
        if k in self.sources:
            self.sources.pop(k).close()

    def fetch(self, p):
        k = p["id"]
        if p["kind"] == "node":
            return call(p)
        if p["kind"] == "file":
            return readfile(self.root / (k + ".json"))
        if k not in self.sources:
            import streams10

            self.sources[k] = streams10.Source(p)
        return self.sources[k].get()

    def store(self, p, doc, now):
        k = p["id"]
        old = self.frames.get(k, {})
        if p["kind"] == "node":
            current(p, doc, now, old.get("ts", 0))
        rows = normalize(doc, now)
        if doc["ts"] < old.get("ts", 0):
            raise ValueError
        last = {r["id"]: r for r in old.get("rows", [])}
        if doc["ts"] == old.get("ts") and [
            (r["id"], r["value"], r["unit"], r["bus"]) for r in rows
        ] != [(r["id"], r["value"], r["unit"], r["bus"]) for r in last.values()]:
            raise ValueError
        for r in rows:
            before = last.get(r["id"], {})
            rule = p.get("rules", {}).get(r["id"])
            prior = before.get("state")
            r["state"] = evaluate(r, rule, prior, now)
            if rule:
                r["limits"] = [rule["low"], rule["high"]]
            if before and before["unit"] != r["unit"]:
                r["state"] = "Unit conflict"
            self.incident(p, r["id"], r["state"], now)
            if before.get("ts") != r["ts"]:
                self.db.execute(
                    "insert or ignore into sample values(?,?,?,?,?,?)",
                    (uid(p), r["id"], r["ts"], r["value"], r["unit"], r["state"]),
                )
            if r["state"] != prior and (prior or r["state"] not in ("In range", "Observed")):
                self.log(k, r["id"] + " · " + r["state"])
        self.incident(p, "@feed", "Connected", now)
        for missing in last.keys() - {r["id"] for r in rows}:
            self.incident(p, missing, "Missing", now)
        value = doc.get("indicator")
        enabled = (
            p["kind"] == "node" and p.get("control") and type(value) == int and value in (0, 1)
        )
        self.frames[k] = dict(
            rows=rows, ts=doc["ts"], observed=now, online=True, indicator=value if enabled else None
        )

    def log(self, k, text):
        owner = "uid:" + uid(self.profiles[k]) if k in self.profiles else k
        self.db.execute("insert into events values(?,?,?)", (time.time(), owner, text))

    def reject(self, p, err, now):
        k = p["id"]
        if isinstance(err, (ssl.SSLError, ValueError, KeyError, TypeError)):
            self.untrusted.add(k)
            self.db.execute("insert or ignore into trust_hold values(?)", (uid(p),))
        self.incident(p, "@feed", "Quarantined" if k in self.untrusted else "Unavailable", now)
        if self.frames.get(k, {}).get("online"):
            self.log(k, "Feed interrupted")
        self.frames.setdefault(k, dict(rows=[])).update(online=False, failedAt=now, indicator=None)
        self.db.commit()

    def restore_holds(self):
        self.db.executescript(
            "create table if not exists trust_hold(d primary key);create table if not exists retention(d primary key,days integer);"
        )
        holds = {r[0] for r in self.db.execute("select d from trust_hold")}
        self.untrusted.update(k for k, p in self.profiles.items() if uid(p) in holds)

    def incident(self, p, tag, status, now):
        key = uid(p)
        old = self.db.execute(
            "select id,reason from incident where dev=? and tag=? and cleared is null", (key, tag)
        ).fetchone()
        if old and status == old[1]:
            return
        if old:
            self.db.execute("update incident set cleared=? where id=?", (now, old[0]))
        if status not in ("Observed", "In range", "Connected"):
            self.db.execute(
                "insert into incident(dev,name,tag,reason,opened) values(?,?,?,?,?)",
                (key, p["id"], tag, status, now),
            )

    def compare(self, p, tag):
        import statistics

        key = uid(p)
        end = self.db.execute("select max(t) from sample where d=? and k=?", (key, tag)).fetchone()[
            0
        ]
        if end is None:
            return []
        # Adjacent windows, median against median. Rank by absolute deviation in baseline MAD units.
        series = collections.defaultdict(list)
        for t, k, v, u in self.db.execute(
            'select t,k,v,u from sample where d=? and t>? and t<=? and state not in ("Stale","Unit conflict") order by t desc limit 30000',
            (key, end - 1500, end),
        ):
            series[(k, u)].append((t, v))
        changes = []
        for (k, u), rows in series.items():
            baseline = [v for t, v in rows if t <= end - 300]
            recent = [v for t, v in rows if t > end - 300]
            if (
                len(baseline) < 12
                or len(recent) < 3
                or rows[0][0] < end - 90
                or rows[-1][0] > end - 900
            ):
                continue
            a = statistics.median(baseline)
            b = statistics.median(recent)
            mad = statistics.median(abs(x - a) for x in baseline)
            changes.append(
                [
                    k,
                    u,
                    a,
                    b,
                    len(baseline),
                    len(recent),
                    round(abs(b - a) / mad, 2) if mad else None,
                ]
            )
        return sorted(changes, key=lambda x: -(x[-1] or 0))[:12]

    def command(self, a):
        if a["op"] == "import10":
            self.pair(json.loads(__import__("base64").b64decode(a["value"], validate=True)))
            self.note = "Profile accepted"
            return
        k, identity, action = a["value"].split("|")
        p = self.profiles[k]
        if uid(p) != identity:
            raise ValueError
        if action.startswith("ack:"):
            n = int(action[4:])
            self.db.execute(
                "update incident set ack=? where id=? and dev=? and ack is null",
                (time.time(), n, identity),
            )
            self.log(k, "Acknowledged incident " + str(n))
            return
        if action == "forget":
            if k in self.waiting:
                self.waiting.pop(k).cancel()
            self.db.execute(
                "update incident set cleared=? where dev=? and cleared is null",
                (time.time(), identity),
            )
            self.history = None
            self.log(k, "Removed")
            self.remove(k)
            self.note = k + " disconnected"
            return
        if action.startswith("history:"):
            tag = action[8:]
            if not safe(tag):
                raise ValueError
            self.history = dict(
                device=k,
                key=tag,
                changes=self.compare(p, tag),
                points=self.db.execute(
                    "select t,v,u,state from sample where d=? and k=? order by t desc limit 240",
                    (identity, tag),
                ).fetchall()[::-1],
            )
            return
        frame = self.frames[k]
        if (
            p["kind"] != "node"
            or k in self.untrusted
            or not p.get("control")
            or not frame["online"]
            or time.time() - frame["observed"] > 20
            or action not in ("0", "1")
            or frame.get("indicator") != int(action)
        ):
            raise ValueError
        old = int(action)
        self.log(k, "Indicator requested · expected " + str(old))
        if k in self.waiting:
            self.waiting.pop(k).cancel()
        self.frames[k]["indicator"] = None
        try:
            stamp = frame["ts"]
            if not -2 <= time.time() - stamp <= 20:
                raise Expired

            def check(doc, want, minimum):
                ts = current(p, doc, time.time(), minimum)
                if type(doc.get("indicator")) != int or doc["indicator"] != want:
                    raise Expired("State changed")
                return ts

            before = check(call(p), old, stamp)
            self.log(k, "Prior state confirmed · requesting " + str(1 - old))
            posted = check(call(p, old), 1 - old, before)
            after = call(p)
            check(after, 1 - old, posted)
            self.store(p, after, time.time())
        except Exception as err:
            self.reject(p, err, time.time())
            raise
        self.note = k + " · Indicator state confirmed"
        self.log(k, self.note)

    def loop(self, stop):
        self.db = sqlite3.connect(self.root / "history.sqlite")
        self.db.executescript(
            "create table if not exists sample(d,k,t,v,u,state,primary key(d,k,t));create table if not exists events(t,d,msg);"
        )
        self.db.executescript(
            "create table if not exists incident(id integer primary key,dev,name,tag,reason,opened,ack,cleared);create index if not exists live_incident on incident(dev,tag,cleared);"
        )
        for path in sorted(self.root.glob("*.pair"))[:32]:
            try:
                p = validate(readfile(path))
                if path.stem == p["id"] and not path.stat().st_mode & 0o077:
                    self.profiles[p["id"]] = p
                else:
                    raise ValueError
            except Exception:
                self.note = "A saved profile was rejected"
        self.restore_holds()
        pool = concurrent.futures.ThreadPoolExecutor(4)
        nextscan = 0
        nexttrim = 0
        ports = []
        products = {}
        nextusb = 0
        while not stop.is_set():
            try:
                a = self.commands.get(timeout=0.4)
                try:
                    self.command(a)
                except Exception:
                    self.note = (
                        "Request rejected or unconfirmed. Check device, permissions and profile."
                    )
                    self.log("Local", self.note)
                nextscan = 0
            except queue.Empty:
                pass
            now = time.time()
            for k, f in list(self.waiting.items()):
                if not f.done():
                    continue
                del self.waiting[k]
                if k not in self.profiles or f.identity != uid(self.profiles[k]):
                    continue
                try:
                    self.store(self.profiles[k], f.result(), now)
                except Exception as err:
                    self.reject(self.profiles[k], err, now)
            if now >= nextscan:
                newports = sorted(x.name for x in Path("/dev").glob("cu.usb*"))[:32]
                if newports != ports or now >= nextusb:
                    ports = newports
                    nextusb = now + 60
                    usb = streams10.usb101() if ports else {}
                    products = {
                        k: {
                            "product": usb.get("/dev/" + k, ""),
                            "reserved": not usb.get("/dev/" + k)
                            or streams10.excluded101(usb["/dev/" + k]),
                        }
                        for k in ports
                    }
                for k, p in self.profiles.items():
                    if k not in self.waiting and k not in self.untrusted:
                        if p["kind"] in ("serial", "mqtt"):
                            f = concurrent.futures.Future()
                            try:
                                f.set_result(self.fetch(p))
                            except Exception as err:
                                f.set_exception(err)
                        else:
                            f = pool.submit(self.fetch, p)
                        f.identity = uid(p)
                        self.waiting[k] = f
                nextscan = now + 5
            if now >= nexttrim:
                trim(self.db, now)
                self.db.execute(
                    "delete from sample where rowid in (select rowid from sample order by rowid desc limit -1 offset 100000)"
                )
                self.db.execute(
                    "delete from events where rowid in (select rowid from events order by rowid desc limit -1 offset 5000)"
                )
                self.db.execute(
                    "delete from incident where cleared is not null and id not in (select id from incident order by id desc limit 5000)"
                )
                nexttrim = now + 300
            self.db.commit()
            self.snap = dict(
                alarms=self.db.execute(
                    "select id,dev,name,tag,reason,opened,ack,cleared from incident order by cleared is null desc,ack is null desc,id desc limit 80"
                ).fetchall(),
                ports=ports,
                portScan120=nextusb - 60,
                products=products,
                note=self.note,
                history=getattr(self, "history", None),
                events=self.db.execute(
                    "select * from events order by rowid desc limit 12"
                ).fetchall(),
                devices=[
                    dict(
                        self.frames.get(k, {}),
                        id=k,
                        kind=p["kind"],
                        ip=p.get("ip"),
                        zone=p.get("zone", ""),
                        uid=uid(p),
                        blocked=k in self.untrusted,
                    )
                    for k, p in self.profiles.items()
                ],
            )
        pool.shutdown(wait=False, cancel_futures=True)
        for source in list(self.sources.values()):
            source.close()
        self.db.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Manage local device history while Asterlane is closed."
    )
    parser.add_argument("action", choices=["list", "retain", "erase"])
    parser.add_argument("identity", nargs="?")
    parser.add_argument("--days", type=int)
    args = parser.parse_args()
    file = Path.home() / "Library/Application Support/Asterlane/Field10/history.sqlite"
    if not file.is_file():
        parser.error("History unavailable")
    db = sqlite3.connect(file)
    with db:
        db.execute("create table if not exists retention(d primary key,days integer)")
        ids = {
            r[0]
            for r in db.execute(
                "select d from sample union select dev from incident union select substr(d,5) from events where d like 'uid:%'"
            )
        }
        if args.action == "list":
            for identity in sorted(ids):
                print(
                    identity,
                    dict(db.execute("select d,days from retention")).get(
                        identity, "Count limits only"
                    ),
                )
        elif args.identity not in ids:
            parser.error("Unknown device identity")
        elif args.action == "retain":
            if not args.days or not 1 <= args.days <= 3650:
                parser.error("Choose 1–3650 days")
            if (
                input(
                    "Type RETAIN " + args.identity + " to apply this age limit and prune history: "
                )
                != "RETAIN " + args.identity
            ):
                parser.error("Cancelled")
            db.execute("insert or replace into retention values(?,?)", (args.identity, args.days))
            trim(db, time.time())
        else:
            erase(
                db,
                args.identity,
                input(
                    "Type ERASE "
                    + args.identity
                    + " to remove samples, scoped events and cleared incidents: "
                ),
            )
    db.close()
