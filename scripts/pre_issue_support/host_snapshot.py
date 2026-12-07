"""Synthetic host observation shared by the runner and leg hardware stand-ins."""


def host_snapshot():
    from joulewise.environment import empty_environment_snapshot

    snapshot = empty_environment_snapshot()
    snapshot.update(
        power_source="AC Power", power={"external_connected": True}, low_power_mode=False,
        display_power_state="all_asleep", screensaver_engaged=False, thermal_pressure="nominal",
    )
    return snapshot
