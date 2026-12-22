"""Tests for conflict handling in import_playlists.py, using a fake server."""

import unittest
from types import SimpleNamespace

import import_playlists


class FakeServer:
    """Records what the importer creates and deletes, in order."""

    def __init__(self, *existing, fail_create=False):
        self.calls = []
        self.fail_create = fail_create
        self._playlists = [self._playlist(title, kind) for title, kind in existing]

    def _playlist(self, title, kind):
        self._last_key = getattr(self, "_last_key", 0) + 1
        playlist = SimpleNamespace(title=title, playlistType=kind, ratingKey=self._last_key)

        def delete():
            self.calls.append(("delete", kind, title))
            self._playlists.remove(playlist)

        playlist.delete = delete
        return playlist

    def playlists(self):
        return list(self._playlists)

    def createPlaylist(self, title, items):
        if self.fail_create:
            raise RuntimeError("server said no")
        self.calls.append(("create", "video", title))
        playlist = self._playlist(title, "video")
        self._playlists.append(playlist)
        return playlist


def run_import(server, on_conflict, created_keys=None):
    movie = SimpleNamespace(title="Film")
    index = import_playlists.LibraryIndex(by_guid={"plex://film": movie})
    doc = {
        "playlist_title": "Favorites",
        "items": [{"title": "Film", "type": "movie", "plex_guid": "plex://film"}],
    }
    return import_playlists.import_playlist(
        server, doc, index, on_conflict=on_conflict, created_keys=created_keys
    )


class ConflictTests(unittest.TestCase):
    def test_other_playlist_types_with_the_same_title_are_left_alone(self):
        for on_conflict in ("skip", "replace", "rename"):
            with self.subTest(on_conflict=on_conflict):
                server = FakeServer(("Favorites", "audio"), ("Favorites", "photo"))

                result = run_import(server, on_conflict)

                self.assertTrue(result.created)
                self.assertEqual(server.calls, [("create", "video", "Favorites")])

    def test_replace_picks_the_video_playlist(self):
        server = FakeServer(("Favorites", "audio"), ("Favorites", "video"))

        run_import(server, "replace")

        self.assertEqual(
            server.calls,
            [("create", "video", "Favorites"), ("delete", "video", "Favorites")],
        )

    def test_replace_keeps_the_old_playlist_if_creating_fails(self):
        server = FakeServer(("Favorites", "video"), fail_create=True)

        with self.assertRaises(RuntimeError):
            run_import(server, "replace")

        self.assertEqual(server.calls, [])

    def test_skip_still_skips_an_existing_video_playlist(self):
        server = FakeServer(("Favorites", "video"))

        result = run_import(server, "skip")

        self.assertFalse(result.created)
        self.assertEqual(server.calls, [])


class SameTitleInOneImportTests(unittest.TestCase):
    """Two playlists in one file may share a title."""

    def import_twice(self, server, on_conflict):
        created = set()
        return [run_import(server, on_conflict, created) for _ in range(2)]

    def test_both_are_created_in_every_mode(self):
        for on_conflict in ("skip", "replace", "rename"):
            with self.subTest(on_conflict=on_conflict):
                server = FakeServer()

                results = self.import_twice(server, on_conflict)

                self.assertEqual([r.created for r in results], [True, True])
                self.assertEqual(server.calls, [("create", "video", "Favorites")] * 2)

    def test_replace_removes_only_what_was_there_before(self):
        server = FakeServer(("Favorites", "video"))

        self.import_twice(server, "replace")

        self.assertEqual([c[0] for c in server.calls], ["create", "delete", "create"])
        self.assertEqual(len(server.playlists()), 2)


if __name__ == "__main__":
    unittest.main()
