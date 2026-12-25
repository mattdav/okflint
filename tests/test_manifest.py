"""Tests for OKF manifest loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from okflint.manifest import (
    IndexConfig,
    ManifestError,
    RootConfig,
    TypeConfig,
    _coerce_level,
    load_manifest,
)

# ---------------------------------------------------------------------------
# _coerce_level
# ---------------------------------------------------------------------------


class TestCoerceLevel:
    def test_false_becomes_off(self) -> None:
        assert _coerce_level(False, "broken_links") == "off"

    def test_true_becomes_warn(self) -> None:
        assert _coerce_level(True, "broken_links") == "warn"

    def test_valid_string_off(self) -> None:
        assert _coerce_level("off", "split_candidates") == "off"

    def test_valid_string_warn(self) -> None:
        assert _coerce_level("warn", "split_candidates") == "warn"

    def test_valid_string_error(self) -> None:
        assert _coerce_level("error", "split_candidates") == "error"

    def test_invalid_value_raises(self) -> None:
        with pytest.raises(ManifestError, match="key"):
            _coerce_level("invalid", "key")


# ---------------------------------------------------------------------------
# load_manifest — errors
# ---------------------------------------------------------------------------


class TestLoadManifestErrors:
    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ManifestError, match="Cannot read"):
            load_manifest(tmp_path / "nonexistent.yaml")

    def test_invalid_yaml_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "bad.yaml"
        f.write_text("key: [unclosed\n", encoding="utf-8")
        with pytest.raises(ManifestError, match="Invalid YAML"):
            load_manifest(f)

    def test_missing_base_key_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "m.yaml"
        f.write_text("okf_version: '0.1'\n", encoding="utf-8")
        with pytest.raises(ManifestError, match="'base' absent"):
            load_manifest(f)

    def test_empty_roots_raises(self, tmp_path: Path) -> None:
        f = tmp_path / "m.yaml"
        f.write_text(
            "base:\n  roots: []\n  reserved_files:\n"
            "    index: index.md\n    log: log.md\n",
            encoding="utf-8",
        )
        with pytest.raises(ManifestError, match="roots must be a non-empty list"):
            load_manifest(f)

    def test_missing_log_in_reserved_files_raises(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n",
            encoding="utf-8",
        )
        with pytest.raises(ManifestError, match="'index' and 'log'"):
            load_manifest(f)

    def test_required_optional_overlap_raises(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            "profile:\n  types:\n    Decision:\n"
            "      required: [type, statut]\n"
            "      optional: [statut]\n"
            "      statut_values: [Accepté]\n"
            "      aliases: []\n"
            "  date_fields: []\n",
            encoding="utf-8",
        )
        with pytest.raises(ManifestError, match="required and optional"):
            load_manifest(f)

    def test_values_suffix_for_undeclared_property_raises(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        # "statut" is not in required nor optional — statut_values is invalid.
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            "profile:\n  types:\n    Decision:\n"
            "      required: [type]\n"
            "      optional: []\n"
            "      statut_values: [Accepté]\n"
            "      aliases: []\n"
            "  date_fields: []\n",
            encoding="utf-8",
        )
        with pytest.raises(ManifestError, match="undeclared"):
            load_manifest(f)

    def test_invalid_hygiene_value_raises(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            "hygiene:\n  broken_links: maybe\n",
            encoding="utf-8",
        )
        with pytest.raises(ManifestError, match="broken_links"):
            load_manifest(f)


# ---------------------------------------------------------------------------
# load_manifest — profile/type structural errors
# ---------------------------------------------------------------------------


class TestParseTypeConfigErrors:
    def _write(self, tmp_path: Path, profile_yaml: str) -> Path:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            f"{profile_yaml}",
            encoding="utf-8",
        )
        return f

    def test_profile_not_a_mapping_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "profile: not-a-mapping\n")
        with pytest.raises(ManifestError, match="profile must be a mapping"):
            load_manifest(f)

    def test_types_not_a_mapping_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "profile:\n  types: not-a-mapping\n")
        with pytest.raises(ManifestError, match="profile.types must be a mapping"):
            load_manifest(f)

    def test_type_config_not_a_mapping_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "profile:\n  types:\n    Decision: not-a-mapping\n")
        with pytest.raises(ManifestError, match="must be a mapping"):
            load_manifest(f)

    def test_required_not_a_list_raises(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path, "profile:\n  types:\n    Decision:\n      required: not-a-list\n"
        )
        with pytest.raises(ManifestError, match="required must be a list"):
            load_manifest(f)

    def test_optional_not_a_list_raises(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path,
            "profile:\n  types:\n    Decision:\n"
            "      required: [type]\n"
            "      optional: not-a-list\n",
        )
        with pytest.raises(ManifestError, match="optional must be a list"):
            load_manifest(f)

    def test_values_not_a_list_raises(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path,
            "profile:\n  types:\n    Decision:\n"
            "      required: [type, statut]\n"
            "      optional: []\n"
            "      statut_values: not-a-list\n",
        )
        with pytest.raises(ManifestError, match="statut_values must be a list"):
            load_manifest(f)

    def test_aliases_not_a_list_raises(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path,
            "profile:\n  types:\n    Decision:\n"
            "      required: [type]\n"
            "      optional: []\n"
            "      aliases: not-a-list\n",
        )
        with pytest.raises(ManifestError, match="aliases must be a list"):
            load_manifest(f)


# ---------------------------------------------------------------------------
# load_manifest — success
# ---------------------------------------------------------------------------


class TestLoadManifestSuccess:
    def test_minimal_manifest_loads(self, minimal_manifest: tuple[Path, Path]) -> None:
        manifest_path, root = minimal_manifest
        m = load_manifest(manifest_path)
        assert m.base.roots == [RootConfig(path=root, exclude_patterns=[])]
        assert m.profile is None
        assert m.hygiene is None

    def test_profile_manifest_loads(self, profile_manifest: tuple[Path, Path]) -> None:
        manifest_path, _ = profile_manifest
        m = load_manifest(manifest_path)
        assert m.profile is not None
        assert "Decision" in m.profile.types
        assert "JournalEntry" in m.profile.types

    def test_journal_entry_has_no_controlled_values(
        self, profile_manifest: tuple[Path, Path]
    ) -> None:
        manifest_path, _ = profile_manifest
        m = load_manifest(manifest_path)
        assert m.profile is not None
        je = m.profile.types["JournalEntry"]
        assert je.controlled_values == {}

    def test_decision_controlled_values_loaded(
        self, profile_manifest: tuple[Path, Path]
    ) -> None:
        manifest_path, _ = profile_manifest
        m = load_manifest(manifest_path)
        assert m.profile is not None
        decision = m.profile.types["Decision"]
        assert decision.controlled_values == {
            "statut": ["Accepté", "Proposé", "Déprécié"]
        }

    def test_decision_aliases_loaded(self, profile_manifest: tuple[Path, Path]) -> None:
        manifest_path, _ = profile_manifest
        m = load_manifest(manifest_path)
        assert m.profile is not None
        assert "adr" in m.profile.types["Decision"].aliases

    def test_hygiene_manifest_loads(self, hygiene_manifest: tuple[Path, Path]) -> None:
        manifest_path, _ = hygiene_manifest
        m = load_manifest(manifest_path)
        assert m.hygiene is not None
        assert m.hygiene.broken_links == "warn"

    def test_yaml_bool_off_coerced(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        # PyYAML parses YAML `off` as Python False; _coerce_level maps it to "off"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            "hygiene:\n  broken_links: 'off'\n",
            encoding="utf-8",
        )
        m = load_manifest(f)
        assert m.hygiene is not None
        assert m.hygiene.broken_links == "off"

    def test_external_refs_loaded(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            "  link_resolution:\n    external_refs: [Wikipedia, GitHub]\n",
            encoding="utf-8",
        )
        m = load_manifest(f)
        assert "wikipedia" in m.base.external_refs
        assert "github" in m.base.external_refs


# ---------------------------------------------------------------------------
# load_manifest — exclude_patterns
# ---------------------------------------------------------------------------


class TestLoadManifestExcludePatterns:
    def _write(self, tmp_path: Path, patterns_yaml: str) -> Path:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        patterns_block = f"      {patterns_yaml}" if patterns_yaml else ""
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            f"{patterns_block}"
            "  reserved_files:\n    index: index.md\n    log: log.md\n",
            encoding="utf-8",
        )
        return f

    def test_exclude_patterns_loaded(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path,
            "exclude_patterns:\n        - .venv/**\n        - src/**/data/**\n",
        )
        m = load_manifest(f)
        assert m.base.roots[0].exclude_patterns == [".venv/**", "src/**/data/**"]

    def test_no_exclude_patterns_defaults_to_empty(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "")
        m = load_manifest(f)
        assert m.base.roots[0].exclude_patterns == []

    def test_invalid_exclude_patterns_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "exclude_patterns: not-a-list\n")
        with pytest.raises(ManifestError, match="exclude_patterns must be a list"):
            load_manifest(f)

    def test_exclude_patterns_non_string_element_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "exclude_patterns:\n        - 42\n")
        with pytest.raises(ManifestError, match="exclude_patterns must be a list"):
            load_manifest(f)


# ---------------------------------------------------------------------------
# load_manifest — hygiene.split (S202 SplitConfig)
# ---------------------------------------------------------------------------


class TestLoadManifestSplitConfig:
    def _write(self, tmp_path: Path, split_yaml: str) -> Path:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n    index: index.md\n    log: log.md\n"
            "hygiene:\n"
            f"{split_yaml}",
            encoding="utf-8",
        )
        return f

    def test_absent_split_block_defaults(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  broken_links: warn\n")
        m = load_manifest(f)
        assert m.hygiene is not None
        assert m.hygiene.split.min_lines == 0
        assert m.hygiene.split.exempt_types == frozenset()
        assert m.hygiene.split.exempt_paths == []
        assert m.hygiene.split.tau == 0.15

    def test_full_split_block_loads(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path,
            "  split:\n"
            "    min_lines: 30\n"
            "    exempt_types: [JournalEntry, Meeting]\n"
            "    exempt_paths: ['archive/**']\n"
            "    tau: 0.2\n",
        )
        m = load_manifest(f)
        assert m.hygiene is not None
        assert m.hygiene.split.min_lines == 30
        assert m.hygiene.split.exempt_types == frozenset({"JournalEntry", "Meeting"})
        assert m.hygiene.split.exempt_paths == ["archive/**"]
        assert m.hygiene.split.tau == 0.2

    def test_split_block_without_tau_defaults_to_015(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    min_lines: 30\n")
        m = load_manifest(f)
        assert m.hygiene is not None
        assert m.hygiene.split.tau == 0.15

    def test_tau_zero_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    tau: 0\n")
        with pytest.raises(ManifestError, match="tau must be a number in the open"):
            load_manifest(f)

    def test_tau_one_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    tau: 1\n")
        with pytest.raises(ManifestError, match="tau must be a number in the open"):
            load_manifest(f)

    def test_tau_negative_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    tau: -0.1\n")
        with pytest.raises(ManifestError, match="tau must be a number in the open"):
            load_manifest(f)

    def test_tau_above_one_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    tau: 1.5\n")
        with pytest.raises(ManifestError, match="tau must be a number in the open"):
            load_manifest(f)

    def test_tau_non_numeric_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    tau: 'high'\n")
        with pytest.raises(ManifestError, match="tau must be a number in the open"):
            load_manifest(f)

    def test_tau_bool_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    tau: true\n")
        with pytest.raises(ManifestError, match="tau must be a number in the open"):
            load_manifest(f)

    def test_split_not_a_mapping_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split: not-a-mapping\n")
        with pytest.raises(ManifestError, match="hygiene.split must be a mapping"):
            load_manifest(f)

    def test_min_lines_negative_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    min_lines: -1\n")
        with pytest.raises(ManifestError, match="min_lines must be a non-negative"):
            load_manifest(f)

    def test_min_lines_non_int_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    min_lines: 'thirty'\n")
        with pytest.raises(ManifestError, match="min_lines must be a non-negative"):
            load_manifest(f)

    def test_min_lines_bool_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    min_lines: true\n")
        with pytest.raises(ManifestError, match="min_lines must be a non-negative"):
            load_manifest(f)

    def test_exempt_types_not_a_list_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    exempt_types: not-a-list\n")
        with pytest.raises(ManifestError, match="exempt_types must be a list"):
            load_manifest(f)

    def test_exempt_types_non_string_element_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    exempt_types:\n      - 42\n")
        with pytest.raises(ManifestError, match="exempt_types must be a list"):
            load_manifest(f)

    def test_exempt_paths_not_a_list_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    exempt_paths: not-a-list\n")
        with pytest.raises(ManifestError, match="exempt_paths must be a list"):
            load_manifest(f)

    def test_exempt_paths_non_string_element_raises(self, tmp_path: Path) -> None:
        f = self._write(tmp_path, "  split:\n    exempt_paths:\n      - 42\n")
        with pytest.raises(ManifestError, match="exempt_paths must be a list"):
            load_manifest(f)


# ---------------------------------------------------------------------------
# okf_version
# ---------------------------------------------------------------------------


def _write_versioned_manifest(tmp_path: Path, version: str) -> Path:
    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    f = tmp_path / "m.yaml"
    f.write_text(
        f"okf_version: '{version}'\n"
        "base:\n"
        "  roots:\n"
        f"    - path: '{root.as_posix()}'\n"
        "  reserved_files:\n"
        "    index: index.md\n"
        "    log: log.md\n",
        encoding="utf-8",
    )
    return f


class TestOkfVersion:
    def test_01_accepted_with_info_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        f = _write_versioned_manifest(tmp_path, "0.1")
        manifest = load_manifest(f)
        assert manifest.okf_version == "0.1"
        assert "manifest targets OKF 0.1" in capsys.readouterr().err

    def test_02_accepted_no_info_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        f = _write_versioned_manifest(tmp_path, "0.2")
        manifest = load_manifest(f)
        assert manifest.okf_version == "0.2"
        assert capsys.readouterr().err == ""

    def test_03_accepted_no_info_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        f = _write_versioned_manifest(tmp_path, "0.3")
        manifest = load_manifest(f)
        assert manifest.okf_version == "0.3"
        assert capsys.readouterr().err == ""

    def test_01_info_message_names_03_as_current(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        load_manifest(_write_versioned_manifest(tmp_path, "0.1"))
        assert "0.3 is the current revision" in capsys.readouterr().err

    def test_unknown_version_raises(self, tmp_path: Path) -> None:
        f = _write_versioned_manifest(tmp_path, "0.4")
        with pytest.raises(ManifestError, match="Unknown okf_version"):
            load_manifest(f)

    def test_absent_key_no_error_no_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            "base:\n"
            "  roots:\n"
            f"    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n"
            "    index: index.md\n"
            "    log: log.md\n",
            encoding="utf-8",
        )
        manifest = load_manifest(f)
        assert manifest.okf_version is None
        assert capsys.readouterr().err == ""


class TestResolvedOkfVersion:
    def test_absent_resolves_to_02(self, tmp_path: Path) -> None:
        root = tmp_path / "root"
        root.mkdir()
        f = tmp_path / "m.yaml"
        f.write_text(
            "base:\n"
            "  roots:\n"
            f"    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n"
            "    index: index.md\n"
            "    log: log.md\n",
            encoding="utf-8",
        )
        assert load_manifest(f).resolved_okf_version == "0.2"

    def test_01_resolves_to_01(self, tmp_path: Path) -> None:
        f = _write_versioned_manifest(tmp_path, "0.1")
        assert load_manifest(f).resolved_okf_version == "0.1"

    def test_02_resolves_to_02(self, tmp_path: Path) -> None:
        f = _write_versioned_manifest(tmp_path, "0.2")
        assert load_manifest(f).resolved_okf_version == "0.2"

    def test_03_resolves_to_03(self, tmp_path: Path) -> None:
        f = _write_versioned_manifest(tmp_path, "0.3")
        assert load_manifest(f).resolved_okf_version == "0.3"


class TestUntypedMarkdownLevel:
    def _manifest(self, tmp_path: Path, hygiene: str) -> Path:
        f = _write_versioned_manifest(tmp_path, "0.3")
        f.write_text(f.read_text(encoding="utf-8") + hygiene, encoding="utf-8")
        return f

    def test_defaults_to_warn(self, tmp_path: Path) -> None:
        m = load_manifest(self._manifest(tmp_path, "hygiene:\n  broken_links: warn\n"))
        assert m.hygiene is not None
        assert m.hygiene.untyped_markdown == "warn"

    def test_error_level_parsed(self, tmp_path: Path) -> None:
        m = load_manifest(
            self._manifest(tmp_path, "hygiene:\n  untyped_markdown: error\n")
        )
        assert m.hygiene is not None
        assert m.hygiene.untyped_markdown == "error"

    def test_invalid_value_raises(self, tmp_path: Path) -> None:
        f = self._manifest(tmp_path, "hygiene:\n  untyped_markdown: loud\n")
        with pytest.raises(ManifestError, match="hygiene.untyped_markdown"):
            load_manifest(f)


# ---------------------------------------------------------------------------
# profile.defaults
# ---------------------------------------------------------------------------


def _write_profile_manifest(tmp_path: Path, profile_yaml: str) -> Path:
    root = tmp_path / "root"
    root.mkdir()
    f = tmp_path / "m.yaml"
    f.write_text(
        f"base:\n  roots:\n    - path: '{root.as_posix()}'\n"
        "  reserved_files:\n    index: index.md\n    log: log.md\n"
        f"{profile_yaml}",
        encoding="utf-8",
    )
    return f


class TestProfileDefaults:
    def test_parse_profile_without_defaults_leaves_defaults_none(
        self, profile_manifest: tuple[Path, Path]
    ) -> None:
        manifest_path, _ = profile_manifest
        m = load_manifest(manifest_path)
        assert m.profile is not None
        assert m.profile.defaults is None
        assert m.profile.types["Decision"].required == ["type", "statut", "created"]

    def test_parse_profile_defaults_only_loads(self, tmp_path: Path) -> None:
        f = _write_profile_manifest(
            tmp_path,
            "profile:\n  defaults:\n"
            "    required: [type, title, status]\n"
            "    optional: [tags]\n"
            "    status_values: [draft, stable]\n",
        )
        m = load_manifest(f)
        assert m.profile is not None
        assert m.profile.types == {}
        assert m.profile.defaults == TypeConfig(
            required=["type", "title", "status"],
            optional=["tags"],
            controlled_values={"status": ["draft", "stable"]},
            aliases=[],
        )

    def test_parse_profile_defaults_with_empty_types_loads(
        self, tmp_path: Path
    ) -> None:
        f = _write_profile_manifest(
            tmp_path, "profile:\n  defaults:\n    required: [type]\n  types:\n"
        )
        m = load_manifest(f)
        assert m.profile is not None
        assert m.profile.types == {}

    def test_parse_profile_type_adds_to_defaults(self, tmp_path: Path) -> None:
        f = _write_profile_manifest(
            tmp_path,
            "profile:\n  defaults:\n"
            "    required: [type, title, status]\n"
            "    optional: [tags, owner]\n"
            "    status_values: [draft, stable]\n"
            "    owner_values: [alice, bob]\n"
            "  types:\n    Decision:\n"
            "      aliases: [adr]\n"
            "      required: [decided_by, owner]\n"
            "      optional: [supersedes]\n"
            "      status_values: [proposed, accepted]\n",
        )
        m = load_manifest(f)
        assert m.profile is not None
        decision = m.profile.types["Decision"]
        assert decision.required == ["type", "title", "status", "decided_by", "owner"]
        # `owner` was optional in defaults and is promoted to required.
        assert decision.optional == ["tags", "supersedes"]
        # The type's status_values replaces the default; owner_values carries over.
        assert decision.controlled_values == {
            "status": ["proposed", "accepted"],
            "owner": ["alice", "bob"],
        }
        assert decision.aliases == ["adr"]

    def test_parse_profile_type_values_for_default_property_loads(
        self, tmp_path: Path
    ) -> None:
        f = _write_profile_manifest(
            tmp_path,
            "profile:\n  defaults:\n    required: [type, status]\n"
            "  types:\n    Note:\n      status_values: [open, closed]\n",
        )
        m = load_manifest(f)
        assert m.profile is not None
        assert m.profile.types["Note"].controlled_values == {
            "status": ["open", "closed"]
        }

    def test_parse_profile_type_relaxing_default_required_raises(
        self, tmp_path: Path
    ) -> None:
        f = _write_profile_manifest(
            tmp_path,
            "profile:\n  defaults:\n    required: [type, title]\n"
            "  types:\n    Note:\n      optional: [title]\n",
        )
        with pytest.raises(ManifestError, match="cannot be made optional"):
            load_manifest(f)

    def test_parse_profile_defaults_not_a_mapping_raises(self, tmp_path: Path) -> None:
        f = _write_profile_manifest(tmp_path, "profile:\n  defaults: [type]\n")
        with pytest.raises(ManifestError, match="profile.defaults must be a mapping"):
            load_manifest(f)

    def test_parse_profile_defaults_required_not_a_list_raises(
        self, tmp_path: Path
    ) -> None:
        f = _write_profile_manifest(
            tmp_path, "profile:\n  defaults:\n    required: type\n"
        )
        with pytest.raises(
            ManifestError, match="profile.defaults.required must be a list"
        ):
            load_manifest(f)

    def test_parse_profile_defaults_values_for_undeclared_property_raises(
        self, tmp_path: Path
    ) -> None:
        f = _write_profile_manifest(
            tmp_path,
            "profile:\n  defaults:\n    required: [type]\n    status_values: [draft]\n",
        )
        with pytest.raises(ManifestError, match="profile.defaults: _values"):
            load_manifest(f)

    def test_parse_profile_defaults_aliases_raises(self, tmp_path: Path) -> None:
        f = _write_profile_manifest(
            tmp_path,
            "profile:\n  defaults:\n    required: [type]\n    aliases: [x]\n",
        )
        with pytest.raises(ManifestError, match="aliases is not allowed"):
            load_manifest(f)

    def test_parse_profile_empty_types_without_defaults_still_raises(
        self, tmp_path: Path
    ) -> None:
        f = _write_profile_manifest(tmp_path, "profile:\n  types:\n")
        with pytest.raises(ManifestError, match="profile.types must be a mapping"):
            load_manifest(f)


# ---------------------------------------------------------------------------
# index block
# ---------------------------------------------------------------------------


class TestLoadManifestIndexConfig:
    def _write(self, tmp_path: Path, index_yaml: str) -> Path:
        root = tmp_path / "root"
        root.mkdir(exist_ok=True)
        f = tmp_path / "m.yaml"
        f.write_text(
            "base:\n"
            "  roots:\n"
            f"    - path: '{root.as_posix()}'\n"
            "  reserved_files:\n"
            "    index: index.md\n"
            "    log: log.md\n" + index_yaml,
            encoding="utf-8",
        )
        return f

    def test_load_manifest_index_absent_defaults_off(self, tmp_path: Path) -> None:
        manifest = load_manifest(self._write(tmp_path, ""))
        assert manifest.index == IndexConfig()
        assert manifest.index.folder_main_page is False
        assert manifest.index.root_folder_map is None

    def test_load_manifest_index_values_parsed(self, tmp_path: Path) -> None:
        f = self._write(
            tmp_path,
            "index:\n  folder_main_page: true\n  root_folder_map: x-acme-folders\n",
        )
        manifest = load_manifest(f)
        assert manifest.index == IndexConfig(
            folder_main_page=True, root_folder_map="x-acme-folders"
        )

    def test_load_manifest_index_not_mapping_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ManifestError, match="index must be a mapping"):
            load_manifest(self._write(tmp_path, "index: [a]\n"))

    def test_load_manifest_index_folder_main_page_not_bool_raises(
        self, tmp_path: Path
    ) -> None:
        f = self._write(tmp_path, "index:\n  folder_main_page: 'yes please'\n")
        with pytest.raises(ManifestError, match="folder_main_page"):
            load_manifest(f)

    @pytest.mark.parametrize("value", ["''", "42", "[a]"])
    def test_load_manifest_index_root_folder_map_invalid_raises(
        self, tmp_path: Path, value: str
    ) -> None:
        f = self._write(tmp_path, f"index:\n  root_folder_map: {value}\n")
        with pytest.raises(ManifestError, match="root_folder_map"):
            load_manifest(f)
