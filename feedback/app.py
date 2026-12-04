"""Anonymous, per-zone classroom feedback. This service has no ThingsBoard credentials."""
import hashlib
import io
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import qrcode
from flask import Flask, Response, jsonify, render_template, request, send_file
from qrcode.image.svg import SvgPathImage

ROOT = Path(__file__).resolve().parents[1]
ISSUES = ('glare', 'dark', 'heat')
WINDOW_SECONDS = 15 * 60


def create_app(database, public_url='', dashboard_url=''):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = 1024
    database = Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS feedback (
                visitor TEXT NOT NULL, zone INTEGER NOT NULL, issue TEXT NOT NULL, at INTEGER NOT NULL,
                PRIMARY KEY (visitor, zone, issue)
            );
            CREATE INDEX IF NOT EXISTS feedback_by_time ON feedback(at);
        """)
    layout = json.loads((ROOT / 'thingsboard/widgets/lighting-layout.json').read_text(encoding='utf-8'))
    dashboard = urlsplit(dashboard_url)
    origin = f'{dashboard.scheme}://{dashboard.netloc}' if dashboard.netloc else ''

    @app.get('/')
    def room():
        return render_template('room.html', lanes=layout['lanes'])

    @app.get('/scene.png')
    def scene():
        return send_file(ROOT / 'assets/classroom-overview-v2.png', max_age=3600)

    @app.get('/qr.svg')
    def qr():
        target = (public_url or request.url_root).rstrip('/') + '/'
        image = qrcode.make(target, image_factory=SvgPathImage, box_size=6)
        stream = io.BytesIO()
        image.save(stream)
        response = Response(stream.getvalue(), mimetype='image/svg+xml')
        response.headers['Cache-Control'] = 'public, max-age=300'
        return response

    @app.post('/api/feedback')
    def submit():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error='Dữ liệu phản hồi không hợp lệ.'), 400
        zone, issue = data.get('zone'), data.get('issue')
        if type(zone) is not int or zone not in range(1, 5) or issue not in ISSUES:
            return jsonify(error='Chọn một vùng và một loại phản hồi.'), 400

        session = request.cookies.get('a302_feedback')
        if not session or len(session) != 32:
            session = secrets.token_hex(16)
        visitor = hashlib.sha256(session.encode()).hexdigest()
        now = int(time.time())
        with closing(sqlite3.connect(database)) as connection, connection:
            saved = connection.execute("""
                INSERT INTO feedback(visitor, zone, issue, at) VALUES (?, ?, ?, ?)
                ON CONFLICT(visitor, zone, issue) DO UPDATE SET at=excluded.at
                WHERE feedback.at <= excluded.at - ?
            """, (visitor, zone, issue, now, WINDOW_SECONDS))
            duplicate = saved.rowcount == 0
        response = jsonify(duplicate=duplicate)
        response.set_cookie('a302_feedback', session, max_age=WINDOW_SECONDS, httponly=True,
                            samesite='Strict', secure=request.is_secure or public_url.startswith('https:'))
        return response

    @app.get('/api/summary')
    def summary():
        zones = {zone: dict.fromkeys(ISSUES, 0) for zone in range(1, 5)}
        with closing(sqlite3.connect(database)) as connection:
            for zone, issue, count in connection.execute("""
                SELECT zone, issue, COUNT(*) FROM feedback WHERE at > ? GROUP BY zone, issue
            """, (int(time.time()) - WINDOW_SECONDS,)):
                zones[zone][issue] = count
        response = jsonify(zones=zones)
        response.headers['Cache-Control'] = 'no-store'
        if origin and request.headers.get('Origin') == origin:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Vary'] = 'Origin'
        return response

    return app


if __name__ == '__main__':
    from waitress import serve

    application = create_app(os.getenv('FEEDBACK_DB', ROOT / 'deployment/runtime/feedback/a302.sqlite3'),
                             os.getenv('FEEDBACK_PUBLIC_URL', ''), os.getenv('TB_PUBLIC_BASE_URL', ''))
    serve(application, host=os.getenv('FEEDBACK_HOST', '127.0.0.1'),
          port=int(os.getenv('FEEDBACK_PORT', '8081')), max_request_body_size=1024)
