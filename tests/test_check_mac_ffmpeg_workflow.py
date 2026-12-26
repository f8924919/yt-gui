"""`.github/workflows/check-mac-ffmpeg.yml` の構造の回帰テスト。

pins.json などを変える PR で、macOS arm64 の ffmpeg / ffprobe の配布元の署名・
アーキテクチャ・最低の macOS・変換のスモークをマージの前に確かめる（#430）。トリガの
paths が欠けると、署名の合わないピンの PR を確認なしでマージできてしまう。

仕様: docs/build.md「macOS arm64 の自動追従と署名の確認」の「署名の確認とスモーク」
"""

from pathlib import Path
from typing import Any

import pytest
import yaml

_WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"
WORKFLOW_PATH = _WORKFLOWS / "check-mac-ffmpeg.yml"
RELEASE_PATH = _WORKFLOWS / "release.yml"

EXPECTED_PATHS = {
    "bin/pins.json",
    "scripts/check_mac_ffmpeg.py",
    "scripts/download_binaries.py",
    ".github/workflows/check-mac-ffmpeg.yml",
}


def _load(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        loaded = yaml.safe_load(f)
    assert isinstance(loaded, dict)
    return loaded


@pytest.fixture(scope="module")
def workflow() -> dict[str, Any]:
    return _load(WORKFLOW_PATH)


@pytest.fixture(scope="module")
def triggers(workflow: dict[str, Any]) -> dict[str, Any]:
    # PyYAML は YAML 1.1 なので、キー `on` が真偽値 True に読まれる
    raw: dict[Any, Any] = workflow
    trig: dict[str, Any] = raw.get("on") or raw[True]
    return trig


@pytest.fixture(scope="module")
def job(workflow: dict[str, Any]) -> dict[str, Any]:
    jobs = workflow["jobs"]
    assert len(jobs) == 1, "ジョブが 1 つだけであること"
    only: dict[str, Any] = next(iter(jobs.values()))
    return only


def _uses(steps: list[dict[str, Any]], prefix: str) -> str:
    hits = [str(s["uses"]) for s in steps if str(s.get("uses", "")).startswith(prefix)]
    assert len(hits) == 1, f"{prefix} が 1 つだけ存在すること"
    return hits[0]


def test_pull_request_paths(triggers: dict[str, Any]) -> None:
    assert set(triggers["pull_request"]["paths"]) == EXPECTED_PATHS


def test_workflow_dispatch_is_available(triggers: dict[str, Any]) -> None:
    assert "workflow_dispatch" in triggers


def test_permissions_are_read_only(workflow: dict[str, Any]) -> None:
    assert workflow["permissions"] == {"contents": "read"}


def test_runs_on_macos_latest(job: dict[str, Any]) -> None:
    """Apple Silicon（arm64）のランナーであること。"""
    assert job["runs-on"] == "macos-latest"


def test_check_step_downloads_and_comes_after_uv_sync(job: dict[str, Any]) -> None:
    steps = list(job["steps"])
    sync = [i for i, s in enumerate(steps) if "uv sync" in str(s.get("run", ""))]
    check = [
        i
        for i, s in enumerate(steps)
        if "check_mac_ffmpeg.py --download" in str(s.get("run", ""))
    ]
    assert len(sync) == 1
    assert len(check) == 1
    assert sync[0] < check[0]


def test_check_step_runs_negative_control(job: dict[str, Any]) -> None:
    """PR の確認では、ad-hoc で署名し直したコピーが弾かれることも毎回確かめる。"""
    runs = [str(s.get("run", "")) for s in job["steps"]]
    check = [r for r in runs if "check_mac_ffmpeg.py" in r]
    assert len(check) == 1
    assert "--negative-control" in check[0].split()


def test_action_refs_match_release_workflow(job: dict[str, Any]) -> None:
    """checkout / setup-uv の参照が、リリースのビルドと同じであること。"""
    release = _load(RELEASE_PATH)
    builds = [
        j for j in release["jobs"].values() if "matrix" in (j.get("strategy") or {})
    ]
    assert len(builds) == 1
    for prefix in ("actions/checkout@", "astral-sh/setup-uv@"):
        assert _uses(list(job["steps"]), prefix) == _uses(
            list(builds[0]["steps"]), prefix
        )
