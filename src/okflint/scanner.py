"""Shared Markdown file scanning primitives for OKF."""

from __future__ import annotations

import datetime
import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml
from beartype import beartype

_WIKILINK_RE = re.compile(r"\[\[([^\[\]#|]+?)(?:#([^\[\]|]*?))?(?:\|([^\[\]]*?))?\]\]")
# Destination: ``<...>`` form (group 2) or bare form (group 3) with spaces and
# balanced parentheses; optional quoted title; the title is not captured.
_MD_LINK_RE = re.compile(
    r"\[([^\[\]]*)\]\(\s*"
    r"(?:<([^<>\n]*)>|((?:[^()\n]|\([^()\n]*\))+?))"
    r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'))?\s*\)"
)
_FRONTMATTER_RE = re.compile(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n?", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_HEADER_RE = re.compile(r"^(#{1,2})\s+(.+)$")
# RFC 3986 — un lien porteur d'un schéma est une URI absolue, jamais un
# chemin de la base : okflint ne le résout pas. Le quantifieur "+" (≥ 2
# caractères) évite de prendre une lettre de lecteur Windows (C:/...) pour
# un schéma.
_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]+:")


@dataclass
class Header:
    """Represents an H1 or H2 heading in a file."""

    level: int
    text: str
    line: int


@dataclass
class WikiLink:
    """Represents an Obsidian wikilink [[...]] in a file."""

    raw: str
    target: str
    alias: str | None
    section: str | None
    resolved_path: str | None
    broken: bool
    ambiguous: bool


@dataclass
class MarkdownLink:
    """Represents a markdown link [text](url) in a file."""

    text: str
    target: str
    is_external: bool
    broken: bool


@beartype
def blank_code_spans(content: str) -> str:
    """Blank out fenced code blocks and inline code spans.

    Allows link extraction without false positives inside code zones.
    Replaces code zone content with spaces while preserving character
    positions (line numbers unchanged). An unclosed fence at end of file
    is treated as open until EOF.

    Args:
        content: Raw file body (after frontmatter).

    Returns:
        Content with code blocks masked by spaces.
    """
    lines = content.split("\n")
    result: list[str] = []
    in_fence = False
    for line in lines:
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if indent < 4 and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = not in_fence
            result.append(" " * len(line))
            continue
        if in_fence:
            result.append(" " * len(line))
        else:
            result.append(_INLINE_CODE_RE.sub(lambda m: " " * len(m.group()), line))
    return "\n".join(result)


class _AsWrittenLoader(yaml.SafeLoader):
    """SafeLoader keeping dates and timestamps as the strings written."""


# Drop the implicit timestamp resolver (OKF v0.2 §5: keep each value as
# written). The resolver table is shared with SafeLoader, so copy it first.
_AsWrittenLoader.yaml_implicit_resolvers = {
    first: [
        (tag, regexp)
        for tag, regexp in resolvers
        if tag != "tag:yaml.org,2002:timestamp"
    ]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _to_json_safe(obj: Any) -> Any:
    """Convert non-JSON-serialisable types from YAML parsing.

    Args:
        obj: Arbitrary value returned by the frontmatter loader.

    Returns:
        Equivalent JSON-serialisable value.
    """
    if isinstance(obj, (datetime.date, datetime.datetime)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): _to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_json_safe(v) for v in obj]
    return obj


@beartype
def read_markdown(path: Path, errors: str = "strict") -> str:
    """Read a markdown file as UTF-8, dropping a leading byte-order mark.

    Args:
        path: Path of the file to read.
        errors: Codec error handler (``"strict"`` or ``"replace"``).

    Returns:
        File content without a leading BOM.

    Raises:
        UnicodeDecodeError: If the file is not valid UTF-8 and ``errors``
            is ``"strict"``.
    """
    return path.read_text(encoding="utf-8-sig", errors=errors)


@beartype
def parse_frontmatter(content: str) -> tuple[dict[str, Any] | None, str]:
    """Extract the YAML frontmatter from a markdown file.

    Args:
        content: Full file content.

    Returns:
        Tuple (frontmatter_dict, body) or (None, content) if absent or invalid.
    """
    match = _FRONTMATTER_RE.match(content)
    if not match:
        return None, content
    try:
        fm = yaml.load(match.group(1), Loader=_AsWrittenLoader)
        if not isinstance(fm, dict):
            return None, content
        body = content[match.end() :]
        return _to_json_safe(fm), body
    except yaml.YAMLError:
        return None, content


@beartype
def frontmatter_block(content: str) -> str | None:
    """Return the raw frontmatter block, delimiters included, as written.

    Unlike ``parse_frontmatter``, this does not parse the block, so a
    producer can copy it unchanged (OKF v0.3 §4: do not re-serialize
    values you did not change).

    Args:
        content: Full file content.

    Returns:
        The block from the opening ``---`` line through the closing ``---``
        line (with its line ending, if any), or None if the file does not
        open with a delimited block.
    """
    match = _FRONTMATTER_RE.match(content)
    return match.group(0) if match else None


@beartype
def has_frontmatter_block(content: str) -> bool:
    """Return True if the file opens with a `---`-delimited frontmatter block.

    Unlike ``parse_frontmatter``, this does not parse the block: it tells a
    file with no frontmatter apart from one whose frontmatter is present but
    does not parse as a YAML mapping (OKF v0.3 §3.2 vs §11.1).

    Args:
        content: Full file content.

    Returns:
        True if a delimited block is present, whatever it contains.
    """
    return frontmatter_block(content) is not None


@beartype
def is_dot_path(file: Path, root: Path) -> bool:
    """Return True if a path below root has a component starting with `.`.

    OKF v0.3 §3.2 rule 4: files and directories whose names start with
    ``.`` are not part of the bundle. Only the part of the path below
    ``root`` counts, so a root that itself sits under a dot-directory is
    not affected.

    Args:
        file: Absolute path of the file or directory to test.
        root: Bundle root the path belongs to.

    Returns:
        True if any component of ``file`` relative to ``root`` starts with
        ``.``; False if ``file`` is not under ``root``.
    """
    try:
        rel = file.relative_to(root)
    except ValueError:
        return False
    return any(part.startswith(".") for part in rel.parts)


def _is_excluded(file: Path, root: Path, patterns: list[str]) -> bool:
    """Return True if the file matches any exclusion pattern relative to root.

    Args:
        file: Absolute path of the file to test.
        root: Root from which the relative path is computed.
        patterns: Glob patterns (fnmatch-style, supports **).

    Returns:
        True if the file should be excluded.
    """
    rel = file.relative_to(root).as_posix()
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


@beartype
def build_file_index(
    roots: list[Path],
    exclude_patterns: dict[Path, list[str]] | None = None,
) -> dict[str, list[str]]:
    """Index all .md files under a list of roots for wikilink resolution.

    Args:
        roots: List of roots to index.
        exclude_patterns: Optional per-root exclusion globs. Files matching any
            pattern for their root are omitted from the index.

    Returns:
        Dictionary stem → list of paths relative to the first root.
    """
    index: dict[str, list[str]] = {}
    for root in roots:
        patterns = (exclude_patterns or {}).get(root, [])
        for md_file in root.rglob("*.md"):
            if patterns and _is_excluded(md_file, root, patterns):
                continue
            name = md_file.stem
            rel = md_file.relative_to(root).as_posix()
            if name not in index:
                index[name] = []
            index[name].append(rel)
    return index


@beartype
def extract_wikilinks(
    content: str,
    vault_index: dict[str, list[str]],
) -> list[WikiLink]:
    """Extract and resolve [[...]] wikilinks in the content.

    Args:
        content: Markdown file body.
        vault_index: Vault index (stem → relative paths).

    Returns:
        List of WikiLink with broken/ambiguous status.
    """
    results: list[WikiLink] = []
    for m in _WIKILINK_RE.finditer(content):
        target = m.group(1).strip()
        section = m.group(2).strip() if m.group(2) is not None else None
        alias = m.group(3).strip() if m.group(3) is not None else None

        candidates = vault_index.get(target, [])
        broken = len(candidates) == 0
        ambiguous = len(candidates) > 1
        resolved_path = candidates[0] if candidates else None

        results.append(
            WikiLink(
                raw=m.group(0),
                target=target,
                alias=alias,
                section=section,
                resolved_path=resolved_path,
                broken=broken,
                ambiguous=ambiguous,
            )
        )
    return results


@beartype
def extract_markdown_links(
    content: str,
    file_path: Path,
    bundle_path: Path,
    other_roots: list[Path] | None = None,
) -> list[MarkdownLink]:
    """Extract [text](target) markdown links and verify internal links.

    Targets carrying a URI scheme (RFC 3986), e.g. http://, mailto:, tel:,
    obsidian://, are absolute URIs and are not checked.

    Args:
        content: Markdown file body.
        file_path: Absolute path of the current file.
        bundle_path: Root owning the current file (tried first for absolute
            paths).
        other_roots: Remaining roots of a multi-root base. An absolute path
            not found under ``bundle_path`` is tried against each of these,
            in order, before being reported broken.

    Returns:
        List of MarkdownLink.
    """
    results: list[MarkdownLink] = []
    for m in _MD_LINK_RE.finditer(content):
        text = m.group(1)
        target = (m.group(2) if m.group(2) is not None else m.group(3)).strip()
        if _URI_SCHEME_RE.match(target):
            results.append(
                MarkdownLink(text=text, target=target, is_external=True, broken=False)
            )
            continue
        raw_path, _, _fragment = target.partition("#")
        path_part = unquote(raw_path)
        # Ignore same-file anchors (#section)
        if path_part == "":
            continue
        if path_part.startswith("/"):
            # Absolute path, bundle-relative: owning root first, then the
            # base's other roots (mirrors wikilink resolution at base scale).
            rel = path_part.lstrip("/")
            candidate_roots = [bundle_path, *(other_roots or [])]
            broken = not any((root / rel).exists() for root in candidate_roots)
        else:
            # Path relative to the current file
            resolved = file_path.parent / path_part
            broken = not resolved.exists()

        results.append(
            MarkdownLink(text=text, target=target, is_external=False, broken=broken)
        )
    return results


@beartype
def extract_headers(content: str) -> list[Header]:
    """Extract H1 and H2 headings with their line number in the body.

    Must receive content pre-blanked via blank_code_spans to ignore
    `#` characters inside code blocks.

    Args:
        content: File body with code blocks masked.

    Returns:
        List of Header (levels 1 and 2 only).
    """
    headers: list[Header] = []
    for i, line in enumerate(content.splitlines(), start=1):
        m = _HEADER_RE.match(line)
        if m:
            headers.append(
                Header(level=len(m.group(1)), text=m.group(2).strip(), line=i)
            )
    return headers
