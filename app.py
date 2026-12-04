"""Palabra: небольшой Flask-сервер. Прогресс хранится в браузере пользователя."""
import os
import accounts
from auth_routes import bp as accounts_blueprint
from flask import Flask, render_template, jsonify, request
from words import WORDS


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=262144, DATA_DIR=str(accounts.storage_path()), DEV_HTTP=os.environ.get('PALABRA_DEV_HTTP') == '1', SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')
    if config:
        app.config.update(config)
    app.config['SESSION_COOKIE_SECURE'] = not app.config['DEV_HTTP']
    accounts.init(app)
    app.register_blueprint(accounts_blueprint)
    @app.context_processor
    def account_context():
        current = accounts.user()
        return dict(account=current, account_csrf=accounts.csrf() if current else '', auth_available=accounts.transport_ok())
    app.json.ensure_ascii = False

    @app.get('/')
    def index():
        return render_template('index.html', word_count=len(WORDS), topic_count=len({w['category'] for w in WORDS}))

    @app.get('/sources')
    def sources():
        return render_template('sources.html', word_count=len(WORDS), topic_count=len({w['category'] for w in WORDS}))

    @app.get('/api/words')
    def words():
        return jsonify(WORDS)

    @app.get('/health')
    def health():
        result = {'status': 'ok'}
        if os.environ.get('PALABRA_RELEASE'):
            result['release'] = os.environ['PALABRA_RELEASE']
        return result

    @app.after_request
    def headers(response):
        if request.path == '/health' or request.path.startswith(('/api/account', '/api/progress', '/login', '/register', '/logout')) or request.path == '/':
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        return accounts.refresh_cookie(response)

    return app


app = create_app()
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000)
