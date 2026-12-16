"""`scripts/check_mac_ffmpeg.py` のテスト。

macOS arm64 の ffmpeg / ffprobe の配布元の署名・アーキテクチャ・最低の macOS・変換の
スモークを確かめるスクリプト（#430）。実物の `codesign` / `lipo` / `otool` / `ffmpeg` は
呼ばず、すべて偽物の `run` で応答を返す。仕様: docs/build.md「macOS arm64 の自動追従と
署名の確認」の「署名の確認とスモーク」。

Windows では一時ディレクトリのパスが `C:\\...`（`:` と `\\`）になり、ass フィルタの
引数に入れてよい文字の検査（`[A-Za-z0-9_./-]+`）を通らない。このテストでは作業
ディレクトリを `main(..., workdir=...)` / `smoke(...)` に、`tmp_path` へ移った上での
相対パス `work` で渡す（`workdir` fixture）。
"""

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

_SCRIPTS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"
)
# check_mac_ffmpeg は同ディレクトリの download_binaries を import するため path を通す
sys.path.insert(0, _SCRIPTS)
_SCRIPT = os.path.join(_SCRIPTS, "check_mac_ffmpeg.py")
_spec = importlib.util.spec_from_file_location("check_mac_ffmpeg", _SCRIPT)
assert _spec is not None and _spec.loader is not None
cmf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cmf)

TEAM = "KU3N25YGLU"

# --- 偽物の出力（実物の形に寄せる） -------------------------------------------


def dv_stderr(team: str | None = TEAM) -> str:
    """`codesign -dv --verbose=4` の標準エラー（実物は stderr に出る）。"""
    lines = [
        "Executable=/work/bin/ffmpeg/ffmpeg",
        "Identifier=ffmpeg",
        "Format=Mach-O thin (arm64)",
        "CodeDirectory v=20500 size=1234 flags=0x10000(runtime) hashes=30+2",
        "Authority=Developer ID Application: Martin Riedl (KU3N25YGLU)",
        "Authority=Developer ID Certification Authority",
        "Authority=Apple Root CA",
    ]
    if team is not None:
        lines.append(f"TeamIdentifier={team}")
    return "\n".join(lines) + "\n"


def otool_out(minos: str | None = "12.0") -> str:
    """`otool -l` の出力。`minos` が None なら LC_BUILD_VERSION を含めない。"""
    head = (
        "ffmpeg:\nMach header\n      magic cputype cpusubtype  caps    filetype ncmds\n"
        "Load command 0\n      cmd LC_SEGMENT_64\n  cmdsize 72\n  segname __PAGEZERO\n"
    )
    if minos is None:
        return head + (
            "Load command 8\n      cmd LC_VERSION_MIN_MACOSX\n  cmdsize 16\n"
            "  version 10.0\n      sdk 10.15\n"
        )
    return head + (
        "Load command 8\n      cmd LC_BUILD_VERSION\n  cmdsize 32\n platform 1\n"
        f"    minos {minos}\n      sdk 12.3\n   ntools 1\n"
        "     tool 3\n  version 857.1\n"
    )


FRAMES_PLAIN = (
    "#format: frame checksums\n#version: 2\n#hash: MD5\n#tb 0: 1/25\n"
    "#media_type 0: video\n#codec_id 0: rawvideo\n#dimensions 0: 320x240\n"
    "#sar 0: 1/1\n#stream#, dts, pts, duration, size, hash\n"
    "0,          0,          0,        1,   115200, 1111aaaa1111aaaa1111aaaa1111aaaa\n"
)
FRAMES_SUB = FRAMES_PLAIN.replace("1111aaaa", "2222bbbb")
FONTSELECT_OK = (
    "fontselect: (Hiragino Sans, 400, 0) -> HiraginoSans-W3, 0, HiraginoSans-W3"
)

# (rc, stdout, stderr) か、argv を受けて同じ 3 つ組を返す関数
Reply = tuple[int, str, str] | Callable[[list[str]], tuple[int, str, str]]

