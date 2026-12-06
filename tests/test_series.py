import unittest
from pathlib import Path, PurePosixPath

from mlib.scan import VideoFile
from mlib.series import classify, norm_name, parse_episode, season_of_folder, show_name

ROOT = Path("E:/ANIMATION")


def files(*rels: str) -> list[VideoFile]:
    return [VideoFile(ROOT / rel, rel, 0.0) for rel in rels]


AEON = "AEON FLUX (1991-1995) - Complete Animated TV Series and 2005 Movie - 720p x264"
BEBOP = "Cowboy Bebop (1998) 720p (BrRip) DualAudio (English,Japanese) HD 1-26 Complete [KoTuWa] v2"
BONKAI = "[bonkai77] The Vision of Escaflowne + Movie [1080p] [DUAL-AUDIO] [x265] [HEVC] [AAC] [10bit]"
PWH = "[pwh] Escaflowne - Series, film & music (BD 1080p HEVC dual-audio)/The Vision of Escaflowne (1996 series)"
LDR1 = "Love, Death & Robots - Season 1 (2019) [1080p]"
LDR2 = "Love Death and Robots  Season 2 1080p NF WEBrip DDP5.1  D0ct0rLew[SEV]"
LDR3 = "Love.Death.and.Robots.S03.1080p.NF.WEBRip.DDP5.1.Atmos.x264-SMURF[rartv]"
GHIBLI = "[Omar Hidan] Studio Ghibli - Hayao Miyazaki Collection [BD720P] Sub(Ara,Jap,Eng,Fre)"
SUPERMAN = ("SUPERMAN Cartoons (1941-2008) - FOUR Complete Animated Series - 480p-720p x264/"
            "1. SHORTS (1941-43 - 480p DVDRip)/01. Fleischer Studios")


class ParseEpisodeTest(unittest.TestCase):
    def test_markers(self):
        cases = {
            "Aeon Flux - S02 E03 - Leisure, with Commentary (720p Upscale - DVDRip)": (2, 3),
            "Love, Death & Robots - S01E02 - Three Robots": (1, 2),
            "Love.Death.and.Robots.S03E01.Three.Robots.Exit.Strategies.1080p.NF.WEB-DL": (3, 1),
            "Twilight.of.the.Gods.S01E05.(NKIRI.COM)": (1, 5),
            "Aeon Flux - S00 E01 - Investigation The History Of Aeon Flux (480p - DVDRip)": (0, 1),
            "Show 2x07 Title": (2, 7),
            "[bonkai77].The.Vision.of.Escaflowne.Episode.01.Fateful.Confession.1080p.Dual.Audio.Bluray [B512C629]":
                (None, 1),
        }
        for stem, expected in cases.items():
            with self.subTest(stem=stem):
                self.assertEqual(parse_episode(stem), expected)

    def test_no_marker(self):
        for stem in ["[bonkai77].Escaflowne.The.Movie.1080p.Dual.Audio.Bluray [3DC74B3A]",
                     "Movie 1920x1080 cut", "01_Asteroid_Blues_720p", "Seven (1995)",
                     "Crusher.Joe.1983.1080p.BluRay.x264.AAC-[YTS.MX]", "Les Misérables (2012)"]:
            with self.subTest(stem=stem):
                self.assertIsNone(parse_episode(stem))


