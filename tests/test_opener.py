import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mlib import opener


class OpenerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.movie = self.dir / "Action & Thriller" / "#1 100% (2010) 악마.mkv"
        self.movie.parent.mkdir()
        self.movie.write_bytes(b"")

    def test_link_round_trip(self):
        url = opener.link(self.movie)
        self.assertTrue(url.startswith("filmlib:"))
        for ch in ' #&"<>\\':
            self.assertNotIn(ch, url[len("filmlib:"):])
        self.assertEqual(opener.parse(url), self.movie)

    def test_parse_tolerates_browser_slashes(self):
        url = opener.link(self.movie)
        self.assertEqual(opener.parse("filmlib://" + url[len("filmlib:"):] + "/"), self.movie)
        self.assertEqual(opener.parse("FILMLIB:" + url[len("filmlib:"):]), self.movie)

    def test_parse_rejects_other_links(self):
        for url in ["https://example.com", "file:///C:/x", "filmlib:", "filmlib:///"]:
            with self.assertRaises(ValueError):
                opener.parse(url)

    def test_explorer_selects_file(self):
        self.assertEqual(opener.explorer_command(self.movie), f'explorer.exe /select,"{self.movie}"')

    def test_explorer_falls_back_to_existing_folder(self):
        gone = self.movie.parent / "renamed.mkv"
        self.assertEqual(opener.explorer_command(gone), f'explorer.exe "{self.movie.parent}"')
        self.assertEqual(opener.explorer_command(self.movie.parent), f'explorer.exe "{self.movie.parent}"')

    def test_open_url(self):
        with mock.patch.object(opener.subprocess, "Popen") as popen:
            self.assertEqual(opener.open_url(opener.link(self.movie)), 0)
        popen.assert_called_once_with(f'explorer.exe /select,"{self.movie}"')

    def test_play_link_round_trip(self):
        url = opener.play_link(self.movie)
        self.assertTrue(url.startswith("filmlib:play/"))
        self.assertEqual(opener.parse_play(url), self.movie)
        self.assertIsNone(opener.parse_play(opener.link(self.movie)))
        self.assertIsNone(opener.parse_watch(url))

    def test_play_opens_video_in_default_player(self):
        with mock.patch.object(opener.os, "startfile", create=True) as start, \
                mock.patch.object(opener.subprocess, "Popen") as popen:
            self.assertEqual(opener.open_url(opener.play_link(self.movie)), 0)
        start.assert_called_once_with(self.movie)
        popen.assert_not_called()

    def test_play_never_starts_programs_or_missing_files(self):
        program = self.dir / "evil.bat"
        program.write_bytes(b"")
        with mock.patch.object(opener.os, "startfile", create=True) as start:
            for target in [program, self.dir / "gone.mkv", self.movie.parent,
                           Path(r"\\server\share\x.mkv")]:
                self.assertEqual(opener.open_url(opener.play_link(target)), 1, target)
        start.assert_not_called()
        with self.assertRaises(ValueError):
            opener.open_url("filmlib:play/")

    def test_handler_prefers_pythonw(self):
        (self.dir / "python.exe").write_bytes(b"")
        script = self.dir / "app" / "movie_library.py"
        self.assertEqual(opener.handler_command(script, python=self.dir / "python.exe"),
                         f'"{self.dir / "python.exe"}" "{script}" --open "%1"')
        (self.dir / "pythonw.exe").write_bytes(b"")
        self.assertEqual(opener.handler_command(script, python=self.dir / "python.exe"),
                         f'"{self.dir / "pythonw.exe"}" "{script}" --open "%1"')

    def test_handler_names_the_library_page(self):
        out = self.dir / "site" / "library.html"
        cmd = opener.handler_command(self.dir / "movie_library.py", out, self.dir / "python.exe")
        self.assertTrue(cmd.endswith(f'--out "{out}" --open "%1"'), cmd)

    def test_watch_link_round_trip(self):
        for key in ["tt0113277", str(self.movie)]:
            for op in ["add", "remove"]:
                url = opener.watch_link(op, key)
                self.assertEqual(opener.parse_watch(url), (op, key))
                self.assertEqual(opener.parse_watch(url.replace("filmlib:", "filmlib://") + "/"), (op, key))
        self.assertIsNone(opener.parse_watch(opener.link(self.movie)))
        for bad in ["filmlib:watch/", "filmlib:watch/play/tt1", "filmlib:watch/add/a/b"]:
            with self.assertRaises(ValueError):
                opener.parse_watch(bad)

    def test_watch_link_from_the_page(self):
        # The page builds links with encodeURIComponent, which leaves ( ) ! ' * unquoted.
        self.assertEqual(opener.parse_watch("filmlib:watch/add/E%3A%5CFILM%5CHeat%20(1995)!.mkv"),
                         ("add", r"E:\FILM\Heat (1995)!.mkv"))

    def test_open_url_changes_watch_list(self):
        from mlib import watchlist
        home = self.dir / "site"
        with mock.patch.object(opener.subprocess, "Popen") as popen:
            self.assertEqual(opener.open_url(opener.watch_link("add", "tt1"), home), 0)
            self.assertEqual(opener.open_url(opener.watch_link("add", str(self.movie)), home), 0)
            self.assertEqual(opener.open_url(opener.watch_link("remove", "tt1"), home), 0)
        popen.assert_not_called()
        self.assertEqual(watchlist.load(home), [str(self.movie)])
        with self.assertRaises(ValueError):
            opener.open_url(opener.watch_link("add", "tt1"))

    def test_match_link_round_trip(self):
        for kind, val, key in [
            ("movie", 949, "Crime & Thriller/Heat (1995)!.mp4"),
            ("tv", 1890, "Anime/ROUGHNECKS"),
            ("movie", "none", "Drama/Unknown.mkv"),
            ("tv", "reset", "Loose::Show Name"),
        ]:
            url = opener.match_link(kind, val, key)
            self.assertEqual(opener.parse_match(url), (kind, val, key))
            self.assertEqual(opener.parse_match(url.replace("filmlib:", "filmlib://") + "/"), (kind, val, key))
        self.assertIsNone(opener.parse_match(opener.link(self.movie)))
        for bad in ["filmlib:match/", "filmlib:match/other/1/a", "filmlib:match/movie/0/a",
                    "filmlib:match/movie/abc/a", "filmlib:match/movie/1/"]:
            with self.assertRaises(ValueError):
                opener.parse_match(bad)

    def test_open_url_saves_match_override(self):
        from mlib.library import load_overrides
        home = self.dir / "site"
        with mock.patch.object(opener.subprocess, "Popen") as popen:
            self.assertEqual(opener.open_url(opener.match_link("movie", 949, "Crime/Heat.mp4"), home), 0)
            self.assertEqual(opener.open_url(opener.match_link("tv", 1890, "ROUGHNECKS"), home), 0)
            self.assertEqual(opener.open_url(opener.match_link("movie", "none", "Crime/X.mp4"), home), 0)
        popen.assert_not_called()
        ov = load_overrides(home / "overrides.json")
        self.assertEqual(ov["Crime/Heat.mp4"], 949)
        self.assertEqual(int(ov["ROUGHNECKS"]), 1890)
        self.assertIsNone(ov["Crime/X.mp4"])
        with self.assertRaises(ValueError):
            opener.open_url(opener.match_link("movie", 949, "Crime/Heat.mp4"))


if __name__ == "__main__":
    unittest.main()
