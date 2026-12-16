"""macOS arm64 の ffmpeg / ffprobe の配布元の署名・アーキテクチャ・最低の macOS・
変換のスモークを確かめる。

配布元（ffmpeg.martin-riedl.de）の Developer ID 署名と、アプリの対応する最低の
macOS 以下で動くこと、変換が実際に動くことを、macOS arm64 のランナーで確かめる。
PyInstaller は同梱するバイナリに ad-hoc の署名を付け直すので、その前
（`download_binaries.py` の直後）に走らせる。

仕様の正本: docs/build.md「macOS arm64 の自動追従と署名の確認」の「署名の確認と
スモーク」。#430。

`scripts/` はパッケージではないため download_binaries を同ディレクトリから import する。
"""

import argparse
import json
import os
import platform
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable

import download_binaries as db

# Apple のルートから Developer ID の中間証明書（6.2.6）と Developer ID Application の
# 葉（6.1.13）を経て、葉の OU が Team ID に一致することを求める。
# `codesign --verify` だけでは ad-hoc の署名も通る。
REQUIREMENT = (
    "anchor apple generic"
    " and certificate 1[field.1.2.840.113635.100.6.2.6] exists"
    " and certificate leaf[field.1.2.840.113635.100.6.1.13] exists"
    ' and certificate leaf[subject.OU] = "{team_id}"'
)
# アプリの対応の下限。正本は docs/spec/overview.md
MIN_MACOS = (12, 0)
# アプリのニコニココメントの ASS が使う書体。yt_gui/nico_ass.py
FONT = "Hiragino Sans"
SUB_TEXT = "日本語の字幕"

_ASS_PATH_RE = re.compile(r"[A-Za-z0-9_./-]+")

Run = Callable[[list[str]], subprocess.CompletedProcess[str]]


class CheckError(RuntimeError):
    """確認の失敗。メッセージはそのまま `::error::` に出す。"""


def _default_run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


# --- 解析 ------------------------------------------------------------------


def parse_team_id(text: str) -> str | None:
    """`codesign -dv` の出力から `TeamIdentifier=` の値を取り出す。"""
    m = re.search(r"^TeamIdentifier=(.*)$", text, re.M)
    if not m:
        return None
    value = m.group(1).strip()
    if not value or value == "not set":
        return None
    return value


def parse_minos(text: str) -> tuple[int, ...] | None:
    """`otool -l` の出力から、LC_BUILD_VERSION の minos を整数のタプルで取り出す。

    `cmd LC_BUILD_VERSION` の行より後にある最初の `minos` の行だけを見る。
    """
    seen = False
    for line in text.splitlines():
        stripped = line.strip()
        if not seen:
            seen = stripped == "cmd LC_BUILD_VERSION"
            continue
        m = re.fullmatch(r"minos (\d+(?:\.\d+)*)", stripped)
        if m:
            return tuple(int(p) for p in m.group(1).split("."))
    return None


