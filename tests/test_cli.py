import contextlib
from html import escape
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import movie_library
from mlib.opener import link
from tests.fakes import HEAT, FakeTmdb, http_error


class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.root = self.dir / "FILM"
        for rel in ["Crime/Heat (1995) Mann, Michael [1080p].mp4", "Crime/Nothing (2001) X, Y.mkv",
                    "Crime/Heat (1995) Mann, Michael [1080p].srt"]:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"")
        self.out = self.dir / "site" / "library.html"
        self.fake = FakeTmdb(movies={949: HEAT}, searches={("Heat", 1995): [949]})
        env = {k: v for k, v in os.environ.items() if k != "TMDB_API_KEY"}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.registered = []  # handler commands passed to register(), instead of the real registry
        self.register_ok = True

    def tearDown(self):
        self._tmp.cleanup()

    def register(self, command):
        self.registered.append(command)
        return self.register_ok

    def run_main(self, *args, env_files=()):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = movie_library.main(list(args), fetch=self.fake, sleep=lambda s: None,
                                      env_files=list(env_files), register=self.register)
        return code, out.getvalue(), err.getvalue()

    def test_missing_key(self):
        code, _, err = self.run_main(str(self.root), "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("TMDB_API_KEY", err)
        self.assertFalse(self.out.exists())

    def test_missing_root(self):
        code, _, err = self.run_main(str(self.dir / "nope"), "--api-key", "k")
        self.assertEqual(code, 2)
        self.assertIn("nope", err)

    def test_invalid_api_key(self):
        self.fake.fail = [http_error(401)]
        code, _, err = self.run_main(str(self.root), "--out", str(self.out), "--api-key", "bad")
        self.assertEqual(code, 2)
        self.assertIn("TMDb rejected the API key", err)
        self.assertFalse(self.out.exists())

    def test_end_to_end_with_env_key(self):
        os.environ["TMDB_API_KEY"] = "k"
        code, out, _ = self.run_main(str(self.root), "--out", str(self.out))
        self.assertEqual(code, 0, out)
        html = self.out.read_text(encoding="utf-8")
        self.assertEqual(html.count('<article class="card'), 2)
        self.assertTrue((self.out.parent / "library_cache" / "cache.json").exists())
        self.assertTrue((self.out.parent / "library_cache" / "posters" / "949.jpg").exists())
        self.assertIn(f"Wrote {self.out}: 2 movies, 1 not matched", out)
        self.assertEqual(len(self.registered), 1)
        self.assertIn(f'movie_library.py" --out "{self.out.resolve()}" --open "%1"', self.registered[0])
        self.assertEqual((self.out.parent / "library_cache" / "watchlist.js").read_text(encoding="utf-8"),
                         "window.FILMLIB_WATCH=[];\n")
        self.assertIn('<script src="library_cache/watchlist.js"></script>', html)

    def test_register_failure_is_a_warning(self):
        self.register_ok = False
        code, out, _ = self.run_main(str(self.root), "--out", str(self.out), "--api-key", "k")
        self.assertEqual(code, 0)
        self.assertIn("couldn't register filmlib:", out)

    def test_open_link(self):
        movie = self.root / "Crime" / "Heat (1995) Mann, Michael [1080p].mp4"
        with mock.patch("mlib.opener.subprocess.Popen") as popen:
            code, _, _ = self.run_main("--open", link(movie))
        self.assertEqual(code, 0)
        popen.assert_called_once_with(f'explorer.exe /select,"{movie}"')
        self.assertFalse(self.out.exists())
        self.assertEqual(self.fake.calls, [])  # no scan, no TMDb

    def test_watch_link_writes_next_to_out(self):
        from mlib import opener, watchlist
        with mock.patch("mlib.opener.subprocess.Popen") as popen:
            code, _, _ = self.run_main("--out", str(self.out), "--open", opener.watch_link("add", "tt0113277"))
        self.assertEqual(code, 0)
        popen.assert_not_called()
        self.assertEqual(watchlist.load(self.out.parent), ["tt0113277"])
        self.assertIn('"tt0113277"', (self.out.parent / "library_cache" / "watchlist.js").read_text(encoding="utf-8"))

    def test_open_bad_link(self):
        with mock.patch("mlib.opener.subprocess.Popen") as popen:
            code, _, err = self.run_main("--open", "https://example.com/")
        self.assertEqual(code, 2)
        popen.assert_not_called()

    def test_key_from_env_file(self):
        env = self.dir / ".env"
        env.write_text("TMDB_key=from-dotenv\n", encoding="utf-8")
        code, _, _ = self.run_main(str(self.root), "--out", str(self.out), env_files=[env])
        self.assertEqual(code, 0)
        self.assertIn("api_key=from-dotenv", self.fake.calls[0][0])

    def test_root_from_env_file(self):
        env = self.dir / ".env"
        env.write_text(f"TMDB_key=k\nFILM_DIR={self.root}\n", encoding="utf-8")
        code, out, _ = self.run_main("--out", str(self.out), env_files=[env])
        self.assertEqual(code, 0)
        self.assertIn("2 movies", out)

    def make_second_root(self):
        second = self.dir / "MORE"
        for rel in ["Crime/Ronin (1998) Frankenheimer, John.mkv", "Drama/Other (2001) X, Y.mp4"]:
            p = second / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"")
        return second

    def test_multiple_roots_merge_same_named_folders(self):
        second = self.make_second_root()
        code, out, _ = self.run_main(str(self.root), str(second), "--out", str(self.out), "--api-key", "k")
        self.assertEqual(code, 0, out)
        html = self.out.read_text(encoding="utf-8")
        self.assertEqual(html.count('<article class="card'), 4)
        self.assertEqual(html.count("<h2>Crime <span>"), 1)  # merged across both folders
        self.assertIn(escape(link(second / "Crime" / "Ronin (1998) Frankenheimer, John.mkv")), html)  # folder link points at the right drive
        self.assertIn(f"Wrote {self.out}: 4 movies", out)

    def test_roots_from_env_semicolon_list(self):
        second = self.make_second_root()
        env = self.dir / ".env"
        env.write_text(f"TMDB_key=k\nFILM_DIR={self.root}; {second}\n", encoding="utf-8")
        code, out, _ = self.run_main("--out", str(self.out), env_files=[env])
        self.assertEqual(code, 0, out)
        self.assertIn("4 movies", out)

    def test_missing_root_is_skipped_and_cache_kept(self):
        second = self.make_second_root()
        code, _, _ = self.run_main(str(self.root), str(second), "--out", str(self.out), "--api-key", "k")
        self.assertEqual(code, 0)
        import shutil
        shutil.rmtree(second)  # "unplug" the second drive
        code, out, _ = self.run_main(str(self.root), str(second), "--out", str(self.out), "--api-key", "k")
        self.assertEqual(code, 0)
        self.assertIn("warning: folder not found", out)
        self.assertIn("2 movies", out)
        cache = (self.out.parent / "library_cache" / "cache.json").read_text(encoding="utf-8")
        self.assertIn("Ronin (1998)", cache)

    def test_all_roots_missing(self):
        code, _, err = self.run_main(str(self.dir / "a"), str(self.dir / "b"), "--api-key", "k")
        self.assertEqual(code, 2)
        self.assertIn("folder not found", err)

    def test_no_root_anywhere(self):
        code, _, err = self.run_main("--api-key", "k")
        self.assertEqual(code, 2)
        self.assertIn("FILM_DIR", err)

    def test_bad_overrides(self):
        self.out.parent.mkdir(parents=True)
        (self.out.parent / "overrides.json").write_text("{oops", encoding="utf-8")
        code, _, err = self.run_main(str(self.root), "--out", str(self.out), "--api-key", "k")
        self.assertEqual(code, 2)
        self.assertIn("overrides.json", err)

    def test_series_build(self):
        from tests.fakes import BEBOP
        for n in (1, 2, 3):
            p = self.root / "Anime" / "Cowboy Bebop (1998)" / f"{n:02d}_Episode_{n}_720p.mkv"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"")
        self.fake.shows[30991] = BEBOP
        self.fake.tv_searches[("Cowboy Bebop", 1998)] = [30991]
        code, out, _ = self.run_main(str(self.root), "--out", str(self.out), "--api-key", "k")
        self.assertEqual(code, 0)
        self.assertIn("2 movies and 1 series (3 episode files)", out)
        self.assertIn("2 movies, 1 not matched; 1 series, 0 not matched", out)
        self.assertEqual(len(self.fake.urls("/search/tv")), 1)
        self.assertFalse([u for u in self.fake.urls("/search/movie") if "Episode" in u])  # episodes aren't movies
        html = self.out.read_text(encoding="utf-8")
        self.assertIn("<h2>Series <span>1</span></h2>", html)
        self.assertIn("<code>E01</code><span>Episode 1</span>", html)
        self.assertTrue((self.out.parent / "library_cache" / "posters" / "tv-30991.jpg").exists())
        cached = (self.out.parent / "library_cache" / "cache.json").read_text(encoding="utf-8")
        self.assertIn('"tv::Anime/Cowboy Bebop (1998)"', cached)

    def test_dry_run_needs_no_key_and_uses_overrides(self):
        for n in (1, 2, 3):
            p = self.root / "Anime" / "Show" / f"{n:02d} Episode name.mkv"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"")
        self.out.parent.mkdir(parents=True)
        (self.out.parent / "overrides.json").write_text('{"Crime": "tv:5"}', encoding="utf-8")
        code, out, _ = self.run_main(str(self.root), "--out", str(self.out), "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("0 movies, 2 shows", out)
        self.assertIn("SHOW Show: 3 files", out)
        self.assertIn("SHOW Crime: 2 files", out)
        self.assertEqual(self.fake.calls, [])
        self.assertFalse(self.out.exists())

    def test_build_writes_tmdb_and_matches_scripts_and_match_link_updates_them(self):
        from mlib.opener import match_link
        code, _, _ = self.run_main(str(self.root), "--out", str(self.out), "--api-key", "secret-key")
        self.assertEqual(code, 0)
        self.assertIn("secret-key", (self.out.parent / "library_cache" / "tmdb.js").read_text(encoding="utf-8"))
        self.assertEqual((self.out.parent / "library_cache" / "matches.js").read_text(encoding="utf-8"),
                         "window.FILMLIB_MATCHES={};\n")

        env = self.out.parent / ".env"
        env.write_text("TMDB_API_KEY=secret-key\n", encoding="utf-8")
        rel = "Crime/Unknown Thing (1971).mkv"
        code, _, err = self.run_main("--out", str(self.out), "--open", match_link("movie", 949, rel), env_files=[env])
        self.assertEqual(code, 0, err)
        self.assertIn('"Crime/Unknown Thing (1971).mkv": 949',
                      (self.out.parent / "overrides.json").read_text(encoding="utf-8"))
        self.assertIn('"Heat"', (self.out.parent / "library_cache" / "matches.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
