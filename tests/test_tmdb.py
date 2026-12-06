import unittest
import urllib.error

from mlib.parse import ParsedName
from mlib.tmdb import MovieInfo, TmdbAuthError, TmdbClient, TmdbUnavailable, lookup
from tests.fakes import HEAT, FakeTmdb, http_error


class ClientTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeTmdb(movies={949: HEAT}, searches={("Heat", 1995): [949]})
        self.sleeps: list[float] = []
        self.client = TmdbClient("abc123", self.fake, self.sleeps.append)

    def test_v3_key_sent_as_query_param(self):
        self.client.search("Heat", 1995)
        url, headers = self.fake.calls[0]
        self.assertIn("api_key=abc123", url)
        self.assertNotIn("Authorization", headers)

    def test_v4_token_sent_as_bearer(self):
        TmdbClient("eyJhbGciOi.token", self.fake).search("Heat", 1995)
        url, headers = self.fake.calls[0]
        self.assertEqual(headers["Authorization"], "Bearer eyJhbGciOi.token")
        self.assertNotIn("api_key", url)

    def test_search_passes_year(self):
        self.assertEqual([r["id"] for r in self.client.search("Heat", 1995)], [949])
        url = self.fake.calls[0][0]
        for part in ("query=Heat", "primary_release_year=1995", "include_adult=false"):
            self.assertIn(part, url)
        self.client.search("Heat", 1995, primary=False)
        self.assertIn("&year=1995", self.fake.calls[1][0])
        self.client.search("Heat", None)
        self.assertNotIn("year=", self.fake.calls[2][0])

    def test_details_maps_fields(self):
        self.assertEqual(self.client.details(949),
                         MovieInfo(949, "Heat", 1995, "A heist.", "tt0113277", "/heat.jpg"))
        self.fake.movies[1] = {"title": "X", "release_date": "", "overview": None,
                               "imdb_id": "", "poster_path": None}
        self.assertEqual(self.client.details(1), MovieInfo(1, "X", None, "", None, None))

    def test_genres_use_imdb_names(self):
        self.fake.movies[2] = {"title": "Y", "genres": [{"id": 878, "name": "Science Fiction"},
                                                        {"id": 18, "name": "Drama"}, {"id": 10770, "name": "TV Movie"}]}
        self.assertEqual(self.client.details(2).genres, ["Sci-Fi", "Drama"])
        self.fake.shows[3] = {"name": "Z", "genres": [{"name": "Sci-Fi & Fantasy"}, {"name": "Action & Adventure"},
                                                      {"name": "Animation"}, {"name": "Fantasy"}]}
        self.assertEqual(self.client.tv_details(3).genres, ["Sci-Fi", "Fantasy", "Action", "Adventure", "Animation"])

    def test_429_waits_and_retries(self):
        self.fake.fail = [http_error(429, "2")]
        self.assertEqual(self.client.search("Heat", 1995)[0]["id"], 949)
        self.assertEqual(self.sleeps, [2.0])

    def test_three_failures_raise_unavailable(self):
        self.fake.fail = [http_error(429), urllib.error.URLError("down"), http_error(503)]
        with self.assertRaises(TmdbUnavailable):
            self.client.search("Heat", 1995)

    def test_garbage_response_is_unavailable(self):
        client = TmdbClient("k", lambda url, headers: b"<html>captive portal</html>", self.sleeps.append)
        with self.assertRaises(TmdbUnavailable):
            client.search("Heat", 1995)

    def test_incomplete_read_is_retried(self):
        import http.client
        self.fake.fail = [http.client.IncompleteRead(b"")]
        self.assertEqual(self.client.search("Heat", 1995)[0]["id"], 949)

    def test_401_raises_auth_error_without_retry(self):
        self.fake.fail = [http_error(401)]
        with self.assertRaises(TmdbAuthError):
            self.client.search("Heat", 1995)
        self.assertEqual(self.sleeps, [])


