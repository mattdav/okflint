"""Tests for Markdown file scanning primitives."""

from __future__ import annotations

from pathlib import Path

from okflint.scanner import (
    blank_code_spans,
    build_file_index,
    extract_headers,
    extract_markdown_links,
    extract_wikilinks,
    frontmatter_block,
    has_frontmatter_block,
    is_dot_path,
    parse_frontmatter,
)

# ---------------------------------------------------------------------------
# parse_frontmatter
# ---------------------------------------------------------------------------


class TestParseFrontmatter:
    def test_valid_frontmatter_returns_dict_and_body(self) -> None:
        content = "---\ntype: Reference\n---\n# Body\n"
        fm, body = parse_frontmatter(content)
        assert fm == {"type": "Reference"}
        assert "# Body" in body

    def test_no_frontmatter_returns_none(self) -> None:
        content = "# No frontmatter\n"
        fm, body = parse_frontmatter(content)
        assert fm is None
        assert body == content

    def test_invalid_yaml_returns_none(self) -> None:
        # colons inside a plain scalar can confuse PyYAML
        content = "---\nkey: [unclosed\n---\n# Body\n"
        fm, _ = parse_frontmatter(content)
        assert fm is None

    def test_impossible_calendar_date_kept_as_written(self) -> None:
        # Valid YAML: an impossible date is a value for the rules, not F001.
        content = "---\ntype: Reference\ncreated: 2026-02-30\n---\n# Body\n"
        fm, body = parse_frontmatter(content)
        assert fm == {"type": "Reference", "created": "2026-02-30"}
        assert body == "# Body\n"

    def test_parse_frontmatter_keeps_timestamps_as_written(self) -> None:
        content = (
            "---\ntype: Reference\n"
            "stale_after: 2026-01-01T00:00:00Z\n"
            "other: 2026-01-01 00:00:00+00:00\n"
            "day: 2026-01-01\n---\n"
        )
        fm, _ = parse_frontmatter(content)
        assert fm == {
            "type": "Reference",
            "stale_after": "2026-01-01T00:00:00Z",
            "other": "2026-01-01 00:00:00+00:00",
            "day": "2026-01-01",
        }

    def test_non_dict_yaml_returns_none(self) -> None:
        content = "---\n- item1\n- item2\n---\n# Body\n"
        fm, _ = parse_frontmatter(content)
        assert fm is None

    def test_date_coerced_to_iso_string(self) -> None:
        content = "---\ntype: JournalEntry\ncreated: 2026-05-01\n---\n"
        fm, _ = parse_frontmatter(content)
        assert fm is not None
        assert fm["created"] == "2026-05-01"


# ---------------------------------------------------------------------------
# blank_code_spans
# ---------------------------------------------------------------------------


class TestBlankCodeSpans:
    def test_inline_code_masked(self) -> None:
        content = "See `[[wikilink]]` here"
        result = blank_code_spans(content)
        assert "[[wikilink]]" not in result

    def test_fenced_code_block_masked(self) -> None:
        content = "```\n[[NotALink]]\n```\n# Real"
        result = blank_code_spans(content)
        assert "[[NotALink]]" not in result
        assert "# Real" in result

    def test_unclosed_fence_masked_to_eof(self) -> None:
        content = "Before\n```\n[[Link]]\nmore content"
        result = blank_code_spans(content)
        assert "[[Link]]" not in result

    def test_tilde_fence_masked(self) -> None:
        content = "~~~\n[[TildeLink]]\n~~~\nOutside"
        result = blank_code_spans(content)
        assert "[[TildeLink]]" not in result
        assert "Outside" in result

    def test_regular_content_preserved(self) -> None:
        content = "Normal [[wikilink]] here"
        result = blank_code_spans(content)
        assert "[[wikilink]]" in result


# ---------------------------------------------------------------------------
# extract_wikilinks
# ---------------------------------------------------------------------------


class TestExtractWikilinks:
    def test_simple_wikilink_resolved(self) -> None:
        index = {"Note": ["Note.md"]}
        links = extract_wikilinks("See [[Note]] here", index)
        assert len(links) == 1
        assert links[0].target == "Note"
        assert not links[0].broken
        assert not links[0].ambiguous

    def test_broken_wikilink(self) -> None:
        links = extract_wikilinks("[[Missing]]", {})
        assert links[0].broken

    def test_ambiguous_wikilink(self) -> None:
        index = {"Note": ["a/Note.md", "b/Note.md"]}
        links = extract_wikilinks("[[Note]]", index)
        assert links[0].ambiguous

    def test_wikilink_with_alias(self) -> None:
        index = {"Target": ["Target.md"]}
        links = extract_wikilinks("[[Target|Alias]]", index)
        assert links[0].alias == "Alias"
        assert links[0].target == "Target"

    def test_wikilink_with_section(self) -> None:
        index = {"Doc": ["Doc.md"]}
        links = extract_wikilinks("[[Doc#Section]]", index)
        assert links[0].section == "Section"


