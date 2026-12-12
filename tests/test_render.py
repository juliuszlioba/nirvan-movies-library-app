import re
import unittest
from datetime import datetime
from html import escape, unescape
from pathlib import Path

from mlib.opener import link, parse, parse_play
from mlib.render import render_page
from mlib.scan import Group, Section, VideoFile
from mlib.tmdb import MovieInfo

ROOT = Path("E:/FILM")
GEN = datetime(2026, 12, 5, 18, 30)


def vf(rel: str, mtime: float = 1700000000.0) -> VideoFile:
    return VideoFile(ROOT / rel, rel, mtime)


def heat(**kw) -> MovieInfo:
    base = dict(tmdb_id=949, title="Heat", year=1995, overview="A heist.", imdb_id="tt0113277",
                poster_path="/heat.jpg", poster="library_cache/posters/949.jpg")
    return MovieInfo(**{**base, **kw})


def page(files_infos, sections=None):
    files = [f for f, _ in files_infos]
    sections = sections or [Section("Crime", [Group("", files)])]
    return render_page(sections, {f.rel: i for f, i in files_infos}, ROOT, GEN)


class RenderTest(unittest.TestCase):
    def test_card_matched(self):
        f = vf("Crime/Heat (1995) Mann, Michael [1080p].mp4")
        out = page([(f, heat())])
        card = re.search(r'<article class="card".*?</article>', out).group(0)
        self.assertIn('src="library_cache/posters/949.jpg"', card)
        self.assertIn('loading="eager"', card)  # first posters load at once
        self.assertIn("<h4>Heat</h4>", card)
        self.assertIn('<p class="yr">1995</p>', card)
        self.assertIn('aria-label="Heat (1995), details"', card)
        self.assertIn('data-imdb="tt0113277"', card)
        self.assertIn(f'data-open="{escape(link(f.path))}"', card)
        self.assertIn(f'data-file="{escape(str(f.path))}"', card)

    def test_card_unmatched(self):
        f = vf("Crime/Obscure Thing (1971) Someone, A.mp4")
        out = page([(f, None)])
        card = re.search(r'<article class="card name-only".*?</article>', out).group(0)
        self.assertIn("<h4>Obscure Thing (1971) Someone, A</h4>", card)  # file name only
        self.assertNotIn("<img", card)
        self.assertNotIn("data-imdb", card)
        self.assertIn("Not Identified", card)
        self.assertIn(escape(link(f.path)), card)
        self.assertIn('href="#unmatched"', out)

    def test_missing_poster_and_imdb(self):
        out = page([(vf("Crime/Heat (1995).mp4"), heat(poster=None, imdb_id=None, overview=""))])
        card = re.search(r'<article class="card".*?</article>', out).group(0)
        self.assertNotIn("<img", card)
        self.assertIn('<span class="ph">Heat</span>', card)
        self.assertNotIn("data-imdb", card)
        self.assertNotIn('class="plot"', card)
        self.assertNotIn("None", card)
        self.assertNotIn('href="#unmatched"', out)  # nothing unmatched, no link

    def test_escaping_and_unicode(self):
        f = vf("Action & Thriller/#1 100%/I Saw the Devil [a.k.a. 악마를 보았다] (2010).mp4")
        out = page([(f, heat(title="I Saw the Devil <b>"))],
                   [Section("Action & Thriller", [Group("", [f])])])
        self.assertTrue(out.startswith("<!doctype html>"))
        self.assertIn('<meta charset="utf-8">', out)
        self.assertIn("Action &amp; Thriller", out)
        self.assertIn("악마를 보았다", out)
        self.assertIn("I Saw the Devil &lt;b&gt;", out)
        href = re.search(r'data-open="(filmlib:[^"]+)"', out).group(1)
        self.assertIn("%23", href)
        self.assertIn("%25", href)
        self.assertNotIn("#", href.replace("&#x27;", ""))
        self.assertEqual(parse(unescape(href)), f.path)

    def test_plot_trimmed(self):
        long = " ".join(["word"] * 120)
        out = page([(vf("Crime/Heat (1995).mp4"), heat(overview=long))])
        plot = re.search(r'<span class="plot">([^<]*)</span>', out).group(1)
        self.assertLessEqual(len(plot), 201)
        self.assertTrue(plot.endswith("…"))
        self.assertTrue(plot[:-1].endswith("word"))

    def test_full_plot_kept_for_details(self):
        long = " ".join(["word"] * 120)
        out = page([(vf("Crime/Heat (1995).mp4"), heat(overview=long))])
        self.assertIn(f'data-plot="{long}"', out)
        out = page([(vf("Crime/Heat (1995).mp4"), heat())])
        self.assertNotIn("data-plot", out)  # short plots are not stored twice

    def test_toc_and_sections(self):
        a, b, c = vf("A/x (2000).mp4"), vf("B/B [1980's]/y (1985).mp4"), vf("B/z (1990).mp4")
        sections = [Section("A", [Group("", [a])]), Section("B", [Group("", [c]), Group("B [1980's]", [b])])]
        out = render_page(sections, {}, ROOT, GEN)
        side = re.search(r'<aside class="side".*?</aside>', out, re.S).group(0)
        self.assertIn('</svg>All Films <span>3</span></a>', side)
        self.assertIn('<a href="#recent">', side)
        self.assertIn('<a href="#sec-1">A <span>1</span></a>', side)
        self.assertIn('<a href="#sec-2">B <span>2</span></a><ul><li>'
                      '<a href="#sec-2-2">1980&#x27;s <span>1</span></a></li></ul>', side)
        self.assertEqual(out.count('<section class="section"'), 2)
        self.assertIn('<section class="section" id="sec-2"><h2>B <span>2</span></h2><div class="groups">', out)
        self.assertIn('<div class="group" id="sec-2-2"><h3>1980&#x27;s <span>1</span></h3>', out)
        lib = re.search(r'<div id="lib">.*?</main>', out, re.S).group(0)
        self.assertEqual(re.findall(r"<h3>([^<]*) <span>", lib), ["1980&#x27;s"])
        self.assertIn('id="side-toggle"', out)

    def test_watch_list_goes_under_library(self):
        a, b = vf("[To-Be-Watched List]/x (2000).mp4"), vf("Drama/y (1990).mp4")
        out = render_page([Section("[To-Be-Watched List]", [Group("", [a])]), Section("Drama", [Group("", [b])])],
                          {}, ROOT, GEN)
        side = re.search(r'<aside class="side".*?</aside>', out, re.S).group(0)
        library, genres = side.split("<h2 class=\"sh\">Browse</h2>")
        self.assertIn('<a href="#watch"><svg class="ico"', library)
        self.assertIn('</svg>To-Be-Watched List <span>1</span></a>', library)
        self.assertNotIn("To-Be-Watched", genres)
        self.assertIn('<a href="#sec-2">Drama', genres)

    def test_genres_sidebar_and_cards(self):
        out = page([(vf("Crime/Heat (1995).mp4"), heat(genres=["Crime", "Drama", "Action"])),
                    (vf("Crime/Alien (1979).mp4"), heat(title="Alien", imdb_id="tt0078748", genres=["Sci-Fi", "Horror"])),
                    (vf("Crime/Nope (2000).mp4"), None)])
        side = re.search(r'<aside class="side".*?</aside>', out, re.S).group(0)
        self.assertIn('data-browse="folders" aria-pressed="true">Folders</button>', side)
        self.assertIn('<ul class="by by-genres"><li><a href="#g-1"', side)
        self.assertEqual(re.findall(r'<a href="#(g-\d+)" data-genre="([^"]*)">\2 <span>(\d+)</span>', side),
                         [("g-1", "Action", "1"), ("g-2", "Crime", "1"), ("g-3", "Drama", "1"),
                          ("g-4", "Horror", "1"), ("g-5", "Sci-Fi", "1")])
        self.assertIn('<ul class="by by-folders"><li><a href="#sec-1">Crime <span>3</span>', side)
        self.assertIn('<a href="#g-2" data-genre="Crime">Crime <span>1</span></a>'
                      '<ul><li><a href="#g-2-1990">1990s <span>1</span></a></li></ul>', side)
        self.assertIn('data-genres="Crime|Drama|Action"', out)
        self.assertEqual(out.count("data-genres="), 2)

    def test_genre_decades_newest_first_unknown_last(self):
        out = page([(vf("A/a.mp4"), heat(year=None, genres=["Drama"])),
                    (vf("A/b.mp4"), heat(year=2016, genres=["Drama"])),
                    (vf("A/c.mp4"), heat(year=1972, genres=["Drama"])),
                    (vf("A/d.mp4"), heat(year=1979, genres=["Drama"]))])
        drama = re.search(r'data-genre="Drama">Drama <span>4</span></a><ul>(.*?)</ul>', out).group(1)
        self.assertEqual(re.findall(r'href="#(g-1-\d+)">([^<]*) <span>(\d+)', drama),
                         [("g-1-2010", "2010s", "1"), ("g-1-1970", "1970s", "2"), ("g-1-0", "Unknown Year", "1")])

    def test_no_genres_yet(self):
        out = page([(vf("Crime/Heat (1995).mp4"), heat())])
        self.assertIn('<ul class="by by-genres"><li class="empty">No genres yet', out)
        self.assertNotIn("data-genres=", out)

    def test_watch_folder_movies_start_marked(self):
        a, b = vf("[To-Be-Watched List]/[Comedy]/x (2000).mp4"), vf("Drama/y (1990).mp4")
        out = render_page([Section("[To-Be-Watched List]", [Group("[Comedy]", [a])]),
                           Section("Drama", [Group("", [b])])], {}, ROOT, GEN)
        cards = re.findall(r'<article class="card[^>]*>', out)
        self.assertEqual(["data-watch-folder" in c for c in cards], [True, False])

    def test_to_watch_entry_without_folder(self):
        out = page([(vf("Crime/Heat (1995).mp4"), heat())])
        self.assertIn('</svg>To Watch <span>0</span></a>', out)
        self.assertNotIn("data-watch-folder", re.search(r'<article class="card[^>]*>', out).group(0))

    def test_short_sidebar_labels(self):
        from mlib.render import _short_heading
        self.assertEqual(_short_heading("Military & War [1930's & 40's]"), "1930's & 40's")
        self.assertEqual(_short_heading("Horror & Supernatural [2010's & '20's]"), "2010's & '20's")
        self.assertEqual(_short_heading("[Comedy]"), "[Comedy]")
        self.assertEqual(_short_heading("Studio Ghibli"), "Studio Ghibli")
        self.assertEqual(_short_heading("Kids › Animated"), "Animated")

    def test_summary_line(self):
        out = page([(vf("Crime/Heat (1995).mp4"), heat()), (vf("Crime/Nope (2000).mp4"), None)])
        self.assertIn("<dt>Movies</dt><dd>2</dd>", out)
        self.assertIn("<dt>Not matched</dt><dd>1</dd>", out)
        self.assertNotIn("<dt>Series</dt>", out)
        self.assertIn("2026-12-05", out)

    def test_cards_start_sorted_by_title(self):
        out = page([(vf("Crime/Godfather, The (1972).mp4"), heat(title="The Godfather")),
                    (vf("Crime/Alien (1979).mp4"), heat(title="Alien"))])
        self.assertLess(out.index('data-title="alien"'), out.index('data-title="the godfather"'))

    def test_card_order_runs_across_sub_folders(self):
        # The All view flows a section's sub-folders into one grid, so order counts per section.
        a, b, c = vf("Crime/80s/Alien.mkv"), vf("Crime/80s/Heat.mkv"), vf("Crime/90s/Brazil.mkv")
        d = vf("War/Dunkirk.mkv")
        files = [(a, heat(title="Alien")), (b, heat(title="Heat")), (c, heat(title="Brazil")), (d, heat(title="Dunkirk"))]
        out = page(files, [Section("Crime", [Group("80s", [b, a]), Group("90s", [c])]), Section("War", [Group("", [d])])])
        self.assertEqual(re.findall(r'style="order:(\d+)" data-title="(\w+)"', out),
                         [("0", "alien"), ("2", "heat"), ("1", "brazil"), ("0", "dunkirk")])

    def test_jump_chips_are_in_the_page(self):
        sections, files = [], []
        for n in range(1, 11):  # section n has n films, so the two smallest go behind "+2 More"
            fs = [vf(f"G&{n}/Film {i}.mkv") for i in range(n)]
            files += [(f, heat()) for f in fs]
            sections.append(Section(f"G&{n}", [Group("", fs)]))
        nav = re.search(r'<nav class="chips".*?</nav>', page(files, sections)).group(0)
        self.assertEqual(nav.count('class="chip extra"'), 2)
        self.assertIn('<a class="chip extra" href="#sec-2">G&amp;2<span>2</span></a>', nav)
        self.assertIn('<a class="chip" href="#sec-3">G&amp;3<span>3</span></a>', nav)
        self.assertIn('aria-expanded="false">+2 More</button>', nav)
        few = re.search(r'<nav class="chips".*?</nav>', page(files[:3], sections[:2])).group(0)
        self.assertNotIn("extra", few)
        self.assertNotIn("<button", few)

    def test_data_attributes(self):
        out = page([(vf("Crime/Heat (1995).mp4", 1700000123.7), heat())])
        self.assertIn('data-title="heat"', out)
        self.assertIn('data-year="1995"', out)
        self.assertIn('data-added="1700000123"', out)

    def test_view_switcher_and_rich_card_markup(self):
        f = VideoFile(ROOT / "Crime/Heat (1995).mkv", "Crime/Heat (1995).mkv", 1.0, 2_000_000_000)
        unmatched = vf("Crime/Obscure Thing (1971).mp4")
        out = render_page(
            [Section("Crime", [Group("", [f, unmatched])])],
            {f.rel: heat(genres=["Crime", "Drama", "Action"]), unmatched.rel: None},
            ROOT, GEN, sizes={str(f.path): (1920, 800)},
        )
        for mode in ("s", "m", "l", "cards", "list"):
            self.assertIn(f'data-size="{mode}"', out)
        card = re.search(r'<article class="card"[^>]*data-title="heat".*?</article>', out).group(0)
        self.assertIn('<p class="c-desc">A heist.</p>', card)
        self.assertIn('<span class="c-genres"><span class="c-pill">Crime</span><span class="c-pill">Drama</span></span>', card)
        self.assertNotIn('<span class="c-pill">Action</span>', card)  # capped at 2 genres
        self.assertIn('<span class="c-qual-col">1080p</span>', card)
        self.assertNotIn('class="c-size"', card)
        self.assertIn('<span class="c-yr-col">1995</span>', card)
        ucard = re.search(r'<article class="card name-only".*?</article>', out).group(0)
        self.assertIn('<span class="c-badge">Not Identified</span>', ucard)
        self.assertNotIn('class="c-desc"', ucard)
        self.assertNotIn('class="c-genres"', ucard)