class LookupTest(unittest.TestCase):
    def test_falls_back_through_candidates(self):
        fake = FakeTmdb(movies={7: {"title": "Lost Bullet"}}, searches={("Lost Bullet", 2020): [7]})
        info = lookup(ParsedName(["Balle perdue", "Lost Bullet"], 2020), TmdbClient("k", fake))
        self.assertEqual(info.tmdb_id, 7)
        self.assertEqual(len(fake.urls("/search/movie")), 2)

    def test_retries_without_year_exact_title_only(self):
        fake = FakeTmdb(movies={949: HEAT, 607: {"title": "Men in Black", "release_date": "1997-07-02"}},
                        searches={("Heat", None): [949], ("Men", None): [607]})
        # file year typo: still found when the title matches exactly
        self.assertEqual(lookup(ParsedName(["Heat"], 1994), TmdbClient("k", fake)).tmdb_id, 949)
        # "Men" (2022) must not become "Men in Black"
        self.assertIsNone(lookup(ParsedName(["Men"], 2022), TmdbClient("k", fake)))
        self.assertIsNone(lookup(ParsedName(["Nothing"], 1994), TmdbClient("k", fake)))

    def test_any_release_date_search_used_before_dropping_year(self):
        fake = FakeTmdb(movies={1: {"title": "The Golem", "release_date": "2018-02-01"}},
                        searches={("The Golem", 2019, "any"): [1]})
        self.assertEqual(lookup(ParsedName(["The Golem"], 2019), TmdbClient("k", fake)).tmdb_id, 1)

    def test_prefers_exact_title_then_closest_year(self):
        fake = FakeTmdb(movies={10: {"title": "The Limehouse Golem", "release_date": "2016-09-10"},
                                11: {"title": "The Golem", "release_date": "2018-02-01"},
                                12: {"title": "Robin Hood", "release_date": "1973-11-08"},
                                13: {"title": "Robin Hood", "release_date": "1991-05-13"}},
                        searches={("The Golem", 2018): [10, 11], ("Robin Hood", 1991): [12, 13]})
        client = TmdbClient("k", fake)
        self.assertEqual(lookup(ParsedName(["The Golem"], 2018), client).tmdb_id, 11)
        self.assertEqual(lookup(ParsedName(["Robin Hood"], 1991), client).tmdb_id, 13)

    def test_exact_match_any_pass_beats_loose_match(self):
        # "Getaway, The (1995)": the 1995 search only finds a loosely related short;
        # the real film (1994) is found by the yearless exact pass.
        fake = FakeTmdb(movies={1: {"title": 'The Adventures of Captain Buzz Cheeply in "A Clean Getaway"',
                                    "release_date": "1995-01-01"},
                                2: {"title": "The Getaway", "release_date": "1994-02-11"},
                                3: {"title": "The Getaway", "release_date": "1972-12-13"}},
                        searches={("The Getaway", 1995): [1], ("The Getaway", None): [3, 2]})
        self.assertEqual(lookup(ParsedName(["The Getaway"], 1995), TmdbClient("k", fake)).tmdb_id, 2)

    def test_loose_match_used_last(self):
        fake = FakeTmdb(movies={5: {"title": "Guy Ritchie's The Covenant", "release_date": "2023-04-19"}},
                        searches={("The Covenant", 2023): [5]})
        self.assertEqual(lookup(ParsedName(["The Covenant"], 2023), TmdbClient("k", fake)).tmdb_id, 5)

    def test_same_year_similar_title_beats_yearless_exact(self):
        # "Dune—Part 2 (2024)": candidates "Dune: Part 2", "Dune"
        fake = FakeTmdb(movies={1: {"title": "Dune: Part Two", "release_date": "2024-02-27"},
                                2: {"title": "Dune", "release_date": "2021-09-15"}},
                        searches={("Dune: Part 2", 2024): [1], ("Dune", 2024): [1], ("Dune", None): [2]})
        self.assertEqual(lookup(ParsedName(["Dune: Part 2", "Dune"], 2024), TmdbClient("k", fake)).tmdb_id, 1)

    def test_rerelease_in_file_year_not_accepted_as_exact(self):
        fake = FakeTmdb(movies={1: {"title": "Dune: Part Two", "release_date": "2024-02-27"},
                                2: {"title": "Dune", "release_date": "2021-09-15"}},
                        searches={("Dune: Part 2", 2024): [1], ("Dune", 2024, "any"): [2]})
        self.assertEqual(lookup(ParsedName(["Dune: Part 2", "Dune"], 2024), TmdbClient("k", fake)).tmdb_id, 1)

    def test_top_same_year_result_is_last_resort(self):
        fake = FakeTmdb(movies={11: {"title": "Star Wars", "release_date": "1977-05-25"},
                                12: {"title": "Star Wars IV - A New Hope", "release_date": "1990-01-01"}},
                        searches={("Star Wars IV - A New Hope", 1977): [11],
                                  ("Star Wars IV - A New Hope", None): [12]})
        info = lookup(ParsedName(["Star Wars IV - A New Hope"], 1977), TmdbClient("k", fake))
        # the yearless exact namesake (1990) still wins over the loose same-year result
        self.assertEqual(info.tmdb_id, 12)
        fake.searches.pop(("Star Wars IV - A New Hope", None))
        info = lookup(ParsedName(["Star Wars IV - A New Hope"], 1977), TmdbClient("k", fake))
        self.assertEqual(info.tmdb_id, 11)

    def test_no_year_uses_top_result(self):
        fake = FakeTmdb(movies={9: {"title": "Samurai II: Duel at Ichijoji Temple", "release_date": "1955-01-03"}},
                        searches={("Samurai II - Musashi Miyamoto 2", None): [9]})
        info = lookup(ParsedName(["Samurai II - Musashi Miyamoto 2"], None), TmdbClient("k", fake))
        self.assertEqual(info.tmdb_id, 9)

    def test_exact_ignores_spacing_and_accents(self):
        fake = FakeTmdb(movies={1: {"title": "The Texas Chain Saw Massacre", "release_date": "1974-10-01"},
                                2: {"title": "Scheherazade", "release_date": "1963-01-01"}},
                        searches={("The Texas Chainsaw Massacre", 1974): [1], ("Shéhérazade", 1963): [2]})
        client = TmdbClient("k", fake)
        self.assertEqual(lookup(ParsedName(["The Texas Chainsaw Massacre"], 1974), client).tmdb_id, 1)
        self.assertEqual(lookup(ParsedName(["Shéhérazade"], 1963), client).tmdb_id, 2)

    def test_missing_details_is_no_match(self):
        fake = FakeTmdb(searches={("Ghost", None): [404404]})
        self.assertIsNone(lookup(ParsedName(["Ghost"], None), TmdbClient("k", fake)))


