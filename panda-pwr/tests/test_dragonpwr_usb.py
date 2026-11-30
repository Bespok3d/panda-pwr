# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The dormant native USB command transport, without a real device."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from panda_pwr.dragonpwr_usb import NativeUsbCommandError, post_usb1
from panda_pwr.settings import PwrAddress

ADDRESS = PwrAddress("192.0.2.10")
TOKEN = "fixture-token"


@pytest.mark.parametrize("switched_on", [True, False])
def test_usb_command_is_fixed_and_authenticated(switched_on: bool) -> None:
    with patch("panda_pwr.dragonpwr_usb.http.client.HTTPConnection") as factory:
        connection = factory.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"outputs":{"usb1":true}}'
        post_usb1(ADDRESS, switched_on, TOKEN)
        args, kwargs = connection.request.call_args
        assert args == ("POST", "/api/v2/command")
        assert json.loads(kwargs["body"]) == {"output": "usb1", "on": switched_on}
        assert kwargs["headers"]["X-Dragon-Auth"] == TOKEN
        connection.request.assert_called_once()
        connection.close.assert_called_once()


@pytest.mark.parametrize("status", [302, 401, 403, 500])
def test_refusal_is_not_replayed_or_echoed(status: int) -> None:
    with patch("panda_pwr.dragonpwr_usb.http.client.HTTPConnection") as factory:
        connection = factory.return_value
        response = connection.getresponse.return_value
        response.status = status
        response.read.return_value = TOKEN.encode()
        with pytest.raises(NativeUsbCommandError) as refused:
            post_usb1(ADDRESS, True, TOKEN)
        assert TOKEN not in str(refused.value)
        connection.request.assert_called_once()


@pytest.mark.parametrize("token", ["", "with space", "x" * 65, "bad\r\nheader", "é"])
def test_invalid_token_never_connects(token: str) -> None:
    with patch("panda_pwr.dragonpwr_usb.http.client.HTTPConnection") as factory:
        with pytest.raises(NativeUsbCommandError):
            post_usb1(ADDRESS, True, token)
        factory.assert_not_called()
