"""Every long-running systemd service that runs `mosaic <cmd>` has a launchd agent.

macOS users install ../launchd, Linux users ../systemd. If a service exists
only on one side, that feature silently does not run on the other platform.
The ActivityWatch units are exempt: ActivityWatch.app runs them on macOS.
"""

from __future__ import annotations

import plistlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SYSTEMD = REPO / "systemd"
LAUNCHD = REPO / "launchd"


def _systemd_commands() -> dict[str, str]:
    """service file name -> mosaic subcommand, for services not started by a timer."""
    out = {}
    for unit in sorted(SYSTEMD.glob("mosaic-*.service")):
        if unit.with_suffix(".timer").exists():
            continue
        m = re.search(r"^ExecStart=.*\bmosaic (\w+)", unit.read_text(), re.M)
        if m:
            out[unit.name] = m.group(1)
    return out


def _launchd_agents() -> dict[str, dict]:
    return {p.name: plistlib.loads(p.read_bytes()) for p in sorted(LAUNCHD.glob("ai.mosaic.*.plist"))}


def _launchd_commands() -> set[str]:
    cmds = set()
    for plist in _launchd_agents().values():
        args = plist["ProgramArguments"]
        if "mosaic" in args:
            cmds.add(args[args.index("mosaic") + 1])
    return cmds


def test_systemd_units_are_found():
    # guards against the parity test passing on an empty glob
    assert {"serve", "capture"} <= set(_systemd_commands().values())


def test_every_long_running_service_has_a_launchd_agent():
    missing = {unit: cmd for unit, cmd in _systemd_commands().items()
               if cmd not in _launchd_commands()}
    assert missing == {}


def test_screen_agent_restarts_on_failure_only():
    agent = _launchd_agents()["ai.mosaic.screen.plist"]
    assert agent["Label"] == "ai.mosaic.screen"
    assert agent["ProgramArguments"][-4:] == ["mosaic", "capture", "--interval", "60"]
    assert agent["RunAtLoad"] is True
    # a clean exit (capture.screen.enabled = false) must not respawn in a loop
    assert agent["KeepAlive"] == {"SuccessfulExit": False}
    assert "/opt/homebrew/bin" in agent["EnvironmentVariables"]["PATH"]  # tesseract


def test_every_agent_label_matches_its_file_name():
    for name, plist in _launchd_agents().items():
        assert plist["Label"] == name.removesuffix(".plist")
