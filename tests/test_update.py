import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from update import normalize, ZONE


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
