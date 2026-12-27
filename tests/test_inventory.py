import os
import tempfile
import unittest
from pathlib import Path

from asterlane.archive import Archive
from asterlane.network import bands


class InventoryTests(unittest.TestCase):
    def test_addressless_and_expired(self):
        report = {
            "ts": 100,
            "bands": [
                {
                    "name": "2.4 GHz",
                    "count": 2,
                    "clients": [
                        {"name": "Bridge", "secret": "omit"},
                        {"ip": "192.0.2.4", "name": "Printer"},
                    ],
                }
            ],
        }
        band = bands(report, 101)[0]
        self.assertEqual(len(band["clients"]), 2)
        self.assertIsNone(band["clients"][0]["ip"])
        self.assertNotIn("secret", str(band))
        with self.assertRaises(ValueError):
            bands(report, 191)

    @unittest.skipUnless(os.name == "posix", "Private POSIX directory")
    def test_private_restart(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            history = Archive(folder)
            history.update({"ts": 3600, "cpu": 0, "jobs": ["private"]})
            rows = Archive(folder).update({"ts": 3660, "cpu": 12})
            self.assertEqual(rows[0]["cpu"], 6)
            self.assertNotIn("private", str(rows))
            self.assertEqual(len(history.update({"ts": 700000, "cpu": 1})), 1)
            alias = folder / "alias"
            alias.symlink_to(folder)
            with self.assertRaises(ValueError):
                Archive(alias)

    @unittest.skipUnless(os.name == "posix", "Private file required")
    def test_private_printer_links(self):
        import json

        from asterlane.network import printer_links

        key = "f" * 32
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "links"
            p.write_text(json.dumps({"wireless": [key]}))
            p.chmod(0o600)
            self.assertEqual(printer_links(p), {key})
            alias = Path(root) / "alias"
            alias.symlink_to(p)
            with self.assertRaises(OSError):
                printer_links(alias)
            p.chmod(0o644)
            with self.assertRaises(ValueError):
                printer_links(p)
            p.chmod(0o600)
            for ids in (["0" * 32], ["bad"], [key] * 129, [42]):
                p.write_text(json.dumps({"wireless": ids}))
                with self.assertRaises(ValueError):
                    printer_links(p)

    def test_wireless_requires_unambiguous_queue_and_service(self):
        from unittest.mock import patch

        import asterlane.printer_services as services

        key = "a" * 32
        queue = "device for Label: dnssd://Label._ipp._tcp.local./?uuid=" + key

        def discover(queues, extra=""):
            def respond(args, deadline):
                if args[0].endswith("lpstat"):
                    return queues
                if args[0].endswith("ippfind"):
                    return f"Label\x00label.local\x00631\x00{key}\x00{extra}"
                return "ip_address: 192.0.2.3"

            with (
                patch.object(services.sys, "platform", "darwin"),
                patch.object(services, "_run", respond),
            ):
                return services.discover(wireless={key: "operator"})

        self.assertEqual(discover(queue)[0]["wireless"], "operator")
        self.assertNotIn(key, str(discover(queue)))
        self.assertIsNone(discover("")[0]["wireless"])
        self.assertIsNone(discover(queue.replace("Label:", "Copy:") + "\n" + queue)[0]["wireless"])
        self.assertEqual(discover(queue, f"Other\x00other.local\x00631\x00{key}\x00"), [])
