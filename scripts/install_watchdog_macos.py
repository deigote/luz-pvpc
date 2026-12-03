"""Install a per-user launchd timer for an ephemeral OrbStack container."""
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

LABEL = 'com.deigote.luz-pvpc-watchdog'
IMAGE = 'luz-pvpc-watchdog:local'


def main():
    if sys.platform != 'darwin':
        raise RuntimeError('Este instalador es para macOS.')
    home = Path.home()
    docker, gh = shutil.which('docker'), shutil.which('gh')
    if not docker or not gh:
        raise RuntimeError('Se necesitan Docker y GitHub CLI en el Mac.')
    subprocess.run([docker, '--context', 'orbstack', 'image', 'inspect', IMAGE], check=True, stdout=subprocess.DEVNULL)
    application = home / 'Library/Application Support/LuzPVPC'
    logs = home / 'Library/Logs/LuzPVPC'
    agents = home / 'Library/LaunchAgents'
    for directory in (application, logs, agents):
        directory.mkdir(parents=True, exist_ok=True)
    runner = application / 'run-watchdog.sh'
    auth_command = shlex.join([gh, 'auth', 'token', '--hostname', 'github.com'])
    docker_command = shlex.join([docker, '--context', 'orbstack', 'run', '--rm', '-i',
        '--name', 'luz-pvpc-watchdog', '--read-only', '--cap-drop=ALL',
        '--security-opt=no-new-privileges',
        '--mount', 'type=volume,source=luz-pvpc-watchdog-state,target=/state', IMAGE, '--until-current'])
    runner.write_text('#!/bin/bash\nset -euo pipefail\n' + auth_command + ' | ' + docker_command + '\n')
    runner.chmod(0o700)
    destination = agents / f'{LABEL}.plist'
    config = {
        'Label': LABEL,
        'ProgramArguments': ['/bin/bash', str(runner)],
        'RunAtLoad': True,
        'StartCalendarInterval': {'Hour': 21, 'Minute': 15},
        'KeepAlive': {'SuccessfulExit': False},
        'ThrottleInterval': 600,
        'ProcessType': 'Background',
        'EnvironmentVariables': {'HOME': str(home), 'PATH': '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'},
        'StandardOutPath': str(logs / 'watchdog.log'),
        'StandardErrorPath': str(logs / 'watchdog.err.log'),
    }
    with destination.open('wb') as stream:
        plistlib.dump(config, stream)
    domain = f'gui/{os.getuid()}'
    subprocess.run(['launchctl', 'bootout', f'{domain}/{LABEL}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(['launchctl', 'bootstrap', domain, str(destination)], check=True)
    print(f'Instalado: {destination}\nA las 21:15, cada 10 minutos hasta confirmar los datos. Logs: {logs}')


if __name__ == '__main__':
    main()
