"""Host-only replacements for the real cadence runner."""

from functools import partial


def install(main):
    from scripts import run_align_r1_smoke as smoke, run_campaign
    from host_snapshot import host_snapshot

    fake = main.FakeHost()

    class DriveHost(main.ProductionHost):
        def night_agents(self):
            return fake.night_agents()

        def ac_power(self):
            return fake.ac_power()

        def read_power(self):
            return fake.read_power()

        def restore_power(self, power_read):
            return fake.restore_power(power_read)

        def display(self):
            return fake.display()

    main.ProductionHost = DriveHost
    clock = main.RealClock()
    for cls, name in (("AgentFeed", "agents"), ("MeterFeed", "meter"), ("VolumeFeed", "volumes")):
        setattr(smoke, cls, partial(main.FakeFeed, name, clock=clock, meter=name == "meter"))
    run_campaign.collect_environment_snapshot = lambda *args, **kwargs: host_snapshot()
