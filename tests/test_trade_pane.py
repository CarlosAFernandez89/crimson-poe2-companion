"""How the trade page's answers are shown, with a small local site in its place."""

import http.server
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from poe2_companion.panels import TradeBrowser, TradePane, load_problem  # noqa: E402

app = QApplication.instance() or QApplication([])


class Site(http.server.BaseHTTPRequestHandler):
    answers: list[tuple[int, dict]] = []

    def do_GET(self):
        status, headers = self.answers.pop(0) if self.path == "/trade2/search" else (404, {})
        self.send_response(status)
        for name, value in {"Content-Type": "text/html", "Content-Length": "5", **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(b"hello")

    def log_message(self, *_args):
        pass


class TradePaneTest(unittest.TestCase):
    def setUp(self):
        self.site = http.server.HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        with mock.patch("poe2_companion.panels.app_dir", return_value=Path(self.folder.name)):
            self.browser = TradeBrowser()
        self.pane = TradePane(self.browser)
        self.address = f"http://127.0.0.1:{self.site.server_port}/trade2/search"

    def tearDown(self):
        self.pane.page.deleteLater()
        self.pane.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.browser.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.site.shutdown()
        self.site.server_close()
        self.folder.cleanup()

    def load(self, status: int, headers: dict | None = None, go=None) -> None:
        Site.answers = [(status, headers or {})]
        done = []
        link = self.pane.page.loadFinished.connect(lambda _worked: done.append(True))
        (go or (lambda: self.pane.search(self.address)))()
        end = time.monotonic() + 30
        while not done and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        self.pane.page.loadFinished.disconnect(link)
        self.assertTrue(done, "the page never finished loading")
        app.processEvents()

    def test_human_check_is_shown_and_the_search_goes_on(self):
        with self.assertLogs("poe2_companion.panels", "WARNING") as notes:
            self.load(403, {"CF-Mitigated": "challenge"})
        self.assertIn("403, a human check", notes.output[0])
        self.assertIs(self.pane.results.currentWidget(), self.pane.view)
        self.assertIn("human", self.pane.status.text())
        # The site loads the same address again once the check is passed.
        real = self.pane.page.url()
        real.setHost("www.pathofexile.com")
        with mock.patch.object(self.pane.page, "url", return_value=real):
            self.load(200, go=self.pane.view.reload)
        self.assertEqual(self.pane.status.text(), "Searching\u2026")
        self.assertTrue(self.pane.watch.isActive())

    def test_other_errors_replace_the_page(self):
        for status, headers, title in (
            (403, {}, "The trade site refused the search"),
            (429, {"Retry-After": "60"}, "Too many searches"),
            (503, {}, "The trade site has a problem"),
        ):
            with self.subTest(status), self.assertLogs("poe2_companion.panels", "WARNING"):
                self.load(status, headers)
                self.assertIs(self.pane.results.currentWidget(), self.pane.instead)
                self.assertEqual(self.pane.instead_title.text(), title)
        self.assertIn("error 503", self.pane.instead_text.text())

    def test_what_it_says(self):
        self.assertIn("connection", load_problem(0)[1])
        self.assertIn("Wait 60 seconds", load_problem(429, 60)[1])
        self.assertIn("Wait 10 minutes", load_problem(429, 600)[1])
        self.assertIn("Wait a bit", load_problem(429)[1])


if __name__ == "__main__":
    unittest.main()
