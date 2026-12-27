"""Optional sources never run on the sampling or HTTP threads."""

import http.client
import logging
import time


class Provider:
    def __init__(self, name, read, interval, lifetime):
        self.name = name
        self.read = read
        self.interval = interval
        self.lifetime = lifetime
        self._latest = None

    def run(self, stop):
        unavailable = False
        while not stop.is_set():
            started = time.time()
            try:
                self._latest = started, self.read()
                unavailable = False
            except (
                ValueError,
                TypeError,
                OSError,
                RuntimeError,
                ArithmeticError,
                http.client.HTTPException,
            ):
                self._latest = None
                if not unavailable:
                    logging.getLogger(__name__).warning("%s provider unavailable", self.name)
                unavailable = True
            stop.wait(self.interval)

    def current(self):
        record = self._latest
        if record and 0 <= time.time() - record[0] <= self.lifetime:
            return record[1]
        return None