def build_version_block(text: str) -> list[str]:
    """`otool -l` の出力のうち、LC_BUILD_VERSION のロードコマンドの行（ログ用）。

    直前の `Load command N` の行から、次の `Load command` の行の手前まで。無ければ空。
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() != "cmd LC_BUILD_VERSION":
            continue
        start = i - 1 if i > 0 and lines[i - 1].startswith("Load command") else i
        block = [lines[start]] if start < i else []
        for ln in lines[i:]:
            if ln.startswith("Load command"):
                break
            block.append(ln)
        return block
    return []


# --- 検査 ------------------------------------------------------------------


def check_runner(machine: str) -> None:
    if machine != "arm64":
        raise CheckError(f"arm64 の macOS で実行すること（このマシンは {machine}）")


def _tail(text: str, n: int = 5) -> str:
    return " | ".join(text.strip().splitlines()[-n:])


def check_signature(path: str, team_id: str, run: Run) -> str:
    """Developer ID の署名と Team ID を確かめ、読めた Team ID を返す。"""
    name = os.path.basename(path)
    req = REQUIREMENT.format(team_id=team_id)
    r = run(["codesign", "--verify", "--strict", f"-R={req}", path])
    if r.returncode != 0:
        raise CheckError(f"{name}: 署名が要件を満たさない（{_tail(r.stderr)}）")
    # codesign は表示を標準エラーに出す
    r = run(["codesign", "-dv", "--verbose=4", path])
    for line in r.stderr.splitlines():
        print(f"[check] {name}: codesign: {line}")
    got = parse_team_id(r.stderr)
    if got is None:
        raise CheckError(f"{name}: TeamIdentifier が無い")
    if got != team_id:
        raise CheckError(f"{name}: TeamIdentifier が {got}（期待 {team_id}）")
    return got


def check_arch(path: str, run: Run) -> None:
    name = os.path.basename(path)
    r = run(["lipo", "-archs", path])
    if r.returncode != 0 or r.stdout.split() != ["arm64"]:
        raise CheckError(
            f"{name}: アーキテクチャが arm64 だけでない（{r.stdout.strip()}）"
        )


def check_minos(path: str, run: Run) -> tuple[int, ...]:
    name = os.path.basename(path)
    r = run(["otool", "-l", path])
    for line in build_version_block(r.stdout):
        print(f"[check] {name}: otool: {line}")
    minos = parse_minos(r.stdout)
    if minos is None:
        raise CheckError(f"{name}: LC_BUILD_VERSION の minos を読めない")
    width = max(len(minos), len(MIN_MACOS))
    padded = minos + (0,) * (width - len(minos))
    floor = MIN_MACOS + (0,) * (width - len(MIN_MACOS))
    if padded > floor:
        ver = ".".join(map(str, minos))
        raise CheckError(
            f"{name}: 最低の macOS が {ver}（アプリの下限 12.0 より新しい）"
        )
    return minos


def negative_control(path: str, team_id: str, workdir: str, run: Run) -> None:
    """ad-hoc で署名し直したコピーが、署名の検査で弾かれることを確かめる（対照）。

    `codesign --verify` だけでは ad-hoc の署名も通るので、要件式が実物の codesign で
    効いていることを毎回確かめる。コピーが通ったら、検査が何も見ていないとして失敗。
    """
    copy = os.path.join(workdir, "adhoc-" + os.path.basename(path))
    shutil.copyfile(path, copy)
    r = run(["codesign", "--force", "--sign", "-", copy])
    if r.returncode != 0:
        raise CheckError(f"対照: ad-hoc の署名を付けられない（{_tail(r.stderr)}）")
    try:
        check_signature(copy, team_id, run)
    except CheckError as e:
        print(f"[check] 対照: ad-hoc の署名は弾かれた（{e}）")
        return
    raise CheckError(
        "対照: ad-hoc で署名し直したコピーが要件式を通った（検査が効いていない）"
    )


# --- スモーク ---------------------------------------------------------------

_ASS_TEMPLATE = (
    "[Script Info]\n"
    "ScriptType: v4.00+\n"
    "PlayResX: 320\n"
    "PlayResY: 240\n"
    "\n"
    "[V4+ Styles]\n"
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour,"
    " BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle,"
    " BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
    "Style: Default,{font},48,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,"
    "0,0,0,0,100,100,0,0,1,2,0,5,10,10,10,1\n"
    "\n"
    "[Events]\n"
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    "Dialogue: 0,0:00:00.00,0:00:05.00,Default,,0,0,0,,{text}\n"
)


def _step_fail(step: str, r: subprocess.CompletedProcess[str]) -> CheckError:
    return CheckError(f"スモーク {step}: 失敗（{_tail(r.stderr)}）")


def _run_ok(run: Run, step: str, argv: list[str]) -> subprocess.CompletedProcess[str]:
    r = run(argv)
    if r.returncode != 0:
        raise _step_fail(step, r)
    return r


def _convert_and_probe(
    ffmpeg: str,
    ffprobe: str,
    run: Run,
    step: str,
    ffmpeg_args: list[str],
    out: str,
    expected: list[str],
) -> None:
    _run_ok(run, step, [ffmpeg, *ffmpeg_args, out])
    probe = ["-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0"]
    r = _run_ok(run, step, [ffprobe, *probe, out])
    got = r.stdout.split()
    if got != expected:
        raise CheckError(f"スモーク {step}: コーデックが {got}（期待 {expected}）")


def _frame_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln and not ln.startswith("#")]


# smoke / _smoke_ass の中のパスは posixpath で組む。このスクリプトは macOS でだけ
# 走り、`ass=` のフィルタの引数は `/` 区切りを前提にするため。
def smoke(ffmpeg: str, ffprobe: str, workdir: str, run: Run) -> None:
    """lavfi で作った入力を変換し、出力を ffprobe で確かめる。"""
    r = _run_ok(run, "version", [ffmpeg, "-hide_banner", "-version"])
    if "ffmpeg version" not in r.stdout:
        raise CheckError("スモーク version: 失敗（出力に ffmpeg version が無い）")
    print("[check] スモーク version: OK")

    common = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-f", "lavfi"]
    sine = ["-i", "sine=frequency=1000:duration=1"]
    steps: list[tuple[str, list[str], str, list[str]]] = [
        (
            "mp4",
            [
                *common[1:],
                "-i",
                "testsrc=size=320x240:rate=25:duration=1",
                "-f",
                "lavfi",
                *sine,
                *["-c:v", "libx264", "-pix_fmt", "yuv420p"],
                *["-c:a", "aac", "-shortest"],
            ],
            posixpath.join(workdir, "out.mp4"),
            ["h264", "aac"],
        ),
        (
            "mp3",
            [*common[1:], *sine, "-c:a", "libmp3lame"],
            posixpath.join(workdir, "out.mp3"),
            ["mp3"],
        ),
        (
            "flac",
            [*common[1:], *sine, "-c:a", "flac"],
            posixpath.join(workdir, "out.flac"),
            ["flac"],
        ),
    ]
    for step, ffmpeg_args, out, expected in steps:
        _convert_and_probe(ffmpeg, ffprobe, run, step, ffmpeg_args, out, expected)
        print(f"[check] スモーク {step}: OK")

    _smoke_ass(ffmpeg, workdir, run)
    print("[check] スモーク ass: OK")


def _smoke_ass(ffmpeg: str, workdir: str, run: Run) -> None:
    ass_path = posixpath.join(workdir, "sub.ass")
    # フィルタの引数に入れるので、想定外の文字を含むパスは使わない
    if not _ASS_PATH_RE.fullmatch(ass_path):
        raise CheckError("スモーク ass: 一時ディレクトリのパスに想定外の文字がある")
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(_ASS_TEMPLATE.format(font=FONT, text=SUB_TEXT))
    base = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:size=320x240:rate=25:duration=1",
    ]
    tail = ["-frames:v", "1", "-f", "framemd5", "-"]
    plain = _run_ok(run, "ass", base + tail)
    sub = _run_ok(run, "ass", [*base, "-vf", f"ass=filename='{ass_path}'", *tail])
    if "Fontconfig error" in sub.stderr or "fontselect: failed" in sub.stderr:
        raise CheckError(f"スモーク ass: フォントを解決できない（{_tail(sub.stderr)}）")
    for line in sub.stderr.splitlines():
        if "fontselect:" in line:
            print("[check] ass: " + line)
    if _frame_lines(plain.stdout) == _frame_lines(sub.stdout):
        raise CheckError(
            "スモーク ass: 字幕が描かれていない（字幕ありとなしのフレームが同じ）"
        )


# --- 入口 ------------------------------------------------------------------


def _read_team_id(pins_path: str) -> str:
    with open(pins_path, encoding="utf-8") as f:
        pins = json.load(f)
    entry = (pins.get("ffmpeg-mac") or {}).get("arm64") or {}
    team_id = entry.get("team_id")
    if not team_id:
        raise CheckError("pins.json の ffmpeg-mac.arm64.team_id が無い")
    return str(team_id)


def _check(
    argv: list[str] | None,
    run: Run,
    machine: str,
    download: Callable[[], object],
    pins_path: str,
    workdir: str | None,
) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", default=os.path.join(db.BIN_DIR, "ffmpeg"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument(
        "--negative-control",
        action="store_true",
        help="ad-hoc で署名し直したコピーが弾かれることも確かめる（PR の確認で使う）",
    )
    args = parser.parse_args(argv)

    check_runner(machine)
    if args.download:
        download()
    team_id = _read_team_id(pins_path)

    paths = [os.path.join(args.bin_dir, t) for t in ("ffmpeg", "ffprobe")]
    for path in paths:
        name = os.path.basename(path)
        tid = check_signature(path, team_id, run)
        print(f"[check] {name}: 署名 OK（TeamIdentifier={tid}）")
        check_arch(path, run)
        print(f"[check] {name}: arm64 のみ")
        minos = check_minos(path, run)
        print(f"[check] {name}: minos {'.'.join(map(str, minos))}")

    def in_workdir(wd: str) -> None:
        if args.negative_control:
            negative_control(paths[0], team_id, wd, run)
        smoke(paths[0], paths[1], wd, run)

    if workdir is not None:
        in_workdir(workdir)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            in_workdir(tmp)


def main(
    argv: list[str] | None = None,
    *,
    run: Run | None = None,
    machine: str | None = None,
    download: Callable[[], object] | None = None,
    pins_path: str | None = None,
    workdir: str | None = None,
) -> int:
    # 既定値は本体で解決する（引数の既定値にすると、呼び出し側の差し替えと区別できない）
    try:
        _check(
            argv,
            run if run is not None else _default_run,
            machine if machine is not None else platform.machine(),
            download if download is not None else db.download_ffmpeg,
            pins_path if pins_path is not None else db.PINS_PATH,
            workdir,
        )
    except CheckError as e:
        print(f"::error::{e}", file=sys.stderr)
        return 1
    print("[check] すべて OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