if __name__ == "__main__":
    unittest.main()


class TvTest(unittest.TestCase):
    def setUp(self):
        from tests.fakes import BEBOP
        self.fake = FakeTmdb(shows={30991: BEBOP})
        self.client = TmdbClient("k", self.fake, lambda s: None)

    def search_tv(self, query, year, ids):
        self.fake.tv_searches[(query, year)] = ids

    def test_search_tv_passes_first_air_year(self):
        self.search_tv("Cowboy Bebop", 1998, [30991])
        self.assertEqual([r["id"] for r in self.client.search_tv("Cowboy Bebop", 1998)], [30991])
        self.assertIn("/search/tv", self.fake.calls[0][0])
        self.assertIn("first_air_date_year=1998", self.fake.calls[0][0])
        self.client.search_tv("Cowboy Bebop", None)
        self.assertNotIn("first_air_date_year", self.fake.calls[1][0])

    def test_tv_details_maps_fields(self):
        info = self.client.tv_details(30991)
        self.assertEqual(info, MovieInfo(30991, "Cowboy Bebop", 1998, "Bounty hunters.", "tt0213338", "/bebop.jpg",
                                         kind="tv", seasons=1, episode_total=26))  # specials not counted
        self.assertIn("append_to_response=external_ids", self.fake.calls[0][0])

    def test_tv_details_without_optional_fields(self):
        self.fake.shows[5] = {"name": "", "original_name": "Orig", "first_air_date": "", "overview": None,
                              "poster_path": None, "number_of_seasons": 2, "number_of_episodes": 20}
        self.assertEqual(self.client.tv_details(5),
                         MovieInfo(5, "Orig", None, "", None, None, kind="tv", seasons=2, episode_total=20))

    def test_tv_details_404(self):
        from mlib.tmdb import TmdbNotFound
        with self.assertRaises(TmdbNotFound):
            self.client.tv_details(1)

    def lookup(self, titles, year=None):
        from mlib.tmdb import lookup_tv
        info = lookup_tv(ParsedName(titles, year), self.client)
        return info and info.tmdb_id

    def test_exact_name_in_year(self):
        self.search_tv("Cowboy Bebop", 1998, [30991])
        self.assertEqual(self.lookup(["Cowboy Bebop"], 1998), 30991)
        self.assertEqual(len(self.fake.urls("/search/tv")), 1)

    def test_season_year_falls_back_to_no_year(self):
        # "Love, Death & Robots - Season 3 (2022)": the show first aired in 2019.
        self.fake.shows[86831] = {"name": "Love, Death & Robots", "first_air_date": "2019-03-15"}
        self.search_tv("Love Death and Robots", None, [86831])
        self.assertEqual(self.lookup(["Love Death and Robots"], 2022), 86831)

    def test_exact_name_closest_year_wins(self):
        self.fake.shows[1] = {"name": "Aeon Flux", "first_air_date": "2030-01-01"}
        self.fake.shows[2] = {"name": "Æon Flux", "first_air_date": "1991-11-30"}
        self.search_tv("AEON FLUX", None, [1, 2])
        self.assertEqual(self.lookup(["AEON FLUX"], 1991), 1)  # only #1 matches exactly
        self.fake.shows[1]["name"] = "Aeon Flux"
        self.fake.shows[2]["name"] = "Aeon Flux"
        self.assertEqual(self.lookup(["AEON FLUX"], 1991), 2)

    def test_similar_name(self):
        self.fake.shows[7] = {"name": "Unrelated Show", "first_air_date": "1999-01-01"}
        self.fake.shows[8] = {"name": "The Vision of Escaflowne", "first_air_date": "1996-04-02"}
        self.search_tv("Vision of Escaflowne", None, [7, 8])
        self.assertEqual(self.lookup(["Vision of Escaflowne"]), 8)

    def test_top_result_when_nothing_similar(self):
        self.fake.shows[9] = {"name": "Roughnecks: Starship Troopers Chronicles", "first_air_date": "1999-08-30"}
        self.search_tv("ROUGHNECKS", None, [9])
        self.assertEqual(self.lookup(["ROUGHNECKS"]), 9)

    def test_no_results(self):
        self.assertIsNone(self.lookup(["Nothing"], 2000))