DEFAULTS: dict[str, Reply] = {
    "verify": (0, "", ""),
    "dv": (0, "", dv_stderr()),
    "lipo": (0, "arm64\n", ""),
    "otool": (0, otool_out("12.0"), ""),
    "version": (
        0,
        "ffmpeg version 9.1 Copyright (c) 2000-2026 the FFmpeg developers\n",
        "",
    ),
    "mp4": (0, "", ""),
    "mp3": (0, "", ""),
    "flac": (0, "", ""),
    "probe_mp4": (0, "h264\naac\n", ""),
    "probe_mp3": (0, "mp3\n", ""),
    "probe_flac": (0, "flac\n", ""),
    "ass_plain": (0, FRAMES_PLAIN, ""),
    "ass_sub": (0, FRAMES_SUB, FONTSELECT_OK + "\n"),
    # 対照（`--negative-control`）: ad-hoc で署名し直したコピーは要件式で弾かれる
    "sign": (0, "", ""),
    "verify_adhoc": (
        3,
        "",
        "test-requirement: code failed to satisfy specified code requirement(s)\n",
    ),
    "dv_adhoc": (0, "", dv_stderr(None)),
}


def classify(argv: list[str]) -> str:
    """argv がどの手順の呼び出しかを返す。"""
    exe = os.path.basename(argv[0])
    if exe == "codesign":
        if "--sign" in argv:
            return "sign"
        key = "verify" if "--verify" in argv else "dv"
        if os.path.basename(argv[-1]).startswith("adhoc-"):
            key += "_adhoc"
        return key
    if exe == "lipo":
        return "lipo"
    if exe == "otool":
        return "otool"
    if exe == "ffprobe":
        return "probe_" + argv[-1].rsplit(".", 1)[-1]
    assert exe == "ffmpeg", argv
    if "-version" in argv:
        return "version"
    last = argv[-1]
    for ext in ("mp4", "mp3", "flac"):
        if last.endswith("." + ext):
            return ext
    return "ass_sub" if "-vf" in argv else "ass_plain"


class Harness:
    """偽物の `run`・`download` と、その呼び出しの記録。"""

    def __init__(self, **overrides: Reply) -> None:
        self.replies: dict[str, Reply] = {**DEFAULTS, **overrides}
        self.calls: list[tuple[str, list[str]]] = []
        self.events: list[str] = []

    def run(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        key = classify(argv)
        self.calls.append((key, list(argv)))
        if key.startswith(("verify", "dv", "sign")):
            self.events.append("codesign")
        reply = self.replies[key]
        rc, out, err = reply(argv) if callable(reply) else reply
        return subprocess.CompletedProcess(argv, rc, out, err)

    def download(self) -> None:
        self.events.append("download")

    def argvs(self, key: str) -> list[list[str]]:
        return [a for k, a in self.calls if k == key]

    def keys_called(self) -> list[str]:
        return [k for k, _ in self.calls]


# --- fixture --------------------------------------------------------------


@pytest.fixture(autouse=True)
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """スモークの作業ディレクトリ（POSIX 形で相対のパス）を返す。

    テストの間だけ `tmp_path` へ移り、そこの `work` を相対パスで渡す（Windows の
    ドライブ文字・空白・非 ASCII のパスを避け、ドライブをまたいでも開ける）。
    """
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path)
    return "work"


def write_pins(tmp_path: Path, pins: dict[str, Any] | None = None) -> str:
    if pins is None:
        pins = {"ffmpeg-mac": {"arm64": {"team_id": TEAM}}}
    p = tmp_path / "pins.json"
    p.write_text(json.dumps(pins), encoding="utf-8")
    return str(p)


@pytest.fixture
def bin_dir(tmp_path: Path) -> str:
    d = tmp_path / "bin"
    d.mkdir()
    return str(d)


def run_main(
    h: Harness,
    bin_dir: str,
    tmp_path: Path,
    *,
    machine: str = "arm64",
    pins: dict[str, Any] | None = None,
    args: tuple[str, ...] = (),
) -> int:
    rc: int = cmf.main(
        ["--bin-dir", bin_dir, *args],
        run=h.run,
        machine=machine,
        download=h.download,
        pins_path=write_pins(tmp_path, pins),
        workdir="work",
    )
    return rc


