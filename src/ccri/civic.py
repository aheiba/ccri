"""CivicActions Guidebook corpus: clone at a pinned commit, convert to the dataset schema.

Pinning the commit is what makes the experiment reproducible: the same
documents, the same hashes, whatever day the corpus is fetched. The converted
documents carry the pinned commit as their version, so a frozen run manifest
records exactly which guidebook text produced which answers.

The guidebook is third-party content. The cloned checkout lives under work/
(gitignored) and the converted dataset directory is gitignored too: anyone can
regenerate it from the pinned commit with one command.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from .io import digest, write_json

DEFAULT_REPO = "https://github.com/CivicActions/guidebook"

# Checked in order, after GIT_EXECUTABLE and whatever is first on PATH. The
# last three matter on macOS and on Windows installers that do not edit PATH.
_FALLBACK_GIT = (
    r"C:\Program Files\Git\cmd\git.exe",
    r"C:\Program Files (x86)\Git\cmd\git.exe",
    "/usr/bin/git",
    "/usr/local/bin/git",
    "/opt/homebrew/bin/git",
)
_GIT_CACHE: dict[str, str] = {}


def git_executable() -> str:
    """Return a git binary that can actually be executed.

    ``shutil.which`` is not enough: on Windows a PATH entry can point at a
    packaged copy of git that the current interpreter is not allowed to spawn
    (``PermissionError: [WinError 5]``). Each candidate is therefore probed
    with ``--version`` and the first one that runs wins. ``GIT_EXECUTABLE``
    overrides the search entirely.
    """
    if "git" in _GIT_CACHE:
        return _GIT_CACHE["git"]
    candidates: list[str] = []
    override = os.environ.get("GIT_EXECUTABLE", "").strip()
    if override:
        candidates.append(override)
    found = shutil.which("git")
    if found:
        candidates.append(found)
    candidates.extend(_FALLBACK_GIT)
    problems = []
    for candidate in candidates:
        path = Path(candidate)
        if not path.exists():
            continue
        try:
            probe = subprocess.run([str(path), "--version"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            problems.append(f"{path}: {type(exc).__name__}: {exc}")
            continue
        if probe.returncode == 0:
            _GIT_CACHE["git"] = str(path)
            return str(path)
        problems.append(f"{path}: exited {probe.returncode}")
    detail = "; ".join(problems) if problems else "no git binary found on PATH"
    raise RuntimeError(
        "git is required to fetch the corpus and no runnable git was found "
        f"({detail}). Set GIT_EXECUTABLE to a git binary this Python process may execute.")


def _git(*args: str) -> str:
    exe = git_executable()
    try:
        result = subprocess.run([exe, *args], capture_output=True, text=True, timeout=600)
    except PermissionError as exc:
        raise RuntimeError(
            f"cannot execute {exe}: {exc}. Set GIT_EXECUTABLE to a git binary this process may run"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"git {' '.join(args)} timed out after 600s") from exc
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def ensure_checkout(root: Path, repo: str, commit: str) -> Path:
    """Clone into work/guidebook if missing and check out the pinned commit."""
    dest = root / "work" / "guidebook"
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        _git("clone", "-q", repo, str(dest))
    head = _git("-C", str(dest), "rev-parse", "HEAD")
    if head != commit:
        _git("-C", str(dest), "fetch", "-q", "origin")
        _git("-C", str(dest), "checkout", "-q", commit)
        head = _git("-C", str(dest), "rev-parse", "HEAD")
    if head != commit:
        raise RuntimeError(f"Corpus HEAD is {head}, expected pinned {commit}")
    return dest


def clean_markdown(raw: str) -> str:
    raw = re.sub(r"\A---.*?---\s*", "", raw, flags=re.S)   # YAML front matter
    raw = re.sub(r"\{[:.#][^}]*\}", "", raw)               # markdown attribute lists
    return re.sub(r"\n{3,}", "\n\n", raw).strip()


def title_of(text: str, fallback: str) -> str:
    """Use the first level-one heading, else a readable form of the file stem.

    Filenames become ids, so the stem is a slug ("ai-usage-policy"). A slug is
    not a title: it reads badly in the report and in the exported sheet.
    """
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    readable = re.sub(r"[-_]+", " ", fallback).strip()
    return readable.title() if readable else fallback


def convert_tree(base: Path, dirs: list[str], commit: str, min_words: int = 30,
                 warn: Callable[[str], None] | None = None) -> list[dict]:
    """Convert every usable markdown file under the given directories.

    Returns documents in the same schema the synthetic builder emits, with the
    pinned commit as the document version. Pure function of the checkout: no
    git, no network, so it is unit-testable on a temporary tree.

    A configured directory that does not exist is an error; a directory that
    exists but holds no usable markdown is reported through ``warn`` and
    skipped, because guidebook directories come and go between commits.
    """
    documents = []
    for name in dirs:
        folder = base / name
        if not folder.exists():
            raise FileNotFoundError(f"Corpus directory missing in checkout: {name}")
        found = 0
        for path in sorted(folder.rglob("*.md")):
            text = clean_markdown(path.read_text(encoding="utf-8", errors="ignore"))
            if len(text.split()) < min_words:
                continue
            relative = path.relative_to(base).as_posix()
            doc_id = relative[:-3].replace("/", "__")      # safe for filenames
            documents.append({"doc_id": doc_id, "version": commit, "effective_date": "pinned",
                              "title": title_of(text, path.stem), "text": text,
                              "sha256": digest(text), "source_path": relative})
            found += 1
        if found == 0 and warn is not None:
            warn(f"{name}/ contains no markdown of at least {min_words} words at this commit; "
                 f"it contributes no documents")
    if not documents:
        raise ValueError("No usable markdown documents found in the configured directories")
    return documents


def build_dataset(root: Path, dataset_dir: str, repo: str, commit: str, dirs: list[str],
                  warn: Callable[[str], None] | None = None) -> dict:
    """Fetch the pinned guidebook and write documents.json + per-document files."""
    checkout = ensure_checkout(root, repo, commit)
    documents = convert_tree(checkout, dirs, commit, warn=warn)
    folder = root / dataset_dir
    if (folder / "documents.json").exists():
        raise FileExistsError(f"{dataset_dir}/documents.json exists; remove it to rebuild")
    folder.mkdir(parents=True, exist_ok=True)
    docs_folder = folder / "documents"
    docs_folder.mkdir(exist_ok=True)
    for doc in documents:
        (docs_folder / f"{doc['doc_id']}.md").write_text(doc["text"] + "\n", encoding="utf-8")
    write_json(folder / "documents.json", documents)
    return {"dataset_dir": dataset_dir, "documents": len(documents), "commit": commit,
            "dirs": {name: sum(1 for d in documents if d["source_path"].startswith(name + "/"))
                     for name in dirs}}
