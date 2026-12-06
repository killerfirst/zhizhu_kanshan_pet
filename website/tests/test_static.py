"""Validate Pages staging and static references without contacting a server."""

import importlib.util
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_pages", ROOT / "build_pages.py")
assert SPEC is not None and SPEC.loader is not None
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.references = []
        self.images = []
        self.headings = []
        self.div_stack = []
        self.ancestors_by_id = {}

    def handle_starttag(self, tag, attrs):
        properties = dict(attrs)
        if "id" in properties:
            assert properties["id"] not in self.ids
            self.ids.add(properties["id"])
            self.ancestors_by_id[properties["id"]] = tuple(self.div_stack)
        if tag == "div":
            self.div_stack.append(properties.get("class", ""))
        for field in ("src", "href"):
            if field in properties:
                self.references.append(properties[field])
        if tag == "img":
            self.images.append(properties)
        if tag in ("h1", "h2", "h3"):
            self.headings.append(tag)

    def handle_endtag(self, tag):
        if tag == "div":
            self.div_stack.pop()


class StaticSiteTests(unittest.TestCase):
    def test_references_and_accessible_images(self):
        parser = PageParser()
        parser.feed((ROOT / "index.html").read_text(encoding="utf-8-sig"))
        self.assertEqual(parser.headings.count("h1"), 1)
        for reference in parser.references:
            if reference.startswith("#"):
                self.assertIn(reference[1:], parser.ids)
            else:
                self.assertTrue(reference.startswith("./"), reference)
                self.assertTrue((ROOT / reference).is_file(), reference)
        for image in parser.images:
            self.assertIn("alt", image)
            self.assertTrue(int(image["width"]) > 0 and int(image["height"]) > 0)
        self.assertIn("main", parser.ids)

    def test_hero_dialogue_does_not_overlay_pet_scene(self):
        parser = PageParser()
        parser.feed((ROOT / "index.html").read_text(encoding="utf-8-sig"))
        self.assertIn("room-scene", parser.ancestors_by_id["hero-pet-button"])
        self.assertNotIn("room-scene", parser.ancestors_by_id["hero-dialogue"])
        self.assertIn("dialogue-lane", parser.ancestors_by_id["hero-dialogue"])

    def test_pages_allowlist_and_repository_context(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "site"
            BUILD.build(output, "test-owner/test-repo")
            files = {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()}
            self.assertEqual(
                files, set(BUILD.PUBLIC_FILES) | {"repository-context.js", ".nojekyll"}
            )
            self.assertIn(
                '"https://github.com/test-owner/test-repo"',
                (output / "repository-context.js").read_text(encoding="utf-8"),
            )
            self.assertFalse(
                any(p.endswith((".exe", ".zip", ".db", ".sqlite", ".py", ".md")) for p in files)
            )
            self.assertEqual(
                (output / "site-config.js").read_bytes(), (ROOT / "site-config.js").read_bytes()
            )

    def test_invalid_repository_and_existing_output_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "site"
            with self.assertRaises(ValueError):
                BUILD.build(output, "https://example.invalid/user/repo")
            output.mkdir()
            with self.assertRaises(FileExistsError):
                BUILD.build(output)


if __name__ == "__main__":
    unittest.main()
