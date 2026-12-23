import importlib.util
import io
import json
import pathlib
import types

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "tools" / "update_python_targets.py"


def load_script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("update_python_targets", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


update_python_targets = load_script()

# Mirrors endoflife.date on 2026-12-21: 3.11 is still in its security
# support window, but the template's own floor is 3.12.
CYCLES = [
    {"cycle": "3.10", "eol": "2026-10-01"},
    {"cycle": "3.11", "eol": "2027-10-31"},
    {"cycle": "3.12", "eol": "2028-10-31"},
    {"cycle": "3.13", "eol": "2029-10-31"},
    {"cycle": "3.14", "eol": "2030-10-31"},
    {"cycle": "3.15", "eol": "2031-10-31"},
]


class FakeUrlopen:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def __call__(self, url: str) -> io.BytesIO:
        return io.BytesIO(self.payload)


def write_project(tmp_path: pathlib.Path, requires_python: str = ">=3.12") -> None:
    (tmp_path / "pyproject.toml").write_text(
        f'[project]\nname = "SHORTNAME"\nrequires-python = "{requires_python}"\n'
    )
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    (workflows / "test.yml").write_text(
        "    strategy:\n"
        "      matrix:\n"
        '        python-version: ["3.12", "3.13", "3.14", "3.15"]\n'
    )


def fake_endoflife(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch, cycles: list[dict[str, str]]
) -> None:
    payload = json.dumps(cycles).encode()
    monkeypatch.setattr(update_python_targets.urllib.request, "urlopen", FakeUrlopen(payload))
    monkeypatch.chdir(tmp_path)


def test_supported_versions_does_not_go_below_template_floor() -> None:
    versions = update_python_targets.supported_versions(CYCLES, "2026-12-21")
    assert versions == ["3.12", "3.13", "3.14", "3.15"]


def test_supported_versions_includes_newer_releases() -> None:
    cycles = [*CYCLES, {"cycle": "3.16", "eol": "2032-10-31"}]
    versions = update_python_targets.supported_versions(cycles, "2026-12-21")
    assert versions == ["3.12", "3.13", "3.14", "3.15", "3.16"]


def test_supported_versions_empty_when_all_below_floor() -> None:
    cycles = [c for c in CYCLES if c["cycle"] < "3.12"]
    assert update_python_targets.supported_versions(cycles, "2026-12-21") == []


def test_main_keeps_template_floor_and_updates_matrix(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_project(tmp_path)
    fake_endoflife(tmp_path, monkeypatch, CYCLES)

    assert update_python_targets.main() == 0

    pyproject = (tmp_path / "pyproject.toml").read_text()
    test_yml = (tmp_path / ".github" / "workflows" / "test.yml").read_text()
    assert 'requires-python = ">=3.12"' in pyproject
    assert 'python-version: ["3.12", "3.13", "3.14", "3.15"]' in test_yml


def test_main_raises_floor_to_template_minimum(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A project that ran the old script already has the too-low 3.11 floor.
    write_project(tmp_path, requires_python=">=3.11")
    workflow = tmp_path / ".github" / "workflows" / "test.yml"
    workflow.write_text(
        "    strategy:\n"
        "      matrix:\n"
        '        python-version: ["3.11", "3.12", "3.13", "3.14", "3.15"]\n'
    )
    fake_endoflife(tmp_path, monkeypatch, CYCLES)

    assert update_python_targets.main() == 0

    assert 'requires-python = ">=3.12"' in (tmp_path / "pyproject.toml").read_text()
    assert 'python-version: ["3.12", "3.13", "3.14", "3.15"]' in workflow.read_text()


def test_main_errors_when_no_version_supported(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_project(tmp_path)
    fake_endoflife(tmp_path, monkeypatch, [c for c in CYCLES if c["cycle"] < "3.12"])

    assert update_python_targets.main() == 1
    assert 'requires-python = ">=3.12"' in (tmp_path / "pyproject.toml").read_text()