# ---------------------------------------------------------------------------
# extract_markdown_links
# ---------------------------------------------------------------------------


class TestExtractMarkdownLinks:
    def test_external_link_not_broken(self, tmp_path: Path) -> None:
        file = tmp_path / "doc.md"
        file.touch()
        links = extract_markdown_links("[Google](https://google.com)", file, tmp_path)
        assert len(links) == 1
        assert links[0].is_external
        assert not links[0].broken

    def test_relative_link_existing(self, tmp_path: Path) -> None:
        target = tmp_path / "other.md"
        target.touch()
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Other](other.md)", src, tmp_path)
        assert not links[0].broken

    def test_relative_link_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Missing](missing.md)", src, tmp_path)
        assert links[0].broken

    def test_extract_markdown_links_angle_brackets_parent_dir_resolved(
        self, tmp_path: Path
    ) -> None:
        target = tmp_path / "ADR — Architecture" / "ADR-033 — retour, blocages.md"
        target.parent.mkdir()
        target.touch()
        src = tmp_path / "Optimizer" / "Presents.md"
        src.parent.mkdir()
        src.touch()
        content = "[a](<../ADR — Architecture/ADR-033 — retour, blocages.md>)"
        links = extract_markdown_links(content, src, tmp_path)
        assert [link.broken for link in links] == [False]

    def test_extract_markdown_links_angle_brackets_fragment_resolved(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "Fiches").mkdir()
        (tmp_path / "Fiches" / "AA-095 — Runner.md").touch()
        src = tmp_path / "Optimizer" / "Presents.md"
        src.parent.mkdir()
        src.touch()
        content = (
            "[a](<../Fiches/AA-095 — Runner.md#Questions>)\n"
            '[b](<../Fiches/AA-095 — Runner.md> "titre")'
        )
        links = extract_markdown_links(content, src, tmp_path)
        assert [link.broken for link in links] == [False, False]

    def test_extract_markdown_links_percent_encoded_fragment_resolved(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "Fiches").mkdir()
        (tmp_path / "Fiches" / "AA-095 — Runner.md").touch()
        src = tmp_path / "Optimizer" / "Presents.md"
        src.parent.mkdir()
        src.touch()
        content = "[a](../Fiches/AA-095%20%E2%80%94%20Runner.md#Questions)"
        links = extract_markdown_links(content, src, tmp_path)
        assert [link.broken for link in links] == [False]

    def test_extract_markdown_links_adr033_forms_missing_broken(
        self, tmp_path: Path
    ) -> None:
        src = tmp_path / "Optimizer" / "Absents.md"
        src.parent.mkdir()
        src.touch()
        content = (
            "[a](<../ADR — X/ADR-999 — absent.md>)\n"
            "[b](<../Fiches/AA-999 — absent.md#Questions>)\n"
            "[c](../Fiches/AA-999%20%E2%80%94%20absent.md)\n"
            "[d](../Fiches/AA-999%20%E2%80%94%20absent.md#Questions)\n"
            '[e](<../Fiches/AA-999 — absent.md> "titre")'
        )
        links = extract_markdown_links(content, src, tmp_path)
        assert [link.broken for link in links] == [True] * 5

    def test_anchor_link_ignored(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Section](#my-section)", src, tmp_path)
        assert len(links) == 0

    def test_relative_link_with_anchor_existing(self, tmp_path: Path) -> None:
        target = tmp_path / "other.md"
        target.touch()
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Other](other.md#anchor)", src, tmp_path)
        assert not links[0].broken

    def test_relative_link_with_anchor_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Other](other.md#anchor)", src, tmp_path)
        assert links[0].broken

    def test_absolute_link_with_anchor_existing(self, tmp_path: Path) -> None:
        target = tmp_path / "abs" / "path.md"
        target.parent.mkdir()
        target.touch()
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Abs](/abs/path.md#frag)", src, tmp_path)
        assert not links[0].broken

    def test_link_without_fragment_still_resolved(self, tmp_path: Path) -> None:
        target = tmp_path / "existing.md"
        target.touch()
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Existing](existing.md)", src, tmp_path)
        assert not links[0].broken

    def test_ticket_case_anchor_with_special_chars(self, tmp_path: Path) -> None:
        target = tmp_path / "fichier.md"
        target.touch()
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links(
            "[A](fichier.md#dax001-use-simple-...-arguments) "
            "[B](fichier.md#qry002-...-__valuefilterdm)",
            src,
            tmp_path,
        )
        assert not links[0].broken
        assert not links[1].broken

    def test_absolute_link_found_in_other_root(self, tmp_path: Path) -> None:
        root_a = tmp_path / "a"
        root_b = tmp_path / "b"
        root_a.mkdir()
        root_b.mkdir()
        src = root_a / "doc.md"
        src.touch()
        (root_b / "shared.md").touch()
        links = extract_markdown_links("[Shared](/shared.md)", src, root_a, [root_b])
        assert not links[0].broken

    def test_absolute_link_missing_in_all_roots(self, tmp_path: Path) -> None:
        root_a = tmp_path / "a"
        root_b = tmp_path / "b"
        root_a.mkdir()
        root_b.mkdir()
        src = root_a / "doc.md"
        src.touch()
        links = extract_markdown_links("[Missing](/absent.md)", src, root_a, [root_b])
        assert links[0].broken

    def test_mailto_link_not_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Mail](mailto:a@b.com)", src, tmp_path)
        assert links[0].is_external
        assert not links[0].broken

    def test_tel_link_not_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Call](tel:+123456789)", src, tmp_path)
        assert links[0].is_external
        assert not links[0].broken

    def test_obsidian_scheme_link_not_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links(
            "[Open](obsidian://open?vault=V&file=F)", src, tmp_path
        )
        assert links[0].is_external
        assert not links[0].broken

    def test_relative_link_neighbor_missing_still_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Neighbor](./voisin.md)", src, tmp_path)
        assert links[0].broken

    def test_relative_link_neighbor_existing_still_not_broken(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "voisin.md").touch()
        src = tmp_path / "src.md"
        src.touch()
        links = extract_markdown_links("[Neighbor](./voisin.md)", src, tmp_path)
        assert not links[0].broken

    def test_link_forms_existing_target_not_broken(self, tmp_path: Path) -> None:
        for name in ("B.md", "B — é.md", "C (p).md"):
            (tmp_path / name).touch()
        src = tmp_path / "src.md"
        src.touch()
        content = (
            "[1](B.md) [2](B — é.md) [3](<B.md>) [4](<B — é.md>) [5](<C (p).md>) "
            '[6](C (p).md) [7](B%20%E2%80%94%20%C3%A9.md) [8](B.md "titre")'
        )
        links = extract_markdown_links(content, src, tmp_path)
        assert len(links) == 8
        assert not any(link.broken for link in links)

    def test_link_forms_missing_target_all_broken(self, tmp_path: Path) -> None:
        src = tmp_path / "src.md"
        src.touch()
        content = (
            "[a](absent.md) [b](<absent — é.md>) [c](absent (p).md) "
            "[d](<absent (p).md>) [e](absent%20x.md)"
        )
        links = extract_markdown_links(content, src, tmp_path)
        assert len(links) == 5
        assert all(link.broken for link in links)


