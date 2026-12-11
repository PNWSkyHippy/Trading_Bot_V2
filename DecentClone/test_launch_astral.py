"""Exercise the real loopback server without opening a browser."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener

import launch_astral


class OtherApp(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Another application")

    def log_message(self, *args):
        pass


class LauncherTests(unittest.TestCase):
    def serve(self, server):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        return server.server_port

    def test_game_only_assets_and_existing_server_reuse(self):
        port = self.serve(launch_astral.create_server(0))
        self.assertTrue(launch_astral.matching_server(port))
        self.assertEqual(launch_astral.main(["--port", str(port), "--no-browser"]), 0)
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/index.html", timeout=2) as response:
            self.assertEqual(response.read(), (Path(launch_astral.GAME_DIRECTORY) / "index.html").read_bytes())
            self.assertEqual(response.headers["Cache-Control"], "no-cache")
        for route, expected in [("/data/", 403), ("/../config.py", 404)]:
            with self.assertRaises(HTTPError) as failure:
                opener.open(f"http://127.0.0.1:{port}{route}", timeout=2)
            self.assertEqual(failure.exception.code, expected)

    def test_other_listener_is_preserved_and_refused(self):
        port = self.serve(ThreadingHTTPServer(("127.0.0.1", 0), OtherApp))
        self.assertFalse(launch_astral.matching_server(port))
        self.assertEqual(launch_astral.main(["--port", str(port), "--no-browser"]), 1)
        self.assertFalse(launch_astral.matching_server(port), "unrelated listener remains alive")


if __name__ == "__main__":
    unittest.main()
