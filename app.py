"""
SB Marketing — Email Tracking Server
Logs email opens (pixel) and link clicks (redirect).
Deployed on Render.com.
"""

import os
import base64
import sqlite3
from datetime import datetime
from flask import Flask, request, Response, jsonify, redirect

app = Flask(__name__)

DB_PATH = os.environ.get('DB_PATH', '/tmp/tracking.db')

# 1x1 transparent GIF
PIXEL = base64.b64decode(
    'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS opens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token TEXT NOT NULL,
            event TEXT DEFAULT 'open',
            occurred_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_agent TEXT,
            ip TEXT
        )
    ''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_token ON opens(token)')
    conn.commit()
    conn.close()


def log_event(token, event, user_agent='', ip=''):
    try:
        conn = get_db()
        c = conn.cursor()
        c.execute(
            'INSERT INTO opens (token, event, user_agent, ip) VALUES (?, ?, ?, ?)',
            (token, event, user_agent[:200], ip)
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


# Initialise DB at import time so gunicorn (which never runs __main__) creates tables
init_db()


@app.route('/pixel/<token>')
def pixel(token):
    """Tracking pixel — called when email is opened."""
    log_event(token, 'open', request.headers.get('User-Agent', ''), request.remote_addr)
    return Response(PIXEL, mimetype='image/gif', headers={
        'Cache-Control': 'no-cache, no-store, must-revalidate',
        'Pragma': 'no-cache',
        'Expires': '0',
    })


@app.route('/click/<token>')
def click(token):
    """Click tracking — redirects to SB Marketing website."""
    dest = request.args.get('url', 'https://sb-grow-now.base44.app')
    log_event(token, 'click', request.headers.get('User-Agent', ''), request.remote_addr)
    return redirect(dest, code=302)


@app.route('/opens')
def get_opens():
    """Return all open/click events since a given timestamp."""
    since = request.args.get('since', '1970-01-01 00:00:00')
    conn = get_db()
    c = conn.cursor()
    c.execute('''
        SELECT token, event,
               COUNT(*) as count,
               MIN(occurred_at) as first_at,
               MAX(occurred_at) as last_at
        FROM opens
        WHERE occurred_at > ?
        GROUP BY token, event
        ORDER BY first_at DESC
    ''', (since,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return jsonify(rows)


@app.route('/unsubscribe/<token>')
def unsubscribe(token):
    """Unsubscribe link — logs event and shows confirmation page."""
    log_event(token, 'unsubscribe', request.headers.get('User-Agent', ''), request.remote_addr)
    html = """<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Unsubscribed — SB Marketing</title>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           background: #F4F5F7; min-height: 100vh; display: flex; align-items: center; justify-content: center; }
    .card { background: #fff; border-radius: 16px; padding: 48px 40px; max-width: 420px;
            text-align: center; box-shadow: 0 4px 24px rgba(0,0,0,0.08); }
    .icon { font-size: 2.5rem; margin-bottom: 16px; }
    h1 { font-size: 1.4rem; font-weight: 700; color: #0D1B3E; margin-bottom: 10px; }
    p { font-size: 0.95rem; color: #666; line-height: 1.6; }
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">✅</div>
    <h1>You've been unsubscribed.</h1>
    <p>You won't receive any more emails from SB Marketing.<br><br>
       If this was a mistake, reply to any previous email and we'll sort it out.</p>
  </div>
</body>
</html>"""
    return Response(html, mimetype='text/html')


@app.route('/ping')
def ping():
    """Health check — also keeps the server warm."""
    return jsonify({'status': 'ok', 'time': datetime.utcnow().isoformat()})


if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