def errors(capsys: pytest.CaptureFixture[str]) -> str:
    """stderr を返す（`::error::` の行が出ていることも確かめる）。"""
    err = capsys.readouterr().err
    assert "::error::" in err
    return err


# --- K1 すべて正常 ---------------------------------------------------------


def test_k1_all_ok(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path) == 0
    out = capsys.readouterr().out
    assert "[check]" in out
    assert TEAM in out
    assert "minos 12.0" in out
    assert "すべて OK" in out
    for name in ("ffmpeg", "ffprobe"):
        assert f"[check] {name}: 署名 OK（TeamIdentifier={TEAM}）" in out
        assert f"[check] {name}: arm64 のみ" in out
        assert f"[check] {name}: minos 12.0" in out
        # `codesign -dv --verbose=4` の出力（stderr）を、1 行ずつログに残す
        authority = "Authority=Developer ID Application: Martin Riedl (KU3N25YGLU)"
        assert f"[check] {name}: codesign: {authority}" in out
    for step in ("version", "mp4", "mp3", "flac", "ass"):
        assert f"[check] スモーク {step}: OK" in out


def test_k1_each_tool_is_checked(bin_dir: str, tmp_path: Path) -> None:
    """署名・アーキテクチャ・minos を ffmpeg と ffprobe の両方に行う。"""
    h = Harness()
    assert run_main(h, bin_dir, tmp_path) == 0
    expect = [os.path.join(bin_dir, "ffmpeg"), os.path.join(bin_dir, "ffprobe")]
    assert [a[-1] for a in h.argvs("verify")] == expect
    assert [a[-1] for a in h.argvs("dv")] == expect
    assert [a[-1] for a in h.argvs("lipo")] == expect
    assert [a[-1] for a in h.argvs("otool")] == expect


def test_smoke_order(bin_dir: str, tmp_path: Path) -> None:
    """署名などの検査がすべて済んでから、スモークを決まった順に走らせる。"""
    h = Harness()
    assert run_main(h, bin_dir, tmp_path) == 0
    keys = h.keys_called()
    smoke_start = keys.index("version")
    assert set(keys[:smoke_start]) <= {"verify", "dv", "lipo", "otool"}
    assert keys[smoke_start:] == [
        "version",
        "mp4",
        "probe_mp4",
        "mp3",
        "probe_mp3",
        "flac",
        "probe_flac",
        "ass_plain",
        "ass_sub",
    ]


def test_default_bin_dir_is_bundled_ffmpeg_dir(tmp_path: Path) -> None:
    """`--bin-dir` を省くと `<BIN_DIR>/ffmpeg` を見る。"""
    h = Harness()
    cmf.main(
        [],
        run=h.run,
        machine="arm64",
        download=h.download,
        pins_path=write_pins(tmp_path),
        workdir="work",
    )
    expect = os.path.join(cmf.db.BIN_DIR, "ffmpeg")
    assert h.argvs("verify")[0][-1] == os.path.join(expect, "ffmpeg")


