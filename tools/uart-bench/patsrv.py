#!/usr/bin/env python3
# Local pattern server: the measurement scripts choose what the monitor shows.
# Run once (keeps running):  py patsrv.py      then open http://127.0.0.1:8765/ on the monitor, press F11.
#   GET /           -> screen.html (fullscreen pattern page; polls /state)
#   GET /state      -> {"id":n,"o":"v|h|flat","a":A,"b":B}
#   GET /set?o=v&a=120&b=136  -> sets the pattern, returns new id
#   GET /ack?id=n   -> page reports it has drawn pattern n
#   GET /acked      -> {"id": last drawn id}
# Bound to 127.0.0.1 only.
import json, os, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
state = {"id": 1, "o": "v", "a": 120, "b": 136, "reload": 0}
acked = {"id": 0}
lock = threading.Lock()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/screen.html"):
            self.send(open(os.path.join(HERE, "screen.html"), "rb").read(), "text/html; charset=utf-8")
        elif u.path == "/state":
            with lock: self.send(json.dumps(state))
        elif u.path == "/set":
            with lock:
                state.update(id=state["id"] + 1, o=q.get("o", "v"), a=int(q.get("a", 0)), b=int(q.get("b", 255)))
                self.send(json.dumps({"id": state["id"]}))
        elif u.path == "/reload":
            with lock:
                state["reload"] = state.get("reload", 0) + 1
                self.send(json.dumps({"reload": state["reload"]}))
        elif u.path == "/ack":
            with lock: acked["id"] = max(acked["id"], int(q.get("id", 0)))
            self.send("{}")
        elif u.path == "/acked":
            with lock: self.send(json.dumps(acked))
        else:
            self.send_response(404); self.end_headers()

print("pattern server on http://127.0.0.1:8765/", flush=True)
ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
