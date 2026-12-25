"""Tests for gui.py. The window tests are skipped when there is no display."""

import os
import tempfile
import tkinter
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar
from unittest import mock

import gui


class DefaultOutputFolderTests(unittest.TestCase):
    def test_does_not_depend_on_the_current_directory(self):
        start = os.getcwd()
        with tempfile.TemporaryDirectory() as elsewhere:
            os.chdir(elsewhere)
            try:
                folder = gui._default_output_folder()
            finally:
                os.chdir(start)

            self.assertNotIn(Path(elsewhere).resolve(), folder.resolve().parents)
        self.assertTrue(folder.is_absolute())
        self.assertEqual(folder.name, "Playvior")


class UpdateNoticeTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = gui.PlayviorApp()
        except tkinter.TclError as exc:
            if os.environ.get("CI"):
                raise
            self.skipTest(f"no display: {exc}")
        self.app.withdraw()
        self.addCleanup(self.close_app)
        QueuedThread.queue.clear()
        patcher = mock.patch.object(gui.threading, "Thread", QueuedThread)
        patcher.start()
        self.addCleanup(patcher.stop)

    def close_app(self):
        for job in self.app.tk.splitlist(self.app.tk.call("after", "info")):
            self.app.tk.call("after", "cancel", job)
        self.app.destroy()

    def check(self, latest):
        with mock.patch.object(gui, "newer_release", return_value=latest):
            self.app.check_for_update()
            QueuedThread.queue.pop().run()
        self.app.update()

    def test_offers_the_download_page_when_there_is_a_newer_release(self):
        self.check("9.9.9")

        self.assertIn("9.9.9", self.app.update_button.cget("text"))
        with mock.patch.object(gui.webbrowser, "open") as browser:
            self.app.update_button.invoke()
        browser.assert_called_once_with(gui.RELEASES_PAGE)

    def test_shows_nothing_when_there_is_no_newer_release(self):
        self.check(None)

        self.assertIsNone(self.app.update_button)


class QueuedThread:
    """Stands in for threading.Thread so a test decides when a worker runs."""

    queue: ClassVar[list] = []

    def __init__(self, target, args=(), daemon=None):
        self.args = args
        self.run = lambda: target(*args)

    def start(self):
        self.queue.append(self)


def fake_server(name, *titles):
    playlists = [
        SimpleNamespace(title=t, playlistType="video", items=lambda: []) for t in titles
    ]
    return SimpleNamespace(friendlyName=name, playlists=lambda: playlists)


def fake_resource(name, server=None):
    def connect():
        if server is None:
            raise RuntimeError("unreachable")
        return server

    return SimpleNamespace(name=name, connect=connect)


class ServerSwitchTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = gui.PlayviorApp()
        except tkinter.TclError as exc:
            if os.environ.get("CI"):
                raise  # CI provides a display, so don't let these pass unrun
            self.skipTest(f"no display: {exc}")
        self.app.withdraw()
        self.addCleanup(self.close_app)

        QueuedThread.queue.clear()
        patcher = mock.patch.object(gui.threading, "Thread", QueuedThread)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.first = fake_server("First", "Kids")
        self.second = fake_server("Second", "Films")
        self.app.resources = [
            fake_resource("First", self.first),
            fake_resource("Second", self.second),
            fake_resource("Broken"),
        ]

    def close_app(self):
        # Cancel pending timers first, or Tk complains when they fire after
        # the window is gone. (Plain "after cancel" rather than after_cancel(),
        # which also deletes commands the widgets expect to delete themselves.)
        for job in self.app.tk.splitlist(self.app.tk.call("after", "info")):
            self.app.tk.call("after", "cancel", job)
        self.app.destroy()

    def choose(self, name):
        """Pick a server and return its not-yet-run connection worker."""
        self.app.on_server_selected(name)
        return QueuedThread.queue.pop()

    def finish(self, worker):
        """Run a worker, then any follow-on workers it starts."""
        worker.run()
        self.app.update()
        while QueuedThread.queue:
            QueuedThread.queue.pop(0).run()
            self.app.update()

    def assert_buttons_disabled(self):
        self.app._update_export_button_state()
        self.app._update_import_button_state()
        self.assertEqual(str(self.app.export_button.cget("state")), "disabled")
        self.assertEqual(str(self.app.import_button.cget("state")), "disabled")

    def load_import_docs(self):
        self.app.import_docs = [{"playlist_title": "Kids", "item_count": 0, "items": []}]
        self.app.import_checkboxes = {0: SimpleNamespace(get=lambda: 1)}

    def test_failed_switch_leaves_nothing_to_act_on(self):
        self.finish(self.choose("First"))
        self.load_import_docs()

        self.finish(self.choose("Broken"))

        self.assertIsNone(self.app.server)
        self.assertEqual(self.app.export_checkboxes, {})
        self.assert_buttons_disabled()

    def test_buttons_stay_disabled_while_connecting(self):
        self.finish(self.choose("First"))
        self.load_import_docs()

        self.choose("Second")

        self.assert_buttons_disabled()

    def test_a_slow_earlier_choice_does_not_override_a_later_one(self):
        slow = self.choose("First")
        self.finish(self.choose("Second"))

        self.finish(slow)

        self.assertIs(self.app.server, self.second)
        self.assertEqual(self.listed_titles(), ["Films"])

    def test_running_import_keeps_its_server_when_another_is_chosen(self):
        self.finish(self.choose("First"))
        self.load_import_docs()
        self.app.start_import()
        import_worker = QueuedThread.queue.pop()
        self.finish(self.choose("Second"))

        result = SimpleNamespace(playlist_title="Kids", skipped_reason="test")
        with mock.patch.object(gui, "build_library_index") as index, \
                mock.patch.object(gui, "import_playlist", return_value=result) as importer:
            self.finish(import_worker)

        index.assert_called_once_with(self.first)
        self.assertIs(importer.call_args.args[0], self.first)

    def listed_titles(self):
        return [cb.cget("text") for cb in self.app.export_checkboxes.values()]

    def test_playlists_are_not_loaded_on_the_ui_thread(self):
        self.app.on_server_selected("First")
        QueuedThread.queue.pop().run()
        self.app.update()

        # Connected, but the playlist request is still waiting to run.
        self.assertIs(self.app.server, self.first)
        self.assertEqual(self.app.export_checkboxes, {})
        self.assertEqual(len(QueuedThread.queue), 1)

        self.finish(QueuedThread.queue.pop())
        self.assertEqual(self.listed_titles(), ["Kids"])

    def test_a_playlist_loading_error_is_shown(self):
        def broken():
            raise RuntimeError("server went away")

        self.first.playlists = broken

        self.finish(self.choose("First"))

        messages = [w.cget("text") for w in self.app.export_list_container.winfo_children()]
        self.assertIn("server went away", " ".join(messages))
        self.assert_buttons_disabled()

    def test_playlists_sharing_a_title_each_keep_their_own_checkbox(self):
        self.app.resources = [fake_resource("Twins", fake_server("Twins", "Movies", "Movies"))]
        self.finish(self.choose("Twins"))
        first, second = self.app.export_playlists_cache
        self.app.export_checkboxes[1].deselect()

        self.app.start_export()

        _server, selected, *_ = QueuedThread.queue[-1].args
        self.assertEqual(len(selected), 1)
        self.assertIs(selected[0], first)
        self.assertIsNot(selected[0], second)

    def button_states(self, buttons):
        return [str(b.cget("state")) for b in buttons]

    def test_select_all_and_deselect_all_for_exports(self):
        self.app.resources = [fake_resource("Big", fake_server("Big", "One", "Two", "Three"))]
        self.finish(self.choose("Big"))
        select_all, deselect_all = self.app.export_select_buttons

        deselect_all.invoke()
        self.assertEqual([cb.get() for cb in self.app.export_checkboxes.values()], [0, 0, 0])
        self.assertEqual(str(self.app.export_button.cget("state")), "disabled")

        select_all.invoke()
        self.assertEqual([cb.get() for cb in self.app.export_checkboxes.values()], [1, 1, 1])
        self.assertEqual(str(self.app.export_button.cget("state")), "normal")

    def test_select_all_and_deselect_all_for_imports(self):
        self.finish(self.choose("First"))
        docs = [{"schema_version": 1, "playlist_title": t, "item_count": 0, "items": []} for t in "AB"]
        with mock.patch.object(gui, "load_playlist_docs", return_value=docs):
            self.app.load_import_file("playlists.json")
        select_all, deselect_all = self.app.import_select_buttons

        deselect_all.invoke()
        self.assertEqual([cb.get() for cb in self.app.import_checkboxes.values()], [0, 0])
        self.assertEqual(str(self.app.import_button.cget("state")), "disabled")

        select_all.invoke()
        self.assertEqual([cb.get() for cb in self.app.import_checkboxes.values()], [1, 1])
        self.assertEqual(str(self.app.import_button.cget("state")), "normal")

    def test_selection_buttons_are_disabled_while_a_list_is_empty(self):
        every_button = self.app.export_select_buttons + self.app.import_select_buttons
        self.assertEqual(self.button_states(every_button), ["disabled"] * 4)

        self.finish(self.choose("First"))
        self.assertEqual(self.button_states(self.app.export_select_buttons), ["normal"] * 2)

        self.finish(self.choose("Broken"))
        self.assertEqual(self.button_states(every_button), ["disabled"] * 4)

    def test_export_cannot_be_started_again_while_running(self):
        self.finish(self.choose("First"))
        self.app.start_export()
        worker = QueuedThread.queue.pop()

        # What ticking a checkbox does.
        self.app._update_export_button_state()
        self.assertEqual(str(self.app.export_button.cget("state")), "disabled")

        with mock.patch.object(gui, "export_separate_files", return_value=[]):
            self.finish(worker)
        self.assertEqual(str(self.app.export_button.cget("state")), "normal")

    def test_import_cannot_be_started_again_while_running(self):
        self.finish(self.choose("First"))
        self.load_import_docs()
        self.app.start_import()
        worker = QueuedThread.queue.pop()

        self.app._update_import_button_state()
        self.assertEqual(str(self.app.import_button.cget("state")), "disabled")

        # A failed import must release the button too.
        with mock.patch.object(gui, "build_library_index", side_effect=RuntimeError("no")):
            self.finish(worker)
        self.assertEqual(str(self.app.import_button.cget("state")), "normal")


if __name__ == "__main__":
    unittest.main()
