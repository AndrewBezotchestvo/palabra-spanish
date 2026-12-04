import json
from pathlib import Path
import unicodedata
from app import create_app
from starter_words import WORDS as STARTER_WORDS


def test_routes():
    client = create_app().test_client()
    assert client.get('/').status_code == 200
    assert '5000' in client.get('/').text
    assert client.get('/health').json == {'status': 'ok'}
    assert client.get('/health').headers['Cache-Control'] == 'no-store'
    assert client.get('/sources').status_code == 200
    assert 'CC BY-SA 4.0' in client.get('/sources').text
    for path in ['/static/app.js', '/static/style.css']:
        assert client.get(path).status_code == 200
    assert "frame-ancestors 'none'" in client.get('/').headers['Content-Security-Policy']


def test_dictionary_count_uniqueness_and_translations():
    data = create_app().test_client().get('/api/words').json
    assert len(data) >= 4000
    assert len({word['id'] for word in data}) == len(data)
    assert len({unicodedata.normalize('NFC', word['spanish']).casefold() for word in data}) == len(data)
    assert len({word['category'] for word in data}) >= 25
    assert all(all(word.get(key) for key in ['id', 'spanish', 'russian', 'category']) for word in data)
    assert all(any('а' <= char <= 'я' or char == 'ё' for char in word['russian'].lower()) for word in data)
    assert all(word.get('source', '').startswith('https://ru.wiktionary.org/wiki/') for word in data[40:])
    assert len(json.dumps(data, ensure_ascii=False).encode()) < 2_500_000


def test_starter_ids_and_progress_remain_compatible():
    data = create_app().test_client().get('/api/words').json
    assert data[:40] == STARTER_WORDS


def test_topics_and_expected_vocabulary():
    data = create_app().test_client().get('/api/words').json
    lookup = {word['spanish']: word for word in data}
    for spanish, russian, category in [
        ('perro', 'собака', 'Животные'), ('cocina', 'кухня', 'Дом и быт'),
        ('coche', 'автомобиль', 'Транспорт и путешествия'),
        ('hermano', 'брат', 'Семья и люди'), ('saber', 'знать', 'Учёба и языки'),
        ('si', 'если', 'Местоимения и служебные слова')
    ]:
        assert russian in lookup[spanish]['russian']
        assert lookup[spanish]['category'] == category
    manifest = json.loads((Path(__file__).resolve().parents[1] / 'data/manifest.json').read_text())
    assert manifest['count'] == len(data)
    assert sum(manifest['topics'].values()) == len(data)
