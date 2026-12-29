"""In-memory SMB fixtures. No service, adapter or mount changes."""

import json
from unittest import TestCase
from unittest.mock import patch

from asterlane_core import smb_sessions, smb_transport
from downloads85 import interfaces
from universal import Traffic, flows


def socket(rx=101, tx=81, local="192.0.2.1", port=55000):
    return f"tcp4 {local}:{port}<->192.0.2.2:445,{rx},{tx},\n"


class TransportTests(TestCase):
    def setUp(self):
        self.cache = smb_sessions.MountCache()
        self.cache.next_check = 1000
        self.cache.result = 99, {"192.0.2.2": ["Archive", "Media"]}
        self.addresses = {"192.0.2.1": "en0", "192.0.2.3": "en3"}
        self.radio = dict(stamp=99, groups={"lan": ["en3"], "wifi": ["en0"]},
                          adapters={"en3": ["Ethernet", "active", 1000],
                                    "en0": ["Wi-Fi", "active", None]},
                          wifi=dict(stamp=98, name="en0", speed=540), route="en3")
        self.sample = dict(nasStamp=99, ts=100, radio=self.radio, share95={
            name: dict(kind="smbfs", paths=[dict(path="/Volumes/" + name)])
            for name in ("Archive", "Media")
        })
        for key, value in (("time.monotonic", 100), ("time.time", 100)):
            mock = patch("asterlane_core.smb_transport." + key, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        self.pair()

    def pair(self, old=socket(1, 1), new=socket(), interval=5, stamp=99):
        prefix = "kernel_task.0,1000,2000,\n"
        smb, rates = {}, {}
        prior = flows(prefix + old, {}, 5)[0]
        flows(prefix + new, prior, interval, smb=smb, smb_rates=rates)
        with patch("asterlane_core.smb_sessions.sys.platform", "darwin"):
            self.cache.match([], smb, 99, (stamp, interval, rates))

    def view(self, mapped=99):
        return smb_transport.view(self.sample, (self.cache.sample, self.cache.result),
                                  self.addresses, mapped)

    def session(self, flag, *channels):
        record = dict(session_info=dict(mc_on=flag, account="private-user"),
                      multi_channel_status={str(i): c for i, c in enumerate(channels)})
        raw = json.dumps({"/Volumes/" + name: record for name in ("Archive", "Media")})
        self.cache.result = 99, smb_sessions.sessions(raw)

    def test_session_flag_independent_of_sockets_and_shared_mounts(self):
        active = dict(state="session active", port=445, server_inet="192.0.2.2")
        self.assertIsNone(self.view()["rows"][0]["channels"])  # Legacy cache.
        for flag, expected in (("no", False), ("yes", True), ("YES", None),
                               (False, None), (None, None), (["yes"], None)):
            self.session(flag, active, dict(state="standby"))
            view = self.view()
            self.assertEqual(self.cache.result[1], {"192.0.2.2": ["Archive", "Media"]})
            self.assertEqual(len(view["flows"]), 1)
            for row in view["rows"]:
                self.assertIs(row["multichannel"], expected)
                self.assertEqual(row["channels"], 1)
                self.assertEqual(row["activity"], "moving")
            for private in ("private-user", "192.0.2.", "server_inet", "/Volumes/"):
                self.assertNotIn(private, json.dumps(view))

    def test_background_refresh_discards_failed_observations_and_recovers(self):
        raw = json.dumps({"/Volumes/Archive": {
            "session_info": {"mc_on": "no"},
            "multi_channel_status": {"main": {
                "state": "session active", "port": 445, "server_inet": "192.0.2.2"
            }}
        }}).encode()
        with patch("subprocess.check_output", side_effect=[raw, PermissionError(), b"{", raw]) as run:
            for expected in (False, None, None, False):
                self.cache._refresh()
                self.assertIs(self.view()["rows"][0]["multichannel"], expected)
            self.assertEqual(run.call_count, 4)
            self.assertEqual(run.call_args.args[0],
                             ["/usr/bin/smbutil", "multichannel", "-a", "-f", "json"])
            self.assertEqual(run.call_args.kwargs["timeout"], 2)

    def test_incomplete_and_multiple_channels_never_prove_a_single_path(self):
        active = dict(state="session active", port="445", server_inet="192.0.2.2")
        for extra in (None, {}, dict(active, port=80), dict(active, server_inet="fe80::1"),
                      dict(active, server_inet="bad")):
            self.session("yes", active, extra)
            row = self.view()["rows"][0]
            self.assertEqual((row["channels"], row["activity"], row["via"]),
                             (None, "unknown", None))
        self.session("yes", *([active] * 257))
        self.assertIsNone(self.view()["rows"][0]["channels"])
        self.session("yes", active, active)
        self.assertEqual(self.view()["flows"], [])
        self.pair(new=socket() + socket(local="192.0.2.3"))
        row = self.view()["rows"][0]
        self.assertEqual((row["state"], row["channels"], row["activity"]),
                         ("multiple", 2, "unknown"))
        self.pair(old=socket() + socket(port=55222), new=socket() + socket(port=55222))
        row = self.view()["rows"][0]
        self.assertEqual((row["via"], row["channels"], row["activity"]), ("en0", 2, "quiet"))
        self.cache.result = 80, self.cache.result[1]
        row = self.view()["rows"][0]
        self.assertEqual((row["channels"], row["multichannel"], row["activity"]),
                         (None, None, "unknown"))

    def test_counters_before_rounding_and_recovery(self):
        for new, interval, expected in [
            (socket(), 18, "quiet"), (socket(102), 18, "moving"),
            (socket(tx=82), .05, "moving"), (socket(), .049, "unknown"),
            (socket(100), 5, "unknown"), (socket() * 2, 5, "unknown"),
            (socket(2**60), 5, "unknown"), (socket(103), 5, "moving"),
        ]:
            self.pair(old=socket(), new=new, interval=interval)
            self.assertEqual(self.view()["rows"][0]["activity"], expected)

    def test_ethernet_inventory_separate_from_socket_adapter(self):
        def wired():
            view = self.view()
            return view["wiredCount"], view["preferred"], view["wiredSpeed"]
        self.assertEqual(wired(), (1, "en3", 1000))
        self.radio["adapters"]["en5"] = ["Ethernet", "active", 2500]
        self.radio["groups"]["lan"].append("en5")
        self.assertEqual(wired(), (2, "en3", 1000))
        self.radio["route"] = "en0"
        self.assertEqual(wired(), (2, None, None))
        self.radio["adapters"]["en3"][1] = "inactive"
        self.assertEqual(wired(), (1, "en5", 2500))
        self.radio["adapters"]["en5"][2] = True
        self.assertEqual(wired(), (1, "en5", None))
        self.radio["adapters"]["en5"][1] = "inactive"
        self.assertEqual(wired(), (0, None, None))
        self.radio["adapters"] = {}
        self.assertEqual(wired(), (None, None, None))

    def test_shared_traffic_once_despite_wired_default(self):
        view = self.view()
        self.assertEqual(view["expires"], 104)
        self.assertEqual(view["preferred"], "en3")
        self.assertEqual(view["default"], "en3")
        self.assertEqual(view["flows"], [dict(rx=20, tx=16, count=2, sockets=1)])
        self.assertEqual([r["flow"] for r in view["rows"]], [0, 0])
        for row in view["rows"]:
            self.assertEqual((row["state"], row["via"], row["kind"], row["speed"]),
                             ("shared", "en0", "Wi-Fi", 540))
            self.assertNotIn("rx", row)

    def test_wired_link_no_preference_guess(self):
        self.addresses["192.0.2.1"] = "en3"
        self.radio["route"] = "en0"
        self.cache.result = 99, {"192.0.2.2": ["Archive"]}
        first, second = self.view()["rows"]
        self.assertEqual((first["state"], first["kind"], first["speed"]),
                         ("observed", "Ethernet", 1000))
        self.assertEqual(second["state"], "unknown")
        self.radio["adapters"]["en5"] = ["Ethernet", "active", 2500]
        self.radio["groups"]["lan"].append("en5")
        self.assertIsNone(self.view()["preferred"])
        self.radio["adapters"]["en3"][1] = "inactive"
        self.assertEqual(self.view()["rows"][0]["state"], "unknown")

    def test_idle_upload_reset_partial_duplicate_and_foreign_process(self):
        foreign = "helper.55,100,100,\n" + socket(5000, 1000)
        for old, new, expected in [
            (socket(), socket() + foreign, (0, 0)),
            (socket(), socket(tx=581), (0, 100)),
            (socket(), socket(99, 581), (None, None)),
            (socket(), socket(102, 80), (None, None)),
            ("", socket(), (None, None)),
            (socket(), socket() + socket(port=55001), (None, None)),
            (socket(), socket() * 2, (None, None)),
            (socket(1, 1) + socket(1, 1, port=55001),
             socket() + socket(port=55001), (40, 32)),
        ]:
            with self.subTest(expected=expected):
                self.pair(old, new)
                rate, = self.view()["flows"]
                self.assertEqual((rate["rx"], rate["tx"]), expected)
        self.assertEqual(rate["sockets"], 2)
        self.pair(new=foreign)
        self.assertEqual(self.view()["flows"], [])

    def test_conflicting_missing_or_multiple_paths(self):
        self.pair(new=socket() + socket(local="192.0.2.3"))
        self.assertEqual(self.view()["rows"][0]["state"], "multiple")
        self.assertEqual(self.view()["flows"], [])
        del self.addresses["192.0.2.3"]
        self.assertEqual(self.view()["rows"][0]["state"], "unknown")
        self.pair()
        self.cache.result[1]["192.0.2.22"] = ["Media"]
        self.assertEqual(self.view()["rows"][1]["state"], "multiple")

    def test_duplicate_interface_addresses_are_not_attributed(self):
        raw = "en0: flags\n inet 192.0.2.1\nen3: flags\n inet 192.0.2.1\n inet 192.0.2.3"
        with patch("downloads85.sys.platform", "darwin"), \
                patch("downloads85.subprocess.check_output", return_value=raw):
            self.assertEqual(interfaces(), {"192.0.2.3": "en3"})

    def test_freshness_boundaries_recovery(self):
        self.assertEqual(self.view(75)["flows"], [])
        self.assertEqual(self.view(101)["flows"], [])
        self.assertEqual(self.view(76)["expires"], 101)
        sessions = self.cache.result
        self.cache.result = 80, sessions[1]
        self.assertEqual(self.view()["flows"], [])
        self.cache.result = sessions
        for stamp, length in ((91, 5), (101, 5), (99, 0), (99, 19)):
            self.pair(stamp=stamp, interval=length)
            self.assertEqual(self.view()["flows"], [])
        self.pair(interval=18)
        self.radio["wifi"]["stamp"] = 94
        self.assertIsNone(self.view()["rows"][0]["speed"])
        self.radio["stamp"] = 101
        self.assertIsNone(self.view()["preferred"])
        self.assertEqual(self.view()["flows"], [])
        self.radio["stamp"] = 100
        self.assertEqual(len(self.view()["flows"]), 1)

    def test_empty_failed_stale_and_unsupported_inventory(self):
        self.sample["share95"] = {"Other": dict(kind="nfs")}
        self.assertEqual(self.view()["status"], "ready")
        self.assertEqual(self.view()["rows"], [])
        self.sample["nasStamp"] = 10
        self.assertEqual(self.view()["status"], "unavailable")
        self.sample["nasStamp"] = 99
        del self.sample["share95"]
        self.assertEqual(self.view()["status"], "unavailable")

    def test_privacy_and_budget(self):
        self.sample["share95"]["Archive"].update(identity="secret", host="private.local")
        bad = ["person@example", "192.0.2.1", "[2001:db8::3]", "child/leaf", "x" * 97]
        self.sample["share95"]["Media"]["paths"].extend(
            dict(path="/Volumes/" + name) for name in bad + [f"Z{i}" for i in range(100)])
        with patch("subprocess.check_output", side_effect=AssertionError):
            view = self.view()
        self.assertEqual(len(view["rows"]), 32)
        self.assertEqual(view["omitted"], 75)
        encoded = json.dumps(view)
        for fragment in bad + ["/Volumes", "192.0.2.", "secret", "private.local"]:
            self.assertNotIn(fragment, encoded)

    def test_sampler_consumer_and_loss(self):
        traffic = Traffic()
        traffic.mounts = self.cache
        def frame(t, line):
            raw = "kernel_task.0,100,200,\n" + line
            return (raw, {0: "kernel"}, t, t), None, None

        with patch("asterlane_core.smb_sessions.sys.platform", "darwin"), \
                patch("asterlane_core.sample_service.stream",
                      return_value=[frame(94, socket(1, 1)), frame(99, socket())]):
            traffic.run(None)
        self.assertEqual(traffic.snapshot["endpoints"], [])
        self.assertEqual(self.view()["flows"][0]["rx"], 20)
        self.assertNotIn("192.0.2.2", json.dumps(self.view()))
        self.assertNotIn("smb138", traffic.snapshot)
        with patch("asterlane_core.sample_service.stream", return_value=[None]):
            traffic.run(None)
        self.assertEqual(self.view()["flows"], [])

    def test_on_link_smb_is_not_its_own_download(self):
        local, peer = "2001:db8:1::1", "2001:db8:1::2"
        block = f"en0: flags=1\n inet6 {local} prefixlen 64 autoconf"
        with patch("downloads85.sys.platform", "darwin"), patch(
                "downloads85.subprocess.check_output", return_value=block):
            addresses = interfaces()
        self.session("no", dict(state="session active", port=445, server_inet=peer))

        def sample(n):
            return (f"kernel_task.0,1000,2000,\n"
                    f"tcp6 {local}.51430<->{peer}.445,{n},0,\n"
                    f"tcp6 {local}.51431<->{peer}.443,{n},0,\n"
                    f"client.42,1000,2000,\n"
                    f"tcp6 {local}.51432<->{peer}.445,{n},0,\n")

        self.assertFalse(flows(sample(0).replace(local, "::1"), {}, 5)[0])
        rows, endpoints, deltas = [], {}, {}
        previous = flows(sample(0), {}, 5)[0]
        flows(sample(500), previous, 5, all91=rows, smb=endpoints, smb_rates=deltas)
        self.assertEqual(len(rows), 3)
        traffic = dict(ts=99, all91=rows[::-1], storage445=dict(rx=200))
        frame = (((99, endpoints), (99, 5, deltas)), self.cache.result)
        filtered = smb_sessions.bandwidth_frame(traffic, frame, addresses, 99)
        self.assertEqual(filtered["all91"], rows[:0:-1])
        self.assertEqual(len(traffic["all91"]), 3)
        self.assertEqual(filtered["storage445"], traffic["storage445"])
        for stale, mapping, stamp in (
                (frame, addresses, 75), (frame, {}, 99),
                ((None, self.cache.result), addresses, 99),
                ((frame[0], (80, self.cache.result[1])), addresses, 99),
                ((frame[0], (99, {})), addresses, 99)):
            self.assertIs(smb_sessions.bandwidth_frame(traffic, stale, mapping, stamp), traffic)
        traffic["ts"] = 98
        self.assertIs(smb_sessions.bandwidth_frame(traffic, frame, addresses, 99), traffic)
        traffic["ts"] = 99
        with patch("downloads85.sys.platform", "darwin"), patch(
                "downloads85.subprocess.check_output", return_value=block.replace("64", "128")):
            remote = interfaces()
        self.assertIs(smb_sessions.bandwidth_frame(traffic, frame, remote, 99), traffic)
        deltas[peer][rows[0].key] = None
        self.assertIs(smb_sessions.bandwidth_frame(traffic, frame, addresses, 99), traffic)
