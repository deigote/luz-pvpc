import sys
import unittest
import io
import json
import tempfile
from unittest.mock import patch
from urllib.error import URLError
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import update
from update import normalize, ZONE, NotPublished


def source(day):
    start = datetime.combine(day, datetime.min.time(), ZONE).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), ZONE).astimezone(timezone.utc)
    rows = []
    autumn = (end - start).total_seconds() == 25 * 3600
    while start < end:
        local = start.astimezone(ZONE)
        hour = len(rows) if autumn else local.hour
        rows.append({'Dia': day.strftime('%d/%m/%Y'), 'Hora': f'{hour:02d}-{hour+1:02d}', 'PCB': '123,45'})
        start += timedelta(hours=1)
    return {'PVPC': rows}


class ImportTests(unittest.TestCase):
    def test_dst_days_and_units(self):
        for day, count in [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 11, 27), 24)]:
            with self.subTest(day=day):
                hours = normalize(source(day), day)['hours']
                self.assertEqual(len(hours), count)
                self.assertEqual(hours[0]['price'], 0.12345)
                for a, b in zip(hours, hours[1:]):
                    self.assertEqual(a['end'], b['start'])
                if count == 25:
                    self.assertEqual(hours[2]['start'], '2026-10-25T02:00:00+02:00')
                    self.assertEqual(hours[3]['start'], '2026-10-25T02:00:00+01:00')

    def test_incomplete_wrong_day_and_order_rejected(self):
        day = date(2026, 11, 27)
        payload = source(day)
        payload['PVPC'].pop()
        with self.assertRaises(ValueError): normalize(payload, day)
        payload = source(day)
        payload['PVPC'][0]['Dia'] = '26/11/2026'
        with self.assertRaises(ValueError): normalize(payload, day)
        payload = source(day)
        payload['PVPC'].reverse()
        with self.assertRaises(ValueError): normalize(payload, day)

    def test_negative_price_accepted(self):
        day = date(2026, 11, 27)
        payload = source(day)
        payload['PVPC'][0]['PCB'] = '-10,00'
        self.assertEqual(normalize(payload, day)['hours'][0]['price'], -.01)

    def test_transient_download_retries_and_recovers(self):
        day = date(2026, 12, 3)
        response = io.BytesIO(json.dumps(source(day)).encode())
        with patch.object(update, 'urlopen', side_effect=[URLError('temporary'), response]) as opener, patch.object(update.time, 'sleep'):
            self.assertEqual(update.download(day)['date'], day.isoformat())
        self.assertEqual(opener.call_count, 2)

    def test_persistent_download_failure_is_not_silenced(self):
        with patch.object(update, 'urlopen', side_effect=URLError('offline')) as opener, patch.object(update.time, 'sleep'):
            with self.assertRaises(URLError): update.download(date(2026, 12, 3))
        self.assertEqual(opener.call_count, 3)

    def test_missing_tomorrow_becomes_failure_after_deadline(self):
        for hour, expected in [(18, 0), (22, 1)]:
            with self.subTest(hour=hour), tempfile.TemporaryDirectory() as root:
                now = datetime(2026, 12, 3, hour, tzinfo=ZONE)
                today = normalize(source(now.date()), now.date())
                with patch.object(update, 'ROOT', Path(root)), patch.object(update, 'download', side_effect=[today, NotPublished('missing')]):
                    self.assertEqual(update.main(now=now), expected)
                self.assertEqual(json.loads((Path(root) / 'latest.json').read_text())['date'], '2026-12-03')

    def test_invalid_tomorrow_is_failure_before_deadline_too(self):
        with tempfile.TemporaryDirectory() as root:
            now = datetime(2026, 12, 3, 18, tzinfo=ZONE)
            today = normalize(source(now.date()), now.date())
            with patch.object(update, 'ROOT', Path(root)), patch.object(update, 'download', side_effect=[today, ValueError('bad order')]):
                self.assertEqual(update.main(now=now), 1)

    def test_failed_today_keeps_last_available_day(self):
        with tempfile.TemporaryDirectory() as root:
            now = datetime(2026, 12, 3, 18, tzinfo=ZONE)
            old = normalize(source(date(2026, 12, 2)), date(2026, 12, 2))
            (Path(root) / '2026-12-02.json').write_text(json.dumps(old))
            with patch.object(update, 'ROOT', Path(root)), patch.object(update, 'download', side_effect=[URLError('offline'), NotPublished('missing')]):
                self.assertEqual(update.main(now=now), 1)
            self.assertEqual(json.loads((Path(root) / 'latest.json').read_text())['date'], '2026-12-02')
