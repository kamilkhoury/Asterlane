"""One confirmed public peer at a time. No report is written to history."""
import ipaddress
import re
import threading
import time


class Inspector:
    def __init__(self, lookup=None):
        self.lookup = lookup
        self.targets = {}
        self.result = None
        self.until = 0
        self.busy = False
        self.after = 0
        self.requests = {}
        self.latest = None
        self.lock = threading.Lock()

    def observe(self, sample, sockets, now):
        targets = {}
        def add(address, stamp):
            if isinstance(address, str) and isinstance(stamp, (int, float)) and 0 <= now-stamp < 18:
                targets[address] = max(targets.get(address, 0), stamp)
        downloads = sample.get("downloads85") or {}
        for row in downloads.get("connections", ()):
            add(row.get("remote"), row.get("ts"))
        for row in (downloads.get("live131") or {}).get("rows", ()):
            add(row.get("remote"), row.get("ts"))
        current = (sample.get("network90") or {}).get("current91") or {}
        for row in current.get("rows", ()):
            if len(row) > 4:
                add(row[4], current.get("ts"))
        if sockets and not sockets.get("error"):
            for row in sockets.get("rows", ()):
                add(row.get("peer"), sockets.get("ts"))
        with self.lock:
            self.targets = targets
            if now >= self.until:
                self.result = None
            return self.result

    def request(self, value, approved, now=None):
        now = time.time() if now is None else now
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,16}/[a-fA-F0-9:.]{2,45}",value):
            return
        nonce, ip = value.split("/")
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return
        with self.lock:
            self.requests = {k:t for k,t in self.requests.items() if t > now}
            if nonce in self.requests:
                return
            if len(self.requests) >= 64:
                return
            self.requests[nonce] = now+60
            self.latest = nonce
            reason = ""
            if not approved:
                reason = "Lookup cancelled."
            elif (not address.is_global or address.is_multicast or address.is_reserved
                  or getattr(address,"ipv4_mapped",None)):
                reason = "Only global unicast addresses can be looked up."
            elif ip not in self.targets or not 0 <= now-self.targets[ip] < 18:
                reason = "This peer is no longer in a fresh local sample."
            elif self.busy or now < self.after:
                reason = "A lookup is active or cooling down. Try again in a few seconds."
            if reason:
                self.result = dict(requestId=nonce, ip=ip, error=reason)
                self.until = now+20
                return
            self.busy = True
            self.after = now+5
            self.result = None
        threading.Thread(target=self._resolve,args=(nonce,ip),daemon=True).start()

    def _resolve(self, nonce, ip):
        result = dict(requestId=nonce,ip=ip,error="Owner lookup unavailable.")
        try:
            if self.lookup is None:
                from .peer_details import lookup
                self.lookup = lookup
            data = self.lookup(ip)
            def field(key):
                v = data.get(key)
                return v[:180] if isinstance(v,str) else ""
            result.update(ptr=field("ptr"),owner=field("org") or field("name"),
                          registry=field("registry"),country=field("country"),
                          network=" – ".join(filter(None,[field("start"),field("end")])),
                          handle=field("handle"),detail=field("detail"))
            if data.get("status") in {"ok","partial"}:
                result["error"] = ""
        except Exception:
            pass
        finally:
            with self.lock:
                self.busy = False
                if self.latest == nonce:
                    self.result = result
                    self.until = time.time()+60