class NamesTest(unittest.TestCase):
    def test_show_name(self):
        cases = {
            AEON: ("AEON FLUX", 1991),
            BEBOP: ("Cowboy Bebop", 1998),
            LDR1: ("Love, Death & Robots", 2019),
            LDR2: ("Love Death and Robots", None),
            LDR3: ("Love Death and Robots", None),
            BONKAI: ("The Vision of Escaflowne", None),
            "The Vision of Escaflowne (1996 series)": ("The Vision of Escaflowne", 1996),
            "ROUGHNECKS": ("ROUGHNECKS", None),
            "Twilight.of.the.Gods.S01E01.(NKIRI.COM)": ("Twilight of the Gods", None),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(show_name(text), expected)

    def test_norm_name_merges_spellings(self):
        self.assertEqual(norm_name("Love, Death & Robots"), norm_name("Love Death and Robots"))
        self.assertEqual(norm_name("The Vision of Escaflowne"), "vision of escaflowne")

    def test_season_folders(self):
        self.assertEqual(season_of_folder("Season 2 (1992)"), 2)
        self.assertEqual(season_of_folder("S01"), 1)
        self.assertEqual(season_of_folder("Specials (XXXX)"), 0)
        self.assertIsNone(season_of_folder("Disc 2"))
        self.assertIs(season_of_folder("Movie (2005)"), False)
        self.assertIs(season_of_folder(LDR2), False)  # a show folder, not a season folder


class ClassifyTest(unittest.TestCase):
    def only_show(self, fs):
        movies, shows = classify(fs)
        self.assertEqual(len(shows), 1, [s.name for s in shows])
        return movies, shows[0]

    def test_season_folders_and_movie_inside_show(self):
        movies, show = self.only_show(files(
            f"{AEON}/Season 1 (1991)/Aeon Flux - S01 E01 - Pilot, with Commentary (720p Upscale - DVDRip).mp4",
            f"{AEON}/Season 3 (1995)/Aeon Flux - S03 E00 - Opening (720p Upscale - DVDRip).mp4",
            f"{AEON}/Specials (XXXX)/Aeon Flux - S00 E01 - Investigation (480p - DVDRip).mp4",
            f"{AEON}/Movie (2005)/Aeon Flux - The Movie (2005 - 720p BluRay).mp4",
        ))
        self.assertEqual((show.name, show.year, show.key), ("AEON FLUX", 1991, AEON))
        self.assertEqual([e.group for e in show.episodes], ["Season 1", "Season 3", "Specials"])
        self.assertEqual([PurePosixPath(m.rel).parent.name for m in movies], ["Movie (2005)"])

    def test_leading_numbers_need_three_files(self):
        _, show = self.only_show(files(*[f"{BEBOP}/{n:02d}_Ep_Name_720p_En_Jp_Cowboy_Bebop.mkv" for n in (1, 2, 3)]))
        self.assertEqual(show.name, "Cowboy Bebop")
        self.assertEqual([e.number for e in show.episodes], [1, 2, 3])
        self.assertEqual({e.group for e in show.episodes}, {"Episodes"})

        movies, shows = classify(files("Sci-Fi/12 Monkeys (1995) Gilliam, Terry.mp4",
                                       "Sci-Fi/28 Weeks Later (2007).mp4", "Sci-Fi/633 Squadron (1964).mp4",
                                       "Two/1 Pluto.mkv", "Two/2 Hydora.mkv"))
        self.assertEqual((len(movies), shows), (5, []))

    def test_numbered_names_with_years_stay_movies(self):
        movies, shows = classify(files(*[f"{SUPERMAN}/0{n}. Short {n} (1941 - 480p DVDRip).mp4" for n in (1, 2, 3)]))
        self.assertEqual((len(movies), shows), (3, []))

    def test_nested_numbered_folder_and_extra_join_outer_show(self):
        _, show = self.only_show(files(
            *[f"ROUGHNECKS/{n} Planet{n}.mkv" for n in (1, 2, 3)],
            *[f"ROUGHNECKS/7 Trackers (and clipshows)/clipshows/{n} Clip{n}.mkv" for n in (1, 2, 3)],
            "ROUGHNECKS/7 Trackers (and clipshows)/Trackers.mkv",
        ))
        self.assertEqual(show.key, "ROUGHNECKS")
        groups = [e.group for e in show.episodes]
        self.assertEqual(groups.count("Episodes"), 3)
        self.assertEqual(groups.count("7 Trackers (and clipshows) › clipshows"), 3)
        trackers = [e for e in show.episodes if e.file.rel.endswith("Trackers.mkv")]
        self.assertEqual([(e.number, e.group) for e in trackers], [(None, "7 Trackers (and clipshows)")])

    def test_one_show_from_three_folders(self):
        _, show = self.only_show(files(
            f"{LDR1}/Love, Death & Robots - S01E01 - Sonnie's Edge.mkv",
            f"{LDR2}/Love Death and Robots S02E01 Automated Customer Service 1080p NF WEBrip DDP5.1  D0ct0rLew[SEV].mkv",
            f"{LDR3}/Love.Death.and.Robots.S03E01.Three.Robots.Exit.Strategies.1080p.NF.WEB-DL.mkv",
        ))
        self.assertEqual(show.year, 2019)
        self.assertEqual(len(show.folders), 3)
        self.assertEqual([e.group for e in show.episodes], ["Season 1", "Season 2", "Season 3"])

    def test_running_number_before_marker_is_not_a_show_name(self):
        _, show = self.only_show(files(*[f"{BEBOP}/{n:02d}_Episode_{n}_720p.mkv" for n in (1, 2)]))
        self.assertEqual((show.name, [e.number for e in show.episodes]), ("Cowboy Bebop", [1, 2]))

    def test_loose_episodes_in_root(self):
        _, show = self.only_show(files(*[f"Twilight.of.the.Gods.S01E0{n}.(NKIRI.COM).mkv" for n in (1, 2)]))
        self.assertEqual((show.name, show.key), ("Twilight of the Gods", "::Twilight of the Gods"))

    def test_loose_episodes_in_section_folder_dont_take_its_name(self):
        _, show = self.only_show(files("Anime/Twilight.of.the.Gods.S01E01.mkv", "Anime/Twilight.of.the.Gods.S01E02.mkv"))
        self.assertEqual((show.name, show.key), ("Twilight of the Gods", "Anime::Twilight of the Gods"))

    def test_two_copies_of_one_show_and_its_movie(self):
        movies, show = self.only_show(files(
            f"{BONKAI}/[bonkai77].Escaflowne.The.Movie.1080p.Dual.Audio.Bluray [3DC74B3A].mkv",
            f"{BONKAI}/[bonkai77].The.Vision.of.Escaflowne.Episode.01.Fateful.Confession.1080p [B512C629].mkv",
            f"{PWH}/01 (DC) Fateful Confession .mkv",
            f"{PWH}/02 (DC) The Girl from the Mystic Moon .mkv",
            f"{PWH}/03 (DC) The Gallant Swordsman .mkv",
        ))
        self.assertEqual((show.name, show.year), ("The Vision of Escaflowne", 1996))
        self.assertEqual(len(movies), 1)
        self.assertEqual(sorted({e.group for e in show.episodes}),
                         ["The Vision of Escaflowne [bonkai77]", "The Vision of Escaflowne [pwh]"])

    def test_movie_collection_stays_movies(self):
        movies, shows = classify(files(
            f"{GHIBLI}/[Omar Hidan] Howl's Moving Castle [BD x264 720p AAC Sub(Ara,Jap,Eng,Fr)][B2ABCCD9].mkv",
            f"{GHIBLI}/[Omar Hidan] Porco Rosso 1992 [BD x264 1280×720 AAC Sub(Ara,Jap,Eng,Fre)][4489E1C3].mkv",
            f"{GHIBLI}/[Omar Hidan] Spirited Away [BD 720p x264 AAC Sub(Ara,Jap,Eng,Fre)][4B5D1CE4].mkv",
            "Samurai X/Trust & Betrayal (Directors Cut)/Samurai X - Trust & Betrayal (Directors Cut)   [DarkDream].mkv",
        ))
        self.assertEqual((len(movies), shows), (4, []))


class OverrideClassifyTest(unittest.TestCase):
    def setUp(self):
        from mlib.library import TvId
        self.TvId = TvId

    def test_tv_override_makes_a_folder_one_show(self):
        top = SUPERMAN.split("/")[0]
        movies, shows = classify(files(
            *[f"{SUPERMAN}/0{n}. Short {n} (1941 - 480p DVDRip).mp4" for n in (1, 2, 3)],
            f"{top}/Bonus.mp4",
        ), {top: self.TvId(1)})
        self.assertEqual(movies, [])
        self.assertEqual(len(shows), 1)
        show = shows[0]
        self.assertEqual((show.key, show.name, show.year), (top, "SUPERMAN Cartoons", 1941))
        self.assertEqual([e.number for e in show.episodes], [None, 1, 2, 3])
        self.assertEqual(show.episodes[1].group, "1. SHORTS (1941-43 - 480p DVDRip) › 01. Fleischer Studios")

    def test_movie_override_beats_episode_marker(self):
        rel = "Twilight.of.the.Gods.S01E01.mkv"
        movies, shows = classify(files(rel, "Twilight.of.the.Gods.S01E02.mkv"), {rel: 42})
        self.assertEqual([m.rel for m in movies], [rel])
        self.assertEqual(len(shows[0].episodes), 1)

    def test_file_override_inside_forced_show(self):
        movies, shows = classify(files("ROUGHNECKS/1 Pluto.mkv", "ROUGHNECKS/Movie.mkv"),
                                 {"ROUGHNECKS": self.TvId(9), "ROUGHNECKS/Movie.mkv": 3})
        self.assertEqual([m.rel for m in movies], ["ROUGHNECKS/Movie.mkv"])
        self.assertEqual([e.file.rel for e in shows[0].episodes], ["ROUGHNECKS/1 Pluto.mkv"])

    def test_null_override_does_not_change_classification(self):
        fs = files(*[f"{BEBOP}/{n:02d}_Ep_Name.mkv" for n in (1, 2, 3)])
        self.assertEqual(classify(fs, {BEBOP: None})[1][0].key, BEBOP)

    def test_three_copies_labelled_once(self):
        _, shows = classify(files(*[f"[{g}] Show X/{n:02d} Name.mkv" for g in ("a", "b", "c") for n in (1, 2, 3)]))
        self.assertEqual(sorted({e.group for e in shows[0].episodes}), ["Show X [a]", "Show X [b]", "Show X [c]"])


if __name__ == "__main__":
    unittest.main()
