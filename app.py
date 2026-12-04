"""Palabra: небольшой Flask-сервер. Прогресс хранится в браузере пользователя."""
import os
from flask import Flask, render_template, jsonify, request
from words import WORDS


def create_app():
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 16384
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
        if request.path == '/health':
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        return response

    return app


app = create_app()
if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000)
