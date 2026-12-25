"""OKF §6 index.md generation.

Pure computation only: no file is written here. ``cli.py`` owns the
dry-run/diff/write orchestration (see ``okflint index``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from beartype import beartype

from okflint.manifest import Manifest, okf_at_least
from okflint.scanner import (
    _is_excluded,
    frontmatter_block,
    is_dot_path,
    parse_frontmatter,
    read_markdown,
)


@dataclass
class IndexEntry:
    """A single concept file to list in an index.md."""

    filename: str
    title: str
    description: str | None


@beartype
def build_index_content(
    dir_path: Path,
    entries: list[IndexEntry],
    subdirs: list[str],
    subdir_descriptions: dict[str, str] | None = None,
) -> str:
    """Build the OKF §6 markdown body of an index.md for one directory.

    No frontmatter is emitted (safe default with respect to R001).
    Sub-directories are listed before files, both in case-insensitive
    alphabetical order.

    Args:
        dir_path: Directory this index.md belongs to (kept for signature
            symmetry with ``generate_indexes``; the content only depends
            on ``entries``/``subdirs``).
        entries: Concept files to list.
        subdirs: Names of sub-directories that own their own index.md.
        subdir_descriptions: Optional description per sub-directory name.
            A sub-directory without one is listed without a description.

    Returns:
        The markdown body (no frontmatter).
    """
    del dir_path  # content is fully determined by entries/subdirs
    descriptions = subdir_descriptions or {}
    lines: list[str] = []
    for name in sorted(subdirs, key=str.lower):
        link = f"- [{name}/]({name}/index.md)"
        description = descriptions.get(name)
        lines.append(f"{link} — {description}" if description else link)
    for entry in sorted(entries, key=lambda e: e.filename.lower()):
        if entry.description:
            lines.append(f"- [{entry.title}]({entry.filename}) — {entry.description}")
        else:
            lines.append(f"- [{entry.title}]({entry.filename})")

    return "\n".join(lines) + ("\n" if lines else "")


@beartype
def generate_indexes(manifest: Manifest) -> dict[Path, str]:
    """Compute the expected index.md content for every directory in the base.

    Walks every manifest root, respecting ``exclude_patterns`` and skipping
    the reserved index/log files. One entry is produced per directory that
    contains at least one (non-excluded) ``.md`` file, directly or in a
    sub-directory. Performs no write.

    The frontmatter of an existing ``index.md`` at a root (bundle metadata,
    OKF v0.3 §8.1, or `okf_version`) is kept byte for byte at the top of the
    regenerated file: producers that regenerate it MUST keep it. A
    sub-directory index gets no frontmatter. From OKF v0.3 on, files and
    directories whose names start with ``.`` are not part of the bundle
    (§3.2) and are neither listed nor given an index.

    Sub-directory entries get a description only when the manifest's
    ``index`` block asks for one. For a direct sub-directory of a root, the
    ``root_folder_map`` mapping in that root's existing index.md
    frontmatter comes first. Otherwise, with ``folder_main_page``, the
    ``description`` of the sub-directory's main page ``<folder>/<folder>.md``
    is used.

    Args:
        manifest: Loaded and validated OKF manifest.

    Returns:
        Mapping from each directory's expected index.md path to its
        expected content.
    """
    index_name = manifest.base.reserved_files.get("index", "index.md")
    log_name = manifest.base.reserved_files.get("log", "log.md")
    reserved = {index_name, log_name}
    skip_dot_paths = okf_at_least(manifest.resolved_okf_version, "0.3")
    index_cfg = manifest.index

    result: dict[Path, str] = {}

    for root_cfg in manifest.base.roots:
        root = root_cfg.path
        patterns = root_cfg.exclude_patterns
        root_map = (
            _root_folder_map(root / index_name, index_cfg.root_folder_map)
            if index_cfg.root_folder_map
            else {}
        )

        dirs: set[Path] = {root}
        for md_file in root.rglob("*.md"):
            if patterns and _is_excluded(md_file, root, patterns):
                continue
            if skip_dot_paths and is_dot_path(md_file, root):
                continue
            current = md_file.parent
            while True:
                dirs.add(current)
                if current == root:
                    break
                current = current.parent

        for d in dirs:
            entries: list[IndexEntry] = []
            subdirs: list[str] = []
            subdir_descriptions: dict[str, str] = {}

            for child in d.iterdir():
                if child.is_dir():
                    if child in dirs:
                        subdirs.append(child.name)
                        description = root_map.get(child.name) if d == root else None
                        if description is None and index_cfg.folder_main_page:
                            description = _main_page_description(
                                child, root, patterns, reserved
                            )
                        if description:
                            subdir_descriptions[child.name] = description
                    continue
                if child.suffix != ".md" or child.name in reserved:
                    continue
                if patterns and _is_excluded(child, root, patterns):
                    continue
                if skip_dot_paths and is_dot_path(child, root):
                    continue
                fm = _frontmatter_of(child)
                title = str(fm["title"]) if fm and fm.get("title") else child.stem
                entries.append(
                    IndexEntry(
                        filename=child.name,
                        title=title,
                        description=_description(fm),
                    )
                )

            index_path = d / index_name
            body = build_index_content(d, entries, subdirs, subdir_descriptions)
            header = _existing_root_header(index_path) if d == root else None
            result[index_path] = header + "\n" + body if header else body

    return result


def _existing_root_header(index_path: Path) -> str | None:
    """Return the frontmatter block of an existing root index.md, as written.

    Args:
        index_path: Path of the root index.md.

    Returns:
        The raw block, ending with a line break, or None if the file does
        not exist or has no frontmatter block.
    """
    if not index_path.is_file():
        return None
    block = frontmatter_block(read_markdown(index_path, errors="replace"))
    if block is None:
        return None
    return block if block.endswith("\n") else block + "\n"


def _frontmatter_of(path: Path) -> dict[str, Any] | None:
    """Return the parsed frontmatter of a markdown file, or None.

    Args:
        path: Markdown file to read (undecodable bytes are replaced).

    Returns:
        The frontmatter mapping, or None if absent or invalid.
    """
    fm, _ = parse_frontmatter(read_markdown(path, errors="replace"))
    return fm


def _description(fm: dict[str, Any] | None) -> str | None:
    """Return the ``description`` of a frontmatter as a string, if set.

    Args:
        fm: Parsed frontmatter, or None.

    Returns:
        The description, or None if the field is absent or empty.
    """
    return str(fm["description"]) if fm and fm.get("description") else None


def _main_page_description(
    folder: Path, root: Path, patterns: list[str], reserved: set[str]
) -> str | None:
    """Return the description of a folder's main page ``<folder>/<folder>.md``.

    Args:
        folder: Sub-directory to describe.
        root: Manifest root the folder belongs to.
        patterns: The root's exclusion patterns.
        reserved: Reserved file names (index/log), never a main page.

    Returns:
        The main page's description, or None if the page is missing,
        excluded, reserved, or has no description.
    """
    main_page = folder / f"{folder.name}.md"
    if main_page.name in reserved or not main_page.is_file():
        return None
    if patterns and _is_excluded(main_page, root, patterns):
        return None
    return _description(_frontmatter_of(main_page))


def _root_folder_map(index_path: Path, key: str) -> dict[str, str]:
    """Read the folder description mapping from a root index.md frontmatter.

    Args:
        index_path: Path of the root index.md.
        key: Frontmatter key holding a mapping of folder name to description.

    Returns:
        Folder name to description. Empty if the file, its frontmatter or
        the key is missing, or if the key is not a mapping. Entries whose
        value is not a non-empty string are left out.
    """
    if not index_path.is_file():
        return {}
    fm = _frontmatter_of(index_path)
    raw = fm.get(key) if fm else None
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if isinstance(v, str) and v}
