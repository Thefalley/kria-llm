"""Regression tests for the static conference site. No network or board required."""
import base64
import csv
import re
import unittest
from urllib.parse import urlsplit

from build import DECK, VERSION, generate


class PublicationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = generate()
        cls.page = cls.assets["index.html"].decode()
        cls.deck = cls.assets["slides/index.html"].decode()
        cls.portable = cls.assets[f"Kria-KV260-v{VERSION}.html"].decode()

    def test_local_links(self):
        for url in re.findall(r'(?:href|src)="([^"]+)"', self.page):
            link = urlsplit(url)
            if link.scheme:
                continue
            path = link.path.lstrip("/")
            if not path or path.endswith("/"):
                path += "index.html"
            self.assertIn(path, self.assets)
            if link.fragment:
                self.assertIn(f'id="{link.fragment}"', self.assets[path].decode())
        self.assertNotIn("{{", self.page)

    def test_recorded_monitor(self):
        for source in (self.assets["slides/live.js"].decode(), self.portable):
            self.assertNotIn("/live.json", source)
            self.assertNotIn("Presentar-Kria.cmd", source)
            self.assertIn("window.recording", source)
        for source in (self.deck, self.portable):
            self.assertIn("Actividad registrada en la Kria", source)
            self.assertNotIn("Notas del ponente", source)
            for aside in re.findall(r"<aside>(.*?)</aside>", source, re.S):
                self.assertTrue(all(line.startswith("https://") for line in aside.splitlines()))

    def test_offline_media(self):
        expected = (DECK / "opencode.mp4").read_bytes()
        self.assertEqual(self.assets["slides/opencode.mp4"], expected)
        embedded = re.search(r'src="data:video/mp4;base64,([^"]+)"', self.portable)
        self.assertIsNotNone(embedded)
        self.assertEqual(base64.b64decode(embedded[1], validate=True), expected)
        for url in re.findall(r'(?:src="|url\()([^")]+)', self.portable):
            self.assertTrue(url.startswith("data:"), url[:64])

    def test_statistics(self):
        raw = self.assets["Mediciones-Kria.csv"].decode("utf-8-sig")
        records = list(csv.DictReader(raw.splitlines(), delimiter=";"))
        self.assertIn(f"Medianas de {len(records)} consultas", self.page)
        self.assertEqual(self.page.count('scope="row"'), len({r["perfil"] for r in records}))


if __name__ == "__main__":
    unittest.main()
