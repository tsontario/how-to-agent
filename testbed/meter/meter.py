"""The meter: every request a Design makes to a model passes through here and is recorded.

It forwards each request to the model provider unchanged, sends the answer back as it
arrives, and appends one line per request to /meter/meter.jsonl with the token usage
the provider reported. It never changes, delays or refuses a request.
"""

import http.client
import json
import os
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

UPSTREAM = urlsplit(os.environ.get("UPSTREAM", "https://api.anthropic.com"))
LOG = os.environ.get("METER_LOG", "/meter/meter.jsonl")
HOP_BY_HOP = {"host", "connection", "keep-alive", "transfer-encoding", "accept-encoding", "content-length",
              "proxy-authorization", "proxy-connection", "te", "trailer", "upgrade"}
LOCK = threading.Lock()


class Usage:
    """Picks the model and token usage out of an answer, whether streamed or whole."""

    def __init__(self, content_type):
        self.streamed = "text/event-stream" in content_type
        self.whole = "application/json" in content_type
        self.buffer = b""
        self.model = None
        self.usage = {}

    def feed(self, chunk):
        self.buffer += chunk
        if self.streamed:
            *lines, self.buffer = self.buffer.split(b"\n")
            for line in lines:
                if line.startswith(b"data:"):
                    self.read(line[5:])

    def finish(self):
        if self.whole:
            self.read(self.buffer)

    def read(self, raw):
        try:
            event = json.loads(raw)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        message = event.get("message") or {} if event.get("type") == "message_start" else event
        self.model = message.get("model") or self.model
        if isinstance(message.get("usage"), dict):
            self.usage.update(message["usage"])


class Meter(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def body(self):
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            parts = []
            while size := int(self.rfile.readline().split(b";")[0].strip() or b"0", 16):
                parts.append(self.rfile.read(size))
                self.rfile.readline()
            while self.rfile.readline().strip():
                pass
            return b"".join(parts)
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else None

    def relay(self):
        started = time.time()
        body = self.body()
        headers = {name: value for name, value in self.headers.items() if name.lower() not in HOP_BY_HOP}
        connect = http.client.HTTPSConnection if UPSTREAM.scheme == "https" else http.client.HTTPConnection
        upstream = connect(UPSTREAM.netloc, timeout=3600)
        record = {"time": datetime.fromtimestamp(started, timezone.utc).isoformat(timespec="seconds"),
                  "method": self.command, "path": self.path}
        answering = False
        try:
            upstream.request(self.command, self.path, body=body, headers=headers)
            answer = upstream.getresponse()
            usage = Usage(answer.getheader("Content-Type", ""))
            self.send_response(answer.status, answer.reason)
            for name, value in answer.getheaders():
                if name.lower() not in HOP_BY_HOP:
                    self.send_header(name, value)
            empty = self.command == "HEAD" or answer.status in (204, 304)
            self.send_header("Content-Length" if empty else "Transfer-Encoding", "0" if empty else "chunked")
            self.end_headers()
            answering = True
            while not empty and (chunk := answer.read1(65536)):
                usage.feed(chunk)
                self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.flush()
            if not empty:
                self.wfile.write(b"0\r\n\r\n")
            usage.finish()
            record.update(status=answer.status, model=usage.model, usage=usage.usage)
        except OSError as problem:
            record.update(status=502, problem=str(problem))
            self.close_connection = True
            if not answering:
                try:
                    self.send_error(502, "The meter could not reach the model provider")
                except OSError:
                    pass
        finally:
            upstream.close()
            record["seconds"] = round(time.time() - started, 3)
            with LOCK, open(LOG, "a") as log:
                log.write(json.dumps(record) + "\n")

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = relay


if __name__ == "__main__":
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    open(LOG, "a").close()
    ThreadingHTTPServer(("0.0.0.0", 8080), Meter).serve_forever()