# ---------------------------------------------------------------------------
# build_file_index
# ---------------------------------------------------------------------------


class TestBuildFileIndex:
    def test_indexes_md_files(self, tmp_path: Path) -> None:
        (tmp_path / "Note.md").write_text("# Note", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "Other.md").write_text("# Other", encoding="utf-8")
        index = build_file_index([tmp_path])
        assert "Note" in index
        assert "Other" in index

    def test_duplicate_names_lists_multiple(self, tmp_path: Path) -> None:
        (tmp_path / "a").mkdir()
        (tmp_path / "b").mkdir()
        (tmp_path / "a" / "Note.md").write_text("# Note", encoding="utf-8")
        (tmp_path / "b" / "Note.md").write_text("# Note", encoding="utf-8")
        index = build_file_index([tmp_path])
        assert len(index["Note"]) == 2


class TestBuildFileIndexExclude:
    def _make_tree(self, root: Path) -> None:
        (root / ".venv" / "lib").mkdir(parents=True)
        (root / ".venv" / "lib" / "x.md").write_text("x", encoding="utf-8")
        (root / "src" / "pkg" / "data").mkdir(parents=True)
        (root / "src" / "pkg" / "data" / "report.md").write_text("r", encoding="utf-8")
        (root / "src" / "pkg" / "data" / "plans").mkdir()
        (root / "src" / "pkg" / "data" / "plans" / "plan.md").write_text(
            "p", encoding="utf-8"
        )
        (root / "src" / "venv_utils.md").write_text("v", encoding="utf-8")
        (root / "notes.md").write_text("n", encoding="utf-8")

    def test_venv_pattern_excludes_nested_file(self, tmp_path: Path) -> None:
        self._make_tree(tmp_path)
        index = build_file_index([tmp_path], {tmp_path: [".venv/**"]})
        assert "x" not in index

    def test_venv_pattern_keeps_non_venv_file(self, tmp_path: Path) -> None:
        self._make_tree(tmp_path)
        index = build_file_index([tmp_path], {tmp_path: [".venv/**"]})
        assert "venv_utils" in index
        assert "notes" in index

    def test_data_glob_excludes_nested_files(self, tmp_path: Path) -> None:
        self._make_tree(tmp_path)
        index = build_file_index([tmp_path], {tmp_path: ["src/**/data/**"]})
        assert "report" not in index
        assert "plan" not in index

    def test_data_glob_keeps_root_note(self, tmp_path: Path) -> None:
        self._make_tree(tmp_path)
        index = build_file_index([tmp_path], {tmp_path: ["src/**/data/**"]})
        assert "notes" in index

    def test_cookiecutter_pattern_excludes_template(self, tmp_path: Path) -> None:
        tpl = tmp_path / "{{cookiecutter.project_name}}"
        tpl.mkdir()
        (tpl / "README.md").write_text("r", encoding="utf-8")
        (tmp_path / "outside.md").write_text("o", encoding="utf-8")
        index = build_file_index([tmp_path], {tmp_path: ["{{cookiecutter.*}}/**"]})
        assert "README" not in index
        assert "outside" in index

    def test_no_exclude_patterns_unchanged(self, tmp_path: Path) -> None:
        self._make_tree(tmp_path)
        index_plain = build_file_index([tmp_path])
        index_empty = build_file_index([tmp_path], {tmp_path: []})
        assert set(index_plain.keys()) == set(index_empty.keys())

    def test_root_without_patterns_unaffected(self, tmp_path: Path) -> None:
        root_a = tmp_path / "a"
        root_b = tmp_path / "b"
        root_a.mkdir()
        root_b.mkdir()
        (root_a / ".venv").mkdir()
        (root_a / ".venv" / "x.md").write_text("x", encoding="utf-8")
        (root_b / "note.md").write_text("n", encoding="utf-8")
        # Only root_a has exclusion; root_b should be fully indexed
        index = build_file_index([root_a, root_b], {root_a: [".venv/**"]})
        assert "x" not in index
        assert "note" in index


