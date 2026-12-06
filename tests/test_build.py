import tempfile
import unittest
import zipfile
from pathlib import Path

import build


class BuildTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def fake_embed_zip(self) -> Path:
        z = self.dir / "embed.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("python.exe", b"")
            zf.writestr("python315._pth", "python315.zip\n.\n\n# Uncomment to run site.main() automatically\n#import site\n")
        return z

    def test_install_python_adds_app_to_path_once(self):
        dest = self.dir / "python"
        build.install_python(self.fake_embed_zip(), dest)
        build.install_python(self.fake_embed_zip(), dest)  # rebuild
        lines = (dest / "python315._pth").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:3], ["python315.zip", ".", r"..\app"])
        self.assertEqual(lines.count(r"..\app"), 1)

    def test_install_app_copies_code_only(self):
        dest = self.dir / "app"
        build.install_app(dest)
        self.assertTrue((dest / "movie_library.py").exists())
        self.assertTrue((dest / "mlib" / "tmdb.py").exists())
        self.assertFalse((dest / "mlib" / "__pycache__").exists())
        self.assertFalse((dest / "tests").exists())

    def test_user_files_never_overwritten(self):
        src, dest = self.dir / "src.json", self.dir / "dest.json"
        src.write_text("new", encoding="utf-8")
        dest.write_text("mine", encoding="utf-8")
        self.assertFalse(build.copy_if_missing(src, dest))
        self.assertEqual(dest.read_text(encoding="utf-8"), "mine")

    def test_env_gets_film_dir(self):
        dest = self.dir / ".env"
        build.write_env(dest, r"E:\FILM")
        self.assertIn(r"FILM_DIR=E:\FILM", dest.read_text(encoding="utf-8"))
        dest.write_text("TMDB_API_KEY=x\n", encoding="utf-8")
        build.write_env(dest, r"D:\OTHER")  # existing build/.env is left alone
        self.assertEqual(dest.read_text(encoding="utf-8"), "TMDB_API_KEY=x\n")

    def test_several_film_dirs(self):
        from unittest import mock
        out = self.dir / "b"
        with mock.patch.object(build, "fetch_embeddable", return_value=self.fake_embed_zip()), \
             mock.patch.object(build, "write_env") as write_env, \
             mock.patch.object(build, "copy_if_missing", return_value=False), \
             mock.patch.object(build, "log"):
            build.main(["--out", str(out), "--film-dir", r"E:\FILM", "--film-dir", r"F:\MOVIES"])
        write_env.assert_called_once_with(out / ".env", r"E:\FILM;F:\MOVIES")

    def test_run_bat_uses_bundled_python_and_crlf(self):
        self.assertIn(r'"%~dp0python\python.exe" "%~dp0app\movie_library.py"', build.RUN_BAT)

    def test_readme_html_copied(self):
        from unittest import mock
        out = self.dir / "b"
        with mock.patch.object(build, "fetch_embeddable", return_value=self.fake_embed_zip()),              mock.patch.object(build, "write_env"),              mock.patch.object(build, "copy_if_missing", return_value=False),              mock.patch.object(build, "log"):
            build.main(["--out", str(out)])
        html = (out / "README.html").read_text(encoding="utf-8")
        self.assertIn("<title>Film Library", html)
        self.assertIn("README.html", (out / "README.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