def test_workdir_defaults_to_temporary_directory(
    bin_dir: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`workdir` を渡さないと `tempfile.TemporaryDirectory()` の戻りでスモークする。"""
    used: list[str] = []

    class RecordingTmp:
        def __enter__(self) -> str:
            used.append("enter")
            return "work"

        def __exit__(self, *exc: object) -> None:
            used.append("exit")

    monkeypatch.setattr(cmf.tempfile, "TemporaryDirectory", RecordingTmp)
    h = Harness()
    rc = cmf.main(
        ["--bin-dir", bin_dir],
        run=h.run,
        machine="arm64",
        download=h.download,
        pins_path=write_pins(tmp_path),
    )
    assert rc == 0
    assert used == ["enter", "exit"]
    assert h.argvs("mp4")[0][-1] == "work/out.mp4"


# --- K2 ランナー -----------------------------------------------------------


@pytest.mark.parametrize("machine", ["x86_64", "AMD64"])
def test_k2_non_arm64_runner_fails_before_anything(
    machine: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path, machine=machine, args=("--download",)) == 1
    err = errors(capsys)
    assert "arm64" in err
    assert machine in err
    assert h.calls == []
    assert h.events == []  # ダウンロードもしない


# --- K3 署名の要件 ---------------------------------------------------------


def test_k3_verify_failure(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness(verify=(3, "", "ffmpeg: code object is not signed at all\n"))
    assert run_main(h, bin_dir, tmp_path) == 1
    err = errors(capsys)
    assert "署名が要件を満たさない" in err
    assert "code object is not signed at all" in err
    assert "ffmpeg" in err
    # スモークまで進まない
    assert "version" not in h.keys_called()


# --- K4 要件式 -------------------------------------------------------------


@pytest.mark.parametrize("team", [TEAM, "ABCDE12345"])
def test_k4_requirement_expression(team: str, bin_dir: str, tmp_path: Path) -> None:
    h = Harness(dv=(0, "", dv_stderr(team)))
    pins = {"ffmpeg-mac": {"arm64": {"team_id": team}}}
    assert run_main(h, bin_dir, tmp_path, pins=pins) == 0
    for argv in h.argvs("verify"):
        assert "--strict" in argv
        reqs = [a for a in argv if a.startswith("-R=")]
        assert len(reqs) == 1
        req = reqs[0]
        assert "anchor apple generic" in req
        assert "certificate 1[field.1.2.840.113635.100.6.2.6] exists" in req
        assert "certificate leaf[field.1.2.840.113635.100.6.1.13] exists" in req
        assert f'certificate leaf[subject.OU] = "{team}"' in req


# --- K5 / K6 TeamIdentifier ------------------------------------------------


@pytest.mark.parametrize(
    ("stderr", "expected"),
    [
        (dv_stderr("ZZZZZZZZZZ"), f"TeamIdentifier が ZZZZZZZZZZ（期待 {TEAM}）"),
        (dv_stderr("not set"), "TeamIdentifier が無い"),
        (dv_stderr(None), "TeamIdentifier が無い"),
    ],
    ids=["other", "not_set", "missing_line"],
)
def test_k5_team_identifier_mismatch(
    stderr: str,
    expected: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(dv=(0, "", stderr))
    assert run_main(h, bin_dir, tmp_path) == 1
    assert expected in errors(capsys)


def test_k6_team_identifier_only_on_stdout_is_not_enough(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """codesign は表示を stderr に出す。stdout だけにある値は読まない。"""
    h = Harness(dv=(0, f"TeamIdentifier={TEAM}\n", dv_stderr(None)))
    assert run_main(h, bin_dir, tmp_path) == 1
    assert "TeamIdentifier が無い" in errors(capsys)


# --- K7 アーキテクチャ -----------------------------------------------------


@pytest.mark.parametrize(
    "reply",
    [(0, "x86_64 arm64\n", ""), (0, "x86_64\n", ""), (1, "", "lipo: can't open")],
    ids=["universal", "x86_64", "lipo_failed"],
)
def test_k7_not_arm64_only(
    reply: tuple[int, str, str],
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(lipo=reply)
    assert run_main(h, bin_dir, tmp_path) == 1
    assert "アーキテクチャが arm64 だけでない" in errors(capsys)


# --- K8 / K9 minos ---------------------------------------------------------


@pytest.mark.parametrize("minos", ["12.0", "11.0", "12"])
def test_k8_minos_within_floor(minos: str, bin_dir: str, tmp_path: Path) -> None:
    h = Harness(otool=(0, otool_out(minos), ""))
    assert run_main(h, bin_dir, tmp_path) == 0


@pytest.mark.parametrize(
    ("minos", "expected"),
    [
        ("13.0", "最低の macOS が 13.0"),
        ("12.1", "最低の macOS が 12.1"),
        ("12.0.1", "最低の macOS が 12.0.1"),
        (None, "LC_BUILD_VERSION の minos を読めない"),
    ],
    ids=["13.0", "12.1", "12.0.1", "no_build_version"],
)
def test_k9_minos_above_floor_or_unreadable(
    minos: str | None,
    expected: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(otool=(0, otool_out(minos), ""))
    assert run_main(h, bin_dir, tmp_path) == 1
    assert expected in errors(capsys)


# --- K10 -version ----------------------------------------------------------


@pytest.mark.parametrize(
    ("reply", "cause"),
    [
        (
            (1, "ffmpeg version 9.1\n", "dyld: Library not loaded"),
            "::error::スモーク version: 失敗（dyld: Library not loaded）",
        ),
        (
            (0, "hello\n", ""),
            "::error::スモーク version: 失敗（出力に ffmpeg version が無い）",
        ),
    ],
    ids=["nonzero", "no_banner"],
)
def test_k10_version_step(
    reply: tuple[int, str, str],
    cause: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(version=reply)
    assert run_main(h, bin_dir, tmp_path) == 1
    assert cause in errors(capsys).splitlines()


# --- K11 コーデックの照合 --------------------------------------------------


@pytest.mark.parametrize(
    ("step", "probe_out", "cause"),
    [
        (
            "mp4",
            "mpeg4\naac\n",
            "コーデックが ['mpeg4', 'aac']（期待 ['h264', 'aac']）",
        ),
        ("mp3", "mp2\n", "コーデックが ['mp2']（期待 ['mp3']）"),
        ("flac", "pcm_s16le\n", "コーデックが ['pcm_s16le']（期待 ['flac']）"),
    ],
)
def test_k11_wrong_codec(
    step: str,
    probe_out: str,
    cause: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(**{f"probe_{step}": (0, probe_out, "")})
    assert run_main(h, bin_dir, tmp_path) == 1
    assert f"::error::スモーク {step}: {cause}" in errors(capsys).splitlines()


def test_k11_probe_failure_is_reported(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness(probe_mp3=(1, "", "PROBE-BOOM"))
    assert run_main(h, bin_dir, tmp_path) == 1
    err = errors(capsys)
    assert "スモーク mp3" in err
    assert "PROBE-BOOM" in err


# --- K12 変換の失敗 --------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "step"),
    [
        ("mp4", "mp4"),
        ("mp3", "mp3"),
        ("flac", "flac"),
        ("ass_sub", "ass"),
        ("ass_plain", "ass"),
    ],
)
def test_k12_conversion_failure(
    key: str,
    step: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(**{key: (1, "", f"BOOM-{key}\n")})
    assert run_main(h, bin_dir, tmp_path) == 1
    err = errors(capsys)
    assert f"スモーク {step}" in err
    assert f"BOOM-{key}" in err


# --- K13 / K14 字幕 --------------------------------------------------------


def test_k13_same_frames_means_no_subtitle(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness(ass_sub=(0, FRAMES_PLAIN, FONTSELECT_OK + "\n"))
    assert run_main(h, bin_dir, tmp_path) == 1
    assert "字幕が描かれていない" in errors(capsys)


def test_k13_comment_lines_do_not_count_as_difference(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`#` で始まる行（ヘッダ）が違っても、フレームの行が同じなら描かれていない。"""
    sub = FRAMES_PLAIN.replace("#version: 2", "#version: 3")
    assert sub != FRAMES_PLAIN
    h = Harness(ass_sub=(0, sub, ""))
    assert run_main(h, bin_dir, tmp_path) == 1
    assert "字幕が描かれていない" in errors(capsys)


@pytest.mark.parametrize(
    "stderr",
    [
        "Fontconfig error: Cannot load default config file\n",
        "fontselect: failed to find font\n",
        "fontselect: failed\n" + FONTSELECT_OK + "\n",
    ],
    ids=["fontconfig", "fontselect_failed", "mixed"],
)
def test_k14_font_trouble_fails(
    stderr: str,
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness(ass_sub=(0, FRAMES_SUB, stderr))
    assert run_main(h, bin_dir, tmp_path) == 1
    err = errors(capsys)
    assert "::error::スモーク ass: フォントを解決できない（" in err
    # 原因の行（stderr の末尾）が理由に入る
    assert stderr.splitlines()[0].strip() in err


def test_k14_fontselect_line_is_logged(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness(ass_sub=(0, FRAMES_SUB, "libass: something\n" + FONTSELECT_OK + "\n"))
    assert run_main(h, bin_dir, tmp_path) == 0
    out = capsys.readouterr().out
    assert f"[check] ass: {FONTSELECT_OK}" in out
    assert "libass: something" not in out


# --- K15 ass の引数とファイル ----------------------------------------------


def test_k15_ass_filter_and_file(workdir: str, bin_dir: str, tmp_path: Path) -> None:
    seen: dict[str, str] = {}

    def sub_reply(argv: list[str]) -> tuple[int, str, str]:
        flt = argv[argv.index("-vf") + 1]
        seen["vf"] = flt
        path = flt.split("filename='", 1)[1].rstrip("'")
        # 実行の最中にファイルが在ることを、ここで読んで確かめる
        with open(path, encoding="utf-8") as f:
            seen["content"] = f.read()
        return (0, FRAMES_SUB, FONTSELECT_OK + "\n")

    h = Harness(ass_sub=sub_reply)
    assert run_main(h, bin_dir, tmp_path) == 0
    assert seen["vf"] == f"ass=filename='{workdir}/sub.ass'"
    assert "Hiragino Sans" in seen["content"]
    assert "日本語の字幕" in seen["content"]
    assert "Dialogue: 0,0:00:00.00" in seen["content"]


def test_ass_file_content_is_utf8_and_style_uses_font(
    workdir: str, bin_dir: str, tmp_path: Path
) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path) == 0
    data = (tmp_path / "work" / "sub.ass").read_bytes()
    text = data.decode("utf-8")
    assert "\r" not in text
    assert "Style: Default,Hiragino Sans,48," in text
    assert text.splitlines()[0] == "[Script Info]"


def test_ass_path_with_unexpected_characters_is_rejected() -> None:
    h = Harness()
    with pytest.raises(cmf.CheckError, match="想定外の文字"):
        cmf.smoke("/x/ffmpeg", "/x/ffprobe", "/tmp/a b", h.run)
    # 字幕ありの ffmpeg は走らせない
    assert "ass_sub" not in h.keys_called()


# --- K16 pins --------------------------------------------------------------


@pytest.mark.parametrize(
    "pins",
    [
        {},
        {"ffmpeg-mac": {}},
        {"ffmpeg-mac": {"arm64": {}}},
        {"ffmpeg-mac": {"arm64": {"team_id": ""}}},
    ],
    ids=["empty", "no_arm64", "no_team_id", "blank_team_id"],
)
def test_k16_missing_team_id(
    pins: dict[str, Any],
    bin_dir: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path, pins=pins) == 1
    expected = "::error::pins.json の ffmpeg-mac.arm64.team_id が無い"
    assert expected in errors(capsys).splitlines()
    assert h.calls == []


# --- K17 --download --------------------------------------------------------


def test_k17_download_runs_once_before_codesign(bin_dir: str, tmp_path: Path) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path, args=("--download",)) == 0
    assert h.events.count("download") == 1
    assert h.events[0] == "download"
    assert "codesign" in h.events


def test_k17_no_download_by_default(bin_dir: str, tmp_path: Path) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path) == 0
    assert "download" not in h.events


