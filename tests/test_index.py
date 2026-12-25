"""Tests for OKF §6 index.md generation."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from okflint.cli import _cmd_index, build_parser
from okflint.index import IndexEntry, build_index_content, generate_indexes
from okflint.manifest import load_manifest
from okflint.validate import run_validate

# ---------------------------------------------------------------------------
# build_index_content
# ---------------------------------------------------------------------------


class TestBuildIndexContent:
    def test_title_from_frontmatter(self, tmp_path: Path) -> None:
        entries = [IndexEntry(filename="a.md", title="My Title", description=None)]
        content = build_index_content(tmp_path, entries, [])
        assert content == "- [My Title](a.md)\n"

    def test_filename_fallback_when_no_title(self, tmp_path: Path) -> None:
        entries = [IndexEntry(filename="my-file.md", title="my-file", description=None)]
        content = build_index_content(tmp_path, entries, [])
        assert content == "- [my-file](my-file.md)\n"

    def test_description_present(self, tmp_path: Path) -> None:
        entries = [
            IndexEntry(filename="a.md", title="A", description="Some description")
        ]
        content = build_index_content(tmp_path, entries, [])
        assert content == "- [A](a.md) — Some description\n"

    def test_description_absent_no_orphan_dash(self, tmp_path: Path) -> None:
        entries = [IndexEntry(filename="a.md", title="A", description=None)]
        content = build_index_content(tmp_path, entries, [])
        assert "—" not in content

    def test_deterministic_sort_subdirs_then_files(self, tmp_path: Path) -> None:
        entries = [
            IndexEntry(filename="Zebra.md", title="Zebra", description=None),
            IndexEntry(filename="apple.md", title="Apple", description=None),
        ]
        subdirs = ["Charlie", "bravo"]
        content = build_index_content(tmp_path, entries, subdirs)
        lines = content.splitlines()
        assert lines == [
            "- [bravo/](bravo/index.md)",
            "- [Charlie/](Charlie/index.md)",
            "- [Apple](apple.md)",
            "- [Zebra](Zebra.md)",
        ]

    def test_empty_directory_yields_empty_content(self, tmp_path: Path) -> None:
        assert build_index_content(tmp_path, [], []) == ""


# ---------------------------------------------------------------------------
# generate_indexes
# ---------------------------------------------------------------------------


class TestGenerateIndexes:
    def test_one_index_per_directory(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        make_md(root / "sub" / "b.md", "---\ntype: Reference\ntitle: B\n---\n")
        manifest = load_manifest(manifest_path)

        indexes = generate_indexes(manifest)

        assert root / "index.md" in indexes
        assert root / "sub" / "index.md" in indexes
        assert "[sub/](sub/index.md)" in indexes[root / "index.md"]
        assert "[B](b.md)" in indexes[root / "sub" / "index.md"]

    def test_non_utf8_file_falls_back_to_filename(
        self,
        minimal_manifest: tuple[Path, Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        (root / "latin1.md").write_bytes(b"---\ntype: X\n---\n\xe9\n")
        manifest = load_manifest(manifest_path)

        indexes = generate_indexes(manifest)

        assert "[latin1](latin1.md)" in indexes[root / "index.md"]

    def test_respects_exclude_patterns(self, tmp_path: Path) -> None:
        import yaml

        root = tmp_path / "root"
        root.mkdir()
        (root / "keep.md").write_text(
            "---\ntype: Reference\ntitle: Keep\n---\n", encoding="utf-8"
        )
        excluded_dir = root / "excluded"
        excluded_dir.mkdir()
        (excluded_dir / "skip.md").write_text(
            "---\ntype: Reference\ntitle: Skip\n---\n", encoding="utf-8"
        )
        manifest_path = tmp_path / "manifest.yaml"
        manifest_path.write_text(
            yaml.dump(
                {
                    "okf_version": "0.1",
                    "base": {
                        "name": "test-base",
                        "roots": [
                            {
                                "path": root.as_posix(),
                                "exclude_patterns": ["excluded/**"],
                            }
                        ],
                        "reserved_files": {"index": "index.md", "log": "log.md"},
                    },
                },
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        manifest = load_manifest(manifest_path)

        indexes = generate_indexes(manifest)

        assert root / "excluded" / "index.md" not in indexes
        assert "excluded" not in indexes[root / "index.md"]

    def test_respects_exclude_patterns_single_file(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "keep.md", "---\ntype: Reference\ntitle: Keep\n---\n")
        make_md(root / "skip.md", "---\ntype: Reference\ntitle: Skip\n---\n")
        manifest = load_manifest(manifest_path)
        manifest.base.roots[0].exclude_patterns.append("skip.md")

        content = generate_indexes(manifest)[root / "index.md"]

        assert "Keep" in content
        assert "Skip" not in content

    def test_ignores_reserved_index_and_log(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "index.md", "old content\n")
        make_md(root / "log.md", "## 2026-01-01\n\nEntry.\n")
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        manifest = load_manifest(manifest_path)

        indexes = generate_indexes(manifest)

        content = indexes[root / "index.md"]
        assert "log.md" not in content
        assert "index.md" not in content
        assert "[A](a.md)" in content


# ---------------------------------------------------------------------------
# R001 conformance of generated indexes
# ---------------------------------------------------------------------------


class TestGeneratedIndexesAreR001Conformant:
    def test_validate_raises_no_r001(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        make_md(root / "sub" / "b.md", "---\ntype: Reference\ntitle: B\n---\n")
        manifest = load_manifest(manifest_path)

        for path, content in generate_indexes(manifest).items():
            path.write_text(content, encoding="utf-8")

        errors, code = run_validate(manifest_path, [root])
        assert all(e.code != "R001" for e in errors)
        assert code == 0


# ---------------------------------------------------------------------------
# Idempotence
# ---------------------------------------------------------------------------


class TestIdempotence:
    def test_generate_twice_is_identical(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        make_md(root / "sub" / "b.md", "---\ntype: Reference\ntitle: B\n---\n")
        manifest = load_manifest(manifest_path)

        first = generate_indexes(manifest)
        second = generate_indexes(manifest)

        assert first == second


# ---------------------------------------------------------------------------
# _cmd_index — dry-run and --apply
# ---------------------------------------------------------------------------


class TestCmdIndex:
    def test_dry_run_writes_nothing(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        parser = build_parser()
        args = parser.parse_args(["index", "--manifest", str(manifest_path)])

        assert _cmd_index(args) == 0
        assert not (root / "index.md").exists()

    def test_apply_writes_then_second_apply_writes_nothing(
        self,
        minimal_manifest: tuple[Path, Path],
        make_md: Callable[[Path, str], Path],
        capsys: object,
    ) -> None:
        manifest_path, root = minimal_manifest
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        parser = build_parser()

        args = parser.parse_args(["index", "--manifest", str(manifest_path), "--apply"])
        assert _cmd_index(args) == 0
        assert (root / "index.md").exists()
        written_first = (root / "index.md").read_text(encoding="utf-8")

        args_again = parser.parse_args(
            ["index", "--manifest", str(manifest_path), "--apply"]
        )
        assert _cmd_index(args_again) == 0
        written_second = (root / "index.md").read_text(encoding="utf-8")

        assert written_first == written_second

    def test_no_manifest_no_vault_exit_2(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["index"])
        assert _cmd_index(args) == 2

    def test_bad_manifest_exit_2(self, tmp_path: Path) -> None:
        bad_manifest = tmp_path / "bad.yaml"
        bad_manifest.write_text("okf_version: '0.1'\n", encoding="utf-8")
        parser = build_parser()
        args = parser.parse_args(["index", "--manifest", str(bad_manifest)])
        assert _cmd_index(args) == 2

    def test_vault_json_mode_applies_each_bundle(
        self,
        tmp_path: Path,
        make_md: Callable[[Path, str], Path],
    ) -> None:
        import json

        import yaml

        bundle = tmp_path / "bundle"
        bundle.mkdir()
        make_md(bundle / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        manifest_path = bundle / "okf-base.yaml"
        manifest_path.write_text(
            yaml.dump(
                {
                    "okf_version": "0.1",
                    "base": {
                        "name": "b",
                        "roots": [{"path": bundle.as_posix()}],
                        "reserved_files": {"index": "index.md", "log": "log.md"},
                    },
                },
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        vault_path = tmp_path / "okf-vault.json"
        vault_path.write_text(
            json.dumps(
                {
                    "okf_vault_version": "0.1",
                    "name": "v",
                    "bundles": [{"path": bundle.as_posix()}],
                }
            ),
            encoding="utf-8",
        )
        parser = build_parser()
        args = parser.parse_args(["index", "--vault", str(vault_path), "--apply"])

        assert _cmd_index(args) == 0
        assert (bundle / "index.md").exists()

    def test_vault_json_skips_bundle_with_bad_manifest(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        import json

        bundle = tmp_path / "bundle"
        bundle.mkdir()
        (bundle / "okf-base.yaml").write_text("okf_version: '0.1'\n", encoding="utf-8")
        vault_path = tmp_path / "okf-vault.json"
        vault_path.write_text(
            json.dumps(
                {
                    "okf_vault_version": "0.1",
                    "name": "v",
                    "bundles": [{"path": bundle.as_posix()}],
                }
            ),
            encoding="utf-8",
        )
        parser = build_parser()
        args = parser.parse_args(["index", "--vault", str(vault_path)])

        assert _cmd_index(args) == 0
        assert "Warning:" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Root index frontmatter is kept (OKF v0.3 §8.1); dot-paths skipped on 0.3
# ---------------------------------------------------------------------------


def _versioned_manifest(tmp_path: Path, version: str) -> tuple[Path, Path]:
    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    manifest_path = tmp_path / "m.yaml"
    manifest_path.write_text(
        f"okf_version: '{version}'\n"
        "base:\n"
        "  roots:\n"
        f"    - path: '{root.as_posix()}'\n"
        "  reserved_files:\n"
        "    index: index.md\n"
        "    log: log.md\n",
        encoding="utf-8",
    )
    return manifest_path, root


_ROOT_HEADER = (
    "---\n"
    'okf_version: "0.3"\n'
    "title: Acme   # spacing and comment kept as written\n"
    "license: CC-BY-4.0\n"
    "x-acme-owner: team:data\n"
    "---\n"
)


class TestRootIndexFrontmatterKept:
    def test_root_header_kept_verbatim(self, tmp_path: Path) -> None:
        manifest_path, root = _versioned_manifest(tmp_path, "0.3")
        (root / "index.md").write_text(_ROOT_HEADER + "# Old body\n", encoding="utf-8")
        (root / "a.md").write_text("---\ntype: X\ntitle: A\n---\n", encoding="utf-8")

        content = generate_indexes(load_manifest(manifest_path))[root / "index.md"]

        assert content == _ROOT_HEADER + "\n- [A](a.md)\n"

    def test_okf_version_header_kept_on_02(self, tmp_path: Path) -> None:
        manifest_path, root = _versioned_manifest(tmp_path, "0.2")
        header = "---\nokf_version: '0.2'\n---\n"
        (root / "index.md").write_text(header + "# Old\n", encoding="utf-8")
        (root / "a.md").write_text("---\ntype: X\n---\n", encoding="utf-8")

        content = generate_indexes(load_manifest(manifest_path))[root / "index.md"]

        assert content.startswith(header)

    def test_subfolder_header_not_kept(self, tmp_path: Path) -> None:
        manifest_path, root = _versioned_manifest(tmp_path, "0.3")
        (root / "sub").mkdir()
        (root / "sub" / "index.md").write_text(
            "---\ntitle: Sub\n---\n# Old\n", encoding="utf-8"
        )
        (root / "sub" / "b.md").write_text("---\ntype: X\n---\n", encoding="utf-8")

        content = generate_indexes(load_manifest(manifest_path))[
            root / "sub" / "index.md"
        ]

        assert not content.startswith("---")

    def test_apply_keeps_header_and_is_stable(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        manifest_path, root = _versioned_manifest(tmp_path, "0.3")
        (root / "index.md").write_text(_ROOT_HEADER, encoding="utf-8")
        (root / "a.md").write_text("---\ntype: X\ntitle: A\n---\n", encoding="utf-8")
        args = build_parser().parse_args(
            ["index", "--manifest", str(manifest_path), "--apply"]
        )

        assert _cmd_index(args) == 0
        written = (root / "index.md").read_text(encoding="utf-8")
        assert written.startswith(_ROOT_HEADER)

        assert _cmd_index(args) == 0
        assert "index.md up to date" in capsys.readouterr().out
        assert (root / "index.md").read_text(encoding="utf-8") == written

    def test_kept_header_passes_r001_on_03(self, tmp_path: Path) -> None:
        manifest_path, root = _versioned_manifest(tmp_path, "0.3")
        (root / "index.md").write_text(_ROOT_HEADER, encoding="utf-8")
        (root / "a.md").write_text("---\ntype: X\n---\n", encoding="utf-8")
        for path, content in generate_indexes(load_manifest(manifest_path)).items():
            path.write_text(content, encoding="utf-8")

        diags, code = run_validate(manifest_path, [root])

        assert "R001" not in {d.code for d in diags}
        assert code == 0


class TestIndexDotPaths:
    def _bundle(self, tmp_path: Path, version: str) -> tuple[Path, Path]:
        manifest_path, root = _versioned_manifest(tmp_path, version)
        (root / ".github").mkdir()
        (root / ".github" / "x.md").write_text("# x\n", encoding="utf-8")
        (root / ".hidden.md").write_text("---\ntype: X\n---\n", encoding="utf-8")
        (root / "a.md").write_text("---\ntype: X\n---\n", encoding="utf-8")
        return manifest_path, root

    def test_dot_paths_not_indexed_on_03(self, tmp_path: Path) -> None:
        manifest_path, root = self._bundle(tmp_path, "0.3")
        indexes = generate_indexes(load_manifest(manifest_path))
        assert set(indexes) == {root / "index.md"}
        assert indexes[root / "index.md"] == "- [a](a.md)\n"

    def test_dot_paths_indexed_on_02(self, tmp_path: Path) -> None:
        manifest_path, root = self._bundle(tmp_path, "0.2")
        indexes = generate_indexes(load_manifest(manifest_path))
        assert root / ".github" / "index.md" in indexes
        assert ".hidden.md" in indexes[root / "index.md"]


# ---------------------------------------------------------------------------
# Folder descriptions (manifest `index` block)
# ---------------------------------------------------------------------------


def _write_index_manifest(tmp_path: Path, index_block: dict[str, object]) -> Path:
    """Write a manifest whose single root is ``tmp_path / "root"``."""
    import yaml

    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    data: dict[str, object] = {
        "okf_version": "0.1",
        "base": {
            "name": "test-base",
            "roots": [{"path": root.as_posix()}],
            "reserved_files": {"index": "index.md", "log": "log.md"},
        },
    }
    if index_block:
        data["index"] = index_block
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text(yaml.dump(data, allow_unicode=True), encoding="utf-8")
    return manifest_path


_FOLDER_MAP_HEADER = (
    "---\nx-acme-folders:\n  company: Plan and team.\n  sales: 42\n---\n"
)


class TestBuildIndexContentSubdirDescriptions:
    def test_build_index_content_subdir_description_rendered(
        self, tmp_path: Path
    ) -> None:
        content = build_index_content(tmp_path, [], ["a", "b"], {"a": "About A."})
        assert content == "- [a/](a/index.md) — About A.\n- [b/](b/index.md)\n"

    def test_build_index_content_no_descriptions_unchanged(
        self, tmp_path: Path
    ) -> None:
        assert build_index_content(tmp_path, [], ["a"], {}) == build_index_content(
            tmp_path, [], ["a"]
        )


class TestGenerateIndexesFolderDescriptions:
    def test_generate_indexes_main_page_description_used(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(tmp_path, {"folder_main_page": True})
        root = tmp_path / "root"
        make_md(
            root / "company" / "decisions" / "decisions.md",
            "---\ntype: Overview\ntitle: Decisions\n"
            "description: One record per decision.\n---\n",
        )

        indexes = generate_indexes(load_manifest(manifest_path))

        assert indexes[root / "company" / "index.md"] == (
            "- [decisions/](decisions/index.md) — One record per decision.\n"
        )
        # `company/` has no company/company.md: no description.
        assert indexes[root / "index.md"] == "- [company/](company/index.md)\n"

    def test_generate_indexes_main_page_without_description_bare(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(tmp_path, {"folder_main_page": True})
        root = tmp_path / "root"
        make_md(root / "sub" / "sub.md", "---\ntype: Overview\ntitle: Sub\n---\n")

        indexes = generate_indexes(load_manifest(manifest_path))

        assert indexes[root / "index.md"] == "- [sub/](sub/index.md)\n"

    def test_generate_indexes_excluded_main_page_ignored(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(tmp_path, {"folder_main_page": True})
        root = tmp_path / "root"
        make_md(root / "sub" / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        make_md(
            root / "sub" / "sub.md",
            "---\ntype: Overview\ndescription: Hidden.\n---\n",
        )
        manifest = load_manifest(manifest_path)
        manifest.base.roots[0].exclude_patterns.append("sub/sub.md")

        indexes = generate_indexes(manifest)

        assert indexes[root / "index.md"] == "- [sub/](sub/index.md)\n"

    def test_generate_indexes_root_map_describes_top_level_folders(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(
            tmp_path, {"root_folder_map": "x-acme-folders"}
        )
        root = tmp_path / "root"
        make_md(root / "index.md", _FOLDER_MAP_HEADER)
        make_md(root / "company" / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        make_md(root / "sales" / "b.md", "---\ntype: Reference\ntitle: B\n---\n")

        indexes = generate_indexes(load_manifest(manifest_path))

        # `sales` maps to a non-string value: left out, not stringified.
        assert indexes[root / "index.md"] == _FOLDER_MAP_HEADER + "\n" + (
            "- [company/](company/index.md) — Plan and team.\n"
            "- [sales/](sales/index.md)\n"
        )

    def test_generate_indexes_root_map_only_for_direct_subfolders(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(
            tmp_path, {"root_folder_map": "x-acme-folders"}
        )
        root = tmp_path / "root"
        make_md(root / "index.md", _FOLDER_MAP_HEADER)
        make_md(
            root / "other" / "company" / "a.md",
            "---\ntype: Reference\ntitle: A\n---\n",
        )

        indexes = generate_indexes(load_manifest(manifest_path))

        assert indexes[root / "other" / "index.md"] == (
            "- [company/](company/index.md)\n"
        )

    def test_generate_indexes_root_map_wins_over_main_page(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(
            tmp_path,
            {"folder_main_page": True, "root_folder_map": "x-acme-folders"},
        )
        root = tmp_path / "root"
        make_md(root / "index.md", _FOLDER_MAP_HEADER)
        make_md(
            root / "company" / "company.md",
            "---\ntype: Overview\ndescription: From the main page.\n---\n",
        )
        make_md(
            root / "sales" / "sales.md",
            "---\ntype: Overview\ndescription: Sales main page.\n---\n",
        )

        indexes = generate_indexes(load_manifest(manifest_path))

        assert indexes[root / "index.md"] == _FOLDER_MAP_HEADER + "\n" + (
            "- [company/](company/index.md) — Plan and team.\n"
            "- [sales/](sales/index.md) — Sales main page.\n"
        )

    def test_generate_indexes_root_map_missing_index_or_key_bare(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(
            tmp_path, {"root_folder_map": "x-other-key"}
        )
        root = tmp_path / "root"
        make_md(root / "company" / "a.md", "---\ntype: Reference\ntitle: A\n---\n")
        manifest = load_manifest(manifest_path)

        # No root index.md at all.
        assert generate_indexes(manifest)[root / "index.md"] == (
            "- [company/](company/index.md)\n"
        )

        # Root index.md present, but without the configured key.
        make_md(root / "index.md", _FOLDER_MAP_HEADER)
        assert generate_indexes(manifest)[
            root / "index.md"
        ] == _FOLDER_MAP_HEADER + "\n" + ("- [company/](company/index.md)\n")

    def test_generate_indexes_without_index_block_output_unchanged(
        self, tmp_path: Path, make_md: Callable[[Path, str], Path]
    ) -> None:
        manifest_path = _write_index_manifest(tmp_path, {})
        root = tmp_path / "root"
        make_md(root / "index.md", _FOLDER_MAP_HEADER)
        make_md(
            root / "company" / "company.md",
            "---\ntype: Overview\ntitle: Company\ndescription: Main page.\n---\n",
        )
        make_md(root / "a.md", "---\ntype: Reference\ntitle: A\ndescription: D\n---\n")

        indexes = generate_indexes(load_manifest(manifest_path))

        assert indexes[root / "index.md"] == _FOLDER_MAP_HEADER + "\n" + (
            "- [company/](company/index.md)\n- [A](a.md) — D\n"
        )
        assert indexes[root / "company" / "index.md"] == (
            "- [Company](company.md) — Main page.\n"
        )
