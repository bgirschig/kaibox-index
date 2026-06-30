import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from ingest import extract_tags_from_metadata, format_index, parse_bitrate_kbps, parse_track_filename, replace_path


class IngestHelpersTest(unittest.TestCase):
    def test_parse_track_filename(self):
        self.assertEqual(parse_track_filename("My Song - Artist.mp3"), ("My Song", "Artist"))

    def test_parse_track_filename_with_extra_hyphen(self):
        self.assertEqual(parse_track_filename("A Song - The Artist.mp3"), ("A Song", "The Artist"))

    def test_parse_track_filename_strips_numeric_prefix(self):
        self.assertEqual(parse_track_filename("121-121-I Want To Die - Marc Rebillet.m4a"), ("I Want To Die", "Marc Rebillet"))

    def test_parse_bitrate_kbps(self):
        self.assertEqual(parse_bitrate_kbps("64k"), 64)
        self.assertEqual(parse_bitrate_kbps("96000"), 96)
        self.assertEqual(parse_bitrate_kbps("0.128m"), 128)

    def test_format_index(self):
        self.assertEqual(format_index(7), "007")

    def test_extract_tags_from_metadata(self):
        self.assertEqual(
            extract_tags_from_metadata({"genre": "Jazz", "artist": "Ella Fitzgerald"}),
            ["jazz"],
        )

    def test_replace_path_across_filesystems(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp_dir:
            source_path = Path(tmp_dir) / "source.txt"
            source_path.write_text("hello", encoding="utf-8")

            destination_dir = Path("/mnt/c/Users/basti/Documents/kaibox-index/tests/.tmp-replace-test")
            destination_dir.mkdir(parents=True, exist_ok=True)
            destination_path = destination_dir / "destination.txt"

            try:
                replace_path(source_path, destination_path)
                self.assertTrue(destination_path.exists())
                self.assertEqual(destination_path.read_text(encoding="utf-8"), "hello")
            finally:
                if destination_path.exists():
                    destination_path.unlink()
                if destination_dir.exists():
                    destination_dir.rmdir()


if __name__ == "__main__":
    unittest.main()