# --- K18 パーサ ------------------------------------------------------------


def test_k18_parse_team_id() -> None:
    text = "Identifier=ffmpeg\nTeamIdentifier=KU3N25YGLU\nSealed Resources=none\n"
    assert cmf.parse_team_id(text) == "KU3N25YGLU"
    assert cmf.parse_team_id("TeamIdentifier=  KU3N25YGLU  \n") == "KU3N25YGLU"
    assert cmf.parse_team_id("TeamIdentifier=not set\n") is None
    assert cmf.parse_team_id("TeamIdentifier=\n") is None
    assert cmf.parse_team_id("Identifier=ffmpeg\n") is None
    # 行頭でないものは拾わない
    assert cmf.parse_team_id("xTeamIdentifier=ABC\n") is None


def test_k18_parse_minos_basic() -> None:
    assert cmf.parse_minos(otool_out("12.0")) == (12, 0)
    assert cmf.parse_minos(otool_out("11.0.1")) == (11, 0, 1)
    assert cmf.parse_minos(otool_out("13")) == (13,)
    assert cmf.parse_minos(otool_out(None)) is None
    assert cmf.parse_minos("") is None


def test_k18_parse_minos_ignores_lines_before_build_version() -> None:
    text = (
        "Load command 7\n      cmd LC_VERSION_MIN_MACOSX\n  cmdsize 16\n"
        "  version 10.0\n      sdk 10.15\n"
        "Load command 8\n      cmd LC_SOMETHING\n    minos 10.0\n"
        "Load command 9\n      cmd LC_BUILD_VERSION\n  cmdsize 32\n platform 1\n"
        "    minos 12.0\n      sdk 12.3\n"
        "Load command 10\n      cmd LC_OTHER\n    minos 99.0\n"
    )
    assert cmf.parse_minos(text) == (12, 0)


