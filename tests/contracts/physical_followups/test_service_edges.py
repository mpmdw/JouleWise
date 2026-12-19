"""Failure windows around the public service calls. No live dependencies."""

from unittest import TestCase
from unittest.mock import Mock, patch

from scripts import magistrate_watchdog as wd, quiet_interlock as quiet
from tests.contracts.physical_followups import test_service_effects as fixtures


class Completion(TestCase):
    def setUp(self):
        service = fixtures.ServiceEffects()
        service.setUp()
        self.addCleanup(service.doCleanups)
        self.fixture = service
        self.permit = service.service()

    def test_unbound_remote_call_has_no_transport_on_deployed_host(self):
        wd.remote_stop_probe()
        self.fixture.run.assert_not_called()

    def test_wrong_binding_cannot_be_restored_in_this_activation(self):
        storage = self.fixture.storage
        storage.root = self.fixture.root.parent / "unrelated"
        self.assertTrue(wd._quiet_hold(storage))
        storage.root = self.fixture.root
        self.assertTrue(wd._quiet_hold(storage))

    def test_loss_between_census_and_driver_does_not_refresh_or_even_start_driver(self):
        fixture = self.fixture
        fixture.case.write_hazard_plan(t0=fixture.case.base.timestamp() - wd.LAUNCH_LIVENESS_S - 60)

        def stale():
            fixture.proof.chmod(0o600)
            return wd.CensusObservation(True, 0, "", "")

        with patch.object(fixture.h.deps, "census", side_effect=stale) as census, patch.object(
                fixture.h.deps, "driver_probe") as driver, self.assertRaises(quiet.Hold):
            wd.tick(fixture.storage, fixture.h.deps)
        census.assert_called_once()
        driver.assert_not_called()
        fixture.fork.assert_not_called()

    def test_supervisor_does_not_leave_worker_behind_on_loss(self):
        fixture = self.fixture
        resident = fixture.case.supervisor(fixture.case.make_plan())
        resident._remote_probe_thread = Mock()
        fixture.proof.chmod(0o600)
        with self.assertRaises(quiet.Hold):
            resident.run()
        resident._remote_probe_thread.join.assert_called_once_with()

    def test_failed_inspection_during_payload_open_must_not_publish_bytes(self):
        fixture = self.fixture
        path = fixture.root / "state.json"
        original = wd.os.open

        def opened(name, *args, **kwargs):
            descriptor = original(name, *args, **kwargs)
            if name in (path, path.name):
                fixture.proof.chmod(0o600)
            return descriptor

        with patch.object(wd.os, "open", side_effect=opened), self.assertRaises(quiet.Hold):
            fixture.storage.exclusive_json(path, {"state": "ACTIVE"})
        self.assertEqual(path.read_bytes(), b"")
