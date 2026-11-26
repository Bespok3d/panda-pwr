# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The USB routes Moonraker's power devices call on loopback: `GET /usb-a` for the state, `POST
/usb-a/on` and `/usb-a/off` to switch, and the same for `usb-c`. Through nginx the POSTs sit
behind Moonraker's own login (the location file). There is no route for the main output.
"""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from typing import TYPE_CHECKING

from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import UsbSwitchRefusedError, switch_usb_port, usb_port_state

if TYPE_CHECKING:
    from panda_pwr.server import PandaPwrRequestHandler

UsbRoute = Callable[["PandaPwrRequestHandler"], None]
SWITCH_WORDS = {"on": True, "off": False}


def state_word(switched_on: bool) -> str:
    return "on" if switched_on else "off"


def answer(
    handler: PandaPwrRequestHandler, port: UsbPortName, find_state: Callable[[], bool]
) -> None:
    try:
        switched_on = find_state()
    except UsbSwitchRefusedError as refusal:
        handler.respond_json(refusal.http_status, {"port": port.value, "error": str(refusal)})
        return
    handler.respond_json(HTTPStatus.OK, {"port": port.value, "state": state_word(switched_on)})


def state_route(port: UsbPortName) -> UsbRoute:
    def serve_state(handler: PandaPwrRequestHandler) -> None:
        answer(handler, port, lambda: usb_port_state(handler.server.monitor, port))

    return serve_state


def switch_route(port: UsbPortName, switched_on: bool) -> UsbRoute:
    def serve_switch(handler: PandaPwrRequestHandler) -> None:
        answer(handler, port, lambda: switch_usb_port(handler.server.monitor, port, switched_on))

    return serve_switch


USB_GET_ROUTES: dict[str, UsbRoute] = {f"/{port.value}": state_route(port) for port in UsbPortName}
USB_POST_ROUTES: dict[str, UsbRoute] = {
    f"/{port.value}/{word}": switch_route(port, switched_on)
    for port in UsbPortName
    for word, switched_on in SWITCH_WORDS.items()
}
