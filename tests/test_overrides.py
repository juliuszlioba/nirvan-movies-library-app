import json
import tempfile
import unittest
from pathlib import Path

from mlib import overrides
from mlib.library import Cache, load_overrides
from mlib.tmdb import TmdbClient
from tests.fakes import BEBOP, HEAT, FakeTmdb


class OverridesPersistenceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)
        self.fake = FakeTmdb(movies={949: {**HEAT, "genres": [{"name": "Crime"}, {"name": "Science Fiction"}]}},
                             shows={30991: {**BEBOP, "genres": [{"name": "Action & Adventure"}]}})
        self.client = TmdbClient("k", self.fake, sleep=lambda _: None)

    def test_apply_movie_match_updates_overrides_cache_poster_and_script(self):
        rel = "Crime/Heat (1995).mp4"
        patch = overrides.apply_match(self.home, "movie", 949, rel, client=self.client)
        self.assertIsNotNone(patch)
        self.assertEqual(patch["title"], "Heat")
        self.assertEqual(patch["year"], 1995)
        self.assertEqual(patch["imdb_id"], "tt0113277")
        self.assertEqual(patch["genres"], ["Crime", "Sci-Fi"])
        self.assertEqual(patch["poster"], "library_cache/posters/949.jpg")

        self.assertEqual(load_overrides(self.home / "overrides.json"), {rel: 949})
        self.assertTrue((self.home / "library_cache" / "posters" / "949.jpg").exists())
        cached = Cache(self.home / "library_cache").get(rel)
        self.assertEqual(cached["tmdb_id"], 949)
        self.assertTrue(cached["override"])

        js = (self.home / "library_cache" / "matches.js").read_text(encoding="utf-8")
        self.assertTrue(js.startswith("window.FILMLIB_MATCHES="))
        payload = json.loads(js[len("window.FILMLIB_MATCHES="):-2])
        self.assertEqual(payload[f"movie:{rel}"]["tmdb_id"], 949)

    def test_apply_tv_match_writes_tv_prefix_and_tv_poster(self):
        key = "Anime/Cowboy Bebop (1998)"
        patch = overrides.apply_match(self.home, "tv", 30991, key, client=self.client)
        self.assertEqual(patch["title"], "Cowboy Bebop")
        self.assertEqual(patch["kind"], "tv")
        self.assertEqual(patch["poster"], "library_cache/posters/tv-30991.jpg")
        raw = json.loads((self.home / "overrides.json").read_text(encoding="utf-8"))
        self.assertEqual(raw[key], "tv:30991")
        self.assertTrue((self.home / "library_cache" / "posters" / "tv-30991.jpg").exists())
        cached = Cache(self.home / "library_cache").get(f"tv::{key}")
        self.assertEqual(cached["tmdb_id"], 30991)
        self.assertTrue(cached["override"])

    def test_mark_none_and_reset(self):
        rel = "Crime/Fan Edit.mkv"
        overrides.apply_match(self.home, "movie", 949, rel, client=self.client)
        overrides.apply_match(self.home, "movie", "none", rel, client=self.client)
        raw = json.loads((self.home / "overrides.json").read_text(encoding="utf-8"))
        self.assertIsNone(raw[rel])
        self.assertEqual(Cache(self.home / "library_cache").get(rel)["status"], "unmatched")
        matches = json.loads((self.home / "library_cache" / "matches.json").read_text(encoding="utf-8"))
        self.assertIsNone(matches[f"movie:{rel}"])

        overrides.apply_match(self.home, "movie", "reset", rel, client=self.client)
        raw = json.loads((self.home / "overrides.json").read_text(encoding="utf-8"))
        self.assertNotIn(rel, raw)
        self.assertIsNone(Cache(self.home / "library_cache").get(rel))
        matches = json.loads((self.home / "library_cache" / "matches.json").read_text(encoding="utf-8"))
        self.assertNotIn(f"movie:{rel}", matches)

    def test_replaces_backslash_duplicate_and_works_offline(self):
        (self.home / "overrides.json").write_text(r'{"Crime\\Heat.mp4": 1}', encoding="utf-8")
        patch = overrides.apply_match(self.home, "movie", 949, "Crime/Heat.mp4", client=None)
        self.assertIsNone(patch)
        raw = json.loads((self.home / "overrides.json").read_text(encoding="utf-8"))
        self.assertEqual(raw, {"Crime/Heat.mp4": 949})

    def test_tmdb_script_and_clear_matches_are_script_safe(self):
        overrides.write_tmdb_script(self.home, "abc</script>xyz")
        js = (self.home / "library_cache" / "tmdb.js").read_text(encoding="utf-8")
        self.assertNotIn("</script>", js)
        self.assertIn(r"<\/script>", js)
        overrides.clear_matches(self.home)
        self.assertEqual((self.home / "library_cache" / "matches.js").read_text(encoding="utf-8"),
                         "window.FILMLIB_MATCHES={};\n")

    def test_rejects_bad_arguments(self):
        for args in [("other", 1, "a/b.mp4"), ("movie", 0, "a/b.mp4"), ("movie", -5, "a/b.mp4"),
                     ("movie", "bad", "a/b.mp4"), ("movie", 1, ""), ("movie", 1, "a\nb.mp4")]:
            with self.assertRaises(ValueError):
                overrides.apply_match(self.home, *args)


if __name__ == "__main__":
    unittest.main()
