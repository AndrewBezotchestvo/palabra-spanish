"""Play2Go bootstrap: refresh the public deployment supervisor on startup."""
from pathlib import Path
import runpy
import urllib.request

root = Path(__file__).resolve().parent
supervisor = root / 'deployment.py'
try:
    request = urllib.request.Request(
        'https://raw.githubusercontent.com/AndrewBezotchestvo/palabra-spanish/main/deployment.py',
        headers={'User-Agent': 'Palabra-Deploy/1.0'},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        source = response.read()
    compile(source, str(supervisor), 'exec')
    pending = root / 'deployment.py.tmp'
    pending.write_bytes(source)
    pending.replace(supervisor)
except Exception as error:
    if not supervisor.exists():
        raise RuntimeError('Cannot download deployment supervisor') from error
    print('[deploy] Using installed supervisor', flush=True)
runpy.run_path(str(supervisor), run_name='__main__')