# ---------------------------------------------------------------------------
# extract_headers
# ---------------------------------------------------------------------------


class TestExtractHeaders:
    def test_extracts_h1_and_h2(self) -> None:
        content = "# Title\n## Section\n### Ignored\n"
        blanked = blank_code_spans(content)
        headers = extract_headers(blanked)
        assert len(headers) == 2
        assert headers[0].level == 1
        assert headers[1].level == 2

    def test_header_in_code_not_extracted(self) -> None:
        content = "```\n# NotAHeader\n```\n# RealHeader"
        blanked = blank_code_spans(content)
        headers = extract_headers(blanked)
        assert len(headers) == 1
        assert headers[0].text == "RealHeader"


# ---------------------------------------------------------------------------
# frontmatter_block / has_frontmatter_block / is_dot_path
# ---------------------------------------------------------------------------


class TestFrontmatterBlock:
    def test_returns_block_as_written(self) -> None:
        content = '---\nokf_version: "0.3"  # keep me\ntitle: A\n---\n# Body\n'
        assert (
            frontmatter_block(content)
            == '---\nokf_version: "0.3"  # keep me\ntitle: A\n---\n'
        )

    def test_returns_unparsable_block(self) -> None:
        content = "---\ntitle: [unclosed\n---\n"
        assert frontmatter_block(content) == content
        assert has_frontmatter_block(content)

    def test_none_without_block(self) -> None:
        assert frontmatter_block("# Body\n") is None
        assert not has_frontmatter_block("# Body\n")


class TestIsDotPath:
    def test_file_in_dot_directory(self, tmp_path: Path) -> None:
        assert is_dot_path(tmp_path / ".github" / "x.md", tmp_path)

    def test_dot_file(self, tmp_path: Path) -> None:
        assert is_dot_path(tmp_path / "sub" / ".draft.md", tmp_path)

    def test_regular_file(self, tmp_path: Path) -> None:
        assert not is_dot_path(tmp_path / "sub" / "x.md", tmp_path)

    def test_root_under_dot_directory_does_not_count(self, tmp_path: Path) -> None:
        root = tmp_path / ".config" / "kb"
        assert not is_dot_path(root / "x.md", root)

    def test_path_outside_root(self, tmp_path: Path) -> None:
        assert not is_dot_path(tmp_path / ".x.md", tmp_path / "kb")
