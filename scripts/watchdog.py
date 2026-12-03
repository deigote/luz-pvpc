"""One-shot freshness check. Token arrives on stdin and is never persisted."""
import argparse
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Europe/Madrid')
SITE = 'https://deigote.github.io/luz-pvpc/datos/'
API = 'https://api.github.com/repos/deigote/luz-pvpc/actions/workflows/pages.yml'
COOLDOWN = 30 * 60
ACTIVE = {'queued', 'in_progress', 'pending', 'waiting', 'requested'}


class Client:
    def json(self, url, *, token=None, method='GET', payload=None):
        headers = {'User-Agent': 'Luz-PVPC-watchdog/1.0', 'Accept': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers['Content-Type'] = 'application/json'
        with urlopen(Request(url, data=body, headers=headers, method=method), timeout=25) as response:
            content = response.read()
            return json.loads(content) if content else {}


def valid_day(data, day):
    try:
        begin = datetime.combine(day, datetime.min.time(), ZONE).astimezone(timezone.utc)
        end = datetime.combine(day + timedelta(days=1), datetime.min.time(), ZONE).astimezone(timezone.utc)
        hours = data['hours']
        if data['date'] != day.isoformat() or data['unit'] != 'EUR/kWh' or len(hours) != (end - begin).total_seconds() / 3600:
            return False
        for i, hour in enumerate(hours):
            if isinstance(hour['price'], bool) or not isinstance(hour['price'], (int, float)) or not math.isfinite(hour['price']):
                return False
            if datetime.fromisoformat(hour['start']) != begin + timedelta(hours=i):
                return False
            if datetime.fromisoformat(hour['end']) != begin + timedelta(hours=i + 1):
                return False
        return True
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def run_once(token, *, now=None, state_path=Path('/state/watchdog.json'), client=None, check_only=False):
    now = (now or datetime.now(ZONE)).astimezone(ZONE)
    client = client or Client()
    try:
        state = json.loads(state_path.read_text())
    except (FileNotFoundError, ValueError):
        state = {}
    required = [now.date()]
    if now.hour >= 22:
        required.append(now.date() + timedelta(days=1))
    missing = []
    for day in required:
        try:
            data = client.json(f'{SITE}{day}.json?watchdog={int(now.timestamp())}')
            if not valid_day(data, day):
                missing.append(day.isoformat())
        except Exception:
            missing.append(day.isoformat())
    if not missing:
        message = f'OK: precios comprobados para {", ".join(map(str, required))}.'
    elif check_only:
        message = f'Faltan precios de {", ".join(missing)}; comprobación sin disparar actualización.'
    else:
        if not token:
            raise RuntimeError('Faltan datos y no hay credencial de GitHub en la entrada estándar.')
        runs = client.json(API + '/runs?per_page=10', token=token)['workflow_runs']
        if any(run['status'] in ACTIVE for run in runs):
            message = f'Faltan precios de {", ".join(missing)}; ya hay una actualización en marcha.'
        elif now.timestamp() - state.get('last_dispatch', 0) < COOLDOWN:
            message = f'Faltan precios de {", ".join(missing)}; esperando al intento anterior (máximo uno cada 30 minutos).'
        else:
            client.json(API + '/dispatches', token=token, method='POST', payload={'ref': 'main'})
            state['last_dispatch'] = now.timestamp()
            message = f'Faltan precios de {", ".join(missing)}; actualización solicitada a GitHub.'
    if state.get('message') != message:
        print(f'{now.isoformat(timespec="seconds")} {message}', flush=True)
    state.update(checked_at=now.isoformat(timespec='seconds'), missing=missing, message=message)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = state_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(state_path)
    return state


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--state', type=Path, default=Path('/state/watchdog.json'))
    args = parser.parse_args()
    token = sys.stdin.read().strip() if not sys.stdin.isatty() else ''
    try:
        run_once(token, state_path=args.state, check_only=args.check_only)
    except Exception as error:
        print(f'Watchdog: {error}', file=sys.stderr)
        sys.exit(1)
