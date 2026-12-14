"""Tests for the real fetch function behind the icons: timeout, size cap, same host only.

Seam: http_fetch(url, host=..., timeout=..., max_bytes=...). The "website" is a tiny HTTP server
started on 127.0.0.1 inside the test (a loopback address: nothing leaves the machine, no real
network is used). Its host is "127.0.0.1:<port>"; the same machine is also reachable as
"localhost", which makes a handy *different host* for the redirect tests.
"""

import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from tvnook.icons import FetchError, host_key, http_fetch


class Site(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - the name http.server looks for
        self.server.requests.append(self.path)
        if self.path == "/page":
            self._send(200, b"<html>hello</html>", "text/html")
        elif self.path == "/big":
            self._send(200, b"x" * 5000, "image/png")
        elif self.path == "/slow":
            time.sleep(1.5)
            self._send(200, b"late", "text/plain")
        elif self.path == "/redirect-same":
            self._redirect("/page")
        elif self.path == "/redirect-away":
            self._redirect(f"http://localhost:{self.server.server_port}/page")
        elif self.path == "/redirect-file":
            self._redirect("file:///etc/passwd")
        else:
            self._send(404, b"nope", "text/plain")

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:  # the client gave up (timeout test)
            pass

    def _redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args):
        pass  # keep the test output clean


@pytest.fixture
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    server.daemon_threads = True
    server.requests = []
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    server.base = f"http://127.0.0.1:{server.server_port}"
    server.host = host_key(server.base)
    yield server
    server.shutdown()
    server.server_close()


def get(site, path, timeout=3, max_bytes=100_000, url=None):
    return http_fetch(url or site.base + path, host=site.host, timeout=timeout, max_bytes=max_bytes)


def test_a_page_comes_back_with_its_type_and_final_url(site):
    page = get(site, "/page")

    assert page.body == b"<html>hello</html>"
    assert page.content_type == "text/html"
    assert page.url == site.base + "/page"
    assert page.truncated is False


def test_a_body_over_the_size_cap_is_cut_off_and_says_so(site):
    page = get(site, "/big", max_bytes=1000)

    assert page.body == b"x" * 1000
    assert page.truncated is True


def test_a_body_exactly_at_the_cap_is_not_truncated(site):
    page = get(site, "/big", max_bytes=5000)

    assert len(page.body) == 5000
    assert page.truncated is False


def test_a_slow_server_hits_the_timeout(site):
    started = time.monotonic()
    with pytest.raises(FetchError):
        get(site, "/slow", timeout=0.3)
    assert time.monotonic() - started < 1.2


def test_an_error_status_is_a_fetch_error(site):
    with pytest.raises(FetchError):
        get(site, "/missing")


def test_a_redirect_inside_the_same_host_is_followed(site):
    page = get(site, "/redirect-same")

    assert page.body == b"<html>hello</html>"
    assert page.url == site.base + "/page"


def test_a_redirect_to_another_host_is_refused_and_never_requested(site):
    with pytest.raises(FetchError):
        get(site, "/redirect-away")
    assert site.requests == ["/redirect-away"]  # /page on "localhost" was not fetched


def test_a_redirect_to_a_file_url_is_refused(site):
    with pytest.raises(FetchError):
        get(site, "/redirect-file")


def test_a_url_on_another_host_is_refused_without_any_request(site):
    with pytest.raises(FetchError):
        get(site, "/page", url=f"http://localhost:{site.server_port}/page")
    assert site.requests == []


def test_other_schemes_are_refused(site):
    with pytest.raises(FetchError):
        http_fetch("file:///etc/passwd", host="", timeout=1, max_bytes=10)
    with pytest.raises(FetchError):
        http_fetch("ftp://127.0.0.1/x", host="127.0.0.1", timeout=1, max_bytes=10)


def test_an_unreachable_server_is_a_fetch_error():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        dead = f"http://127.0.0.1:{sock.getsockname()[1]}/page"  # port is free again below
    with pytest.raises(FetchError):
        http_fetch(dead, host=host_key(dead), timeout=1, max_bytes=100)


def test_a_server_that_sends_garbage_is_a_fetch_error():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/page"

        def answer_with_garbage():
            connection, _ = sock.accept()
            with connection:
                connection.recv(4096)
                connection.sendall(b"this is not http\r\n\r\n")

        threading.Thread(target=answer_with_garbage, daemon=True).start()
        with pytest.raises(FetchError):
            http_fetch(url, host=host_key(url), timeout=2, max_bytes=100)


def test_same_host_ignores_the_scheme_and_the_usual_ports_but_not_other_ports():
    assert host_key("http://Example.COM/a") == "example.com"
    assert host_key("https://example.com:443/b") == "example.com"
    assert host_key("http://192.168.1.20:8096/") == "192.168.1.20:8096"
    assert host_key("http://192.168.1.20:8096/") != host_key("http://192.168.1.20:9999/")
    assert host_key("http://192.168.1.20/") != host_key("http://192.168.1.21/")
