"""Tests for the command-line behaviour of the two scripts."""

import contextlib
import io
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

import export_playlists
import import_playlists

SCRIPTS = (export_playlists, import_playlists)


class SignInTests(unittest.TestCase):
    def test_sign_in_opens_the_browser(self):
        resource = SimpleNamespace(name="Home", provides="server", connect=lambda: "connected")
        for script in SCRIPTS:
            with self.subTest(script=script.__name__), \
                    mock.patch.object(script, "MyPlexPinLogin") as pin_login, \
                    mock.patch.object(script, "MyPlexAccount") as account, \
                    mock.patch.object(script.webbrowser, "open") as open_browser, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                pin_login.return_value.oauthUrl.return_value = "https://example.test/approve"
                account.return_value.resources.return_value = [resource]

                self.assertEqual(script.connect_via_pin_login(), "connected")

                open_browser.assert_called_once_with("https://example.test/approve")
                # Still printed, for machines with no browser to open.
                self.assertIn("https://example.test/approve", output.getvalue())


class ServerChoiceTests(unittest.TestCase):
    def run_main(self, script, *extra):
        """Run a script signed in to two servers; return its exit message."""
        resources = [SimpleNamespace(name=n, provides="server") for n in ("Home", "Attic Box")]
        argv = [script.__name__, *extra]
        if script is import_playlists:
            argv += ["--input", "x.json"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(script, "MyPlexPinLogin") as pin_login, \
                mock.patch.object(script, "MyPlexAccount") as account, \
                mock.patch.object(script.webbrowser, "open"), \
                contextlib.redirect_stdout(io.StringIO()):
            pin_login.return_value.oauthUrl.return_value = "https://example.test/approve"
            account.return_value.resources.return_value = resources
            with self.assertRaises(SystemExit) as exited:
                script.main()
        return str(exited.exception.code)

    def test_several_servers_explains_the_option(self):
        for script in SCRIPTS:
            with self.subTest(script=script.__name__):
                message = self.run_main(script)

                self.assertIn('"Home", "Attic Box"', message)
                self.assertIn('--server-name "Home"', message)

    def test_unknown_name_lists_the_servers(self):
        for script in SCRIPTS:
            with self.subTest(script=script.__name__):
                message = self.run_main(script, "--server-name", "home")

                self.assertIn('No server named "home"', message)
                self.assertIn('"Home", "Attic Box"', message)


class LimitedEncodingTests(unittest.TestCase):
    """A redirected stream on Windows is often cp1252, which lacks many symbols."""

    def test_import_report_does_not_crash(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252")
        result = import_playlists.ImportResult(playlist_title="Kids \u6620\u753b", created=True)
        argv = ["import_playlists.py", "--input", "x.json", "--baseurl", "u", "--token", "t"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(sys, "stdout", stream), \
                mock.patch.object(import_playlists, "connect_via_token"), \
                mock.patch.object(import_playlists, "build_library_index"), \
                mock.patch.object(import_playlists, "import_from_file", return_value=[result]):
            import_playlists.main()
            stream.flush()

        self.assertIn(b"? Kids ??: 0 matched", raw.getvalue())


if __name__ == "__main__":
    unittest.main()
