# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off's settings: off by default, and a value that cannot be used is said plainly."""

from __future__ import annotations

import json
from pathlib import Path

from panda_pwr.power_off_settings import PowerOffSettings, read_power_off_settings


def settings_file(tmp_path: Path, **values: object) -> Path:
    path = tmp_path / "user_vars.json"
    path.write_text(json.dumps(values), encoding="utf-8")
    return path


def test_off_by_default_and_without_a_file() -> None:
    assert read_power_off_settings(None) == PowerOffSettings()
    assert read_power_off_settings(None).turned_on is False


def test_the_daemon_s_toggles_and_numbers_are_read(tmp_path: Path) -> None:
    path = settings_file(
        tmp_path, POWER_OFF_AFTER_PRINT="true", POWER_OFF_ALSO_AFTER_FAILED="true",
        POWER_OFF_GRACE_MINUTES="10", POWER_OFF_COOL_BELOW_C=45,
        POWER_OFF_CUT_DELAY_SECONDS="90",
    )
    assert read_power_off_settings(path) == PowerOffSettings(True, True, 10, 45, 90)


def test_a_countdown_shorter_than_a_minute_is_refused_with_a_sentence(tmp_path: Path) -> None:
    path = settings_file(tmp_path, POWER_OFF_CUT_DELAY_SECONDS="20", POWER_OFF_COOL_BELOW_C="hot")
    settings = read_power_off_settings(path)
    assert settings.cut_delay_seconds == 60 and settings.cool_below_c == 50
    assert len(settings.problems) == 2
    assert "from 60 to 600" in settings.problems[1]
