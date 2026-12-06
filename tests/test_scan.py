import tempfile
import unittest
from pathlib import Path

from mlib.scan import build_sections, scan_videos


def make_tree(root: Path, rels: list[str]) -> None:
    for rel in rels:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")


class ScanTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def rels(self):
        return [v.rel for v in scan_videos(self.root)]

    def test_only_video_files(self):
        make_tree(self.root, ["a.mp4", "b.MKV", "c.srt", "d.txt", "e.m4a", "f.jpg"])
        self.assertEqual(self.rels(), ["a.mp4", "b.MKV"])

    def test_excludes_extras_subtree_and_samples(self):
        make_tree(self.root, [
            "Science Fiction/EXTRAS/Alien (1979) Extras/x.mp4",
            "Science Fiction/Deleted/sample.mkv",
            "Science Fiction/Movie-trailer.mkv",
            "Science Fiction/Alien (1979).mp4",
            "Science Fiction/Trailer Park Boys The Movie (2006).mkv",
            "Science Fiction/Free Sample Days (2010).mkv",
        ])
        self.assertEqual(self.rels(), ["Science Fiction/Alien (1979).mp4",
                                       "Science Fiction/Free Sample Days (2010).mkv",
                                       "Science Fiction/Trailer Park Boys The Movie (2006).mkv"])

    def test_rel_is_posix_and_path_absolute(self):
        rel = "Crime & Thriller/Crime & Thriller [1980's]/Heat (1995).mp4"
        make_tree(self.root, [rel])
        [v] = scan_videos(self.root)
        self.assertEqual(v.rel, rel)
        self.assertTrue(v.path.is_absolute())
        self.assertIsInstance(v.mtime, float)

    def sections(self, rels):
        make_tree(self.root, rels)
        return build_sections(scan_videos(self.root))

    def test_sections_genre_and_era(self):
        [s] = self.sections(["Crime/Crime [1980's]/a.mp4", "Crime/Crime [1970's]/b.mp4", "Crime/c.mp4"])
        self.assertEqual(s.name, "Crime")
        self.assertEqual([g.heading for g in s.groups], ["", "Crime [1970's]", "Crime [1980's]"])

    def test_nested_heading(self):
        secs = self.sections(["Animation/Studio Ghibli/x.mp4", "Animation/Studio Ghibli/y.mp4",
                              "A/B/C/x.mp4", "A/B/C/y.mp4"])
        self.assertEqual([(s.name, [g.heading for g in s.groups]) for s in secs],
                         [("A", ["B › C"]), ("Animation", ["Studio Ghibli"])])

    def test_single_movie_folder_collapses(self):
        secs = self.sections(["Drama/Australia (2008)/Australia.mp4", "Drama/Other.mp4",
                              "Mr Lonesome (2019) [1080p]/m.mp4"])
        self.assertEqual([(s.name, [g.heading for g in s.groups]) for s in secs],
                         [("Drama", [""]), ("Other", [""])])
        self.assertEqual(len(secs[0].groups[0].files), 2)

    def test_folder_with_one_video_but_deeper_videos_does_not_collapse(self):
        secs = self.sections(["G/Coll (1999)/one.mp4", "G/Coll (1999)/Sub/a.mp4", "G/Coll (1999)/Sub/b.mp4"])
        self.assertEqual([g.heading for g in secs[0].groups], ["Coll (1999)", "Coll (1999) › Sub"])

    def test_single_movie_decade_or_collection_folder_kept(self):
        [s] = self.sections(["SF/SF [1960's]/x.mp4", "SF/Studio Ghibli/y.mp4", "SF/SF [1920's & 30's]/z.mp4"])
        self.assertEqual([g.heading for g in s.groups], ["SF [1920's & 30's]", "SF [1960's]", "Studio Ghibli"])

    def test_section_order_other_last(self):
        secs = self.sections(["root.mp4", "b/x.mp4", "b/y.mp4", "A/x.mp4", "A/y.mp4"])
        (self.root / "Empty").mkdir()
        self.assertEqual([s.name for s in secs], ["A", "b", "Other"])


if __name__ == "__main__":
    unittest.main()
