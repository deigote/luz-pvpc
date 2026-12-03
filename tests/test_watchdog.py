import json
import sys
import tempfile
import unittest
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
        self.run_check(client, self.now + timedelta(minutes=15))
        self.assertEqual(len(client.dispatches), 1)
        self.run_check(client, self.now + timedelta(minutes=31))
        self.assertEqual(len(client.dispatches), 2)
        client.available.add(self.now.date())
        self.assertEqual(self.run_check(client)['missing'], [])
        self.assertNotIn('test-secret', self.state.read_text())

    def test_active_job_prevents_duplicate_dispatch(self):
        client = FakeClient(active=True)
        self.run_check(client)
        self.assertEqual(client.dispatches, [])

    def test_tomorrow_required_only_after_22_madrid(self):
        client = FakeClient([self.now.date()])
        self.assertEqual(self.run_check(client, self.now.replace(hour=21))['missing'], [])
        self.assertEqual(self.run_check(client, self.now.replace(hour=22))['missing'], ['2026-12-04'])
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
