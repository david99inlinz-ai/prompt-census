import codecs
import tempfile
import unittest
from pathlib import Path, PurePosixPath

from prompt_census import BLOCK, scan


class PromptCensusTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(content)
        return path

    def inspect(self, path):
        result = scan(path)
        self.assertIsInstance(result, dict)
        for key in ("files", "bytes", "characters", "words"):
            self.assertIs(type(result[key]), int)
            self.assertGreaterEqual(result[key], 0)
        self.assertIs(type(result["complete"]), bool)
        for key in ("problems", "skipped_directories", "entries"):
            self.assertIsInstance(result[key], list)
        names = [row["path"] for row in result["entries"]]
        self.assertEqual(names, sorted(names))
        self.assertEqual(len(names), len(set(names)))
        for name in [*names, *result["skipped_directories"]]:
            self.assertIsInstance(name, str)
            self.assertTrue(name)
            self.assertNotIn("\\", name)
            self.assertFalse(PurePosixPath(name).is_absolute())
            self.assertNotRegex(name, r"^[A-Za-z]:")
            self.assertNotIn("..", PurePosixPath(name).parts)
        return result, names

    def test_bom_counts_as_bytes_only_and_crlf_is_not_normalized(self):
        parts = {"zeta.txt": "甲 乙\r\nCafé\t🙂", "alpha.txt": "α\u00a0β\nword"}
        encoded = {
            "zeta.txt": codecs.BOM_UTF8 + parts["zeta.txt"].encode("utf-8"),
            "alpha.txt": parts["alpha.txt"].encode("utf-8"),
        }
        for name, data in encoded.items():
            self.put(name, data)
        result, names = self.inspect(self.root)
        self.assertEqual(names, ["alpha.txt", "zeta.txt"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["bytes"], sum(map(len, encoded.values())))
        self.assertEqual(result["characters"], sum(map(len, parts.values())))
        self.assertEqual(result["words"], sum(len(text.split()) for text in parts.values()))
        self.assertGreater(result["estimated_tokens"], 0)

    def test_ignores_matching_child_directories_at_any_depth(self):
        ignored = [".git", "node_modules", ".venv", "venv", "__pycache__", "build", "dist"]
        deeper = ["alpha/shared/build", "beta/shared/build", "beta/shared/venv"]
        for name in [*ignored, *deeper]:
            self.put(name + "/excluded.txt", b"\xff")
        wanted = ["alpha/shared/page.txt", "beta/shared/page.txt", "build-tools/page.txt",
                  "distribution/page.txt", "main.txt"]
        for name in reversed(wanted):
            self.put(name, b"kept")
        result, names = self.inspect(self.root)
        self.assertTrue(result["complete"])
        self.assertEqual(result["problems"], [])
        self.assertEqual(names, sorted(wanted))
        self.assertEqual(result["files"], len(wanted))
        self.assertEqual(result["bytes"], len(b"kept") * len(wanted))
        self.assertCountEqual(result["skipped_directories"], [*ignored, *deeper])

    def test_explicit_root_and_ancestors_with_ignored_names(self):
        self.put("build/dist/project/notes.txt", b"selected")
        self.put("build/dist/project/dist/ignored.txt", b"ignored")
        self.put("build/own.txt", b"outer")
        for relative, expected in (
            ("build", ["own.txt"]),
            ("build/dist", ["project/notes.txt"]),
            ("build/dist/project", ["notes.txt"]),
        ):
            with self.subTest(root=relative):
                result, names = self.inspect(self.root / relative)
                self.assertTrue(result["complete"])
                self.assertEqual(names, expected)

    def test_plain_file_named_build_is_scanned_as_file(self):
        target = self.put("docs/build", b"one two")
        self.put("docs/other.txt", b"separate")
        report, paths = self.inspect(target)
        self.assertTrue(report["complete"])
        self.assertEqual(len(paths), 1)
        self.assertEqual((report["files"], report["bytes"], report["words"]), (1, 7, 2))
        together, names = self.inspect(target.parent)
        self.assertEqual(names, ["build", "other.txt"])
        self.assertEqual(together["files"], 2)

    def test_empty_directory_ignored_only_and_explicit_empty_file(self):
        empty, names = self.inspect(self.root)
        self.assertFalse(empty["complete"])
        self.assertEqual((empty["files"], empty["estimated_tokens"], names), (0, 0, []))
        self.put("build/generated.txt", b"hidden content")
        ignored, names = self.inspect(self.root)
        self.assertFalse(ignored["complete"])
        self.assertEqual((ignored["files"], ignored["estimated_tokens"], names), (0, 0, []))
        self.assertIn("build", ignored["skipped_directories"])
        empty_file = self.put("empty.txt", b"")
        valid, names = self.inspect(empty_file)
        self.assertTrue(valid["complete"])
        self.assertEqual(len(names), 1)
        self.assertEqual((valid["files"], valid["bytes"], valid["characters"], valid["words"],
                          valid["estimated_tokens"]), (1, 0, 0, 0, 0))
        self.assertEqual(valid["problems"], [])

    def test_unreadable_as_text_marks_mixed_scan_incomplete(self):
        for label, data in (("encoding", b"test\xff"), ("binary", b"a\x00b\x00c\x00")):
            with self.subTest(label=label):
                self.put(label + "/good.txt", b"valid words")
                bad = self.put(label + "/bad.txt", data)
                for selection in (bad, bad.parent):
                    result, names = self.inspect(selection)
                    self.assertFalse(result["complete"])
                    self.assertTrue(result["problems"])
                    if selection == bad.parent:
                        self.assertIn("good.txt", names)

    def test_missing_path(self):
        with self.assertRaises(FileNotFoundError):
            scan(self.root / "absent" / "file.txt")

    def test_boundary_preserves_unicode_and_continuing_words(self):
        text = "x" * (BLOCK - 1) + "界ABC" + " " * BLOCK + "β" * BLOCK + "\r\nend"
        path = self.put("long", text.encode())
        result = scan(path, chars_per_token=3)
        self.assertTrue(result["complete"])
        self.assertEqual(result["characters"], len(text))
        self.assertEqual(result["bytes"], len(text.encode()))
        self.assertEqual(result["words"], len(text.split()))
        self.assertEqual(result["estimated_tokens"], (len(text) + 2) // 3)

    def test_bad_tail_does_not_leave_partial_counts(self):
        for index, data in enumerate((b"\xef", b"\xef\xbb", b"ok " * BLOCK + b"\xe2")):
            path = self.put("incomplete-" + str(index), data)
            result = scan(path)
            self.assertFalse(result["complete"])
            self.assertEqual(result["files"], 0)
            self.assertTrue(result["problems"])

    def test_invalid_scale(self):
        for divisor in (0, -1):
            with self.assertRaises(ValueError):
                scan(self.root, chars_per_token=divisor)


if __name__ == "__main__":
    unittest.main()
