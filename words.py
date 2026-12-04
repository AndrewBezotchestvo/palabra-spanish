"""Runtime vocabulary, stored as UTF-8 JSON. Attribution: data/SOURCES.md."""
import json
from pathlib import Path

WORDS = json.loads((Path(__file__).resolve().parent / 'data' / 'words.json').read_text(encoding='utf-8'))
