import json
import sys
import tempfile
import unittest
from unittest.mock import Mock
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import watchdog
from update import normalize
from test_update import source


class FakeClient:
    def __init__(self, available=(), active=False):
        self.available = set(available)
        self.active = active
        self.dispatches = []
        self.private_calls = []

    def json(self, url, *, token=None, method='GET', payload=None):
        if url.startswith(watchdog.SITE):
            assert token is None
            day = datetime.fromisoformat(url.split('/')[-1].split('.json')[0]).date()
            if day not in self.available:
                raise OSError('404')
            return normalize(source(day), day)
        self.private_calls.append(token)
        if method == 'POST':
            self.dispatches.append(payload)
            return {}
        return {'workflow_runs': [{'status': 'in_progress' if self.active else 'completed'}]}


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.state = Path(self.directory.name) / 'state.json'
        self.now = datetime(2026, 12, 3, 10, tzinfo=watchdog.ZONE)

    def tearDown(self):
        self.directory.cleanup()

    def run_check(self, client, now=None):
        return watchdog.run_once('test-secret', now=now or self.now, state_path=self.state, client=client)

    def test_healthy_never_contacts_authenticated_api(self):
        client = FakeClient([self.now.date()])
        self.assertEqual(self.run_check(client)['missing'], [])
        self.assertEqual(client.private_calls, [])

    def test_missing_today_dispatches_once_and_recovers(self):
        client = FakeClient()
        self.run_check(client)
        self.assertEqual(client.dispatches, [{'ref': 'main'}])
        self.run_check(client, self.now + timedelta(minutes=9))
        self.assertEqual(len(client.dispatches), 1)
        self.run_check(client, self.now + timedelta(minutes=10))
        self.assertEqual(len(client.dispatches), 2)
        client.available.add(self.now.date())
        self.assertEqual(self.run_check(client)['missing'], [])
        self.assertNotIn('test-secret', self.state.read_text())

    def test_active_job_prevents_duplicate_dispatch(self):
        client = FakeClient(active=True)
        self.run_check(client)
        self.assertEqual(client.dispatches, [])

    def test_tomorrow_required_from_2115_madrid(self):
        client = FakeClient([self.now.date()])
        self.assertEqual(self.run_check(client, self.now.replace(hour=21, minute=14))['missing'], [])
        self.assertEqual(self.run_check(client, self.now.replace(hour=21, minute=15))['missing'], ['2026-12-04'])
        self.assertEqual(len(client.dispatches), 1)

    def test_dry_run_does_not_dispatch(self):
        client = FakeClient()
        result = watchdog.run_once('', now=self.now, state_path=self.state, client=client, check_only=True)
        self.assertEqual(result['missing'], ['2026-12-03'])
        self.assertEqual(client.dispatches, [])

    def test_validate_dst_and_reject_wrong_date_and_corrupt_price(self):
        for day in [self.now.date(), datetime(2026, 3, 29).date(), datetime(2026, 10, 25).date()]:
            data = normalize(source(day), day)
            self.assertTrue(watchdog.valid_day(data, day))
            self.assertFalse(watchdog.valid_day(data, day + timedelta(days=1)))
            data['hours'][0]['price'] = float('nan')
            self.assertFalse(watchdog.valid_day(data, day))

    def test_recovery_stops_on_success_and_restart_does_no_network(self):
        client = FakeClient()
        now = self.now.replace(hour=21, minute=15)
        tomorrow = now.date() + timedelta(days=1)
        def publish_after_first_attempt(seconds):
            self.assertEqual(seconds, 600)
            client.available.add(tomorrow)
        sleeper = Mock(side_effect=publish_after_first_attempt)
        watchdog.run_until_current('test-secret', now_fn=lambda: now, sleep_fn=sleeper, state_path=self.state, client=client)
        self.assertEqual(sleeper.call_count, 1)
        self.assertEqual(json.loads(self.state.read_text())['confirmed_for'], '2026-12-04')
        forbidden = Mock()
        watchdog.run_until_current('test-secret', now_fn=lambda: now, sleep_fn=forbidden, state_path=self.state, client=forbidden)
        forbidden.assert_not_called()
        forbidden.json.assert_not_called()

    def test_recovery_keeps_target_after_midnight(self):
        client = FakeClient(active=True)
        times = iter([self.now.replace(hour=23, minute=55), self.now.replace(hour=23, minute=55), (self.now + timedelta(days=1)).replace(hour=0, minute=5)])
        next_day = self.now.date() + timedelta(days=1)
        def publish(seconds):
            client.available.add(next_day)
        watchdog.run_until_current('test-secret', now_fn=lambda: next(times), sleep_fn=publish, state_path=self.state, client=client)
        self.assertEqual(json.loads(self.state.read_text())['confirmed_for'], '2026-12-04')

    def test_target_uses_madrid_in_winter_and_summer(self):
        for day in [(2026, 12, 3), (2026, 7, 3)]:
            now = datetime(*day, 21, 15, tzinfo=watchdog.ZONE)
            utc = now.astimezone(watchdog.timezone.utc)
            self.assertEqual(watchdog.target_day(utc), now.date() + timedelta(days=1))

    def test_api_failure_retries_then_stops_after_recovery(self):
        now = self.now.replace(hour=21, minute=15)
        tomorrow = now.date() + timedelta(days=1)
        client = Mock()
        client.json.side_effect = [OSError('Pages offline'), OSError('GitHub offline'), normalize(source(tomorrow), tomorrow)]
        sleeper = Mock()
        watchdog.run_until_current('test-secret', now_fn=lambda: now, sleep_fn=sleeper, state_path=self.state, client=client)
        sleeper.assert_called_once_with(600)
        self.assertEqual(json.loads(self.state.read_text())['confirmed_for'], '2026-12-04')
