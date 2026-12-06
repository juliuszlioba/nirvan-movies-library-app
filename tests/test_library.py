import json
import tempfile
import unittest
import urllib.error
from pathlib import Path

from mlib.library import Cache, TvId, load_overrides, merge_same_show, resolve_all, resolve_shows
from mlib.scan import VideoFile
from mlib.tmdb import TmdbClient
from mlib.series import Episode, Show
from tests.fakes import BEBOP, HEAT, FakeTmdb

REL = "Crime/Crime [1990's]/Heat (1995) Mann, Michael [1080p].mp4"


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.cache_dir = self.dir / "library_cache"
        self.fake = FakeTmdb(movies={949: HEAT, 603: {"title": "The Matrix", "release_date": "1999-03-30"}},
                             searches={("Heat", 1995): [949]})
        self.client = TmdbClient("k", self.fake, lambda s: None)
        self.logs: list[str] = []

    def tearDown(self):
        self._tmp.cleanup()

    def video(self, rel=REL):
        return VideoFile(Path("E:/FILM", rel), rel, 1.0)

    def resolve(self, files=None, overrides=None, refresh=False):
        cache = Cache(self.cache_dir)
        return resolve_all(files or [self.video()], self.client, cache, overrides or {}, refresh,
                           self.logs.append), cache

    def test_matches_and_downloads_poster_once(self):
        res, _ = self.resolve()
        info = res[REL]
        self.assertEqual((info.tmdb_id, info.imdb_id), (949, "tt0113277"))
        self.assertEqual(info.poster, "library_cache/posters/949.jpg")
        self.assertTrue((self.cache_dir / "posters" / "949.jpg").exists())
        self.fake.calls.clear()
        res, _ = self.resolve()
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(res[REL].poster, "library_cache/posters/949.jpg")

    def test_refresh_fetches_again(self):
        self.resolve()
        self.fake.calls.clear()
        self.resolve(refresh=True)
        self.assertTrue(self.fake.urls("/search/movie"))

    def test_network_failure_not_cached(self):
        other = self.video("Crime/Other (2000).mp4")
        self.fake.fail = [urllib.error.URLError("down")] * 3
        res, cache = self.resolve(files=[self.video(), other])
        self.assertIsNone(res[REL])
        self.assertIsNone(cache.get(REL))
        self.assertEqual(cache.get(other.rel), {"status": "unmatched"})
        saved = json.loads((self.cache_dir / "cache.json").read_text(encoding="utf-8"))
        self.assertIn(other.rel, saved)
        self.assertTrue(any("retry next run" in line for line in self.logs))

    def test_refresh_failure_keeps_cached_match(self):
        self.resolve()
        self.fake.fail = [urllib.error.URLError("down")] * 3
        res, cache = self.resolve(refresh=True)
        self.assertEqual(res[REL].tmdb_id, 949)
        self.assertEqual(cache.get(REL)["tmdb_id"], 949)

    def test_unknown_override_id_not_refetched(self):
        res, _ = self.resolve(overrides={REL: 404404})
        self.assertIsNone(res[REL])
        self.fake.calls.clear()
        self.resolve(overrides={REL: 404404})
        self.assertEqual(self.fake.calls, [])

    def test_unmatched_is_cached(self):
        rel = "Crime/Nothing (2001).mp4"
        res, cache = self.resolve(files=[self.video(rel)])
        self.assertIsNone(res[rel])
        self.assertEqual(cache.get(rel)["status"], "unmatched")
        self.fake.calls.clear()
        self.resolve(files=[self.video(rel)])
        self.assertEqual(self.fake.calls, [])

    def test_override_file_and_folder(self):
        res, _ = self.resolve(overrides={REL: 603})
        self.assertEqual(res[REL].tmdb_id, 603)
        self.assertEqual(self.fake.urls("/search/movie"), [])
        # file key wins over folder key
        res, _ = self.resolve(overrides={"Crime/Crime [1990's]": 949, REL: 603})
        self.assertEqual(res[REL].tmdb_id, 603)

    def test_folder_override(self):
        res, _ = self.resolve(overrides={"Crime/Crime [1990's]": 603})
        self.assertEqual(res[REL].tmdb_id, 603)

    def test_null_override_and_change_refetches(self):
        res, _ = self.resolve()
        self.assertEqual(res[REL].tmdb_id, 949)
        self.fake.calls.clear()
        res, _ = self.resolve(overrides={REL: None})
        self.assertIsNone(res[REL])
        self.assertEqual(self.fake.calls, [])
        res, _ = self.resolve(overrides={REL: 603})
        self.assertEqual(res[REL].tmdb_id, 603)
        res, _ = self.resolve()  # override removed -> normal search again
        self.assertEqual(res[REL].tmdb_id, 949)

    def test_prune_removes_missing_files(self):
        _, cache = self.resolve()
        cache.put("old.mp4", {"status": "unmatched"})
        cache.save()
        _, cache = self.resolve()
        self.assertIsNone(cache.get("old.mp4"))

    def test_genres_cached_and_backfilled_once(self):
        self.fake.movies[949] = {**HEAT, "genres": [{"name": "Crime"}, {"name": "Drama"}]}
        res, cache = self.resolve()
        self.assertEqual(res[REL].genres, ["Crime", "Drama"])
        # An entry cached before genres were stored gets them on the next run, with one details call.
        entry = dict(cache.get(REL)); del entry["genres"]
        cache.put(REL, entry); cache.save()
        self.fake.calls.clear()
        res, cache = self.resolve()
        self.assertEqual(res[REL].genres, ["Crime", "Drama"])
        self.assertEqual(self.fake.urls("/search/movie"), [])
        self.assertEqual(len(self.fake.urls("/movie/949")), 1)
        self.fake.calls.clear()
        self.resolve()
        self.assertEqual(self.fake.calls, [])

    def test_genre_backfill_network_failure_keeps_entry(self):
        _, cache = self.resolve()
        entry = dict(cache.get(REL)); del entry["genres"]
        cache.put(REL, entry); cache.save()
        self.fake.fail = [urllib.error.URLError("down")] * 3
        res, cache = self.resolve()
        self.assertEqual(res[REL].tmdb_id, 949)
        self.assertNotIn("genres", cache.get(REL))

    def test_no_poster_path(self):
        self.fake.movies[949] = {**HEAT, "poster_path": None}
        res, _ = self.resolve()
        self.assertIsNone(res[REL].poster)


class CacheAndOverridesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_cache_roundtrip_unicode(self):
        c = Cache(self.dir / "c")
        c.put("x.mp4", {"status": "matched", "title": "악마를 보았다"})
        c.save()
        self.assertEqual(Cache(self.dir / "c").get("x.mp4")["title"], "악마를 보았다")

    def test_load_overrides(self):
        p = self.dir / "overrides.json"
        self.assertEqual(load_overrides(p), {})
        p.write_text('{"A\\\\b.mp4": 5, "C/": null}', encoding="utf-8")
        self.assertEqual(load_overrides(p), {"A/b.mp4": 5, "C": None})
        p.write_text("{oops", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_overrides(p)
        p.write_text('{"a": "603"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            load_overrides(p)
        p.write_text('{"a": "tv:7", "b": " movie:8 ", "c": "tv:"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            load_overrides(p)
        p.write_text('{"a": "tv:7", "b": "movie:8"}', encoding="utf-8")
        ov = load_overrides(p)
        self.assertEqual(ov, {"a": 7, "b": 8})
        self.assertIsInstance(ov["a"], TvId)
        self.assertNotIsInstance(ov["b"], TvId)


BEBOP_DIR = "Anime/Cowboy Bebop (1998) 720p"


def bebop_show(n=2, key=BEBOP_DIR, name="Cowboy Bebop", year=1998):
    eps = [Episode(VideoFile(Path("E:/A", f"{key}/{i:02d}_Ep.mkv"), f"{key}/{i:02d}_Ep.mkv", 1.0),
                   None, i, "Episodes") for i in range(1, n + 1)]
    return Show(key, name, year, [key], eps)


class ResolveShowsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cache_dir = Path(self._tmp.name) / "library_cache"
        self.fake = FakeTmdb(movies={30991: HEAT}, searches={("Heat", 1995): [30991]},
                             shows={30991: BEBOP, 5: {"name": "Other", "first_air_date": "2001-01-01"}},
                             tv_searches={("Cowboy Bebop", 1998): [30991]})
        self.client = TmdbClient("k", self.fake, lambda s: None)
        self.logs: list[str] = []

    def tearDown(self):
        self._tmp.cleanup()

    def resolve(self, shows=None, overrides=None, refresh=False):
        cache = Cache(self.cache_dir)
        return resolve_shows(shows or [bebop_show()], self.client, cache, overrides or {}, refresh,
                             self.logs.append), cache

    def test_one_lookup_per_show_and_tv_poster_name(self):
        res, cache = self.resolve()
        info = res[BEBOP_DIR]
        self.assertEqual((info.kind, info.tmdb_id, info.seasons), ("tv", 30991, 1))
        self.assertEqual(info.poster, "library_cache/posters/tv-30991.jpg")
        self.assertEqual(cache.get("tv::" + BEBOP_DIR)["kind"], "tv")
        self.assertEqual(len(self.fake.urls("/search/tv")), 1)
        self.fake.calls.clear()
        res, _ = self.resolve([bebop_show(n=5)])  # new episodes: no new lookup
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(res[BEBOP_DIR].tmdb_id, 30991)

    def test_movie_and_show_with_the_same_id_keep_separate_posters(self):
        self.resolve()
        movie = VideoFile(Path("E:/FILM", REL), REL, 1.0)
        res = resolve_all([movie], self.client, Cache(self.cache_dir), {}, False, self.logs.append)
        self.assertEqual(res[REL].poster, "library_cache/posters/30991.jpg")
        self.assertTrue((self.cache_dir / "posters" / "tv-30991.jpg").exists())
        self.assertTrue((self.cache_dir / "posters" / "30991.jpg").exists())

    def test_folder_override_and_change(self):
        res, _ = self.resolve(overrides={BEBOP_DIR: TvId(5)})
        self.assertEqual(res[BEBOP_DIR].title, "Other")
        res, _ = self.resolve(overrides={BEBOP_DIR: TvId(30991)})
        self.assertEqual(res[BEBOP_DIR].poster, "library_cache/posters/tv-30991.jpg")
        res, _ = self.resolve(overrides={BEBOP_DIR: TvId(30991)})  # from the cache this time
        self.assertEqual(res[BEBOP_DIR].poster, "library_cache/posters/tv-30991.jpg")
        self.assertIs(type(res[BEBOP_DIR].tmdb_id), int)
        self.assertFalse(self.fake.urls("/search/tv"))
        res, _ = self.resolve(overrides={"Anime": None})  # null on a parent folder: no match
        self.assertIsNone(res[BEBOP_DIR])
        res, _ = self.resolve()
        self.assertEqual(res[BEBOP_DIR].tmdb_id, 30991)

    def test_override_on_loose_show_key(self):
        show = bebop_show(key="Anime::Cowboy Bebop")
        res, _ = self.resolve([show], overrides={"Anime::Cowboy Bebop": TvId(5)})
        self.assertEqual(res["Anime::Cowboy Bebop"].tmdb_id, 5)

    def test_movie_override_on_parent_folder_is_ignored_for_shows(self):
        res, _ = self.resolve(overrides={"Anime": 949})
        self.assertEqual(res[BEBOP_DIR].tmdb_id, 30991)

    def test_network_failure_not_cached(self):
        self.fake.fail = [urllib.error.URLError("down")] * 3
        res, cache = self.resolve()
        self.assertIsNone(res[BEBOP_DIR])
        self.assertIsNone(cache.get("tv::" + BEBOP_DIR))

    def test_prune_keeps_the_other_kind(self):
        movie = VideoFile(Path("E:/FILM", REL), REL, 1.0)
        resolve_all([movie], self.client, Cache(self.cache_dir), {}, False, self.logs.append)
        _, cache = self.resolve()
        self.assertIsNotNone(cache.get(REL))  # resolve_shows leaves movie entries alone
        resolve_all([movie], self.client, Cache(self.cache_dir), {}, False, self.logs.append)
        cache = Cache(self.cache_dir)
        self.assertIsNotNone(cache.get("tv::" + BEBOP_DIR))  # and resolve_all leaves shows alone
        resolve_shows([], self.client, cache, {}, False, self.logs.append)
        self.assertIsNone(Cache(self.cache_dir).get("tv::" + BEBOP_DIR))
        self.assertIsNotNone(Cache(self.cache_dir).get(REL))

    def test_merge_same_show(self):
        a, b = bebop_show(2), bebop_show(1, key="Other/Bebop copy", name="Bebop")
        c = bebop_show(1, key="Third", name="Third")
        infos, _ = self.resolve([a])
        merged = merge_same_show([a, b, c], {a.key: infos[a.key], b.key: infos[a.key], c.key: None})
        self.assertEqual([s.key for s in merged], [a.key, c.key])
        self.assertEqual(len(merged[0].episodes), 3)
        self.assertEqual(merged[0].folders, [a.key, b.key])


if __name__ == "__main__":
    unittest.main()


class OldCacheEntryTest(unittest.TestCase):
    def test_entry_without_kind_is_a_movie(self):
        from mlib.library import _entry_to_info
        info = _entry_to_info({"status": "matched", "tmdb_id": 949, "title": "Heat", "year": 1995,
                               "overview": "", "imdb_id": None, "poster_path": None})
        self.assertEqual((info.kind, info.seasons), ("movie", None))
