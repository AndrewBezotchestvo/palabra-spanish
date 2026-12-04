"""Public-repository deployment supervisor for the Play2Go Python egg.

No tokens required. Only main from the fixed repository below is executed.
Each release gets its own virtualenv; failed releases leave the old app running.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

REPOSITORY = 'AndrewBezotchestvo/palabra-spanish'
BRANCH = 'main'
INTERVAL = max(60, int(os.environ.get('DEPLOY_INTERVAL', '120')))
ROOT = Path(__file__).resolve().parent
STATE = ROOT / '.deploy'
RELEASES = STATE / 'releases'
STOP = False


def log(message):
    print('[deploy] ' + message, flush=True)


def request(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={
        'User-Agent': 'Palabra-Deploy/1.0', 'Accept': 'application/vnd.github+json'
    }), timeout=30)


def latest_commit():
    with request(f'https://api.github.com/repos/{REPOSITORY}/commits/{BRANCH}') as response:
        sha = json.load(response)['sha']
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Invalid GitHub commit SHA')
    return sha


def extract_release(archive, destination):
    """Reject links, devices and traversal before writing any archive member."""
    with tarfile.open(archive, 'r:gz') as package:
        members = package.getmembers()
        for member in members:
            path = Path(member.name)
            if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
                raise ValueError('Unsafe release archive')
        package.extractall(destination, filter='data')
    directories = list(destination.iterdir())
    if len(directories) != 1 or not directories[0].is_dir():
        raise ValueError('Unexpected release layout')
    return directories[0]


def prepare(sha):
    """Build without stopping the current app. Do not copy runtime data."""
    RELEASES.mkdir(parents=True, exist_ok=True)
    target = RELEASES / sha
    if target.exists():
        shutil.rmtree(target)  # Only this supervisor's incomplete/retried release.
    with tempfile.TemporaryDirectory(dir=STATE, prefix='prepare-') as scratch:
        scratch = Path(scratch)
        archive = scratch / 'source.tar.gz'
        with request(f'https://codeload.github.com/{REPOSITORY}/tar.gz/{sha}') as response:
            with archive.open('wb') as output:
                shutil.copyfileobj(response, output)
        unpack = scratch / 'unpack'
        unpack.mkdir()
        source = extract_release(archive, unpack)
        shutil.move(str(source), target)
    if not (target / 'app.py').is_file() or not (target / 'requirements.txt').is_file():
        raise ValueError('Missing app.py or requirements.txt')
    subprocess.run([sys.executable, '-m', 'venv', str(target / '.venv')], check=True, timeout=120)
    python = str(target / '.venv' / 'bin' / 'python')
    # Dependency failures are logged without exposing the server environment.
    subprocess.run([python, '-m', 'pip', 'install', '--disable-pip-version-check', '--no-cache-dir', '-r', str(target / 'requirements.txt')], check=True, timeout=300)
    subprocess.run([python, '-c', 'from app import app; assert app.test_client().get("/health").status_code == 200'], cwd=target, check=True, timeout=30)
    return target


def launch(directory, port):
    python = directory / '.venv' / 'bin' / 'python'
    if not python.is_file():
        python = Path(sys.executable)  # Initial uploaded application.
    env = os.environ.copy()
    env['PALABRA_RELEASE'] = directory.name if re.fullmatch(r'[0-9a-f]{40}', directory.name) else 'uploaded'
    return subprocess.Popen([str(python), '-m', 'gunicorn', '--chdir', str(directory), '--bind', f'0.0.0.0:{port}', '--workers', '2', '--no-control-socket', '--access-logfile', '-', '--error-logfile', '-', 'app:app'], start_new_session=True, env=env)


def stop(process):
    if process is not None and process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def healthy(process, port):
    for _ in range(30):
        if process.poll() is not None or STOP:
            return False
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=1) as response:
                if response.status == 200 and json.load(response).get('status') == 'ok':
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(1)
    return False


def switch(process, previous, candidate, port):
    stop(process)
    replacement = launch(candidate, port)
    if healthy(replacement, port):
        return replacement, True
    stop(replacement)
    log('New release failed health check; restoring previous release')
    restored = launch(previous, port)
    if not healthy(restored, port):
        stop(restored)
        raise RuntimeError('Previous release could not restart')
    return restored, False


def record(sha):
    pending = STATE / 'current.tmp'
    pending.write_text(sha)
    pending.replace(STATE / 'current')


def clean(current, previous):
    for directory in RELEASES.iterdir():
        if directory.is_dir() and directory.name not in {current, previous}:
            shutil.rmtree(directory)


def run():
    global STOP
    port = int(os.environ.get('SERVER_PORT') or os.environ.get('PORT') or '0')
    if not 1 <= port <= 65535:
        raise RuntimeError('SERVER_PORT or PORT must be an allocated HTTP port')
    STATE.mkdir(exist_ok=True)
    RELEASES.mkdir(exist_ok=True)
    current = (STATE / 'current').read_text().strip() if (STATE / 'current').exists() else ''
    active = RELEASES / current if re.fullmatch(r'[0-9a-f]{40}', current) else ROOT
    if not (active / 'app.py').is_file():
        active, current = ROOT, ''
    process = launch(active, port)
    failed = ''
    def shutdown(_signum, _frame):
        global STOP
        STOP = True
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    try:
        if not healthy(process, port):
            raise RuntimeError('Initial application failed its health check')
        log(f'Watching {REPOSITORY}@{BRANCH}; interval {INTERVAL}s')
        while not STOP:
            try:
                sha = latest_commit()
                if sha not in {current, failed}:
                    log(f'Preparing {sha}')
                    candidate = prepare(sha)
                    if STOP:
                        break
                    old = current
                    process, accepted = switch(process, active, candidate, port)
                    if accepted:
                        active, current = candidate, sha
                        record(sha)
                        clean(current, old)
                        log(f'Deployed {sha}')
                    else:
                        failed = sha
            except Exception as error:
                # Print only exception type: request errors may contain sensitive URLs.
                log(f'Update failed ({type(error).__name__}); current app retained')
            for _ in range(INTERVAL):
                if STOP:
                    break
                if process.poll() is not None:
                    log('Application exited; restarting current release')
                    process = launch(active, port)
                time.sleep(1)
    finally:
        stop(process)


if __name__ == '__main__':
    run()
