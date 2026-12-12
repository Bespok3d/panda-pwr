# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The promises that only fail after an install.

A placed file missing from the package, a service argument naming a file that does not exist, a port
declared in one place and bound in another, an nginx location publishing a path the service does not
serve: each has broken a real Bespok3d plugin, and each is cheap to assert here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from panda_pwr.cli import build_argument_parser
from panda_pwr.server import GET_ROUTES, POST_ROUTES
from panda_pwr.service_identity import SERVICE_VERSION, UNKNOWN_VERSION, version_in

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PLUGIN_ROOT / "manifest.json"
NGINX_PATH = PLUGIN_ROOT / "files" / "etc" / "nginx" / "locations" / "panda-pwr.conf"

MANIFEST: dict[str, Any] = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
NGINX = NGINX_PATH.read_text(encoding="utf-8")

SERVICE: dict[str, Any] = MANIFEST["install"]["service"][0]
SERVICE_ARGS: list[str] = SERVICE["args"]
ENDPOINT_PATH: str = MANIFEST["endpoints"][0]["path"]

# The installed layout keeps the files/ segment: $BESPOK3D_PLUGINS/<name>/files/...
INSTALLED_PREFIX = "$BESPOK3D_PLUGINS/panda-pwr/"
SHIPPED_SUBDIRECTORY = "files/"

LOCATION_PATTERN = re.compile(r"^\s*location\s+(=\s*)?(\S+)\s*\{", re.MULTILINE)
LOOPBACK_PROXY_PATTERN = re.compile(r"proxy_pass\s+http://127\.0\.0\.1:(\d+)")

# The builder packs files/ verbatim and the daemon refuses a package holding a member files[] does
# not list, so any of these under files/ is a failed install, not untidiness.
UNSHIPPABLE_NAMES = frozenset({"__pycache__", ".DS_Store", ".mypy_cache", ".ruff_cache"})
UNSHIPPABLE_SUFFIXES = frozenset({".pyc", ".pyo", ".orig", ".rej"})

# The hazard that shapes this plugin (DESIGN.md section 2): the Panda PWR powers the printer's own
# computer. Nothing shipped may ever ask it to switch the main output off, reset itself, or wipe its
# energy count, on the V1 (form requests) or the V2 (JSON over its WebSocket, DESIGN.md 3.2).
# Checked on every shipped text file, so a later feature cannot add one by accident.
FORBIDDEN_DEVICE_REQUESTS = {
    "V1 main output off": re.compile(r"power=0"),
    "V1 factory reset": re.compile(r"factory=1"),
    "energy count wiped (V1 and V2)": re.compile(r"reset_usage"),
    "V2 main output off": re.compile(r"\bsw_power[\"']?\s*[:=]\s*(0|False|false)\b"),
    "V2 factory reset": re.compile(r"factory_reset"),
    "native main output": re.compile(r"""["']output["']\s*:\s*["']mains["']"""),
}


def nginx_block(location_header: str) -> str:
    start = NGINX.index(f"location {location_header}")
    opening = NGINX.index("{", start)
    return NGINX[opening + 1 : NGINX.index("}", opening)]


def nginx_exact_service_paths() -> set[str]:
    """Exact-match locations under this plugin's prefix, as the paths the service would receive."""
    return {
        "/" + location[len(ENDPOINT_PATH) :]
        for exact, location in LOCATION_PATTERN.findall(NGINX)
        if exact and location.startswith(ENDPOINT_PATH)
    }


def shipped_files() -> list[Path]:
    return [path for path in (PLUGIN_ROOT / "files").rglob("*") if path.is_file()]


def test_the_publisher_is_left_for_the_signing_step() -> None:
    assert MANIFEST["publisher"] == "PLACEHOLDER"


def test_the_integrity_list_is_left_for_the_builder() -> None:
    assert MANIFEST["files"] == []


def test_the_service_reports_the_manifest_version() -> None:
    # Checks that four levels up from the package still lands on the plugin root.
    assert SERVICE_VERSION == MANIFEST["version"]
    assert SERVICE_VERSION != UNKNOWN_VERSION


def test_a_missing_or_broken_manifest_reads_as_unknown(tmp_path: Path) -> None:
    assert version_in(tmp_path / "nothing-here.json") == UNKNOWN_VERSION
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    assert version_in(broken) == UNKNOWN_VERSION
    versionless = tmp_path / "versionless.json"
    versionless.write_text('{"name": "panda-pwr"}', encoding="utf-8")
    assert version_in(versionless) == UNKNOWN_VERSION


