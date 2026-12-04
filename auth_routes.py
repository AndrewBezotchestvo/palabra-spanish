import json
import re
import sqlite3
import time
from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash, check_password_hash
import accounts as auth
from words import WORDS

bp = Blueprint('accounts', __name__)
WORD_IDS = {word['id'] for word in WORDS}


@bp.before_request
def protection():
    if not auth.transport_ok():
        if request.path.startswith('/api/'):
            return jsonify(error='Для входа и синхронизации нужен HTTPS.', https_required=True), 503
        return render_template('auth.html', secure_required=True, registration=request.path == '/register'), 503
    if request.method != 'GET':
        auth.check_csrf()


@bp.route('/register', methods=['GET', 'POST'])
@bp.route('/login', methods=['GET', 'POST'])
def login():
    registration = request.path == '/register'
    error, status = None, 200
    if request.method == 'POST':
        username = request.form.get('username', '').strip().lower()
        password = request.form.get('password', '')
        if auth.throttle(username[:32]):
            error, status = 'Слишком много попыток. Попробуйте через 15 минут.', 429
        elif not re.fullmatch(r'[a-z0-9_]{3,32}', username):
            error, status = 'Логин: от 3 до 32 латинских букв, цифр или знаков _.', 400
        elif not 12 <= len(password) <= 128:
            error, status = 'Пароль должен содержать от 12 до 128 символов.', 400
        elif registration:
            if password != request.form.get('password_confirm'):
                error, status = 'Пароли не совпадают.', 400
            else:
                try:
                    cursor = auth.db().execute('INSERT INTO users (username,password_hash,created) VALUES (?,?,?)', (username, generate_password_hash(password), int(time.time())))
                    auth.db().commit()
                    return auth.set_login(redirect(url_for('index')), cursor.lastrowid)
                except sqlite3.IntegrityError:
                    auth.db().rollback()
                    error, status = 'Этот логин уже занят.', 409
        else:
            account = auth.db().execute('SELECT id,password_hash FROM users WHERE username=?', (username,)).fetchone()
            valid = check_password_hash(account['password_hash'] if account else auth.DUMMY_HASH, password)
            if valid and account:
                return auth.set_login(redirect(url_for('index')), account['id'])
            error, status = 'Неверный логин или пароль.', 401
    return render_template('auth.html', registration=registration, error=error, secure_required=False, csrf=auth.csrf()), status


@bp.post('/logout')
def logout():
    return auth.logout(redirect(url_for('index')))


@bp.get('/api/account')
def account():
    current = auth.user()
    return jsonify(user=dict(current) if current else None, csrf=auth.csrf())


def require_user():
    current = auth.user()
    if not current:
        abort(401)
    return current['id']


def validate_progress(value):
    if not isinstance(value, dict) or not isinstance(value.get('known'), list) or len(value['known']) > len(WORD_IDS):
        abort(400)
    if any(not isinstance(word_id, str) or word_id not in WORD_IDS for word_id in value['known']):
        abort(400)
    correct, total = value.get('correct'), value.get('total')
    if type(correct) is not int or type(total) is not int or not 0 <= correct <= total <= 10_000_000:
        abort(400)
    return dict(known=sorted(set(value['known'])), correct=correct, total=total)


@bp.route('/api/progress', methods=['GET', 'PUT'])
def progress():
    user_id = require_user()
    if request.method == 'GET':
        row = auth.db().execute('SELECT payload,version FROM progress WHERE user_id=?', (user_id,)).fetchone()
        return jsonify(progress=json.loads(row['payload']) if row else {'known':[], 'correct':0, 'total':0}, version=row['version'] if row else 0)
    value = request.get_json(silent=True)
    if not isinstance(value, dict) or type(value.get('version')) is not int:
        abort(400)
    payload = validate_progress(value.get('progress'))
    with auth.db():
        auth.db().execute('INSERT OR IGNORE INTO progress VALUES (?,?,0)', (user_id, json.dumps({'known':[], 'correct':0, 'total':0})))
        changed = auth.db().execute('UPDATE progress SET payload=?,version=version+1 WHERE user_id=? AND version=?', (json.dumps(payload, ensure_ascii=False), user_id, value['version'])).rowcount
    if not changed:
        return jsonify(error='Прогресс изменён в другой вкладке. Обновите страницу.'), 409
    return jsonify(version=value['version']+1)


@bp.post('/api/progress/import')
def import_progress():
    user_id = require_user()
    payload = validate_progress(request.get_json(silent=True))
    # A browser's legacy progress can only initialize an empty server account.
    with auth.db():
        inserted = auth.db().execute('INSERT OR IGNORE INTO progress VALUES (?,?,1)', (user_id, json.dumps(payload, ensure_ascii=False))).rowcount
    return jsonify(imported=bool(inserted))
