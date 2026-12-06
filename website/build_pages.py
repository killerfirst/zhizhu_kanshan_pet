"""Stage the website's explicit public-file allowlist; no app or release files."""

import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PET_NAMES = (
    "classic",
    "pixel",
    "christmas",
    "office",
    "heart",
    "read",
    "think",
    "feed",
    "celebrate",
)
PUBLIC_FILES = (
    "index.html",
    "style.css",
    "app.js",
    "site-config.js",
    *(f"assets/pets/{name}.{ext}" for name in PET_NAMES for ext in ("png", "gif")),
    *(
        f"assets/screens/{name}"
        for name in ("overview.webp", "question.png", "answer.png", "shelf.png", "recall.png")
    ),
)


def build(output: Path, repository: str = "") -> None:
    """Create a fresh output directory without copying source or private data."""
    output = output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError("Output must be outside the website source directory")
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    if repository and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Repository must be OWNER/REPO")
    for name in PUBLIC_FILES:
        source = ROOT / name
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError(f"Missing or unsafe static file: {name}")
    output.mkdir(parents=True)
    for name in PUBLIC_FILES:
        destination = output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    url = f"https://github.com/{repository}" if repository else ""
    (output / "repository-context.js").write_text(
        f"window.KANSHAN_REPOSITORY = {json.dumps(url)};\n", encoding="utf-8"
    )
    (output / ".nojekyll").touch()
    print(f"Staged {len(PUBLIC_FILES) + 2} files in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--repository", default="", help="GitHub OWNER/REPO; optional for local preview"
    )
    args = parser.parse_args()
    build(args.output, args.repository)