def test_the_changelog_the_manifest_names_exists_and_has_this_version() -> None:
    changelog = (PLUGIN_ROOT / MANIFEST["changelog"]).read_text(encoding="utf-8")
    assert f"## {MANIFEST['version']}" in changelog


def test_every_placed_file_is_in_the_package() -> None:
    for placement in MANIFEST["install"]["place"]:
        assert (PLUGIN_ROOT / placement["src"]).is_file(), placement["src"]


def test_nothing_that_should_not_ship_is_under_files() -> None:
    strays = sorted(
        str(path.relative_to(PLUGIN_ROOT))
        for path in (PLUGIN_ROOT / "files").rglob("*")
        if path.name in UNSHIPPABLE_NAMES or path.suffix in UNSHIPPABLE_SUFFIXES
    )
    assert strays == []


def forbidden_requests_in(text: str) -> list[str]:
    return [what for what, pattern in FORBIDDEN_DEVICE_REQUESTS.items() if pattern.search(text)]


def test_nothing_shipped_asks_the_panda_pwr_to_cut_power_or_reset() -> None:
    offenders = [
        f"{path.relative_to(PLUGIN_ROOT)}: {what}"
        for path in shipped_files()
        for what in forbidden_requests_in(path.read_text(encoding="utf-8", errors="ignore"))
    ]
    assert offenders == []


def test_the_forbidden_list_catches_each_model_s_way_of_asking() -> None:
    caught = {
        '{"pwr_info":{"sw_power":0}}': ["V2 main output off"],
        "{'pwr_info': {'sw_power': False}}": ["V2 main output off"],
        "sw_power=0": ["V1 main output off", "V2 main output off"],
        '{"command":"set.factory_reset"}': ["V2 factory reset"],
        '{"pwr_info":{"reset_usage":1}}': ["energy count wiped (V1 and V2)"],
        "power=0&usb=1": ["V1 main output off"],
        '{"output":"mains","on":true}': ["native main output"],
    }
    for request, expected in caught.items():
        assert forbidden_requests_in(request) == expected, request


def test_the_forbidden_list_leaves_harmless_requests_alone() -> None:
    harmless = (
        '{"pwr_info":{"sw_usba":0}}',
        '{"pwr_info":{"sw_power":1}}',
        "usb=0",
        "sw_power_off_finished",
    )
    for request in harmless:
        assert forbidden_requests_in(request) == [], request


def test_every_placed_class_carries_its_permission() -> None:
    for placement in MANIFEST["install"]["place"]:
        assert placement["class"] in MANIFEST["permissions"], placement["class"]


def test_placing_an_nginx_location_restarts_the_web_server() -> None:
    assert "web" in MANIFEST["install"]["restart"]


def test_a_supervised_service_carries_its_permission() -> None:
    assert "managed-service" in MANIFEST["permissions"]


def test_the_service_runs_on_the_system_interpreter_with_no_dependencies() -> None:
    # Standard library only: no venv to build, no wheels to bake.
    assert SERVICE["command"] == "/usr/bin/python3"
    assert not (PLUGIN_ROOT / "requirements.txt").exists()
    assert not (PLUGIN_ROOT / "klipper_requirements.txt").exists()


def test_every_service_argument_naming_a_shipped_file_points_at_one() -> None:
    for argument in SERVICE_ARGS:
        if not argument.startswith(INSTALLED_PREFIX + SHIPPED_SUBDIRECTORY):
            continue
        assert (PLUGIN_ROOT / argument[len(INSTALLED_PREFIX) :]).is_file(), argument


def test_the_declared_port_is_the_one_the_service_is_told_to_bind() -> None:
    bound_port = int(SERVICE_ARGS[SERVICE_ARGS.index("--port") + 1])
    assert SERVICE["ports"] == [bound_port]


def test_every_service_option_is_one_the_parser_accepts() -> None:
    # The first two are the interpreter flag and the script path; the parser sees the rest.
    parsed = build_argument_parser().parse_args(SERVICE_ARGS[2:])
    assert parsed.port == SERVICE["ports"][0]
    assert parsed.bind == "127.0.0.1"


