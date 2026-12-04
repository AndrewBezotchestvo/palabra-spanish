"""SQLite accounts and revocable sessions without server-side expiry, outside deployment releases."""
import hashlib
import os
from pathlib import Path
import secrets
import sqlite3
import time
from flask import abort, current_app, g, request, session
from werkzeug.security import generate_password_hash, check_password_hash

COOKIE = 'palabra_auth'
COOKIE_LIFETIME = 400 * 24 * 60 * 60


def storage_path():
    if os.environ.get('PALABRA_DATA_DIR'):
        return Path(os.environ['PALABRA_DATA_DIR']).resolve()
    root = Path(__file__).resolve().parent
    for parent in root.parents:
        if parent.name == '.deploy':
            return parent.parent / 'private-data'
    return root / 'instance'


def init(app):
    directory = Path(app.config['DATA_DIR'])
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Concurrent workers read exactly one key, without exposing it in logs or Git.
    import fcntl
    with (directory / 'init.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        key = directory / 'secret.key'
        if not key.exists():
            fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as stream:
                stream.write(secrets.token_hex(32))
        app.secret_key = key.read_text().strip()
        connection = sqlite3.connect(directory / 'accounts.sqlite3', timeout=30)
        connection.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL, created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                expires INTEGER);
            CREATE TABLE IF NOT EXISTS progress (
                user_id INTEGER PRIMARY KEY REFERENCES users(id),
                payload TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS attempts (
                key TEXT NOT NULL, created INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS attempt_key ON attempts(key, created);
        ''')
        if any(column[1] == 'expires' and column[3] for column in connection.execute('PRAGMA table_info(sessions)')):
            with connection:
                connection.execute('ALTER TABLE sessions RENAME TO sessions_legacy')
                connection.execute('CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER)')
                connection.execute('INSERT INTO sessions SELECT token_hash,user_id,NULL FROM sessions_legacy')
                connection.execute('DROP TABLE sessions_legacy')
        connection.close()
        os.chmod(directory / 'accounts.sqlite3', 0o600)
    app.teardown_appcontext(lambda error: g.pop('database', None).close() if 'database' in g else None)


def db():
    if 'database' not in g:
        g.database = sqlite3.connect(Path(current_app.config['DATA_DIR']) / 'accounts.sqlite3', timeout=30)
        g.database.row_factory = sqlite3.Row
        g.database.execute('PRAGMA foreign_keys=ON')
    return g.database


def transport_ok():
    return request.is_secure or (current_app.config['DEV_HTTP'] and request.remote_addr in {'127.0.0.1', '::1'} and request.host.split(':')[0] in {'localhost', '127.0.0.1', '[::1]'})


def csrf():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(32)
    return session['csrf']


def check_csrf():
    supplied = request.headers.get('X-CSRF-Token') or request.form.get('csrf', '')
    if not session.get('csrf') or not secrets.compare_digest(session['csrf'], supplied):
        abort(400, description='Сессия формы устарела. Обновите страницу и попробуйте снова.')


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def user():
    if not transport_ok():
        return None
    if 'account' not in g:
        token = request.cookies.get(COOKIE, '')
        g.account = db().execute('SELECT users.id, users.username FROM sessions JOIN users ON users.id=sessions.user_id WHERE token_hash=? AND (expires IS NULL OR expires>?)', (digest(token), int(time.time()))).fetchone() if token else None
    return g.account


def set_login(response, user_id):
    old = request.cookies.get(COOKIE)
    if old:
        db().execute('DELETE FROM sessions WHERE token_hash=?', (digest(old),))
    token = secrets.token_urlsafe(48)
    now = int(time.time())
    db().execute('DELETE FROM sessions WHERE expires<=?', (now,))
    db().execute('INSERT INTO sessions VALUES (?,?,?)', (digest(token), user_id, None))
    db().commit()
    session.clear()
    session['csrf'] = secrets.token_urlsafe(32)
    response.set_cookie(COOKIE, token, max_age=COOKIE_LIFETIME, secure=not current_app.config['DEV_HTTP'], httponly=True, samesite='Lax', path='/')
    return response


def logout(response):
    token = request.cookies.get(COOKIE)
    if token:
        db().execute('DELETE FROM sessions WHERE token_hash=?', (digest(token),))
        db().commit()
    session.clear()
    response.delete_cookie(COOKIE, path='/', secure=not current_app.config['DEV_HTTP'], httponly=True, samesite='Lax')
    return response


def throttle(username):
    now = int(time.time())
    address = request.remote_addr or 'unknown'
    keys = ['ip:' + address, 'name:' + username]
    db().execute('DELETE FROM attempts WHERE created<?', (now - 900,))
    blocked = any(db().execute('SELECT count(*) FROM attempts WHERE key=? AND created>?', (key, now-900)).fetchone()[0] >= limit for key, limit in zip(keys, [30, 10]))
    if not blocked:
        db().executemany('INSERT INTO attempts VALUES (?,?)', [(key, now) for key in keys])
    db().commit()
    return blocked


# Equalize most of the verification cost for nonexistent users.
DUMMY_HASH = generate_password_hash('nonexistent-account-password')


def refresh_cookie(response):
    """Browsers cap persistent cookies; renew without expiring the server record."""
    if request.endpoint != 'accounts.logout' and user():
        response.headers['Cache-Control'] = 'private, no-store'
        token = request.cookies.get(COOKIE)
        if token:
            response.set_cookie(COOKIE, token, max_age=COOKIE_LIFETIME, secure=not current_app.config['DEV_HTTP'], httponly=True, samesite='Lax', path='/')
    return response
