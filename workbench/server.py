"""Loopback transport. The SBCL process owns all project operations."""
import argparse
import json
import hashlib
from pathlib import Path
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASSETS = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/style.css': ('style.css', 'text/css'),
          '/expression.json': ('../examples/seam/edge-sensitivity.json', 'application/json')}
active = threading.Semaphore(4)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data, mime='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        return self.headers.get('Host') == self.server.host

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        if self.path == '/events':
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            last = None
            try:
                while True:
                    stamp = (self.server.project / 'refs/main.json').stat().st_mtime_ns
                    if stamp != last:
                        digest = hashlib.sha256((self.server.project / 'refs/main.json').read_bytes()).hexdigest()
                        message = 'data: ' + digest
                    else:
                        message = ': heartbeat'
                    self.wfile.write((message + chr(10)*2).encode())
                    self.wfile.flush()
                    last = stamp
                    time.sleep(1)
            except OSError:
                return
        if self.path not in ASSETS:
            return self.send_error(404)
        file, mime = ASSETS[self.path]
        self.reply(200, (HERE / file).read_bytes(), mime)

    def do_POST(self):
        if (self.path != '/api' or not self.allowed() or
                self.headers.get('Origin') != 'http://' + self.server.host or
                self.headers.get_content_type() != 'application/json'):
            return self.send_error(403)
        try:
            length = int(self.headers['Content-Length'])
            if not 0 < length <= 1048576:
                return self.send_error(413)
            raw = self.rfile.read(length)
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise ValueError
            # Do not reserialize. Preserve duplicate keys for the strict reader.
            if b'\n' in raw or b'\r' in raw:
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            return self.reply(400, b'{"error":"INVALID_SPEC"}')
        command = [ROOT / 'bin/weaver', 'workbench', self.server.project]
        if obj.get('action') == 'run':
            command.append('--with-run')
        elif obj.get('action') == 'investigate':
            command.append('--with-witness')
        try:
            with active:
                p = subprocess.run(command, input=raw, capture_output=True, timeout=30)
            if not p.stdout:
                return self.reply(500, b'{"error":"HOST_FAILED"}')
            self.reply(200 if p.returncode == 0 else 409, p.stdout)
        except subprocess.TimeoutExpired:
            self.reply(504, b'{"error":"BUDGET_EXCEEDED"}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('project', type=Path)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if not (args.project / 'refs/main.json').is_file():
        parser.error('Initialize the project with bin/weaver init first')
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.project = args.project.resolve()
    server.host = f'127.0.0.1:{server.server_port}'
    print(json.dumps({'url': 'http://' + server.host}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
