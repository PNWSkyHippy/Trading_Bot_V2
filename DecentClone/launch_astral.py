"""Serve the canonical Astral Drift folder locally and open its menu."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import sys
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
import webbrowser


GAME_DIRECTORY = Path(__file__).resolve().parent


class GameHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(403, "Directory listing is disabled")
        return None


def matching_server(port):
    """Only reuse a listener serving this checkout's game shell."""
    expected = (GAME_DIRECTORY / "game_shell.js").read_bytes()
    request = Request(f"http://127.0.0.1:{port}/game_shell.js", headers={"Cache-Control": "no-cache"})
    try:
        # A local development request should never go through an HTTP proxy.
        with build_opener(ProxyHandler({})).open(request, timeout=2) as response:
            return response.status == 200 and response.read(len(expected) + 1) == expected
    except (HTTPError, URLError, TimeoutError, OSError):
        return False


class GameServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def create_server(port):
    return GameServer(("127.0.0.1", port), partial(GameHandler, directory=str(GAME_DIRECTORY)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8127)
    parser.add_argument("--no-browser", action="store_true", help="Serve without opening the default browser")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    url = f"http://127.0.0.1:{args.port}/index.html"
    try:
        server = create_server(args.port)
    except OSError:
        if not matching_server(args.port):
            print(f"Port {args.port} is occupied by a different or outdated server. Choose another --port or close that server yourself.", file=sys.stderr)
            return 1
        print(f"Using the existing Astral Drift server: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0
    with server:
        print(f"Astral Drift: {url}\nServing {GAME_DIRECTORY}\nKeep this window open. Ctrl+C stops this server.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
