import tempfile
import unittest
from pathlib import Path

from mlib.env import find_api_key, read_env_file


class EnvTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text: str, name: str = ".env") -> Path:
        p = self.dir / name
        p.write_text(text, encoding="utf-8")
        return p

    def test_parse(self):
        p = self.write('# comment\n\nTMDB_key=abc123\nexport OTHER="quoted value"\nX=\'y\'\nZ=v # note\n')
        self.assertEqual(read_env_file(p), {"TMDB_key": "abc123", "OTHER": "quoted value", "X": "y", "Z": "v"})

    def test_missing_file(self):
        self.assertEqual(read_env_file(self.dir / "nope"), {})

    def test_key_name_any_case(self):
        for line in ("TMDB_key=k1", "TMDB_API_KEY=k1", "tmdb_token = k1"):
            with self.subTest(line=line):
                self.assertEqual(find_api_key({}, [self.write(line)]), "k1")

    def test_environment_wins_over_file(self):
        self.assertEqual(find_api_key({"TMDB_API_KEY": "env"}, [self.write("TMDB_key=file")]), "env")

    def test_first_file_with_key_wins(self):
        a = self.write("OTHER=1", "a.env")
        b = self.write("TMDB_KEY=from-b", "b.env")
        self.assertEqual(find_api_key({}, [a, b]), "from-b")
        self.assertEqual(find_api_key({}, [a]), "")


if __name__ == "__main__":
    unittest.main()
