import unittest

from mlib.parse import parse_filename

CASES = [
    # stem, folder, primary, year, also-in-titles
    ("Accountant, The (2016) O'Connor, Gavin [1080p]", "Action & Thriller", "The Accountant", 2016, []),
    ("Leon, the Professional (1994) Besson, Luc", "x", "Leon, the Professional", 1994, []),
    ("Balle perdue [a.k.a. Lost Bullet] (2020) Guillaume, Pierret [720p]", "x", "Balle perdue", 2020, ["Lost Bullet"]),
    ("Scythian, The [a.k.a. Скиф a.k.a. Skif a.k.a. The Warrior] (2018) Mosafir, Rustam [1080p]", "x",
     "The Scythian", 2018, ["Скиф", "Skif", "The Warrior"]),
    ("Serbuan Maut [The Raid, Redemption] (2011) Evans, Gareth", "x", "Serbuan Maut", 2011, ["The Raid, Redemption"]),
    ("Kon, Satoshi (2006) Paprika [1080p]", "Kon, Satoshi", "Paprika", 2006, ["Kon, Satoshi"]),
    ("Saulnier, Jeremy (2024) Rebel Ridge [1080p]", "Action & Thriller", "Rebel Ridge", 2024, []),
    ("Killer, The—Girl Who Deserves to Die (2022) Choi, Jae-hoon [1080p]", "x",
     "The Killer: Girl Who Deserves to Die", 2022, ["The Killer"]),
    ("Atlantis--The Lost Empire (2001) Trousdale, Gary & Wise, Kirk [1080p]", "x", "Atlantis: The Lost Empire", 2001, []),
    ("Assault on Precinct 13 (2005) [1976 Remake] Richet, Jean-François [1080p]", "x", "Assault on Precinct 13", 2005, []),
    ("Memories [Anth.] (1995) Morimoto, Kōji [1080p]", "x", "Memories", 1995, []),
    ("Bon Cop, Bad Cop (2006), Canuel, Érik [720p]", "x", "Bon Cop, Bad Cop", 2006, []),
    ("Safe (2012) Yakin Boaz [1080p]", "x", "Safe", 2012, []),
    ("Mr Lonesome (2019) [1080p] [WEBRip] [YTS.MX]", "x", "Mr Lonesome", 2019, []),
    ("Yol.1982.(The.Road-Turkish).720p..x264-Classics", "x", "Yol", 1982, []),
    ("Some.Movie_Name.2010.1080p.BluRay.x264", "x", "Some Movie Name", 2010, []),
    ("movie", "Heat (1995)", "Heat", 1995, []),
    ("Nobody (2021) Naishuller, Ilya", "x", "Nobody", 2021, []),
    ("Fargo (1996) [Remastered] The Coen Brothers [1080p]", "x", "Fargo", 1996, []),
    ("Samurai Cop (1981) {Direct-to-Video} Shervan, Amir [1080p]", "x", "Samurai Cop", 1981, []),
    ("Umizaru [海猿] (2004) Hasumi, Eiichirō", "x", "Umizaru", 2004, ["海猿"]),
    ("BAC Nord [aka The Stronghold] (2020) Jimenez, Cédric", "x", "BAC Nord", 2020, ["The Stronghold"]),
    ("Battle for Sevastopol [a.ka. Битва за Севастополь] (2015) x, y", "x", "Battle for Sevastopol", 2015,
     ["Битва за Севастополь"]),
    ("빈집 a.k.a. Bin-jip [3-Iron] (2004) Kim, Ki-duk", "x", "빈집", 2004, ["Bin-jip", "3-Iron"]),
    ("Hagazussa--A Heathen's Curse {2017) Feigelfeld, Lukas", "x", "Hagazussa: A Heathen's Curse", 2017, []),
    ("Liquid Sky.1982.cd1", "x", "Liquid Sky", 1982, []),
    ("Blade.Runner.2049.2017.1080p", "x", "Blade Runner 2049", 2017, []),
    ("1917.2019.1080p", "x", "1917", 2019, []),
    ("2001.A.Space.Odyssey.1968.720p", "x", "2001 A Space Odyssey", 1968, []),
    ("Miyamoto.Musashi.6.Swords.Of.Death.1971.Unfinished.eng sub", "x", "Miyamoto Musashi 6 Swords Of Death", 1971, []),
]


class ParseFilenameTest(unittest.TestCase):
    def test_cases(self):
        for stem, folder, primary, year, also in CASES:
            with self.subTest(stem=stem):
                p = parse_filename(stem, folder)
                self.assertEqual(p.titles[0], primary)
                self.assertEqual(p.year, year)
                for t in also:
                    self.assertIn(t, p.titles)
                self.assertEqual(len(p.titles), len(set(p.titles)))

    def test_director_first_keeps_folder_title_last(self):
        p = parse_filename("Kon, Satoshi (2006) Paprika [1080p]", "Kon, Satoshi")
        self.assertEqual(p.titles[-1], "Kon, Satoshi")

    def test_tag_brackets_not_candidates(self):
        p = parse_filename("Memories [Anth.] (1995) Morimoto, Kōji [1080p]", "x")
        self.assertNotIn("Anth.", p.titles)
        p = parse_filename("Seven Chances (1925) [Silent Film] Keaton, Buster [1080p]", "x")
        self.assertEqual(p.titles, ["Seven Chances"])
        for tag in ("Extended 131 minute Composite", "Direct-to-Video", "Unrated", "Dubbed"):
            p = parse_filename(f"Manhunter [{tag}] (1986) Mann, Michael", "x")
            self.assertEqual(p.titles, ["Manhunter"])

    def test_no_year(self):
        p = parse_filename("Some Film", "x")
        self.assertEqual((p.titles[0], p.year), ("Some Film", None))


if __name__ == "__main__":
    unittest.main()