if __name__ == "__main__":
    unittest.main()


class SeriesRenderTest(unittest.TestCase):
    def setUp(self):
        from mlib.series import classify
        self.movie = vf("Crime/Heat (1995) Mann, Michael [1080p].mp4")
        eps = [vf("Anime/Love, Death & Robots - Season 1 (2019)/Love, Death & Robots - S01E02 - Three Robots.mkv", 1700000500.0),
               vf("Anime/Love, Death & Robots - Season 1 (2019)/Love, Death & Robots - S01E01 - Sonnie's Edge.mkv"),
               vf("Anime/Gōst Show/Gōst.Show.S01E01.mkv"), vf("Anime/Gōst Show/Gōst.Show.S01E02.mkv")]
        _, self.shows = classify(eps)
        self.ldr = next(s for s in self.shows if "Robots" in s.name)
        self.ghost = next(s for s in self.shows if s is not self.ldr)
        self.info = MovieInfo(86831, "Love, Death & Robots", 2019, "Shorts.", "tt9561862", "/ldr.jpg",
                              "library_cache/posters/tv-86831.jpg", kind="tv", seasons=4, episode_total=45)

    def render(self):
        return render_page([Section("Crime", [Group("", [self.movie])])], {self.movie.rel: heat()}, ROOT, GEN,
                           self.shows, {self.ldr.key: self.info, self.ghost.key: None})

    def card(self, out, needle):
        return next(c for c in re.findall(r'<article class="card[^"]*".*?</article>', out, re.S) if needle in c)

    def test_play_link_and_file_info(self):
        f = VideoFile(ROOT / "Crime/Heat.mkv", "Crime/Heat.mkv", 1.0, 4_700_000_000)
        out = render_page([Section("Crime", [Group("", [f])])], {f.rel: heat()}, ROOT, GEN,
                          sizes={str(f.path): (1920, 800)})
        card = re.search(r'<article class="card".*?</article>', out).group(0)
        play = unescape(re.search(r'data-play="([^"]*)"', card).group(1))
        self.assertTrue(play.startswith("filmlib:play/"))
        self.assertIn('data-info="1920 × 800 (1080p) · 4.38 GB"', card)
        self.assertIn("ICONS.play+'Play</a>'", out)

    def test_file_info_without_size(self):
        out = page([(vf("Crime/Heat.mkv"), heat())])
        self.assertNotIn("data-info=", out)

    def test_no_shows_keeps_the_old_page(self):
        out = page([(self.movie, heat())])
        self.assertNotIn("<h2 class=\"sh\">Series</h2>", out)
        self.assertIn('<h1 id="title">All Films</h1>', out)
        self.assertIn('NOUN=["film","films"]', out)

    def test_series_shelf_and_sidebar(self):
        out = self.render()
        self.assertIn('<section class="section" id="sec-2"><h2>Series <span>2</span></h2>', out)
        self.assertIn('<h2 class="sh">Series</h2><ul><li><a href="#sec-2">All Series <span>2</span></a></li></ul>', out)
        self.assertIn('All Titles <span>3</span>', out)
        self.assertIn("<dt>Movies</dt><dd>1</dd></div><div><dt>Series</dt><dd>2</dd></div>"
                      "<div><dt>Episode files</dt><dd>4</dd></div><div><dt>Not matched</dt><dd>1</dd>", out)

    def test_show_card(self):
        card = self.card(self.render(), 'data-imdb="tt9561862"')
        self.assertIn('data-kind="tv"', card)
        self.assertIn('<span class="badge tv">Series</span>', card)
        self.assertIn('<span class="c-badge tv">Series</span>', card)
        self.assertIn('<p class="c-desc">Shorts.</p>', card)
        self.assertIn('<span class="c-qual-col">2 eps</span>', card)
        self.assertIn('src="library_cache/posters/tv-86831.jpg"', card)
        self.assertIn('<p class="yr">2019 · 2 episodes</p>', card)
        self.assertIn('data-added="1700000500"', card)
        self.assertIn(f'data-file="{escape(str(ROOT / "Anime/Love, Death & Robots - Season 1 (2019)"))}"', card)
        self.assertIn("4 seasons, 45 episodes on TMDb · 2 files here", unescape(card))

    def test_episode_list(self):
        card = self.card(self.render(), 'data-imdb="tt9561862"')
        rows = re.findall(r'<li><a class="ep" href="([^"]+)"[^>]*><code>([^<]*)</code><span>([^<]*)</span><i></i></a>'
                          r'<a class="dir" href="([^"]+)"', card)
        self.assertEqual([(c, unescape(t)) for _, c, t, _ in rows], [("S01E01", "Sonnie's Edge"), ("S01E02", "Three Robots")])
        self.assertEqual(parse_play(unescape(rows[0][0])).name, "Love, Death & Robots - S01E01 - Sonnie's Edge.mkv")
        self.assertEqual(parse(unescape(rows[0][3])).name, "Love, Death & Robots - S01E01 - Sonnie's Edge.mkv")
        self.assertIn('aria-label="Play S01E01 Sonnie&#x27;s Edge"', card)
        self.assertIn("<details open><summary>Season 1<span>2</span></summary>", card)

    def test_unmatched_show_and_unicode(self):
        card = self.card(self.render(), 'data-kind="tv" data-title="gōst show"')
        self.assertIn('class="card name-only"', card)
        self.assertIn("Series · Not Identified", card)
        rows = re.findall(r'<li><a class="ep" href="([^"]+)"[^>]*><code>([^<]*)</code><span>([^<]*)</span>', card)
        self.assertEqual([t for _, _, t in rows], ["Episode 1", "Episode 2"])
        self.assertEqual(parse_play(unescape(rows[0][0])), ROOT / "Anime/Gōst Show/Gōst.Show.S01E01.mkv")

    def test_match_attributes_and_scripts(self):
        f1 = vf("Crime/Heat (1995) Mann, Michael [1080p].mp4")
        f2 = vf("Crime/Obscure Thing (1971).mp4")
        out = render_page([Section("Crime", [Group("", [f1, f2])])],
                          {f1.rel: heat(), f2.rel: None}, ROOT, GEN,
                          overrides={f1.rel: 949})
        self.assertIn('<script src="library_cache/tmdb.js"></script>', out)
        self.assertIn('<script src="library_cache/matches.js"></script>', out)
        c1 = re.search(r'<article class="card"[^>]*data-rel="Crime/Heat[^"]*"[^>]*>', out).group(0)
        self.assertIn('data-overridden="1"', c1)
        self.assertIn('data-guess="Heat"', c1)
        self.assertIn('data-guess-year="1995"', c1)
        c2 = re.search(r'<article class="card name-only"[^>]*data-rel="Crime/Obscure[^"]*"[^>]*>', out).group(0)
        self.assertNotIn('data-overridden', c2)
        self.assertIn('data-guess="Obscure Thing"', c2)
        self.assertIn('data-guess-year="1971"', c2)