def test_k18_parse_minos_requires_exact_cmd_line() -> None:
    """`cmd LC_BUILD_VERSION` の行（前後の空白を除いた完全一致）だけを見出しとする。"""
    text = "      cmd LC_BUILD_VERSION_X\n    minos 12.0\n"
    assert cmf.parse_minos(text) is None


# --- K19 スモークの argv ---------------------------------------------------


def test_k19_smoke_argv(workdir: str) -> None:
    ffmpeg, ffprobe = "/x/ffmpeg", "/x/ffprobe"
    h = Harness()
    cmf.smoke(ffmpeg, ffprobe, workdir, h.run)
    probe = ["-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0"]
    head = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-f", "lavfi"]
    sine = ["-f", "lavfi", "-i", "sine=frequency=1000:duration=1"]
    assert h.argvs("version") == [[ffmpeg, "-hide_banner", "-version"]]
    assert h.argvs("mp4") == [
        [
            *head,
            "-i",
            "testsrc=size=320x240:rate=25:duration=1",
            *sine,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            f"{workdir}/out.mp4",
        ]
    ]
    assert h.argvs("mp3") == [
        [
            *head,
            "-i",
            "sine=frequency=1000:duration=1",
            "-c:a",
            "libmp3lame",
            f"{workdir}/out.mp3",
        ]
    ]
    assert h.argvs("flac") == [
        [
            *head,
            "-i",
            "sine=frequency=1000:duration=1",
            "-c:a",
            "flac",
            f"{workdir}/out.flac",
        ]
    ]
    for ext in ("mp4", "mp3", "flac"):
        assert h.argvs(f"probe_{ext}") == [[ffprobe, *probe, f"{workdir}/out.{ext}"]]
    base = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:size=320x240:rate=25:duration=1",
    ]
    assert h.argvs("ass_plain") == [[*base, "-frames:v", "1", "-f", "framemd5", "-"]]
    assert h.argvs("ass_sub") == [
        [
            *base,
            "-vf",
            f"ass=filename='{workdir}/sub.ass'",
            "-frames:v",
            "1",
            "-f",
            "framemd5",
            "-",
        ]
    ]


