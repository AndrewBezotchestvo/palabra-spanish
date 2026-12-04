import re
import sqlite3
import time
import pytest
from app import create_app
from accounts import COOKIE

HTTPS = 'https://localhost'
PASSWORD = 'correct horse battery staple'


@pytest.fixture
def app(tmp_path):
    return create_app({'TESTING': True, 'DATA_DIR': str(tmp_path), 'DEV_HTTP': False})


def token(client, path='/login'):
    page = client.get(path, base_url=HTTPS)
    return re.search(r'name="csrf" value="([^"]+)"', page.text)[1]


def signup(client, name='alice'):
    return client.post('/register', base_url=HTTPS, data={'csrf':token(client,'/register'), 'username':name, 'password':PASSWORD, 'password_confirm':PASSWORD})


def identity(client):
    return client.get('/api/account', base_url=HTTPS).json


def test_registration_password_hash_cookie_and_duplicate(app):
    client = app.test_client()
    response = signup(client)
    assert response.status_code == 302
    cookie = response.headers.getlist('Set-Cookie')[0]
    assert 'HttpOnly' in cookie and 'Secure' in cookie and 'SameSite=Lax' in cookie
    assert 'Max-Age=34560000' in cookie
    with sqlite3.connect(app.config['DATA_DIR']+'/accounts.sqlite3') as db:
        password_hash = db.execute('select password_hash from users').fetchone()[0]
        token_hash = db.execute('select token_hash from sessions').fetchone()[0]
    assert password_hash.startswith('scrypt:') and password_hash != PASSWORD
    assert len(token_hash) == 64 and token_hash != client.get_cookie(COOKIE).value
    other = app.test_client()
    assert signup(other, 'ALICE').status_code == 409
    assert identity(client)['user']['username'] == 'alice'


def test_login_csrf_logout_and_revocation(app):
    client = app.test_client()
    assert client.post('/register', base_url=HTTPS).status_code == 400
    signup(client)
    stale = client.get_cookie(COOKIE).value
    csrf = identity(client)['csrf']
    assert client.post('/logout',base_url=HTTPS,data={'csrf':csrf}).status_code == 302
    assert identity(client)['user'] is None
    client.set_cookie(COOKIE, stale)
    assert identity(client)['user'] is None
    response = client.post('/login',base_url=HTTPS,data={'csrf':token(client),'username':'alice','password':'wrong-password-long'})
    assert response.status_code == 401
    response = client.post('/login',base_url=HTTPS,data={'csrf':token(client),'username':'alice','password':PASSWORD})
    assert response.status_code == 302
    assert client.get_cookie(COOKIE).value != stale


def test_session_survives_app_restart_without_server_expiry(app):
    first = app.test_client(); signup(first)
    auth_cookie = first.get_cookie(COOKIE).value
    restarted = create_app({'TESTING':True,'DATA_DIR':app.config['DATA_DIR'],'DEV_HTTP':False}).test_client()
    restarted.set_cookie(COOKIE,auth_cookie)
    assert identity(restarted)['user']['username'] == 'alice'
    with sqlite3.connect(app.config['DATA_DIR']+'/accounts.sqlite3') as db:
        assert db.execute('select expires from sessions').fetchone()[0] is None
    assert identity(restarted)['user']['username'] == 'alice'
    response = restarted.get('/api/account',base_url=HTTPS)
    assert any('Max-Age=34560000' in value for value in response.headers.getlist('Set-Cookie'))


def test_user_progress_isolation_import_and_version_conflict(app):
    alice, bob = app.test_client(), app.test_client()
    signup(alice); signup(bob,'bob')
    progress={'known':['0-0'],'correct':2,'total':3}
    csrf=identity(alice)['csrf']
    assert alice.put('/api/progress',base_url=HTTPS,json={'progress':progress,'version':0}).status_code == 400
    headers={'X-CSRF-Token':csrf}
    assert alice.post('/api/progress/import',base_url=HTTPS,headers=headers,json=progress).json['imported']
    assert not alice.post('/api/progress/import',base_url=HTTPS,headers=headers,json={'known':[],'correct':0,'total':0}).json['imported']
    assert alice.get('/api/progress',base_url=HTTPS).json['progress']==progress
    assert bob.get('/api/progress',base_url=HTTPS).json['progress']['known']==[]
    assert alice.put('/api/progress',base_url=HTTPS,headers=headers,json={'progress':progress,'version':0}).status_code==409
    assert alice.put('/api/progress',base_url=HTTPS,headers=headers,json={'progress':progress,'version':1}).status_code==200
    assert alice.put('/api/progress',base_url=HTTPS,headers=headers,json={'progress':{'known':['invalid'],'correct':0,'total':0},'version':2}).status_code==400


def test_http_never_accepts_passwords_or_sends_login_form(app):
    client=app.test_client()
    page=client.get('/register',base_url='http://localhost')
    assert page.status_code==503
    assert 'name="password"' not in page.text
    assert client.post('/login',base_url='http://localhost',data={'username':'alice','password':PASSWORD}).status_code==503
    assert client.get('/').status_code==200


def test_rate_limit_is_shared_between_workers(app):
    client=app.test_client(); signup(client)
    other=app.test_client()
    for _ in range(10):
        response=other.post('/login',base_url=HTTPS,data={'csrf':token(other),'username':'alice','password':'wrong-password-long'})
    assert response.status_code==429


def test_persistent_storage_outside_release(tmp_path, monkeypatch):
    import accounts
    root=tmp_path/'server'
    release=root/'.deploy'/'releases'/('a'*40)
    release.mkdir(parents=True)
    monkeypatch.delenv('PALABRA_DATA_DIR', raising=False)
    monkeypatch.setattr(accounts,'__file__',str(release/'accounts.py'))
    assert accounts.storage_path()==root/'private-data'


def test_spoofed_https_header_does_not_enable_public_http(app):
    client=app.test_client()
    response=client.get('/register',base_url='http://example.test',headers={'X-Forwarded-Proto':'https'})
    assert response.status_code==503


def test_old_expiring_schema_migrates_without_losing_session(tmp_path):
    import hashlib
    from werkzeug.security import generate_password_hash
    with sqlite3.connect(tmp_path/'accounts.sqlite3') as db:
        db.executescript('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, created INTEGER NOT NULL); CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL);')
        db.execute('INSERT INTO users VALUES (1,?,?,0)',('olduser',generate_password_hash(PASSWORD)))
        db.execute('INSERT INTO sessions VALUES (?,1,?)',(hashlib.sha256(b'old-session-token').hexdigest(),int(time.time())+600))
    app=create_app({'TESTING':True,'DATA_DIR':str(tmp_path),'DEV_HTTP':False})
    client=app.test_client();client.set_cookie(COOKIE,'old-session-token')
    assert identity(client)['user']['username']=='olduser'
    with sqlite3.connect(tmp_path/'accounts.sqlite3') as db:
        assert db.execute('SELECT expires FROM sessions').fetchone()[0] is None
