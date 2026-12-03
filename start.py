"""Production entry point for Play2Go / Pterodactyl Python environments."""
import os
import sys

port = os.environ.get('SERVER_PORT') or os.environ.get('PORT')
if not port:
    raise RuntimeError('Set SERVER_PORT or PORT to the allocated HTTP port')
os.execv(sys.executable, [sys.executable, '-m', 'gunicorn', '--bind', '0.0.0.0:' + str(int(port)), '--workers', '2', '--access-logfile', '-', '--error-logfile', '-', 'app:app'])
