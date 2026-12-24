#!/usr/bin/env python3
"""Build test only: stands in for ssh, answering like a Force that has the controller installed."""
import hashlib
import http.server
import json
import os
import socketserver
import sys

args = sys.argv[1:]
if "-N" in args:
    port = int(args[args.index("-L") + 1].split(":")[1])
    names = [ln.split("=")[0].strip() for ln in open(os.environ["FAKE_PROFILE"]) if "=" in ln and ln[0] != "#"]

    class Force(http.server.BaseHTTPRequestHandler):
        def reply(self, obj):
            data = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply({"/info": {"version": "test"}, "/buttons": names,
                        "/knobs": ["QLINK%d" % i for i in range(1, 9)]}.get(self.path, "ok"))

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            text = "Sent straight into MPC's input (test)"
            self.reply({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": text}]}})

        def log_message(self, *a):
            pass

    class Server(http.server.ThreadingHTTPServer):
        def server_bind(self):                            # without looking its own name up, which can take long
            socketserver.TCPServer.server_bind(self)
            self.server_name, self.server_port = "localhost", port
    Server(("127.0.0.1", port), Force).serve_forever()
cmd = args[-1]
if "fvc-ok" in cmd:
    print("fvc-ok\n5.15 armv7l\nNAME=\"MPC OS\"\nVERSION=\"test\"")
elif "md5sum" in cmd:
    print(hashlib.md5(open(os.environ["FAKE_ADDIN"], "rb").read()).hexdigest(), "-")
