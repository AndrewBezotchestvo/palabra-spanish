from app import create_app

def test_routes():
    c=create_app().test_client()
    assert c.get('/').status_code==200
    assert c.get('/health').json=={'status':'ok'}
    assert c.get('/health').headers['Cache-Control']=='no-store'
    for p in ['/static/app.js','/static/style.css']:
        assert c.get(p).status_code==200
    assert "frame-ancestors 'none'" in c.get('/').headers['Content-Security-Policy']

def test_words():
    data=create_app().test_client().get('/api/words').json
    assert len(data)==40
    assert len({w['id'] for w in data})==40
    assert all(all(w.get(k) for k in ['id','spanish','russian','example','category']) for w in data)
