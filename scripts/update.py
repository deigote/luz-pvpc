"""Download official PVPC (PCB), validate complete days, publish €/kWh JSON."""
import json
import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Europe/Madrid')
ROOT = Path(__file__).resolve().parents[1] / 'web' / 'datos'
SOURCE = 'https://api.esios.ree.es/archives/70/download_json?locale=es&date='


class NotPublished(ValueError):
    """The official source has not published this date yet."""


def download(day):
    for attempt in range(3):
        try:
            req = Request(SOURCE + day.isoformat(), headers={'User-Agent': 'Luz-PVPC/1.0', 'Accept': 'application/json'})
            with urlopen(req, timeout=30) as response:
                payload = json.load(response)
            if not payload.get('PVPC'):
                raise NotPublished(f'{day}: not published')
            return normalize(payload, day)
        except NotPublished:
            raise
        except HTTPError as error:
            if error.code in (404, 422):
                raise NotPublished(f'{day}: HTTP {error.code}') from error
            if attempt == 2:
                raise
        except Exception:
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def normalize(payload, day):
    begin = datetime.combine(day, datetime.min.time(), ZONE).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), ZONE).astimezone(timezone.utc)
    rows = payload['PVPC']
    expected_count = int((end - begin).total_seconds() / 3600)
    if len(rows) != expected_count:
        raise ValueError(f'{day}: incomplete day ({len(rows)} hours)')
    hours = []
    for i, row in enumerate(rows):
        start = (begin + timedelta(hours=i)).astimezone(ZONE)
        finish = (begin + timedelta(hours=i + 1)).astimezone(ZONE)
        if row['Dia'] != day.strftime('%d/%m/%Y'):
            raise ValueError('Source returned a different date')
        # On the 25-hour autumn day ESIOS numbers slots 00-01 … 24-25.
        # Spring uses clock labels, skipping 02-03. UTC defines real intervals.
        expected_hour = i if expected_count == 25 else start.hour
        source_hour = int(row['Hora'].split('-')[0])
        if source_hour != expected_hour:
            raise ValueError(f'Unexpected hour order: {row["Hora"]}, expected {expected_hour}')
        price = float(row['PCB'].replace(',', '.')) / 1000
        if not math.isfinite(price):
            raise ValueError('Non-finite price')
        hours.append({'start': start.isoformat(), 'end': finish.isoformat(), 'price': round(price, 8)})
    return {'date': day.isoformat(), 'region': 'Península', 'unit': 'EUR/kWh', 'taxes': False,
            'source': SOURCE + day.isoformat(), 'hours': hours}


def save(day, data):
    path = ROOT / f'{day}.json'
    old = json.loads(path.read_text()) if path.exists() else None
    if old and {k: v for k, v in old.items() if k != 'updated'} == data:
        return
    data['updated'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def main(now=None):
    ROOT.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(ZONE)
    today = now.date()
    errors = []
    for day in (today, today + timedelta(days=1)):
        try:
            data = download(day)
            save(day, data)
            print(f'{day}: OK ({len(data["hours"])} hours)')
        except NotPublished as error:
            if day > today and now.hour < 22:
                print(f'{day}: not yet published')
            else:
                errors.append(str(error))
        except Exception as error:
            errors.append(f'{day}: {error}')
    available = sorted(p for p in ROOT.glob('????-??-??.json') if p.stem <= today.isoformat())
    if available:
        (ROOT / 'latest.json').write_text(available[-1].read_text())
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
