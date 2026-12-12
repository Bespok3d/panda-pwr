# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The three firmware families as pretend devices, shaped after what was measured on 2026-11-26
(DESIGN.md 3.1 and 3.2), with obviously fake secrets in every place a real device keeps one.
DragonPWR's answers follow Daniel's simulator `dragon-pwr-sim` (its API-CONTRACT, DragonPWR at
f87ee2b): the V1 profile, the partial meter."""

from __future__ import annotations

import json
from typing import Any

from pretend_pwr import REDIRECT_HOME, Answer, PretendPwr

FAKE_WIFI_PASSWORD = "fake-wifi-password-0451"
FAKE_HOTSPOT_PASSWORD = "fake-hotspot-password-7782"
FAKE_BROKER_PASSWORD = "fake-broker-password-3310"
FAKE_SERIAL = "FAKESERIAL0001"
FAKE_SESSION_ID = "fake-session-id-5521"
FAKE_SECRETS = (
    FAKE_WIFI_PASSWORD, FAKE_HOTSPOT_PASSWORD, FAKE_BROKER_PASSWORD, FAKE_SERIAL, FAKE_SESSION_ID
)

WEB_PAGE = Answer("200 OK", "text/html", b"<!DOCTYPE html><title>Panda PWR</title>" + b" " * 2000)


def as_json(document: dict[str, Any]) -> Answer:
    return Answer(body=json.dumps(document).encode())


def v2_pwr_info(voltage: float = 231.0, power: float = 0.17) -> dict[str, Any]:
    return {
        "sw_power": 1, "sw_usba": 1, "sw_usbc": 0, "sw_power_off_when_fire": 0,
        "sw_power_off_finished": 0, "countdown_config": 0, "sw_auto_power_off": 0,
        "voltage": voltage, "current": 0.0028, "power": power, "eng_usage": 0.0,
        "countdown_target_s": 1800, "countdown_current_s": 0,
    }


def v2_first_message() -> str:
    return json.dumps(
        {
            "wifi": {"ssid": "example-network", "password": FAKE_WIFI_PASSWORD},
            "sta": {"hostname": "PandaPWRV2", "ip": "192.0.2.10", "state": 3},
            "ap": {"ssid": "PandaPWR-setup", "password": FAKE_HOTSPOT_PASSWORD},
            "printer": [{"ip": "192.0.2.20", "name": "example", "sn": FAKE_SERIAL}],
            "settings": {"fw_version": "V1.0.0", "printer_type": 0, "language": "en"},
            "ha": {"ip": "192.0.2.30", "port": 1883, "user": "example",
                   "password": FAKE_BROKER_PASSWORD},
            "pwr_info": v2_pwr_info(),
        }
    )


def v2_push(voltage: float, power: float) -> str:
    return json.dumps({"pwr_info": v2_pwr_info(voltage, power)})


V2_DEVICE_INFO = {
    "uuid": "00000000-0000-0000-0000-000000000000",
    "device_type": "urn:bigtree-tech-com:device:PandaPWRV2:1",
    "model": "PandaPWRV2",
    "sn": FAKE_SERIAL,
    "mac": "00:00:5E:00:53:01",
    "fw_version": "V1.0.0",
    "api_version": 4,
}


def v2_auth_status(high_security_on: bool) -> dict[str, Any]:
    """`/auth/status` as measured on 2026-11-29, both ways; with it off the V2 counts you as in."""
    return {
        "ok": True, "enabled": high_security_on, "authenticated": not high_security_on,
        "storage_fault": False, "password_min": 8, "password_max": 64, "language": "en",
        "session_id": FAKE_SESSION_ID, "channel_ready": not high_security_on,
    }


def pretend_v2(
    websocket_script: list[tuple[str, object]] | None = None, high_security_on: bool = False
) -> PretendPwr:
    script = websocket_script or [("text", v2_first_message()), ("text", v2_push(230.5, 120.4))]
    return PretendPwr(
        answers={
            "/device-info": as_json(V2_DEVICE_INFO),
            "/auth/status": as_json(v2_auth_status(high_security_on)),
        },
        fallback=REDIRECT_HOME,
        websocket_script=script,
        v2_pwr_info=v2_pwr_info(230.5, 120.4),
        apply_command=v2_takes_command,
    )


def v2_takes_command(pwr_info: dict[str, Any], change: dict[str, Any]) -> None:
    """A V2's countdown as measured on 2026-11-27 (DESIGN.md 3.2): a target alone starts it, and
    `countdown_config` 0 stops it and resets the count. `sw_auto_power_off` follows at once here
    (2 s later on the device). Anything else is copied in."""
    if "countdown_target_s" in change:
        target = change["countdown_target_s"]
        pwr_info.update(
            countdown_target_s=target, countdown_current_s=target, countdown_config=1,
            sw_auto_power_off=1,
        )
        return
    if change.get("countdown_config") == 0:
        pwr_info.update(
            countdown_config=0, sw_auto_power_off=0,
            countdown_current_s=pwr_info["countdown_target_s"],
        )
        return
    pwr_info.update(change)


STOCK_V1_ELE_DATA = {
    "countdown_state": 0, "auto_poweroff": "0", "countdown": "0", "voltage": 118.4,
    "current": 0.5, "power": 59.2, "power_state": 1, "usb_state": 0, "ele": 0.242313,
}


def pretend_stock_v1() -> PretendPwr:
    state = {
        "fw_version": "V1.0.0.1 Mar  8 2025", "connected": "1", "ap_ssid": "PandaPWR",
        "ap_pwd": FAKE_HOTSPOT_PASSWORD, "sta_ip": "192.0.2.11",
    }
    return PretendPwr(
        answers={
            "/get_state": as_json(state),
            "/update_ele_data": as_json(STOCK_V1_ELE_DATA),
            "/set": Answer(content_type="text/plain", body=b"OK"),
            "/": WEB_PAGE,
        },
        fallback=REDIRECT_HOME,
        on_post=stock_v1_takes_usb_form,
    )


def stock_v1_takes_usb_form(device: PretendPwr, path: str, form: str) -> None:
    """A stock V1 taking `POST /set` as BIQU's pwr_api.md describes it: `usb=0|1`, and its
    countdown as Daniel measured it (2026-11-27): `countdown_ctl=1` with `countdown_val` starts it,
    `countdown_ctl=0` stops it and leaves `auto_poweroff` as it was, `auto_poweroff=0|1` sets the
    flag. The V1 writes `auto_poweroff` and `countdown` as strings."""
    fields = dict(field.split("=", 1) for field in form.split("&") if "=" in field)
    if path != "/set":
        return
    ele_data = json.loads(device.answers["/update_ele_data"].body)
    changes: dict[str, Any] = {}
    if "usb" in fields:
        changes["usb_state"] = int(fields["usb"])
    if "countdown_val" in fields:
        changes["countdown"] = fields["countdown_val"]
    if "countdown_ctl" in fields:
        changes["countdown_state"] = int(fields["countdown_ctl"])
    if "auto_poweroff" in fields:
        changes["auto_poweroff"] = fields["auto_poweroff"]
    device.answers["/update_ele_data"] = as_json({**ele_data, **changes})


DRAGONPWR_V1_CAPABILITIES = ["power_switch", "usb_switch", "polling"]
DRAGONPWR_PARTIAL_METER = {
    "status": "fresh", "voltage": 118.0, "current": 0.15, "power": None, "frequency": None,
    "energy": None,
    "reasons": {"energy": "not_implemented", "power": "parun_disabled",
                "frequency": "frequency_disabled"},
    "raw": {"voltage": 1, "current": 1},
}


def dragonpwr_info(capabilities: list[str]) -> dict[str, Any]:
    return {
        "device_id": "fixture-device-001", "boot_id": "fixture-boot-1",
        "firmware": "0.0.1-synthetic", "product": "dragonpwr", "display_name": "DragonPWR",
        "version": "0.0.1-synthetic", "capabilities": capabilities,
        "ui": {"schema": 1, "product": "dragonpwr", "display_name": "DragonPWR"},
    }


def dragonpwr_state(meter: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "device_id": "fixture-device-001", "boot_id": "fixture-boot-1",
        "firmware": "0.0.1-synthetic", "outputs": {"mains": True, "usb1": False},
        "restore": "off", "meter": meter, "printer": None,
        "heap": {"free": 70000, "min_free": 60000, "largest_block": 50000},
    }


def pretend_community_v1(
    capabilities: list[str] | None = None, meter: dict[str, Any] | None = None
) -> PretendPwr:
    """DragonPWR: its own API, and the compatibility zeros on `/update_ele_data` as a trap."""
    placeholders = {**STOCK_V1_ELE_DATA, "voltage": 0, "current": 0, "power": 0, "ele": 0}
    return PretendPwr(
        answers={
            "/api/v2/info": as_json(dragonpwr_info(capabilities or DRAGONPWR_V1_CAPABILITIES)),
            "/api/v2/state": as_json(dragonpwr_state(meter or DRAGONPWR_PARTIAL_METER)),
            "/update_ele_data": as_json(placeholders),
        },
        fallback=WEB_PAGE,
    )


def pretend_unknown_device() -> PretendPwr:
    return PretendPwr(fallback=WEB_PAGE)
