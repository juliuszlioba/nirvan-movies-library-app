import io
import unittest

from mlib.progress import Status, _elapsed


class TtyStream(io.StringIO):
    def isatty(self):
        return True


class StatusTest(unittest.TestCase):
    def test_not_a_terminal_just_prints(self):
        out = io.StringIO()
        with Status(out) as status:
            status.set("Scanning")
            status.log("Found 3 video files")
        self.assertEqual(out.getvalue(), "Found 3 video files\n")

    def test_terminal_draws_and_clears_spinner(self):
        out = TtyStream()
        with Status(out, interval=60) as status:
            status.set("Looking up movies")
            status.update("Looking up movies 2/5")
            status.log("[2/5] Heat -> Heat (1995)")
        text = out.getvalue()
        self.assertIn("Looking up movies 2/5", text)
        self.assertIn("\r[2/5] Heat -> Heat (1995)\n", text)  # spinner line cleared first
        # The last thing written blanks the spinner line and returns to its start.
        self.assertTrue(text.endswith("\r"))
        self.assertTrue(text.rstrip("\r").endswith(" "))

    def test_elapsed(self):
        self.assertEqual(_elapsed(5.9), "5s")
        self.assertEqual(_elapsed(65), "1m 05s")
