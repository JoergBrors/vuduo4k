"""Contract with OpenWebif, derived from its source (oe-alliance/OpenWebif, read 2026-12-04):
statusinfo reports isRecording as the strings "true"/"false"; servicelistreload?mode=2
reloads user bouquets and answers with an e2simplexmlresult. Responses here are synthetic.
"""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from sbm.receiver import Receiver

XML = ('<?xml version="1.0" encoding="UTF-8"?>\n<e2simplexmlresult>\n\t<e2state>{}</e2state>\n'
       "\t<e2statetext>bouquets</e2statetext>\n</e2simplexmlresult>\n")


class OpenWebifContract(unittest.TestCase):
    def serve(self, answers):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append(self.path)
                status, body = answers.get(self.path, (404, ""))
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body.encode())

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return Receiver(f"http://127.0.0.1:{server.server_address[1]}"), seen

    def test_recording_and_reload(self):
        receiver, seen = self.serve({"/api/statusinfo": (200, json.dumps({"isRecording": "false"})),
                                     "/web/servicelistreload?mode=2": (200, XML.format("True"))})
        self.assertIs(receiver.recording(), False)
        self.assertTrue(receiver.reload_bouquets())
        self.assertEqual(seen, ["/api/statusinfo", "/web/servicelistreload?mode=2"])

    def test_faults_are_unknown_or_failure(self):
        for status, body in ((401, ""), (500, "x"), (200, "<html>"), (200, "{}"), (200, '{"isRecording": "maybe"}')):
            receiver, _ = self.serve({"/api/statusinfo": (status, body),
                                      "/web/servicelistreload?mode=2": (status, XML.format("False"))})
            self.assertIsNone(receiver.recording(), (status, body))
            self.assertFalse(receiver.reload_bouquets())
