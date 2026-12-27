import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__
from .archive import Archive
from .collector import Collector, volume_capacity, volume_paths
from .monitor import Monitor
from .network import Network, printer_links, printer_view
from .operations import Transfers, instruments, local_model
from .providers import Provider
from .server import Dashboard


def main(desktop=None):
    parser = argparse.ArgumentParser(description="Monitor this computer in a local browser.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--processes",
        action="store_true",
        help="include names, IDs, parent links and scheduling priorities",
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="show the private link in this terminal"
    )
    parser.add_argument(
        "--network", action="store_true", help="include local interface addresses and activity"
    )
    parser.add_argument(
        "--printers",
        action="store_true",
        help="include local interfaces and advertised printers on macOS",
    )
    parser.add_argument(
        "--printer-links", type=Path, help="private operator-confirmed wireless printer list"
    )
    parser.add_argument(
        "--listeners", action="store_true", help="include local interfaces and bound endpoints"
    )
    parser.add_argument(
        "--router-report", type=Path, help="read a local router inventory and show interfaces"
    )
    parser.add_argument(
        "--history", type=Path, help="private POSIX directory for seven days of aggregate history"
    )
    parser.add_argument(
        "--downloads", type=Path, help="observe and fingerprint regular files in one directory"
    )
    parser.add_argument("--instruments", type=Path, help="local instrument report")
    parser.add_argument(
        "--queue-report", type=Path, help="private directory used by the copy worker"
    )
    parser.add_argument("--model-port", type=int, help="check a local inference service")
    parser.add_argument("--graphics", action="store_true", help="read macOS accelerator counters")
    parser.add_argument("--disk-devices", action="store_true", help="show per-device disk counters")
    parser.add_argument(
        "--volume",
        action="append",
        default=[],
        metavar="LABEL=MOUNT",
        help="monitor one absolute mount point, repeat up to eight times",
    )
    parser.add_argument(
        "--node", type=Path, help="read a paired controller using a private profile"
    )
    parser.add_argument(
        "--guard", type=Path, help="publish bounded admission holds to a private directory"
    )
    parser.add_argument("--serial-fd", type=int, help="dedicated inherited sensor stream")
    parser.add_argument("--mqtt-profile", type=Path, help="private loopback sensor profile")
    parser.add_argument("--ledger", type=Path, help="retain download integrity decisions")
    parser.add_argument(
        "--encounters", action="store_true", help="retain network observations for this session"
    )
    parser.add_argument(
        "--model-metrics", action="store_true", help="request local server counters"
    )
    parser.add_argument(
        "--model-key", type=Path, help="owner-only key for the selected local endpoint"
    )
    parser.add_argument(
        "--capacity",
        action="append",
        default=[],
        metavar="METRIC=BPS",
        help="reference for read, write, rx or tx in bytes per second",
    )
    parser.add_argument("--model-transfers", type=Path, help="private model report directory")
    args = parser.parse_args()
    if args.model_key and args.model_port is None:
        parser.error("--model-key requires --model-port")
    if args.ledger and not args.downloads:
        parser.error("--ledger requires --downloads")
    if args.encounters and not args.router_report:
        parser.error("--encounters requires --router-report")
    if args.model_metrics and args.model_port is None:
        parser.error("--model-metrics requires --model-port")
    if (
        sum(
            value is not None
            for value in (args.node, args.instruments, args.serial_fd, args.mqtt_profile)
        )
        > 1
    ):
        parser.error("Choose one instrument source per session.")
    if args.printer_links:
        if not args.printers or sys.platform != "darwin":
            parser.error("Printer links require --printers on macOS.")
        try:
            printer_links(args.printer_links)
        except (OSError, ValueError, RecursionError):
            parser.error("Expected a private wireless printer list.")
    if args.no_browser and not sys.stdout.isatty():
        parser.error("Use an interactive terminal to display the private link.")
    monitor = Monitor(Collector(processes=args.processes, disk_devices=args.disk_devices))
    try:
        mounts = volume_paths(args.volume)
    except ValueError as error:
        parser.error(str(error))
    for label, path in mounts.items():
        monitor.providers.append(
            Provider("volume:" + label, lambda path=path: volume_capacity(path), 15, 30)
        )
    if args.graphics:
        if sys.platform != "darwin":
            parser.error("Live graphics counters require macOS.")
        from .hardware import graphics

        monitor.providers.append(Provider("graphics", graphics, 4, 10))
    for spec in args.capacity:
        metric, _, value = spec.partition("=")
        if (
            metric not in ("read", "write", "rx", "tx")
            or metric in monitor.capacity
            or not value.isascii()
            or not value.isdecimal()
            or len(value) > 15
            or not int(value)
        ):
            parser.error(
                "Choose one positive bytes-per-second reference per read, write, rx or tx counter"
            )
        monitor.capacity[metric] = int(value)
    if args.history:
        try:
            monitor.archive = Archive(args.history)
        except (ValueError, OSError):
            parser.error("History requires a private, user-owned POSIX directory.")
    if args.network or args.printers or args.listeners or args.router_report:
        network = Network(args.router_report, args.listeners, args.encounters)
        monitor.providers.append(Provider("network", network.sample, 3, 10))
    if args.printers:
        if sys.platform != "darwin":
            parser.error("Live printer discovery requires macOS.")
        monitor.providers.append(
            Provider(
                "printers",
                lambda: printer_view(monitor.stopping, args.printer_links, args.router_report),
                40,
                90,
            )
        )
    if args.model_port is not None:
        if not 1 <= args.model_port <= 65535:
            parser.error("Invalid model port")
        monitor.providers.append(
            Provider("model", lambda: local_model(args.model_port, args.model_key), 15, 25)
        )
        if args.model_metrics:
            from .operations import InferenceMetrics

            monitor.providers.append(
                Provider("usage", InferenceMetrics(args.model_port, args.model_key), 15, 25)
            )
    if args.model_transfers:
        from .operations import model_reports

        monitor.providers.append(
            Provider("modelTransfers", lambda: model_reports(args.model_transfers), 3, 10)
        )
    if args.downloads:
        try:
            downloads = Transfers(args.downloads, ledger_path=args.ledger)
        except (OSError, ValueError):
            parser.error("Select a readable directory.")
        monitor.providers.append(Provider("downloads", downloads.sample, 3, 10))
    if args.node:
        from .node import link as paired_controller

        try:
            controller = paired_controller(args.node)
        except (OSError, ValueError, RecursionError):
            parser.error("Expected an owner-only paired controller profile.")
        monitor.providers.append(Provider("instruments", controller.report, 5, 12))
    if args.instruments:
        monitor.providers.append(
            Provider("instruments", lambda: instruments(args.instruments), 5, 15)
        )
    if args.queue_report:
        from .copy_queue import status

        monitor.providers.append(Provider("queue", lambda: status(args.queue_report), 2, 8))
    feed = None
    if args.mqtt_profile or args.serial_fd is not None:
        from .devices import DeviceFeed

        try:
            feed = (
                DeviceFeed.mqtt(args.mqtt_profile)
                if args.mqtt_profile
                else DeviceFeed.serial(args.serial_fd)
            )
        except (OSError, ValueError, RecursionError):
            parser.error("Invalid or unavailable device feed.")
        monitor.providers.append(feed)
    if args.guard:
        from .response import ERRORS, Publisher

        try:
            monitor.providers.append(Publisher(args.guard, monitor))
        except ERRORS:
            parser.error("Choose an unused private local guard directory with mode 0700.")
    with Dashboard(monitor) as server:
        sampler = threading.Thread(target=monitor.run, daemon=True)
        sampler.start()
        try:
            print("Asterlane is running locally. Press Ctrl+C to stop.")
            if desktop is not None:
                return desktop(server)
            if args.no_browser:
                print(server.url)
            elif not webbrowser.open(server.url):
                parser.error("Start with --no-browser in a terminal to get a private link.")
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            monitor.stop()
            if feed:
                feed.close()
            sampler.join(timeout=4)


if __name__ == "__main__":
    main()
