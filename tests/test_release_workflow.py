"""`.github/workflows/release.yml` の macOS arm64 の署名確認ステップの回帰テスト。

PyInstaller は同梱するバイナリに ad-hoc の署名を付け直すので、配布元（ffmpeg.martin-
riedl.de）の署名を確かめられるのは `download_binaries.py` の直後・PyInstaller の前だけ
（#430）。このステップが消える・位置がずれる・arm64 以外で走る形になっても、ビルドは
green のまま何も見なくなるので、ワークフロー定義そのものを検証する。

仕様: docs/build.md「macOS arm64 の自動追従と署名の確認」の「署名の確認とスモーク」
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOW_PATH = Path(__file__).parent.parent / ".github" / "workflows" / "release.yml"

CHECK_SCRIPT = "check_mac_ffmpeg.py"
CHECK_IF = "runner.os == 'macOS' && matrix.macos_arch == 'arm64'"


@pytest.fixture(scope="module")
def build_job() -> dict[str, Any]:
    """matrix を持つジョブ（build）を返す。"""
    with open(WORKFLOW_PATH, encoding="utf-8") as f:
        loaded = yaml.safe_load(f)
    jobs = [j for j in loaded["jobs"].values() if "matrix" in (j.get("strategy") or {})]
    assert len(jobs) == 1, "matrix を持つジョブが 1 つだけ存在すること"
    job: dict[str, Any] = jobs[0]
    return job


def _index_of_run(steps: list[dict[str, Any]], needle: str) -> int:
    hits = [i for i, s in enumerate(steps) if needle in str(s.get("run", ""))]
    assert len(hits) == 1, f"run に {needle} を含むステップが 1 つだけ存在すること"
    return hits[0]


def test_check_step_is_between_download_and_pyinstaller(
    build_job: dict[str, Any],
) -> None:
    """署名の確認は、取得の後・PyInstaller の前（署名が付け直される前）にあること。"""
    steps = list(build_job["steps"])
    download = _index_of_run(steps, "download_binaries.py")
    check = _index_of_run(steps, CHECK_SCRIPT)
    pyinstaller = _index_of_run(steps, "pyinstaller")
    assert download < check < pyinstaller


def test_check_step_runs_only_on_macos_arm64(build_job: dict[str, Any]) -> None:
    """macOS arm64 のランナーでだけ走ること（他では codesign が無い・対象外）。"""
    steps = list(build_job["steps"])
    step = steps[_index_of_run(steps, CHECK_SCRIPT)]
    assert step.get("if") == CHECK_IF


def test_matrix_has_macos_arm64_entry(build_job: dict[str, Any]) -> None:
    """`macos_arch: arm64` の要素が matrix に在ること（無いと確認が常に走らない）。"""
    include = build_job["strategy"]["matrix"].get("include") or []
    arm64 = [e for e in include if e.get("macos_arch") == "arm64"]
    assert arm64, "matrix に macos_arch: arm64 の要素が無い"
