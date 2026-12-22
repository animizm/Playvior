"""Tests for export_playlists.py, using stand-ins for the Plex objects."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import export_playlists


def fake_playlist(title, item_titles=()):
    items = [
        SimpleNamespace(title=t, year=2000, type="movie", guid=f"plex://{t}", guids=[], duration=1)
        for t in item_titles
    ]
    return SimpleNamespace(title=title, summary="", items=lambda: items)


class SeparateFileNameTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def export(self, *playlists):
        server = SimpleNamespace(friendlyName="Test server")
        with contextlib.redirect_stdout(io.StringIO()):
            return export_playlists.export_separate_files(playlists, server, self.folder)

    def titles_on_disk(self):
        return sorted(
            json.loads(path.read_text(encoding="utf-8"))["playlist_title"]
            for path in self.folder.iterdir()
        )

    def test_titles_that_sanitise_to_one_name_get_separate_files(self):
        written = self.export(fake_playlist("Sci/Fi", "abc"), fake_playlist("Sci:Fi", "d"))

        self.assertEqual([p.name for p in written], ["Sci_Fi.json", "Sci_Fi (2).json"])
        self.assertEqual(self.titles_on_disk(), ["Sci/Fi", "Sci:Fi"])

    def test_titles_differing_only_in_case_get_separate_files(self):
        written = self.export(fake_playlist("Kids"), fake_playlist("kids"))

        self.assertEqual(len({p.name.casefold() for p in written}), 2)
        self.assertEqual(self.titles_on_disk(), ["Kids", "kids"])

    def test_identical_titles_get_separate_files(self):
        self.export(fake_playlist("Movies"), fake_playlist("Movies"), fake_playlist("Movies"))

        self.assertEqual(
            sorted(p.name for p in self.folder.iterdir()),
            ["Movies (2).json", "Movies (3).json", "Movies.json"],
        )

    def test_blank_title_still_gets_a_name(self):
        written = self.export(fake_playlist("   "))

        self.assertEqual(written[0].name, "playlist.json")

    def test_exporting_again_overwrites_rather_than_piling_up(self):
        self.export(fake_playlist("Kids"))
        self.export(fake_playlist("Kids"))

        self.assertEqual([p.name for p in self.folder.iterdir()], ["Kids.json"])


if __name__ == "__main__":
    unittest.main()
