"""Synthetic host observation shared by the runner and leg hardware stand-ins."""

import time
from types import SimpleNamespace


def host_snapshot():
    from joulewise.environment import empty_environment_snapshot

    snapshot = empty_environment_snapshot()
    snapshot.update(
        power_source="AC Power", power={"external_connected": True}, low_power_mode=False,
        display_power_state="all_asleep", screensaver_engaged=False, thermal_pressure="nominal",
    )
    return snapshot


def battery_probe(argv):
    from joulewise import battery_float

    if tuple(argv) != battery_float.IOREG_BATTERY_ARGV:
        raise ValueError("unexpected WP5 battery probe arguments")
    raw = (
        "+-o AppleSmartBattery  <class AppleSmartBattery, id 0x1, registered, "
        "matched, active, busy 0 (0 ms), retain 1>\n"
        "    {\n"
        '      "ExternalConnected" = Yes\n'
        '      "IsCharging" = No\n'
        '      "InstantAmperage" = 0\n'
        f'      "UpdateTime" = {int(time.time())}\n'
        "    }\n"
    ).encode("ascii")
    return SimpleNamespace(args=argv, returncode=0, stdout=raw, stderr=b"")


def install_battery_probe():
    from joulewise import battery_float

    battery_float.run_bundle_probe = battery_probe