def test_nginx_proxies_only_to_the_declared_port() -> None:
    proxied = {int(port) for port in LOOPBACK_PROXY_PATTERN.findall(NGINX)}
    assert proxied == set(SERVICE["ports"])


def test_the_advertised_endpoint_is_a_location_nginx_publishes() -> None:
    assert f"location {ENDPOINT_PATH} " in NGINX


def test_nginx_publishes_no_exact_path_the_service_does_not_serve() -> None:
    assert nginx_exact_service_paths() <= set(GET_ROUTES) | set(POST_ROUTES)


def test_every_route_that_changes_something_is_behind_the_subrequest() -> None:
    # None exist in 0.0.1. The test is here so the first one cannot arrive unguarded: without an
    # exact guarded location it would fall through to the unguarded page location.
    for path in POST_ROUTES:
        assert "auth_request" in nginx_block(f"= {ENDPOINT_PATH.rstrip('/')}{path}"), path


def test_the_health_endpoint_is_not_guarded() -> None:
    assert "auth_request" not in nginx_block(f"= {ENDPOINT_PATH}health")


def test_no_location_name_collides_with_another_plugin() -> None:
    # u1-remote-screen defines /auth_check; two placed files defining it is an nginx config error.
    assert "location = /auth_check" not in NGINX


def test_every_config_key_is_also_a_declared_variable() -> None:
    declared = {variable["name"] for variable in MANIFEST["requires"]["variables"]}
    assert {entry["key"] for entry in MANIFEST.get("config", [])} == declared


def test_the_history_lives_in_the_plugin_s_declared_data_directory() -> None:
    # The daemon creates $BESPOK3D/var/lib/<name> for each `install.data` name, and keeps it.
    database = SERVICE_ARGS[SERVICE_ARGS.index("--history-database") + 1]
    assert MANIFEST["install"]["data"] == ["panda-pwr"]
    assert database.startswith("$BESPOK3D/var/lib/panda-pwr/")


def test_native_token_is_optional_and_never_expanded() -> None:
    key = "DRAGONPWR_CONTROL_TOKEN"
    setting = next(entry for entry in MANIFEST["config"] if entry["key"] == key)
    assert setting["type"] == "text" and setting["scope"] == "printer"
    assert setting["required"] is False and setting["userEditable"] is True
    assert setting["default"] == "web"
    assert "$" + key not in json.dumps(MANIFEST)
    assert all("$" + key not in path.read_text(encoding="utf-8", errors="ignore")
               for path in shipped_files())


def test_no_optional_text_setting_defaults_to_empty() -> None:
    """The daemon a printer runs today refuses an empty text setting when settings are saved
    ("Variable ... allows only letters, numbers, spaces ... Got: ''", seen on a U1 with 0.0.20), so
    an optional text setting left empty broke saving any of the plugin's settings."""
    optional_text = [entry for entry in MANIFEST["config"]
                     if entry["type"] == "text" and not entry["required"]]
    assert optional_text, "the DragonPWR token is an optional text setting"
    for entry in optional_text:
        assert str(entry.get("default", "")).strip(), entry["key"]


# The countdown is the one path to the main output going off (DESIGN.md 2 and 5). Its commands are
# built in one module, so a later feature cannot arm one from anywhere else by accident.
COUNTDOWN_COMMAND = re.compile(r"countdown_target_s|countdown_ctl|auto_poweroff=")
COUNTDOWN_COMMANDS_MODULE = "files/lib/panda_pwr/countdown_commands.py"


def test_countdown_commands_are_built_in_one_module_only() -> None:
    builders = sorted(
        str(path.relative_to(PLUGIN_ROOT))
        for path in shipped_files()
        if COUNTDOWN_COMMAND.search(path.read_text(encoding="utf-8", errors="ignore"))
    )
    assert builders == [COUNTDOWN_COMMANDS_MODULE]


def test_every_power_off_setting_is_declared_and_off_by_default() -> None:
    declared = {entry["key"]: entry for entry in MANIFEST["config"]}
    variables = {entry["name"] for entry in MANIFEST["requires"]["variables"]}
    power_off_keys = [key for key in declared if key.startswith("POWER_OFF_")]
    assert len(power_off_keys) == 5 and set(power_off_keys) <= variables
    assert declared["POWER_OFF_AFTER_PRINT"]["default"] is False

