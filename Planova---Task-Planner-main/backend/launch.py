"""Run Planova locally and open its URL once the server is listening."""

import webbrowser
from threading import Timer
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from werkzeug.serving import make_server

from backend import create_app


def open_when_ready(url):
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(url, timeout=5) as response:
            if response.status != 200 or b'id="loginForm"' not in response.read():
                print("Startup check failed: unexpected login-page response.", flush=True)
                return
        print("HTTP check passed: login page returned 200.", flush=True)
    except (URLError, OSError) as exc:
        print(f"Startup HTTP check failed: {exc}", flush=True)
        return
    if not webbrowser.open(url):
        print(f"Automatic browser launch failed. Open {url} manually.", flush=True)


def main():
    with make_server("127.0.0.1", 5000, create_app(), threaded=True) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Planova is listening at {url}", flush=True)
        print("Keep this window open. Press Ctrl+C to stop Planova.", flush=True)
        Timer(0.2, open_when_ready, args=(url,)).start()
        server.serve_forever()


if __name__ == "__main__":
    main()
