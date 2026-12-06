import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from mlib import watchlist


class WatchlistTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name)

    def script(self) -> str:
        return (self.home / "library_cache" / "watchlist.js").read_text(encoding="utf-8")

    def test_missing_or_broken_file_is_empty(self):
        self.assertEqual(watchlist.load(self.home), [])
        (self.home / "watchlist.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(watchlist.load(self.home), [])
        (self.home / "watchlist.json").write_text('{"a": 1}', encoding="utf-8")
        self.assertEqual(watchlist.load(self.home), [])

    def test_add_and_remove(self):
        self.assertEqual(watchlist.change(self.home, "add", "tt2"), ["tt2"])
        self.assertEqual(watchlist.change(self.home, "add", "tt1"), ["tt1", "tt2"])
        self.assertEqual(watchlist.change(self.home, "add", "tt1"), ["tt1", "tt2"])
        self.assertEqual(watchlist.change(self.home, "remove", "tt2"), ["tt1"])
        self.assertEqual(watchlist.change(self.home, "remove", "nope"), ["tt1"])
        self.assertEqual(json.loads((self.home / "watchlist.json").read_text(encoding="utf-8")), ["tt1"])
        self.assertEqual(self.script(), 'window.FILMLIB_WATCH=["tt1"];\n')
        self.assertFalse((self.home / "watchlist.lock").exists())

    def test_paths_are_kept_readable_and_script_safe(self):
        key = r"E:\FILM\Drama\악마 </script> (2010).mkv"
        watchlist.change(self.home, "add", key)
        self.assertIn("악마", (self.home / "watchlist.json").read_text(encoding="utf-8"))
        self.assertNotIn("</script>", self.script())
        self.assertEqual(watchlist.load(self.home), [key])

    def test_hand_edited_file_is_cleaned_up(self):
        (self.home / "watchlist.json").write_text(json.dumps(["tt2", "tt1", "tt1", 5, "", " x"]), encoding="utf-8")
        self.assertEqual(watchlist.load(self.home), ["tt1", "tt2"])

    def test_rejects_bad_input(self):
        for op, key in [("play", "tt1"), ("add", ""), ("add", "a\nb"), ("add", "x" * 1001)]:
            with self.assertRaises(ValueError):
                watchlist.change(self.home, op, key)

    def test_stale_lock_is_ignored(self):
        lock = self.home / "watchlist.lock"
        lock.write_bytes(b"")
        old = time.time() - 60
        os.utime(lock, (old, old))
        self.assertEqual(watchlist.change(self.home, "add", "tt1"), ["tt1"])

    def test_held_lock_times_out(self):
        (self.home / "watchlist.lock").write_bytes(b"")
        with self.assertRaises(TimeoutError):
            with watchlist._Lock(self.home, timeout=0.1):
                pass


if __name__ == "__main__":
    unittest.main()
