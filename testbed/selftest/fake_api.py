"""Stands in for the model provider in the self-test. It answers every request with fixed token usage."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STREAMED = [
    {"type": "message_start", "message": {"id": "msg_1", "model": "claude-fable-5-2", "usage": {
        "input_tokens": 100, "output_tokens": 1, "cache_read_input_tokens": 30000, "cache_creation_input_tokens": 2000,
        "cache_creation": {"ephemeral_5m_input_tokens": 1500, "ephemeral_1h_input_tokens": 500}}}},
    {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Done."}},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 400}},
    {"type": "message_stop"},
]
WHOLE = {"id": "msg_2", "type": "message", "model": "claude-fable-5-2", "content": [{"type": "text", "text": "Done."}],
         "usage": {"input_tokens": 50, "output_tokens": 20, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if asked.get("stream"):
            body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in STREAMED).encode()
            kind = "text/event-stream"
        else:
            body, kind = json.dumps(WHOLE).encode(), "application/json"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Fake).serve_forever()