# --- 実物の codesign -dv の出力（2026-12-16 のリリースのドライランのログから） --------

_MR_DATA = Path(__file__).parent / "data" / "martin_riedl_arm64_9.1"


@pytest.mark.parametrize("tool", ["ffmpeg", "ffprobe"])
def test_real_codesign_dv_output_passes_signature_check(
    tool: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """実物の `codesign -dv --verbose=4` の出力（stderr）から Team ID を読み、通す。

    出力は GitHub Actions の macos-latest（arm64）で `check_mac_ffmpeg.py` が
    ログに出した行（run 49719152467）。
    """
    text = (_MR_DATA / f"codesign_dv_{tool}.txt").read_text(encoding="utf-8")
    assert "Authority=Developer ID Application: Martin Riedl (KU3N25YGLU)" in text
    assert cmf.parse_team_id(text) == TEAM
    h = Harness(dv=(0, "", text))
    assert cmf.check_signature(f"/x/{tool}", TEAM, h.run) == TEAM
    # 別の Team ID を期待すれば、同じ実物の出力でも落ちる
    with pytest.raises(cmf.CheckError):
        cmf.check_signature(f"/x/{tool}", "AAAAAAAAAA", Harness(dv=(0, "", text)).run)


# --- otool -l の LC_BUILD_VERSION の塊をログに出す ---------------------------


def test_build_version_block_is_the_load_command_only() -> None:
    text = otool_out("12.0") + "Load command 9\n      cmd LC_MAIN\n  cmdsize 24\n"
    block = cmf.build_version_block(text)
    assert block[0] == "Load command 8"
    assert block[1].strip() == "cmd LC_BUILD_VERSION"
    assert "    minos 12.0" in block
    assert "      sdk 12.3" in block
    assert not any("LC_MAIN" in ln or "Load command 9" in ln for ln in block)
    assert not any("LC_SEGMENT_64" in ln for ln in block)
    assert cmf.build_version_block(otool_out(None)) == []


def test_otool_build_version_is_logged(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_main(Harness(), bin_dir, tmp_path) == 0
    out = capsys.readouterr().out
    for name in ("ffmpeg", "ffprobe"):
        assert f"[check] {name}: otool: Load command 8" in out
        assert f"[check] {name}: otool:     minos 12.0" in out
        assert f"[check] {name}: otool:       sdk 12.3" in out


# --- 対照: ad-hoc で署名し直したコピーは要件式で弾かれる（--negative-control） -------


def _with_binaries(bin_dir: str) -> str:
    for tool in ("ffmpeg", "ffprobe"):
        Path(bin_dir, tool).write_bytes(b"binary-" + tool.encode())
    return bin_dir


def test_negative_control_passes_when_adhoc_copy_is_rejected(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness()
    rc = run_main(h, _with_binaries(bin_dir), tmp_path, args=("--negative-control",))
    assert rc == 0
    out = capsys.readouterr().out
    assert "[check] 対照: ad-hoc の署名は弾かれた" in out
    copy = os.path.join("work", "adhoc-ffmpeg")
    assert h.argvs("sign") == [["codesign", "--force", "--sign", "-", copy]]
    assert Path(copy).read_bytes() == b"binary-ffmpeg"
    (verify,) = h.argvs("verify_adhoc")
    assert verify[-1] == copy
    assert any(
        a.startswith("-R=") and f'certificate leaf[subject.OU] = "{TEAM}"' in a
        for a in verify
    )
    # 対照は本物の検査の後、スモークの前
    keys = h.keys_called()
    assert keys.index("sign") > max(i for i, k in enumerate(keys) if k == "otool")
    assert keys.index("sign") < keys.index("version")


def test_negative_control_fails_when_adhoc_copy_passes(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness(verify_adhoc=(0, "", ""), dv_adhoc=(0, "", dv_stderr()))
    rc = run_main(h, _with_binaries(bin_dir), tmp_path, args=("--negative-control",))
    assert rc == 1
    assert "要件式を通った" in errors(capsys)
    assert h.argvs("version") == []


def test_negative_control_fails_when_adhoc_signing_fails(
    bin_dir: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    h = Harness(sign=(1, "", "codesign: something broke\n"))
    rc = run_main(h, _with_binaries(bin_dir), tmp_path, args=("--negative-control",))
    assert rc == 1
    assert "something broke" in errors(capsys)


def test_negative_control_is_off_by_default(bin_dir: str, tmp_path: Path) -> None:
    h = Harness()
    assert run_main(h, bin_dir, tmp_path) == 0
    assert h.argvs("sign") == []
    assert h.argvs("verify_adhoc") == []


@pytest.mark.parametrize("tool", ["ffmpeg", "ffprobe"])
def test_real_otool_build_version_passes_minos_check(
    tool: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """実物の `otool -l` の LC_BUILD_VERSION の塊から minos を読み、下限の検査を通す。

    塊は GitHub Actions の macos-latest（arm64）で `check_mac_ffmpeg.py` がログに
    出した行（run 49720321336）。
    """
    text = (_MR_DATA / f"otool_l_build_version_{tool}.txt").read_text(encoding="utf-8")
    assert cmf.parse_minos(text) == (12, 0)
    assert cmf.build_version_block(text) == text.splitlines()
    h = Harness(otool=(0, text, ""))
    assert cmf.check_minos(f"/x/{tool}", h.run) == (12, 0)
    # 下限を 11.0 に下げれば、同じ実物でも落ちる（値を本当に比べている）
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(cmf, "MIN_MACOS", (11, 0))
        with pytest.raises(cmf.CheckError):
            cmf.check_minos(f"/x/{tool}", Harness(otool=(0, text, "")).run)
