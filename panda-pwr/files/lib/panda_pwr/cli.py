# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command line: parse the manifest's service arguments, follow the Panda PWR and serve until told
to stop.

The daemon supervises this process and stops it with a termination signal, so stopping cleanly on
SIGTERM is part of the contract, not a nicety. `shutdown()` must be called from a thread other than
the one in `serve_forever()`, which is why the signal handler hands it to one.
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import FrameType

from panda_pwr.history_recorder import HistoryRecorder
from panda_pwr.monitor import PwrMonitor
from panda_pwr.moonraker_reads import DEFAULT_MOONRAKER_URL
from panda_pwr.power_off_sequence import PowerOffSequence
from panda_pwr.server import build_server
from panda_pwr.service_identity import SERVICE_NAME, SERVICE_VERSION

_log = logging.getLogger("bespok3d.panda_pwr")

LOOPBACK_ADDRESS = "127.0.0.1"
# Everything a stop does for a countdown, end to end: the wait for a tick in flight, the requests
# and the confirmations (power_off_sequence.py).
POWER_OFF_STOP_SECONDS = 15.0
STOP_SLACK_SECONDS = 2.0


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=SERVICE_NAME, description="Bespok3d Panda PWR service")
    parser.add_argument("--bind", default=LOOPBACK_ADDRESS, help="address to listen on")
    parser.add_argument("--port", type=int, required=True, help="port to listen on")
    parser.add_argument(
        "--settings",
        type=Path,
        default=None,
        help="the daemon's user_vars.json for this plugin, read again on every use",
    )
    parser.add_argument(
        "--history-database",
        type=Path,
        default=None,
        help="where the minute rows of the readings are kept; none: no history",
    )
    parser.add_argument(
        "--v2-login-file",
        type=Path,
        default=None,
        help="where a V2's High Security login is kept, entered on the page; none: never logs in",
    )
    parser.add_argument(
        "--power-off-record",
        type=Path,
        default=None,
        help="where the latest power-off after a print is recorded; none: no power-off at all",
    )
    parser.add_argument(
        "--moonraker", default=DEFAULT_MOONRAKER_URL, help="Moonraker, read for the print's state"
    )
    return parser


def history_recorder(database: Path | None, settings: Path | None) -> HistoryRecorder | None:
    return None if database is None else HistoryRecorder(database, settings)


def power_off_sequence(
    monitor: PwrMonitor, settings: Path | None, record: Path | None, moonraker_url: str
) -> PowerOffSequence | None:
    return None if record is None else PowerOffSequence(monitor, settings, record, moonraker_url)


def stop_on_termination(
    server: ThreadingHTTPServer, monitor: PwrMonitor, power_off: PowerOffSequence | None
) -> threading.Event:
    """The U1's init script sends SIGTERM and does not wait; a restart starts the next process a
    second later. So the web server goes first, freeing the port, then a countdown is cancelled
    within its budget while the Panda PWR is still followed, then the monitor. The returned event
    is set when that is done; `main` waits for it before the process ends."""
    stopped = threading.Event()

    def stop_in_order() -> None:
        server.shutdown()
        if power_off is not None:
            power_off.shutdown(POWER_OFF_STOP_SECONDS)
        monitor.stop()
        stopped.set()

    def request_stop(signal_number: int, frame: FrameType | None) -> None:
        _log.info("stopping on signal %d", signal_number)
        threading.Thread(target=stop_in_order, daemon=True).start()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    return stopped


def main(arguments: list[str]) -> int:
    options = build_argument_parser().parse_args(arguments)
    logging.basicConfig(
        stream=sys.stdout, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    recorder = history_recorder(options.history_database, options.settings)
    monitor = PwrMonitor(
        options.settings,
        on_reading=recorder.add if recorder else None,
        saved_login_path=options.v2_login_file,
    )
    power_off = power_off_sequence(
        monitor, options.settings, options.power_off_record, options.moonraker
    )
    server = build_server(options.bind, options.port, monitor, recorder, power_off)
    stopped = stop_on_termination(server, monitor, power_off)
    threading.Thread(target=monitor.run, name="panda-pwr-monitor", daemon=True).start()
    if power_off is not None:
        threading.Thread(target=power_off.run, name="panda-pwr-power-off", daemon=True).start()
    bound_address, bound_port = server.server_address[:2]
    _log.info("%s %s listening on %s:%s", SERVICE_NAME, SERVICE_VERSION, bound_address, bound_port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if recorder is not None:
            recorder.flush()
    stopped.wait(POWER_OFF_STOP_SECONDS + STOP_SLACK_SECONDS)
    _log.info("stopped")
    return 0
