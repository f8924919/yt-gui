"""`scripts/refresh_pins.py` の純粋ロジック（解析・選択・サマリ）のテスト。

ネットワークアクセスを伴う関数は対象外（CI / 実機で検証する）。
"""

import hashlib
import http.server
import importlib.util
import io
import json
import os
import sys
import threading
import urllib.error
import zipfile
from typing import ClassVar

import pytest

_SCRIPTS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"
)
# refresh_pins は同ディレクトリの download_binaries を import するため path を通す
sys.path.insert(0, _SCRIPTS)
_SCRIPT = os.path.join(_SCRIPTS, "refresh_pins.py")
_spec = importlib.util.spec_from_file_location("refresh_pins", _SCRIPT)
assert _spec is not None and _spec.loader is not None
refresh_pins = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(refresh_pins)


# --- _parse_sha256sum ------------------------------------------------------


def test_parse_sha256sum_plain_form():
    """`<hash>  <path>` 形式を解析する。"""
    text = "2d7bb6195226ac832e0bf7109a115f0af65ee69ac797a4bbde5b27a06cc242d9  deno.zip"
    assert refresh_pins._parse_sha256sum(text) == (
        "2d7bb6195226ac832e0bf7109a115f0af65ee69ac797a4bbde5b27a06cc242d9"
    )


def test_parse_sha256sum_verbose_form_is_lowercased():
    """deno Windows の `Hash : <HASH>` 形式（大文字）も小文字で取り出す。"""
    digest = "5FB5BAC71F609FB91EC8960FB290885AADC27EEB22F07A8ECA0C3DB6BE38B11A"
    text = f"Algorithm : SHA256\nHash : {digest}\n"
    assert refresh_pins._parse_sha256sum(text) == (
        "5fb5bac71f609fb91ec8960fb290885aadc27eeb22f07a8eca0c3db6be38b11a"
    )


def test_parse_sha256sum_rejects_garbage():
    with pytest.raises(RuntimeError):
        refresh_pins._parse_sha256sum("no hash here")


# --- _select_latest_autobuild ---------------------------------------------


def _release(tag: str, names: list[str] | None = None) -> dict:
    return {
        "tag_name": tag,
        "assets": [_asset(n) for n in (names or [])],
    }


def test_select_latest_autobuild_picks_newest_dated_tag():
    """ローリングの latest を除外し、日時タグが最大の autobuild を選ぶ。"""
    releases = [
        _release("latest"),
        _release("autobuild-2026-06-02-14-20"),
        _release("autobuild-2026-05-31-13-22"),
        _release("autobuild-2026-06-01-15-02"),
    ]
    rel = refresh_pins._select_latest_autobuild(releases)
    assert rel["tag_name"] == "autobuild-2026-06-02-14-20"


def test_select_latest_autobuild_raises_when_no_autobuild():
    with pytest.raises(RuntimeError):
        refresh_pins._select_latest_autobuild([_release("latest")])


# --- _select_btbn_versioned_asset -----------------------------------------


def _asset(name: str) -> dict:
    return {"name": name, "browser_download_url": f"https://example/{name}"}


def test_select_btbn_picks_highest_stable_version():
    """master / shared / lgpl を除外し、最大のリリースブランチ X.Y を選ぶ。

    autobuild タグのアセットは `ffmpeg-nX.Y.Z-<N>-g<hash>-<variant>-X.Y.<ext>` 形式。
    """
    assets = [
        _asset("ffmpeg-N-124739-gbb5c461a47-win64-gpl.zip"),
        _asset("ffmpeg-n7.1.4-7-gadcf20da26-win64-gpl-7.1.zip"),
        _asset("ffmpeg-n8.1.1-9-g58d4114d36-win64-gpl-8.1.zip"),
        _asset("ffmpeg-n8.1.1-9-g58d4114d36-win64-gpl-shared-8.1.zip"),
        _asset("ffmpeg-n8.1.1-9-g58d4114d36-win64-lgpl-8.1.zip"),
    ]
    version, url = refresh_pins._select_btbn_versioned_asset(assets, "win64-gpl", "zip")
    assert version == "n8.1.1-9-g58d4114d36"
    assert url == "https://example/ffmpeg-n8.1.1-9-g58d4114d36-win64-gpl-8.1.zip"


def test_select_btbn_compares_minor_numerically():
    """ブランチ X.Y は文字列比較ではなく数値比較（8.10 > 8.9）。"""
    assets = [
        _asset("ffmpeg-n8.9.1-3-gabcdef0123-win64-gpl-8.9.zip"),
        _asset("ffmpeg-n8.10.1-3-gabcdef0123-win64-gpl-8.10.zip"),
    ]
    version, _ = refresh_pins._select_btbn_versioned_asset(assets, "win64-gpl", "zip")
    assert version == "n8.10.1-3-gabcdef0123"


def test_select_btbn_accepts_exact_tag_without_git_describe():
    """git-describe サフィックスが無いタグ直上のアセットも採用する。"""
    assets = [_asset("ffmpeg-n8.1-win64-gpl-8.1.zip")]
    version, _ = refresh_pins._select_btbn_versioned_asset(assets, "win64-gpl", "zip")
    assert version == "n8.1"


def test_select_btbn_raises_when_no_stable():
    with pytest.raises(RuntimeError):
        refresh_pins._select_btbn_versioned_asset(
            [_asset("ffmpeg-N-124739-gbb5c461a47-win64-gpl.zip")], "win64-gpl", "zip"
        )


def test_select_btbn_linux_variants_pick_tar_xz():
    """linux64-gpl / linuxarm64-gpl の tar.xz を variant 別に選べる（#272）。

    `linuxarm64` は `linux64` を部分文字列に含まないため相互に誤爆しない。
    """
    assets = [
        _asset("ffmpeg-n8.1.2-22-g94138f6973-win64-gpl-8.1.zip"),
        _asset("ffmpeg-n8.1.2-22-g94138f6973-linux64-gpl-8.1.tar.xz"),
        _asset("ffmpeg-n8.1.2-22-g94138f6973-linux64-gpl-shared-8.1.tar.xz"),
        _asset("ffmpeg-n8.1.2-22-g94138f6973-linux64-lgpl-8.1.tar.xz"),
        _asset("ffmpeg-n8.1.2-22-g94138f6973-linuxarm64-gpl-8.1.tar.xz"),
    ]
    version, url = refresh_pins._select_btbn_versioned_asset(
        assets, "linux64-gpl", "tar.xz"
    )
    assert version == "n8.1.2-22-g94138f6973"
    assert url.endswith("-linux64-gpl-8.1.tar.xz")
    version, url = refresh_pins._select_btbn_versioned_asset(
        assets, "linuxarm64-gpl", "tar.xz"
    )
    assert version == "n8.1.2-22-g94138f6973"
    assert url.endswith("-linuxarm64-gpl-8.1.tar.xz")


# --- _build_summary --------------------------------------------------------


def test_build_summary_with_changes():
    out = refresh_pins._build_summary(
        ["deno: v2.8.1 → v2.9.0（上流 .sha256sum と照合）"],
        ["deno: v2.8.1 → v2.9.0", "ffmpeg-win: n8.1（変更なし）"],
    )
    assert "ピン更新" in out
    assert "v2.9.0" in out
    assert "変更なし" in out  # 状況セクションに全件が載る


def test_build_summary_no_changes():
    out = refresh_pins._build_summary([], ["deno: v2.8.1（変更なし）"])
    assert "更新はありません" in out


def test_build_summary_does_not_mention_removed_supplier():
    """johnvansickle 廃止（#272）後の定型文に旧取得元が残っていない。"""
    out = refresh_pins._build_summary([], ["deno: v2.8.1（変更なし）"])
    assert "johnvansickle" not in out


# --- macOS arm64（ffmpeg.martin-riedl.de）のピンの共通部品（#430） ---------------
# 仕様: docs/build.md「macOS arm64 の自動追従と署名の確認」。実物との突き合わせの
# フィクスチャは `tests/data/martin_riedl_arm64_9.1/`（実物の応答を保存したもの）。

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_MR_DATA = os.path.join(_DATA, "martin_riedl_arm64_9.1")
_ARM_ID = 1795207104
_SHA_ARM_FFMPEG = "1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1"
_SHA_ARM_FFPROBE = "6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd"
_MR = "https://ffmpeg.martin-riedl.de"
# 配布元の URL の形を持たない（任意の）配布元。verify: binary の経路の例に使う
_ARM_SRC = "https://dist.example/"


def _mr_url(id_: int, version: str, tool: str) -> str:
    return f"{_MR}/download/macos/arm64/{id_}_{version}/{tool}.zip"


def _http_error(url: str, code: int):
    import urllib.error

    return urllib.error.HTTPError(url, code, "x", {}, None)  # type: ignore[arg-type]


def _arm_pin_91(id_: int = _ARM_ID, version: str = "9.1") -> dict:
    """martin-riedl.de の最新のリリースビルドをミラーした状態の arm64 のピン。"""
    tag = f"bin-ffmpeg-mac-arm64-{version}-0123abcd"
    pin: dict = {
        "version": version,
        "source": "ffmpeg.martin-riedl.de",
        "verify": "zip",
        "team_id": "KU3N25YGLU",
        "comment": "c",
    }
    for tool, sha in (("ffmpeg", _SHA_ARM_FFMPEG), ("ffprobe", _SHA_ARM_FFPROBE)):
        pin[tool] = {
            "url": f"{_MIRROR_BASE}{tag}/{tool}.zip",
            "sha256": sha,
            "upstream_url": _mr_url(id_, version, tool),
        }
    return pin


def test_same_version_ignores_trailing_zero():
    assert refresh_pins._same_version("9", "9.0")
    assert refresh_pins._same_version("9.0", "9")
    assert refresh_pins._same_version("9.1", "9.1")
    assert not refresh_pins._same_version("9.1", "9.0")
    assert not refresh_pins._same_version("10", "1.0")


def test_write_alerts_uses_lf_and_creates_empty_file(tmp_path):
    path = tmp_path / "alerts.txt"
    refresh_pins._write_alerts(str(path), [])
    assert path.exists() and path.read_bytes() == b""
    refresh_pins._write_alerts(str(path), ["a\r\nb", "c"])
    assert path.read_bytes() == b"a b\nc\n"


# 警告の出力（PR 本文のまとめ）

_SUMMARY_FOOTER = (
    "検証根拠は docs/research/binary-supply-chain.md §5 を参照。"
    "evermeet（x86_64）は TOFU のため、別経路での再確認を推奨します。"
    "martin-riedl.de（arm64）は配布元の .sha256 と照合し、"
    "署名は PR の check-mac-ffmpeg で確かめます。"
)


def test_build_summary_puts_alerts_first():
    alerts = [f"{refresh_pins._ALERT_ARM64}: HTTP 404"]
    out = refresh_pins._build_summary([], ["deno: v2.8.1（変更なし）"], alerts)
    assert "[!CAUTION]" in out
    assert out.index("[!CAUTION]") < out.index("更新はありません")
    assert alerts[0] in out
    assert "bin/pins.json" in out and "ffmpeg-mac.arm64" in out


def test_build_summary_without_alerts_has_no_caution():
    out = refresh_pins._build_summary([], ["deno: v2.8.1（変更なし）"], [])
    assert "[!CAUTION]" not in out


def test_build_summary_arm64_alert_guidance_points_to_martin_riedl():
    """M2: 警告つきのまとめは、arm64 の追従とミラーの両方の案内を新しい文言で出す。"""
    alerts = ["arm64 のピンを更新できなかった: x"]
    out = refresh_pins._build_summary([], ["s"], alerts)
    lines = out.splitlines()
    i = lines.index("> [!CAUTION]")
    assert lines[i + 1] == (
        "> **同梱バイナリのピン（macOS arm64 の追従、またはミラーのアセット）に"
        "問題があります**。このワークフローは失敗として終わります。"
    )
    assert "> - arm64 のピンを更新できなかった: x" in lines
    assert (
        "> - arm64: 配布元（https://ffmpeg.martin-riedl.de/）の状況を確かめ、"
        "必要なら docs/build.md「同梱バイナリのミラー」の「人手の更新」で "
        "`bin/pins.json` の `ffmpeg-mac.arm64` を更新すること"
        "（docs/build.md「macOS arm64 の自動追従と署名の確認」）。"
    ) in lines
    assert "ffmpeg.martin-riedl.de" in out
    assert "osxexperts" not in out
    assert _SUMMARY_FOOTER in lines


def test_build_summary_footer_without_alerts():
    """M3: 警告が無いときも末尾の行は新しい文言で、旧入手元の名前を含まない。"""
    out = refresh_pins._build_summary([], ["s"])
    assert _SUMMARY_FOOTER in out.splitlines()
    assert "osxexperts" not in out


# === 同梱バイナリのミラー（#419） ==========================================
# 仕様: docs/build.md「同梱バイナリのミラー」「再ピンは BtbN のタグの版が変わった
# ときだけ」。ミラー（このリポジトリの Release）の読み書きは偽の Mirror に差し替え、
# 配布元からの取得は `_fetch` を差し替える（ネットワークにはアクセスしない）。

_MIRROR_BASE = "https://github.com/f8924919/yt-gui/releases/download/"
_WIN_SHA = "9eed0a1d7afe36f2ecb44c03104a545c62ef87cc017f7d862ea18bffe0204a14"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeMirror:
    """`refresh_pins.Mirror` の偽物。

    形は 2026-12-02 に `gh api repos/f8924919/yt-gui/releases/tags/v0.8.2` で
    取得した実物に合わせる（アセットは `name`・`state`・`digest`
    （`sha256:<hex>`）を持つ。`releases/tags/<tag>` は下書きを返さない）。
    """

    def __init__(self, releases=None, main_pins=None):
        self.releases: dict[str, dict] = {}
        for rel in releases or []:
            self.releases[rel["tag_name"]] = rel
        self.main = main_pins
        self.calls: list[tuple] = []
        self.fail_delete: set[str] = set()
        self.fail_list = False
        self._clock = 0

    def get(self, tag):
        self.calls.append(("get", tag))
        rel = self.releases.get(tag)
        if rel is None or rel.get("draft"):
            return None
        return json.loads(json.dumps(rel))

    def list(self):
        self.calls.append(("list",))
        if self.fail_list:
            raise RuntimeError("list failed")
        return [
            {k: r[k] for k in ("tag_name", "prerelease", "draft", "published_at")}
            for r in self.releases.values()
        ]

    def create(self, tag, title, body_file):
        with open(body_file, encoding="utf-8") as f:
            body = f.read()
        self.calls.append(("create", tag, title, body))
        assert tag not in self.releases, "同じタグの Release を二重に作った"
        self._clock += 1
        self.releases[tag] = {
            "tag_name": tag,
            "prerelease": True,
            "draft": False,
            "published_at": f"2099-01-01T00:00:{self._clock:02d}Z",
            "body": body,
            "assets": [],
        }

    def upload(self, tag, files):
        self.calls.append(("upload", tag, [os.path.basename(f) for f in files]))
        rel = self.releases[tag]
        for path in files:
            name = os.path.basename(path)
            assert all(a["name"] != name for a in rel["assets"]), "clobber した"
            with open(path, "rb") as f:
                digest = _sha(f.read())
            rel["assets"].append(
                {"name": name, "state": "uploaded", "digest": f"sha256:{digest}"}
            )

    def delete_asset(self, tag, name):
        self.calls.append(("delete_asset", tag, name))
        rel = self.releases[tag]
        rel["assets"] = [a for a in rel["assets"] if a["name"] != name]

    def delete(self, tag):
        self.calls.append(("delete", tag))
        if tag in self.fail_delete:
            raise RuntimeError("delete failed")
        del self.releases[tag]

    def main_pins(self):
        self.calls.append(("main_pins",))
        if self.main is None:
            raise RuntimeError("main の pins.json を読めない")
        return self.main

    def writes(self):
        return [c for c in self.calls if c[0] not in ("get", "list", "main_pins")]


def _mirror_release(tag, assets: dict[str, str], *, published="2026-01-01T00:00:00Z"):
    """`assets` は名前 → sha256。"""
    return {
        "tag_name": tag,
        "prerelease": True,
        "draft": False,
        "published_at": published,
        "assets": [
            {"name": n, "state": "uploaded", "digest": f"sha256:{s}"}
            for n, s in assets.items()
        ],
    }


class FakeFetch:
    """`refresh_pins._fetch(url, dest, label)` の偽物。URL ごとの中身を書く。"""

    def __init__(self, contents: dict[str, bytes]):
        self.contents = contents
        self.urls: list[str] = []

    def __call__(self, url, dest, label):
        self.urls.append(url)
        if url not in self.contents:
            raise AssertionError(f"想定外の取得: {url}")
        with open(dest, "wb") as f:
            f.write(self.contents[url])


# --- 純関数: 版・タグ・URL --------------------------------------------------


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("n9.1-7-gb19b76de55", "n9.1"),
        ("n9.1.1", "n9.1.1"),
        ("n9.1", "n9.1"),
        ("n9.1.1-3-g0123456789", "n9.1.1"),
        ("n10.0", "n10.0"),
    ],
)
def test_btbn_tag_version(token, expected):
    assert refresh_pins._btbn_tag_version(token) == expected


@pytest.mark.parametrize("token", ["9.1", "n9", "latest", "n9.1-7", "N9.1", ""])
def test_btbn_tag_version_rejects_unknown_form(token):
    with pytest.raises(ValueError):
        refresh_pins._btbn_tag_version(token)


def test_content_id_single_asset_is_sha_prefix():
    """アセットが 1 つなら、その sha256 の先頭 8 桁（build.md の例と同じ）。"""
    assert refresh_pins._content_id({"x.zip": _WIN_SHA}) == "9eed0a1d"


def test_content_id_multiple_assets_hashes_shas_in_name_order():
    a, b = "1" * 64, "2" * 64
    expected = _sha((a + b).encode("ascii"))[:8]
    assert refresh_pins._content_id({"b.zip": b, "a.zip": a}) == expected
    assert refresh_pins._content_id({"a.zip": a, "b.zip": b}) == expected
    # 名前の順でつなぐ（中身が入れ替われば別の値）
    assert refresh_pins._content_id({"a.zip": b, "b.zip": a}) != expected


def test_mirror_tag_example_from_build_md():
    tag = refresh_pins._mirror_tag(
        "win",
        "n9.1-7-gb19b76de55",
        {"ffmpeg-n9.1-7-gb19b76de55-win64-gpl-9.1.zip": _WIN_SHA},
    )
    assert tag == "bin-ffmpeg-win-n9.1-7-gb19b76de55-9eed0a1d"


def test_mirror_tag_differs_when_content_differs():
    """BtbN は同じ版の名前のまま中身の違うビルドを出すので、中身でタグが変わる。"""
    v = "n9.1-7-gb19b76de55"
    t1 = refresh_pins._mirror_tag("win", v, {"f.zip": "a" * 64})
    t2 = refresh_pins._mirror_tag("win", v, {"f.zip": "b" * 64})
    assert t1 != t2


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        (
            "bin-ffmpeg-win-n9.1-7-gb19b76de55-9eed0a1d",
            ("win", "n9.1-7-gb19b76de55", "9eed0a1d"),
        ),
        ("bin-ffmpeg-linux-n9.1.1-0123abcd", ("linux", "n9.1.1", "0123abcd")),
        ("bin-ffmpeg-mac-x86_64-9.1-0123abcd", ("mac-x86_64", "9.1", "0123abcd")),
        ("bin-ffmpeg-mac-arm64-9.1-0123abcd", ("mac-arm64", "9.1", "0123abcd")),
    ],
)
def test_parse_mirror_tag(tag, expected):
    assert refresh_pins._parse_mirror_tag(tag) == expected


@pytest.mark.parametrize(
    "tag",
    [
        "v0.8.2",
        "bin-test-spike",
        "bin-ffmpeg-win-arm64-n9.1-0123abcd",  # 将来の別コンポーネント
        "bin-ffmpeg-win-n9.1-0123abc",  # 7 桁
        "bin-ffmpeg-win-n9.1-0123abcde",  # 9 桁
        "bin-ffmpeg-win-9.1-0123abcd",  # BtbN の版の形でない
        "bin-ffmpeg-mac-x86_64-n9.1-0123abcd",  # mac の版の形でない
        "bin-ffmpeg-mac-9.1-0123abcd",
        "bin-ffmpeg-win-n9.1-0123ABCD",
        "xbin-ffmpeg-win-n9.1-0123abcd",
    ],
)
def test_parse_mirror_tag_rejects_other_forms(tag):
    assert refresh_pins._parse_mirror_tag(tag) is None


def test_tag_of_url_and_is_mirror_url():
    url = _MIRROR_BASE + "bin-ffmpeg-win-n9.1-0123abcd/ffmpeg-n9.1-win64-gpl-9.1.zip"
    assert refresh_pins._tag_of_url(url) == "bin-ffmpeg-win-n9.1-0123abcd"
    assert refresh_pins._is_mirror_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/"
        "autobuild-2026-11-30-12-45/f.zip",
        "https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip",
        "https://dist.example/ffmpeg91arm.zip",
        _MIRROR_BASE + "v0.8.2/yt-gui.zip",
        # 接頭辞は合うがタグの形が違う（将来のコンポーネント・桁数違い）
        _MIRROR_BASE + "bin-ffmpeg-win-arm64-n9.1-0123abcd/f.zip",
        _MIRROR_BASE + "bin-ffmpeg-win-n9.1-0123abc/f.zip",
        _MIRROR_BASE + "bin-ffmpeg-win-n9.1-0123abcd/",
        _MIRROR_BASE + "bin-ffmpeg-win-n9.1-0123abcd/a/b.zip",
        "https://github.com/other/yt-gui/releases/download/"
        "bin-ffmpeg-win-n9.1-0123abcd/f.zip",
        "http://github.com/f8924919/yt-gui/releases/download/"
        "bin-ffmpeg-win-n9.1-0123abcd/f.zip",
    ],
)
def test_is_mirror_url_rejects_others(url):
    assert not refresh_pins._is_mirror_url(url)


def test_mirror_constants():
    assert refresh_pins._REPO == "f8924919/yt-gui"
    assert refresh_pins._MIRROR_URL_PREFIX == _MIRROR_BASE + "bin-ffmpeg-"
    assert refresh_pins._MIRROR_KEEP == 3


# --- Release の本文 ----------------------------------------------------------


def test_mirror_body_btbn_names_license_upstream_source_and_sha():
    name = "ffmpeg-n9.1-7-gb19b76de55-win64-gpl-9.1.zip"
    up = (
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/"
        f"autobuild-2026-11-30-12-45/{name}"
    )
    body = refresh_pins._mirror_body(
        "win",
        "n9.1-7-gb19b76de55",
        {name: up},
        {name: _WIN_SHA},
        build_commit=_BTBN_COMMIT,
    )
    assert "GPL" in body
    assert up in body
    assert "https://github.com/FFmpeg/FFmpeg/commit/b19b76de55" in body
    # ビルドスクリプトは commit で示す（BtbN は autobuild タグを約 2 週間で消すので、
    # タグのリンクは 404 になる。evaluator の指摘・ユーザー確認）
    assert f"https://github.com/BtbN/FFmpeg-Builds/tree/{_BTBN_COMMIT}" in body
    assert "/tree/autobuild-" not in body
    assert "autobuild-2026-11-30-12-45" in body  # どの autobuild かは文字で残す
    assert _WIN_SHA in body


def test_mirror_body_btbn_without_commit_has_no_expiring_link():
    """`build_commit` が渡されなければ、消えるリンク（タグの tree）は書かない。

    関数の契約の確認（呼び出し側は commit を引けなければ Release を作らずに止める）。
    """
    name = "f.zip"
    up = (
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/"
        f"autobuild-2026-11-30-12-45/{name}"
    )
    body = refresh_pins._mirror_body("win", "n9.1", {name: up}, {name: _WIN_SHA})
    assert "/tree/autobuild-" not in body
    assert "https://github.com/BtbN/FFmpeg-Builds" in body


# --- BtbN の autobuild タグが指す commit -------------------------------------
# 形は 2026-12-02 に `gh api repos/BtbN/FFmpeg-Builds/git/ref/tags/
# autobuild-2026-11-30-12-45` で得た実物（軽量タグで `object.type` は commit）。

_BTBN_COMMIT = "c749f2e6531ef8ff4b83c5babe7af739d5243aa6"
_BTBN_API = "https://api.github.com/repos/BtbN/FFmpeg-Builds"


def _ref(sha: str, kind: str) -> dict:
    return {"object": {"sha": sha, "type": kind, "url": "x"}}


def test_btbn_build_commit_lightweight_tag(monkeypatch):
    calls = []

    def fake(url, headers=None):
        calls.append(url)
        return _ref(_BTBN_COMMIT, "commit")

    monkeypatch.setattr(refresh_pins, "_http_json", fake)
    assert refresh_pins._btbn_build_commit("autobuild-2026-11-30-12-45") == (
        _BTBN_COMMIT
    )
    assert calls == [f"{_BTBN_API}/git/ref/tags/autobuild-2026-11-30-12-45"]


def test_btbn_build_commit_annotated_tag_is_dereferenced(monkeypatch):
    tag_sha = "1" * 40
    answers = {
        f"{_BTBN_API}/git/ref/tags/t": _ref(tag_sha, "tag"),
        f"{_BTBN_API}/git/tags/{tag_sha}": _ref(_BTBN_COMMIT, "commit"),
    }
    monkeypatch.setattr(
        refresh_pins, "_http_json", lambda url, headers=None: answers[url]
    )
    assert refresh_pins._btbn_build_commit("t") == _BTBN_COMMIT


@pytest.mark.parametrize(
    "answer",
    [_ref("xyz", "commit"), _ref(_BTBN_COMMIT, "blob"), {"object": {}}],
    ids=["bad_sha", "not_commit", "empty"],
)
def test_btbn_build_commit_rejects_unexpected(monkeypatch, answer):
    monkeypatch.setattr(refresh_pins, "_http_json", lambda url, headers=None: answer)
    with pytest.raises(RuntimeError):
        refresh_pins._btbn_build_commit("t")


def test_mirror_body_exact_btbn_tag_links_ffmpeg_tag():
    body = refresh_pins._mirror_body(
        "linux",
        "n9.1.1",
        {"a.tar.xz": "https://example/a.tar.xz"},
        {"a.tar.xz": "1" * 64},
    )
    assert "https://github.com/FFmpeg/FFmpeg/tree/n9.1.1" in body


@pytest.mark.parametrize(
    ("component", "upstream"),
    [
        ("mac-x86_64", "https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip"),
        (
            "mac-arm64",
            "https://ffmpeg.martin-riedl.de/download/macos/arm64/1795207104_9.1/ffmpeg.zip",
        ),
    ],
)
def test_mirror_body_mac_links_ffmpeg_tag_and_distributor(component, upstream):
    body = refresh_pins._mirror_body(
        component, "9.1", {"ffmpeg.zip": upstream}, {"ffmpeg.zip": "1" * 64}
    )
    assert "GPL" in body
    assert upstream in body
    assert "https://github.com/FFmpeg/FFmpeg/tree/n9.1" in body
    assert "1" * 64 in body


# --- _ensure_mirrored（作成・冪等・照合） ------------------------------------


def _file(tmp_path, name: str, data: bytes) -> tuple[str, str]:
    path = tmp_path / name
    path.write_bytes(data)
    return str(path), _sha(data)


def test_ensure_mirrored_creates_prerelease_and_uploads(tmp_path):
    mirror = FakeMirror()
    path, sha = _file(tmp_path, "ffmpeg-9.1.zip", b"zip")
    up = "https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip"
    urls = refresh_pins._ensure_mirrored(
        mirror, "mac-x86_64", "9.1", [(path, sha)], {"ffmpeg-9.1.zip": up}
    )
    tag = f"bin-ffmpeg-mac-x86_64-9.1-{sha[:8]}"
    assert urls == {"ffmpeg-9.1.zip": f"{_MIRROR_BASE}{tag}/ffmpeg-9.1.zip"}
    assert [c[0] for c in mirror.writes()] == ["create", "upload"]
    create = mirror.writes()[0]
    assert create[1] == tag
    assert up in create[3]
    assert mirror.releases[tag]["assets"][0]["digest"] == f"sha256:{sha}"


def test_ensure_mirrored_is_idempotent_when_asset_matches(tmp_path):
    path, sha = _file(tmp_path, "ffmpeg-9.1.zip", b"zip")
    tag = f"bin-ffmpeg-mac-x86_64-9.1-{sha[:8]}"
    mirror = FakeMirror([_mirror_release(tag, {"ffmpeg-9.1.zip": sha})])
    refresh_pins._ensure_mirrored(
        mirror, "mac-x86_64", "9.1", [(path, sha)], {"ffmpeg-9.1.zip": "u"}
    )
    assert mirror.writes() == []


def test_ensure_mirrored_uploads_only_missing_asset(tmp_path):
    """前回 Release を作った後に失敗した場合、次の実行は足りないアセットだけ置く。"""
    p1, s1 = _file(tmp_path, "ffmpeg-9.1.zip", b"a")
    p2, s2 = _file(tmp_path, "ffprobe-9.1.zip", b"b")
    tag = refresh_pins._mirror_tag(
        "mac-x86_64", "9.1", {"ffmpeg-9.1.zip": s1, "ffprobe-9.1.zip": s2}
    )
    mirror = FakeMirror([_mirror_release(tag, {"ffmpeg-9.1.zip": s1})])
    refresh_pins._ensure_mirrored(
        mirror,
        "mac-x86_64",
        "9.1",
        [(p1, s1), (p2, s2)],
        {"ffmpeg-9.1.zip": "u1", "ffprobe-9.1.zip": "u2"},
    )
    assert mirror.writes() == [("upload", tag, ["ffprobe-9.1.zip"])]


@pytest.mark.parametrize(
    "asset",
    [
        {"name": "ffmpeg-9.1.zip", "state": "uploaded", "digest": "sha256:" + "0" * 64},
        {"name": "ffmpeg-9.1.zip", "state": "starter", "digest": None},
        {"name": "ffmpeg-9.1.zip", "state": "uploaded", "digest": None},
    ],
    ids=["digest_mismatch", "not_uploaded", "no_digest"],
)
def test_ensure_mirrored_fails_on_broken_asset_without_repair(tmp_path, asset):
    path, sha = _file(tmp_path, "ffmpeg-9.1.zip", b"zip")
    tag = f"bin-ffmpeg-mac-x86_64-9.1-{sha[:8]}"
    rel = _mirror_release(tag, {})
    rel["assets"] = [asset]
    mirror = FakeMirror([rel])
    with pytest.raises(RuntimeError):
        refresh_pins._ensure_mirrored(
            mirror, "mac-x86_64", "9.1", [(path, sha)], {"ffmpeg-9.1.zip": "u"}
        )
    assert mirror.writes() == []


def test_ensure_mirrored_repair_replaces_only_broken_asset(tmp_path):
    """`--mirror-only` では、壊れたアセット 1 つだけを消して置き直す。

    ユーザー確認（2026-12-02）。Release とタグは残す。
    """
    p1, s1 = _file(tmp_path, "ffmpeg-9.1.zip", b"a")
    p2, s2 = _file(tmp_path, "ffprobe-9.1.zip", b"b")
    tag = refresh_pins._mirror_tag(
        "mac-x86_64", "9.1", {"ffmpeg-9.1.zip": s1, "ffprobe-9.1.zip": s2}
    )
    mirror = FakeMirror(
        [_mirror_release(tag, {"ffmpeg-9.1.zip": "0" * 64, "ffprobe-9.1.zip": s2})]
    )
    refresh_pins._ensure_mirrored(
        mirror,
        "mac-x86_64",
        "9.1",
        [(p1, s1), (p2, s2)],
        {"ffmpeg-9.1.zip": "u1", "ffprobe-9.1.zip": "u2"},
        repair=True,
    )
    assert mirror.writes() == [
        ("delete_asset", tag, "ffmpeg-9.1.zip"),
        ("upload", tag, ["ffmpeg-9.1.zip"]),
    ]
    assert tag in mirror.releases  # Release とタグは残す


def test_ensure_mirrored_refuses_when_draft_with_same_tag_exists(tmp_path):
    path, sha = _file(tmp_path, "ffmpeg-9.1.zip", b"zip")
    tag = f"bin-ffmpeg-mac-x86_64-9.1-{sha[:8]}"
    draft = _mirror_release(tag, {})
    draft["draft"] = True
    mirror = FakeMirror([draft])
    with pytest.raises(RuntimeError):
        refresh_pins._ensure_mirrored(
            mirror, "mac-x86_64", "9.1", [(path, sha)], {"ffmpeg-9.1.zip": "u"}
        )
    assert mirror.writes() == []


def test_ensure_mirrored_verifies_after_upload(tmp_path):
    """置いた後に読み直し、digest が合わなければ失敗する。"""
    path, sha = _file(tmp_path, "ffmpeg-9.1.zip", b"zip")

    class Corrupting(FakeMirror):
        def upload(self, tag, files):
            super().upload(tag, files)
            self.releases[tag]["assets"][-1]["digest"] = "sha256:" + "0" * 64

    with pytest.raises(RuntimeError):
        refresh_pins._ensure_mirrored(
            Corrupting(), "mac-x86_64", "9.1", [(path, sha)], {"ffmpeg-9.1.zip": "u"}
        )


# --- Mirror（gh の呼び出し） --------------------------------------------------
# 404 の出力は 2026-12-02 に gh 2.104.0 で
# `gh api repos/f8924919/yt-gui/releases/tags/bin-nonexistent-xyz` を実行して得た
# 実物（終了コード 1。本文は標準出力、`gh: Not Found (HTTP 404)` は標準エラー）。

_GH_404_STDOUT = (
    '{"message":"Not Found","documentation_url":"https://docs.github.com/rest/'
    'releases/releases#get-a-release-by-tag-name","status":"404"}'
)
_GH_404_STDERR = "gh: Not Found (HTTP 404)\n"


class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class FakeRunner:
    def __init__(self, results):
        self.results = list(results)
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, args, **kw):
        self.calls.append((list(args), kw))
        return self.results.pop(0)


def test_mirror_get_returns_none_on_real_404_output():
    runner = FakeRunner([_Proc(1, _GH_404_STDOUT, _GH_404_STDERR)])
    got = refresh_pins.Mirror(runner=runner).get("bin-ffmpeg-win-n9.1-0123abcd")
    assert got is None
    args, kw = runner.calls[0]
    assert args[:2] == ["gh", "api"]
    assert "repos/f8924919/yt-gui/releases/tags/bin-ffmpeg-win-n9.1-0123abcd" in args
    assert kw.get("encoding") == "utf-8"


@pytest.mark.parametrize(
    "stderr",
    ["gh: Server Error (HTTP 502)\n", "error connecting to api.github.com\n", ""],
)
def test_mirror_get_raises_on_other_failures(stderr):
    runner = FakeRunner([_Proc(1, "", stderr)])
    with pytest.raises(RuntimeError):
        refresh_pins.Mirror(runner=runner).get("bin-ffmpeg-win-n9.1-0123abcd")


def test_mirror_get_parses_release():
    rel = _mirror_release("bin-ffmpeg-win-n9.1-0123abcd", {"f.zip": "1" * 64})
    runner = FakeRunner([_Proc(0, json.dumps(rel), "")])
    assert refresh_pins.Mirror(runner=runner).get(rel["tag_name"]) == rel


def test_mirror_list_paginates_and_parses_lines():
    lines = "\n".join(
        json.dumps(
            {"tag_name": t, "prerelease": True, "draft": False, "published_at": "x"}
        )
        for t in ("a", "b")
    )
    runner = FakeRunner([_Proc(0, lines + "\n", "")])
    got = refresh_pins.Mirror(runner=runner).list()
    assert [r["tag_name"] for r in got] == ["a", "b"]
    args, _kw = runner.calls[0]
    assert "--paginate" in args


def test_mirror_list_raises_on_failure():
    runner = FakeRunner([_Proc(1, "", "gh: Server Error (HTTP 500)\n")])
    with pytest.raises(RuntimeError):
        refresh_pins.Mirror(runner=runner).list()


def test_mirror_create_makes_prerelease_without_assets(tmp_path):
    body = tmp_path / "body.md"
    body.write_text("本文", encoding="utf-8")
    runner = FakeRunner([_Proc(0)])
    tag = "bin-ffmpeg-win-n9.1-0123abcd"
    refresh_pins.Mirror(runner=runner).create(tag, "t", str(body))
    args, kw = runner.calls[0]
    assert args[:4] == ["gh", "release", "create", tag]
    assert "--prerelease" in args
    assert args[args.index("--notes-file") + 1] == str(body)
    assert args[args.index("--repo") + 1] == "f8924919/yt-gui"
    assert args[args.index("--target") + 1] == "main"
    assert "--draft" not in args
    assert kw.get("encoding") == "utf-8"


def test_mirror_upload_does_not_clobber():
    runner = FakeRunner([_Proc(0)])
    refresh_pins.Mirror(runner=runner).upload("bin-x", ["a.zip", "b.zip"])
    args, _kw = runner.calls[0]
    assert args[:4] == ["gh", "release", "upload", "bin-x"]
    assert "a.zip" in args and "b.zip" in args
    assert "--clobber" not in args


def test_mirror_delete_cleans_up_tag():
    runner = FakeRunner([_Proc(0)])
    refresh_pins.Mirror(runner=runner).delete("bin-x")
    args, _kw = runner.calls[0]
    assert args[:4] == ["gh", "release", "delete", "bin-x"]
    assert "--cleanup-tag" in args and "--yes" in args


@pytest.mark.parametrize("method", ["create", "upload", "delete", "delete_asset"])
def test_mirror_write_failures_raise(method, tmp_path):
    runner = FakeRunner([_Proc(1, "", "gh: boom\n")])
    m = refresh_pins.Mirror(runner=runner)
    with pytest.raises(RuntimeError):
        if method == "create":
            m.create("bin-x", "t", str(tmp_path / "b.md"))
        elif method == "upload":
            m.upload("bin-x", ["a.zip"])
        elif method == "delete":
            m.delete("bin-x")
        else:
            m.delete_asset("bin-x", "a.zip")


def test_mirror_main_pins_reads_main_ref():
    runner = FakeRunner([_Proc(0, json.dumps({"deno": {}}), "")])
    assert refresh_pins.Mirror(runner=runner).main_pins() == {"deno": {}}
    args, _kw = runner.calls[0]
    assert any("contents/bin/pins.json" in a and "ref=main" in a for a in args)


# --- BtbN（win / linux）: 版が変わったときだけ取り直す -----------------------

_BTBN_TAG = "autobuild-2026-12-01-12-00"
_BTBN_BASE = f"https://github.com/BtbN/FFmpeg-Builds/releases/download/{_BTBN_TAG}/"


def _btbn_names(token: str, branch: str = "9.1") -> dict[str, str]:
    return {
        "win": f"ffmpeg-{token}-win64-gpl-{branch}.zip",
        "amd64": f"ffmpeg-{token}-linux64-gpl-{branch}.tar.xz",
        "arm64": f"ffmpeg-{token}-linuxarm64-gpl-{branch}.tar.xz",
    }


def _btbn_api(token: str, branch: str = "9.1") -> list[dict]:
    names = _btbn_names(token, branch)
    return [
        {"tag_name": "latest", "assets": []},
        {
            "tag_name": _BTBN_TAG,
            "assets": [
                {"name": n, "browser_download_url": _BTBN_BASE + n}
                for n in names.values()
            ],
        },
    ]


def _btbn_contents(token: str, branch: str = "9.1") -> dict[str, bytes]:
    return {
        _BTBN_BASE + n: f"{k}-{token}".encode()
        for k, n in _btbn_names(token, branch).items()
    }


def _mirrored_btbn_pins(token: str, mirror: FakeMirror) -> tuple[dict, dict]:
    """ミラー済みの win / linux のピンを作り、偽のミラーにも登録する。"""
    names = _btbn_names(token)
    contents = _btbn_contents(token)
    shas = {k: _sha(contents[_BTBN_BASE + n]) for k, n in names.items()}
    win_tag = refresh_pins._mirror_tag("win", token, {names["win"]: shas["win"]})
    lin_shas = {names["amd64"]: shas["amd64"], names["arm64"]: shas["arm64"]}
    lin_tag = refresh_pins._mirror_tag("linux", token, lin_shas)
    mirror.releases[win_tag] = _mirror_release(win_tag, {names["win"]: shas["win"]})
    mirror.releases[lin_tag] = _mirror_release(lin_tag, lin_shas)
    win = {
        "version": token,
        "comment": "c",
        "url": f"{_MIRROR_BASE}{win_tag}/{names['win']}",
        "upstream_url": _BTBN_BASE + names["win"],
        "sha256": shas["win"],
    }
    linux = {
        "version": token,
        "comment": "c",
        "assets": {
            arch: {
                "url": f"{_MIRROR_BASE}{lin_tag}/{names[arch]}",
                "upstream_url": _BTBN_BASE + names[arch],
                "sha256": shas[arch],
            }
            for arch in ("amd64", "arm64")
        },
    }
    return win, linux


def _deno_and_mac_unchanged(monkeypatch):
    monkeypatch.setattr(
        refresh_pins, "refresh_deno", lambda old: (dict(old), "deno（変更なし）")
    )
    monkeypatch.setattr(
        refresh_pins,
        "refresh_ffmpeg_mac",
        lambda old, mirror, workdir: (dict(old), "ffmpeg-mac（変更なし）"),
    )


def _btbn_http(monkeypatch, token: str, branch: str = "9.1") -> list[str]:
    calls: list[str] = []

    def fake(url, headers=None):
        if "/git/ref/tags/" in url:
            assert url == f"{_BTBN_API}/git/ref/tags/{_BTBN_TAG}"
            return _ref(_BTBN_COMMIT, "commit")
        calls.append(url)
        assert "BtbN" in url
        return _btbn_api(token, branch)

    monkeypatch.setattr(refresh_pins, "_http_json", fake)
    return calls


def _pins_with(win: dict, linux: dict) -> dict:
    return {
        "deno": {"version": "v1"},
        "ffmpeg-win": win,
        "ffmpeg-mac": {"x86_64": {}, "arm64": {}},
        "ffmpeg-linux": linux,
    }


def test_btbn_same_tag_version_does_not_fetch(monkeypatch, tmp_path):
    """タグの版（n9.1）が同じなら、commit が進んでいても取得しない（C2）。"""
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    pins = _pins_with(win, linux)
    _deno_and_mac_unchanged(monkeypatch)
    _btbn_http(monkeypatch, "n9.1-9-gccccccccc0")
    fetch = FakeFetch({})
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    new, changes, statuses = refresh_pins.refresh_pins(pins, mirror, str(tmp_path))
    assert fetch.urls == []
    assert mirror.writes() == []
    assert new["ffmpeg-win"] == win and new["ffmpeg-linux"] == linux
    assert changes == []
    assert any("ffmpeg-win" in s and "変更なし" in s for s in statuses)


@pytest.mark.parametrize(
    ("new_token", "branch"), [("n9.1.1", "9.1"), ("n9.2-1-gaaaaaaaaaa", "9.2")]
)
def test_btbn_new_tag_version_refetches_and_mirrors_both(
    monkeypatch, tmp_path, new_token, branch
):
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    pins = _pins_with(win, linux)
    _deno_and_mac_unchanged(monkeypatch)
    calls = _btbn_http(monkeypatch, new_token, branch)
    contents = _btbn_contents(new_token, branch)
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    new, changes, _statuses = refresh_pins.refresh_pins(pins, mirror, str(tmp_path))
    assert len(calls) == 1  # BtbN の一覧は 1 回だけ
    assert sorted(fetch.urls) == sorted(contents)
    names = _btbn_names(new_token, branch)
    nw = new["ffmpeg-win"]
    assert nw["version"] == new_token
    assert nw["upstream_url"] == _BTBN_BASE + names["win"]
    assert nw["sha256"] == _sha(contents[_BTBN_BASE + names["win"]])
    assert refresh_pins._is_mirror_url(nw["url"])
    assert nw["url"].endswith("/" + names["win"])
    assert nw["comment"] == "c"
    win_tag = refresh_pins._tag_of_url(nw["url"])
    assert refresh_pins._parse_mirror_tag(win_tag)[0] == "win"
    nl = new["ffmpeg-linux"]
    assert nl["version"] == new_token
    lin_tags = set()
    for arch in ("amd64", "arm64"):
        entry = nl["assets"][arch]
        assert entry["upstream_url"] == _BTBN_BASE + names[arch]
        assert entry["sha256"] == _sha(contents[_BTBN_BASE + names[arch]])
        assert refresh_pins._is_mirror_url(entry["url"])
        lin_tags.add(refresh_pins._tag_of_url(entry["url"]))
    assert len(lin_tags) == 1  # amd64 / arm64 は 1 つの Release
    lin_tag = lin_tags.pop()
    assert refresh_pins._parse_mirror_tag(lin_tag)[0] == "linux"
    bodies = [c[3] for c in mirror.writes() if c[0] == "create"]
    assert len(bodies) == 2
    for body in bodies:
        assert f"https://github.com/BtbN/FFmpeg-Builds/tree/{_BTBN_COMMIT}" in body
    for tag in (win_tag, lin_tag):
        assert tag in mirror.releases
        for a in mirror.releases[tag]["assets"]:
            assert a["state"] == "uploaded"
    assert len(changes) == 2


def test_btbn_refetches_when_either_pin_is_not_mirrored(monkeypatch, tmp_path):
    """ミラーされていなければ（初回の移行）、最新の autobuild から両方を取り直す。

    C4。
    """
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    win = dict(win, url=win["upstream_url"])  # win だけ配布元のまま
    pins = _pins_with(win, linux)
    _deno_and_mac_unchanged(monkeypatch)
    _btbn_http(monkeypatch, "n9.1-9-gccccccccc0")
    contents = _btbn_contents("n9.1-9-gccccccccc0")
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    new, _c, _s = refresh_pins.refresh_pins(pins, mirror, str(tmp_path))
    assert sorted(fetch.urls) == sorted(contents)
    assert new["ffmpeg-win"]["version"] == new["ffmpeg-linux"]["version"]
    assert new["ffmpeg-win"]["version"] == "n9.1-9-gccccccccc0"


def test_btbn_force_refetches_even_if_same_version(monkeypatch, tmp_path):
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    _deno_and_mac_unchanged(monkeypatch)
    _btbn_http(monkeypatch, "n9.1-7-gb19b76de55")
    contents = _btbn_contents("n9.1-7-gb19b76de55")
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    refresh_pins.refresh_pins(
        _pins_with(win, linux), mirror, str(tmp_path), force_btbn=True
    )
    assert sorted(fetch.urls) == sorted(contents)


def test_btbn_refetches_when_linux_version_differs_from_win(monkeypatch, tmp_path):
    """win と linux のどちらかの版が違えば取り直す（1 回だけ判断して揃える）。"""
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    linux = dict(linux, version="n9.0-1-gaaaaaaaaaa")
    _deno_and_mac_unchanged(monkeypatch)
    _btbn_http(monkeypatch, "n9.1-7-gb19b76de55")
    contents = _btbn_contents("n9.1-7-gb19b76de55")
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    refresh_pins.refresh_pins(_pins_with(win, linux), mirror, str(tmp_path))
    assert sorted(fetch.urls) == sorted(contents)


def test_btbn_mirror_failure_stops(monkeypatch, tmp_path):
    """ミラーの作成に失敗したら例外で止まる（pins.json は書かれない）。"""

    class Failing(FakeMirror):
        def upload(self, tag, files):
            raise RuntimeError("upload failed")

    mirror = Failing()
    win, linux = _mirrored_btbn_pins("n9.0-1-gaaaaaaaaaa", mirror)
    _deno_and_mac_unchanged(monkeypatch)
    _btbn_http(monkeypatch, "n9.1-7-gb19b76de55")
    monkeypatch.setattr(
        refresh_pins, "_fetch", FakeFetch(_btbn_contents("n9.1-7-gb19b76de55"))
    )
    with pytest.raises(RuntimeError):
        refresh_pins.refresh_pins(_pins_with(win, linux), mirror, str(tmp_path))


def test_btbn_linux_arch_version_mismatch_raises(monkeypatch, tmp_path):
    mirror = FakeMirror()
    old_win, old_linux = _mirrored_btbn_pins("n9.0-1-gaaaaaaaaaa", mirror)
    api = _btbn_api("n9.1-7-gb19b76de55")
    bad = "ffmpeg-n9.1-8-gddddddddd0-linuxarm64-gpl-9.1.tar.xz"
    api[1]["assets"][2] = {"name": bad, "browser_download_url": _BTBN_BASE + bad}
    _deno_and_mac_unchanged(monkeypatch)
    monkeypatch.setattr(refresh_pins, "_http_json", lambda url, headers=None: api)
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch({}))
    with pytest.raises(RuntimeError):
        refresh_pins.refresh_pins(_pins_with(old_win, old_linux), mirror, str(tmp_path))


def test_mirror_only_skips_version_updates_and_btbn_api(monkeypatch, tmp_path):
    """--mirror-only は版の更新をしない。ミラー済みなら BtbN の API も呼ばない。"""
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    monkeypatch.setattr(
        refresh_pins, "refresh_deno", lambda old: pytest.fail("deno を更新した")
    )
    monkeypatch.setattr(
        refresh_pins,
        "refresh_ffmpeg_mac",
        lambda *a, **k: pytest.fail("evermeet の版を見た"),
    )
    monkeypatch.setattr(
        refresh_pins, "_http_json", lambda *a, **k: pytest.fail("API を呼んだ")
    )
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch({}))
    pins = _pins_with(win, linux)
    new, changes, _s = refresh_pins.refresh_pins(
        pins, mirror, str(tmp_path), mirror_only=True
    )
    assert new == pins and changes == []


def test_mirror_only_refetches_unmirrored_btbn(monkeypatch, tmp_path):
    """初回の移行: --mirror-only でも、ミラーされていない BtbN は最新から取り直す。"""
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    win = dict(win, url=win["upstream_url"])
    del win["upstream_url"]
    monkeypatch.setattr(refresh_pins, "refresh_deno", lambda old: pytest.fail("deno"))
    monkeypatch.setattr(
        refresh_pins, "refresh_ffmpeg_mac", lambda *a, **k: pytest.fail("mac")
    )
    _btbn_http(monkeypatch, "n9.1-9-gccccccccc0")
    contents = _btbn_contents("n9.1-9-gccccccccc0")
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    new, _c, _s = refresh_pins.refresh_pins(
        _pins_with(win, linux), mirror, str(tmp_path), mirror_only=True
    )
    assert sorted(fetch.urls) == sorted(contents)
    assert refresh_pins._is_mirror_url(new["ffmpeg-win"]["url"])


# --- evermeet（mac x86_64）: info API の版が変わったときだけ ------------------


def _evermeet_info(version: str):
    def info(url, headers=None):
        tool = "ffprobe" if "/ffprobe/" in url else "ffmpeg"
        assert url == f"https://evermeet.cx/ffmpeg/info/{tool}/release"
        return {
            "version": version,
            "download": {
                "zip": {
                    "url": f"https://evermeet.cx/ffmpeg/{tool}-{version}.zip",
                    "size": len(f"{tool}-{version}".encode()),
                    "sig": f"https://evermeet.cx/ffmpeg/{tool}-{version}.zip.sig",
                }
            },
        }

    return info


def _mac_pins(x86: dict) -> dict:
    return {"x86_64": x86, "arm64": _arm_pin_91()}


def test_evermeet_same_version_does_not_fetch_or_touch_pin(monkeypatch, tmp_path):
    """版が同じなら取得せず、ミラーの url も配布元に書き戻さない（C2）。"""
    tag = "bin-ffmpeg-mac-x86_64-9.1-0123abcd"
    x86: dict = {"version": "9.1"}
    for tool, sha in (("ffmpeg", "1" * 64), ("ffprobe", "2" * 64)):
        x86[tool] = {
            "url": f"{_MIRROR_BASE}{tag}/{tool}-9.1.zip",
            "upstream_url": f"https://evermeet.cx/ffmpeg/{tool}-9.1.zip",
            "sha256": sha,
        }
    old = _mac_pins(x86)
    before = json.loads(json.dumps(old))
    monkeypatch.setattr(refresh_pins, "_http_json", _evermeet_info("9.1"))
    fetch = FakeFetch({})
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    mirror = FakeMirror()
    new, summary = refresh_pins.refresh_ffmpeg_mac(old, mirror, str(tmp_path))
    assert fetch.urls == []
    assert mirror.writes() == []
    assert new == before
    assert "変更なし" in summary
    assert "arm64=9.1（martin-riedl.de）" in summary
    assert "osxexperts" not in summary and "x86_64 と版が異なる" not in summary


def test_evermeet_new_version_fetches_and_mirrors(monkeypatch, tmp_path):
    old = _mac_pins(
        {
            "version": "9.0",
            "source": "evermeet.cx",
            "ffmpeg": {"url": "u", "sha256": "1" * 64},
            "ffprobe": {"url": "u", "sha256": "2" * 64},
        }
    )
    monkeypatch.setattr(refresh_pins, "_http_json", _evermeet_info("9.2"))
    contents = {
        f"https://evermeet.cx/ffmpeg/{t}-9.2.zip": f"{t}-9.2".encode()
        for t in ("ffmpeg", "ffprobe")
    }
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    mirror = FakeMirror()
    new, summary = refresh_pins.refresh_ffmpeg_mac(old, mirror, str(tmp_path))
    assert sorted(fetch.urls) == sorted(contents)
    x86 = new["x86_64"]
    assert x86["version"] == "9.2" and x86["source"] == "evermeet.cx"
    tags = set()
    for tool in ("ffmpeg", "ffprobe"):
        up = f"https://evermeet.cx/ffmpeg/{tool}-9.2.zip"
        assert x86[tool]["upstream_url"] == up
        assert x86[tool]["sha256"] == _sha(contents[up])
        assert refresh_pins._is_mirror_url(x86[tool]["url"])
        tags.add(refresh_pins._tag_of_url(x86[tool]["url"]))
    assert len(tags) == 1
    assert refresh_pins._parse_mirror_tag(tags.pop())[:2] == ("mac-x86_64", "9.2")
    assert new["arm64"] == _arm_pin_91()  # arm64 は書き換えない
    assert "9.0" in summary and "9.2" in summary
    assert "x86_64 と版が異なる" in summary  # arm64 は 9.1 のまま
    assert "arm64=9.1（martin-riedl.de）（x86_64 と版が異なる）" in summary
    assert "osxexperts" not in summary


# --- ミラーされていない・壊れたピン（mirror_unmirrored） ----------------------


def _zip_with(tool: str, binary: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("__MACOSX/._" + tool, b"apple")
        z.writestr(tool, binary)
    return buf.getvalue()


def _unmirrored_mac(arm_verify: str = "binary") -> tuple[dict, dict[str, bytes]]:
    """ミラーされていない mac のピン。

    arm64 は `arm_verify` が `binary` なら台帳が展開後のバイナリの sha256、`zip` なら
    zip（zip の形をしていない中身）の sha256。
    """
    contents: dict[str, bytes] = {}
    x86: dict = {"version": "9.1", "source": "evermeet.cx", "verify": "zip"}
    arm: dict = {"version": "9.1", "source": "dist.example", "verify": arm_verify}
    for tool in ("ffmpeg", "ffprobe"):
        xurl = f"https://evermeet.cx/ffmpeg/{tool}-9.1.zip"
        contents[xurl] = f"x86-{tool}".encode()
        x86[tool] = {"url": xurl, "sha256": _sha(contents[xurl])}
        aurl = f"{_ARM_SRC}{tool}91arm.zip"
        if arm_verify == "binary":
            binary = f"arm-binary-{tool}".encode()
            contents[aurl] = _zip_with(tool, binary)
            arm[tool] = {"url": aurl, "sha256": _sha(binary)}
        else:
            contents[aurl] = f"opaque-{tool}".encode()
            arm[tool] = {"url": aurl, "sha256": _sha(contents[aurl])}
    return {"x86_64": x86, "arm64": arm}, contents


def test_mirror_unmirrored_mirrors_mac_after_ledger_check(monkeypatch, tmp_path):
    mac, contents = _unmirrored_mac()
    pins = {"ffmpeg-mac": json.loads(json.dumps(mac))}
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    mirror = FakeMirror()
    new, changes = refresh_pins.mirror_unmirrored(pins, mirror, str(tmp_path))
    assert sorted(fetch.urls) == sorted(contents)
    for arch, component in (("x86_64", "mac-x86_64"), ("arm64", "mac-arm64")):
        entry = new["ffmpeg-mac"][arch]
        for tool in ("ffmpeg", "ffprobe"):
            assert entry[tool]["upstream_url"] == mac[arch][tool]["url"]
            assert entry[tool]["sha256"] == mac[arch][tool]["sha256"]  # 台帳は不変
            assert refresh_pins._is_mirror_url(entry[tool]["url"])
            tag = refresh_pins._tag_of_url(entry[tool]["url"])
            assert refresh_pins._parse_mirror_tag(tag)[:2] == (component, "9.1")
    # arm64 のミラーは zip を置く（タグの内容 id は zip の sha256 から）
    arm_tag = refresh_pins._tag_of_url(new["ffmpeg-mac"]["arm64"]["ffmpeg"]["url"])
    zips = {
        f"{t}91arm.zip": _sha(contents[f"{_ARM_SRC}{t}91arm.zip"])
        for t in ("ffmpeg", "ffprobe")
    }
    assert arm_tag == refresh_pins._mirror_tag("mac-arm64", "9.1", zips)
    assert len(changes) == 2
    assert pins["ffmpeg-mac"] == mac  # 入力は書き換えない


@pytest.mark.parametrize("arch", ["x86_64", "arm64"])
def test_mirror_unmirrored_fails_on_ledger_mismatch(monkeypatch, tmp_path, arch):
    """取得物が台帳の sha256 と合わなければ、ミラーせずに失敗する（arm64 は展開後）。"""
    mac, contents = _unmirrored_mac()
    mac[arch]["ffprobe"]["sha256"] = "0" * 64
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    mirror = FakeMirror()
    with pytest.raises(RuntimeError):
        refresh_pins.mirror_unmirrored({"ffmpeg-mac": mac}, mirror, str(tmp_path))
    component = f"mac-{arch}"
    assert not [
        c
        for c in mirror.writes()
        if c[0] in ("create", "upload")
        and refresh_pins._parse_mirror_tag(c[1])[0] == component
    ]


def test_mirror_unmirrored_leaves_healthy_mirror_alone(monkeypatch, tmp_path):
    mac, contents = _unmirrored_mac()
    mirror = FakeMirror()
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    once, _ = refresh_pins.mirror_unmirrored({"ffmpeg-mac": mac}, mirror, str(tmp_path))
    writes = len(mirror.writes())
    fetch = FakeFetch({})
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    twice, changes = refresh_pins.mirror_unmirrored(once, mirror, str(tmp_path))
    assert fetch.urls == []
    assert len(mirror.writes()) == writes
    assert twice == once and changes == []


def test_mirror_unmirrored_reuploads_missing_asset_from_upstream(monkeypatch, tmp_path):
    """ミラーのアセットが消えていたら、upstream_url から取り直して置き直す（C13）。"""
    mac, contents = _unmirrored_mac()
    mirror = FakeMirror()
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    once, _ = refresh_pins.mirror_unmirrored({"ffmpeg-mac": mac}, mirror, str(tmp_path))
    tag = refresh_pins._tag_of_url(once["ffmpeg-mac"]["x86_64"]["ffmpeg"]["url"])
    mirror.releases[tag]["assets"] = [
        a for a in mirror.releases[tag]["assets"] if a["name"] != "ffmpeg-9.1.zip"
    ]
    fetch = FakeFetch(contents)
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    twice, _ = refresh_pins.mirror_unmirrored(once, mirror, str(tmp_path))
    assert "https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip" in fetch.urls
    assert twice == once
    names = sorted(a["name"] for a in mirror.releases[tag]["assets"])
    assert names == ["ffmpeg-9.1.zip", "ffprobe-9.1.zip"]


def test_mirror_unmirrored_repairs_btbn_mirror_from_upstream(monkeypatch, tmp_path):
    """BtbN のミラーが壊れていたら、upstream_url から台帳で照合して置き直す。"""
    mirror = FakeMirror()
    token = "n9.1-7-gb19b76de55"
    win, linux = _mirrored_btbn_pins(token, mirror)
    tag = refresh_pins._tag_of_url(win["url"])
    mirror.releases[tag]["assets"][0]["digest"] = "sha256:" + "0" * 64
    fetch = FakeFetch(_btbn_contents(token))
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    pins = {"ffmpeg-win": win, "ffmpeg-linux": linux}
    new, _ = refresh_pins.mirror_unmirrored(pins, mirror, str(tmp_path), repair=True)
    assert fetch.urls == [win["upstream_url"]]
    assert new == pins
    assert mirror.releases[tag]["assets"][0]["digest"] == f"sha256:{win['sha256']}"


def _recreate_setup(monkeypatch, http_json):
    """win の Release が丸ごと消えた状態（復旧で作り直す経路）を作る。"""
    mirror = FakeMirror()
    token = "n9.1-7-gb19b76de55"
    win, linux = _mirrored_btbn_pins(token, mirror)
    del mirror.releases[refresh_pins._tag_of_url(win["url"])]
    fetch = FakeFetch(_btbn_contents(token))
    monkeypatch.setattr(refresh_pins, "_fetch", fetch)
    monkeypatch.setattr(refresh_pins, "_http_json", http_json)
    return mirror, fetch, {"ffmpeg-win": win, "ffmpeg-linux": linux}


def test_mirror_unmirrored_recreated_btbn_release_names_commit(monkeypatch, tmp_path):
    """BtbN の Release が消えたら作り直し、本文のビルドスクリプトを commit で示す。"""
    asked: list[str] = []

    def http_json(url, headers=None):
        asked.append(url)
        return _ref(_BTBN_COMMIT, "commit")

    mirror, _fetch, pins = _recreate_setup(monkeypatch, http_json)
    new, _ = refresh_pins.mirror_unmirrored(pins, mirror, str(tmp_path))
    assert new == pins  # 中身が同じなので同じタグ・同じ URL に作り直される
    assert asked == [f"{_BTBN_API}/git/ref/tags/{_BTBN_TAG}"]
    bodies = [c[3] for c in mirror.writes() if c[0] == "create"]
    assert len(bodies) == 1
    assert f"https://github.com/BtbN/FFmpeg-Builds/tree/{_BTBN_COMMIT}" in bodies[0]


def test_mirror_unmirrored_recreate_stops_when_commit_unreadable(monkeypatch, tmp_path):
    """commit を引けなければ、対応ソースの無い本文で作らずに止める（週次と同じ）。"""

    def http_json(url, headers=None):
        raise OSError("api down")

    mirror, _fetch, pins = _recreate_setup(monkeypatch, http_json)
    with pytest.raises(Exception):  # noqa: B017
        refresh_pins.mirror_unmirrored(pins, mirror, str(tmp_path))
    assert not [c for c in mirror.writes() if c[0] == "create"]


def test_mirror_unmirrored_recreate_stops_when_autobuild_tag_unknown(
    monkeypatch, tmp_path
):
    """配布元の URL から autobuild タグを 1 つに決められなければ、作らずに止める。"""
    mirror = FakeMirror()
    token = "n9.1-7-gb19b76de55"
    win, linux = _mirrored_btbn_pins(token, mirror)
    del mirror.releases[refresh_pins._tag_of_url(win["url"])]
    name = win["url"].rsplit("/", 1)[1]
    rolling = f"https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/{name}"
    win = dict(win, upstream_url=rolling)
    contents = _btbn_contents(token)
    monkeypatch.setattr(
        refresh_pins, "_fetch", FakeFetch({rolling: contents[_BTBN_BASE + name]})
    )
    monkeypatch.setattr(
        refresh_pins, "_http_json", lambda *a, **k: pytest.fail("API を呼んだ")
    )
    with pytest.raises(RuntimeError):
        refresh_pins.mirror_unmirrored(
            {"ffmpeg-win": win, "ffmpeg-linux": linux}, mirror, str(tmp_path)
        )
    assert not [c for c in mirror.writes() if c[0] == "create"]


def test_mirror_unmirrored_existing_btbn_release_does_not_ask_commit(
    monkeypatch, tmp_path
):
    """Release があれば（置き直し・置き足し）commit は引かない（API を増やさない）。"""
    mirror = FakeMirror()
    token = "n9.1-7-gb19b76de55"
    win, linux = _mirrored_btbn_pins(token, mirror)
    tag = refresh_pins._tag_of_url(win["url"])
    mirror.releases[tag]["assets"] = []
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(_btbn_contents(token)))
    monkeypatch.setattr(
        refresh_pins, "_http_json", lambda *a, **k: pytest.fail("API を呼んだ")
    )
    refresh_pins.mirror_unmirrored(
        {"ffmpeg-win": win, "ffmpeg-linux": linux}, mirror, str(tmp_path)
    )
    assert [a["name"] for a in mirror.releases[tag]["assets"]] == [
        win["url"].rsplit("/", 1)[1]
    ]


def test_mirror_unmirrored_broken_asset_without_repair_fails(monkeypatch, tmp_path):
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    tag = refresh_pins._tag_of_url(win["url"])
    mirror.releases[tag]["assets"][0]["digest"] = "sha256:" + "0" * 64
    monkeypatch.setattr(
        refresh_pins, "_fetch", FakeFetch(_btbn_contents("n9.1-7-gb19b76de55"))
    )
    with pytest.raises(RuntimeError):
        refresh_pins.mirror_unmirrored(
            {"ffmpeg-win": win, "ffmpeg-linux": linux}, mirror, str(tmp_path)
        )
    assert not [c for c in mirror.writes() if c[0] == "delete_asset"]


# --- ミラーの点検（check_mirrors。C13） ----------------------------------------


def _all_mirrored(
    monkeypatch, tmp_path, arm_verify: str = "binary"
) -> tuple[dict, FakeMirror]:
    mirror = FakeMirror()
    win, linux = _mirrored_btbn_pins("n9.1-7-gb19b76de55", mirror)
    mac, contents = _unmirrored_mac(arm_verify)
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    pins, _ = refresh_pins.mirror_unmirrored(
        {"ffmpeg-win": win, "ffmpeg-linux": linux, "ffmpeg-mac": mac},
        mirror,
        str(tmp_path),
    )
    return pins, mirror


def test_check_mirrors_ok(monkeypatch, tmp_path):
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    mirror.calls.clear()
    assert refresh_pins.check_mirrors(pins, mirror) == []
    # 4 コンポーネントの 4 つの Release を見ている
    assert len({c[1] for c in mirror.calls if c[0] == "get"}) == 4


def _break(mirror: FakeMirror, url: str, how: str) -> None:
    tag = refresh_pins._tag_of_url(url)
    name = url.rsplit("/", 1)[1]
    if how == "release":
        del mirror.releases[tag]
        return
    rel = mirror.releases[tag]
    if how == "asset":
        rel["assets"] = [a for a in rel["assets"] if a["name"] != name]
        return
    asset = next(a for a in rel["assets"] if a["name"] == name)
    if how == "state":
        asset["state"] = "starter"
    else:
        asset["digest"] = "sha256:" + "0" * 64


@pytest.mark.parametrize("how", ["release", "asset", "state", "digest"])
@pytest.mark.parametrize(
    "where",
    [
        ("ffmpeg-win",),
        ("ffmpeg-linux", "assets", "arm64"),
        ("ffmpeg-mac", "x86_64", "ffprobe"),
    ],
    ids=["win", "linux-arm64", "mac-x86_64-ffprobe"],
)
def test_check_mirrors_reports_problem(monkeypatch, tmp_path, how, where):
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    entry = pins
    for key in where:
        entry = entry[key]
    _break(mirror, entry["url"], how)
    alerts = refresh_pins.check_mirrors(pins, mirror)
    name = entry["url"].rsplit("/", 1)[1]
    mine = [a for a in alerts if name in a]
    assert mine, alerts
    assert all(a.startswith(refresh_pins._ALERT_MIRROR) for a in alerts)
    if how != "release":
        assert len(alerts) == 1


@pytest.mark.parametrize("how", ["release", "asset", "state"])
def test_check_mirrors_arm64_checks_presence_and_state(monkeypatch, tmp_path, how):
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    _break(mirror, pins["ffmpeg-mac"]["arm64"]["ffmpeg"]["url"], how)
    alerts = refresh_pins.check_mirrors(pins, mirror)
    assert any("ffmpeg91arm.zip" in a for a in alerts)


def test_check_mirrors_arm64_does_not_compare_digest_with_binary_sha(
    monkeypatch, tmp_path
):
    """arm64 の台帳は展開後の値なので、zip の digest とは比べない。"""
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    arm = pins["ffmpeg-mac"]["arm64"]["ffmpeg"]
    tag = refresh_pins._tag_of_url(arm["url"])
    digests = [a["digest"] for a in mirror.releases[tag]["assets"]]
    assert f"sha256:{arm['sha256']}" not in digests  # 前提: 値は違う
    assert refresh_pins.check_mirrors(pins, mirror) == []


def test_check_mirrors_skips_unmirrored_pins():
    """ミラーされていないピンは mirror_unmirrored が扱うので、点検では警告しない。"""
    mac, _ = _unmirrored_mac()
    assert refresh_pins.check_mirrors({"ffmpeg-mac": mac}, FakeMirror()) == []


def test_check_mirrors_turns_exception_into_alert(monkeypatch, tmp_path):
    pins, _mirror = _all_mirrored(monkeypatch, tmp_path)

    class Broken(FakeMirror):
        def get(self, tag):
            raise RuntimeError("secret detail")

    alerts = refresh_pins.check_mirrors(pins, Broken())
    assert alerts and all(a.startswith(refresh_pins._ALERT_MIRROR) for a in alerts)
    assert "RuntimeError" in alerts[0] and "secret detail" not in alerts[0]


# --- verify（zip / binary）でのミラーの点検・ミラーの分岐（#430。V1〜V7） ---------


def _arm_zip_mirrored(monkeypatch, tmp_path) -> tuple[dict, FakeMirror]:
    return _all_mirrored(monkeypatch, tmp_path, arm_verify="zip")


def test_verify_of_defaults_to_zip_and_reads_the_pin():
    pins = {
        "ffmpeg-mac": {
            "x86_64": {},
            "arm64": {"verify": "binary"},
        }
    }
    assert refresh_pins._verify_of(pins, "mac-arm64") == "binary"
    assert refresh_pins._verify_of(pins, "mac-x86_64") == "zip"  # キーなしは zip
    assert refresh_pins._verify_of({"ffmpeg-mac": {"arm64": {}}}, "mac-arm64") == "zip"
    # win / linux は ffmpeg-mac を見ない（キーが無くても zip）
    assert refresh_pins._verify_of({}, "win") == "zip"
    assert refresh_pins._verify_of({}, "linux") == "zip"


def test_verify_of_rejects_unknown_value():
    """V5: zip / binary 以外は設定の誤りとして例外にする。"""
    pins = {"ffmpeg-mac": {"arm64": {"verify": "gzip"}}}
    with pytest.raises(ValueError, match="gzip"):
        refresh_pins._verify_of(pins, "mac-arm64")


def test_check_mirrors_arm64_zip_compares_digest(monkeypatch, tmp_path):
    """V1: verify: zip の arm64 は、digest が台帳と違えば警告する。"""
    pins, mirror = _arm_zip_mirrored(monkeypatch, tmp_path)
    assert refresh_pins.check_mirrors(pins, mirror) == []  # 前提: 壊さなければ空
    url = pins["ffmpeg-mac"]["arm64"]["ffmpeg"]["url"]
    _break(mirror, url, "digest")
    alerts = refresh_pins.check_mirrors(pins, mirror)
    assert len(alerts) == 1 and "ffmpeg91arm.zip" in alerts[0]
    assert "digest" in alerts[0]


def test_check_mirrors_arm64_binary_does_not_compare_digest(monkeypatch, tmp_path):
    """V2: verify: binary の arm64 は、digest が違っても存在と state だけ見る。"""
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    assert pins["ffmpeg-mac"]["arm64"]["verify"] == "binary"
    _break(mirror, pins["ffmpeg-mac"]["arm64"]["ffmpeg"]["url"], "digest")
    assert refresh_pins.check_mirrors(pins, mirror) == []


@pytest.mark.parametrize("keep_key", [True, False], ids=["verify_zip", "no_key"])
def test_check_mirrors_x86_64_compares_digest_with_or_without_key(
    monkeypatch, tmp_path, keep_key
):
    """V3: x86_64 は verify が zip でもキーなしでも digest を比べる。"""
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    if not keep_key:
        del pins["ffmpeg-mac"]["x86_64"]["verify"]
    _break(mirror, pins["ffmpeg-mac"]["x86_64"]["ffmpeg"]["url"], "digest")
    alerts = refresh_pins.check_mirrors(pins, mirror)
    assert len(alerts) == 1 and "ffmpeg-9.1.zip" in alerts[0]


def test_check_mirrors_unknown_verify_raises_instead_of_alerting(monkeypatch, tmp_path):
    """V5: verify の値の誤りは警告に変えず、そのまま例外にする。"""
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    pins["ffmpeg-mac"]["arm64"]["verify"] = "gzip"
    with pytest.raises(ValueError, match="gzip"):
        refresh_pins.check_mirrors(pins, mirror)


def test_check_mirrors_unknown_verify_raises_even_if_unmirrored():
    mac, _ = _unmirrored_mac()
    mac["arm64"]["verify"] = "gzip"
    with pytest.raises(ValueError, match="gzip"):
        refresh_pins.check_mirrors({"ffmpeg-mac": mac}, FakeMirror())


def test_mirror_unmirrored_unknown_verify_raises(monkeypatch, tmp_path):
    """V5: ミラーする側も、verify の値の誤りは例外にして何も置かない。"""
    mac, contents = _unmirrored_mac()
    mac["arm64"]["verify"] = "gzip"
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    mirror = FakeMirror()
    with pytest.raises(ValueError, match="gzip"):
        refresh_pins.mirror_unmirrored({"ffmpeg-mac": mac}, mirror, str(tmp_path))
    assert mirror.writes() == []


def test_mirror_unmirrored_arm64_zip_checks_zip_sha(monkeypatch, tmp_path):
    """V6: verify: zip の arm64 は zip の sha256 で台帳と照合してミラーする。

    zip の中身は読まない（zip の形をしていない中身でも通る）。
    """
    mac, contents = _unmirrored_mac(arm_verify="zip")
    pins = {"ffmpeg-mac": {"arm64": mac["arm64"]}}
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    mirror = FakeMirror()
    new, changes = refresh_pins.mirror_unmirrored(pins, mirror, str(tmp_path))
    arm = new["ffmpeg-mac"]["arm64"]
    for tool in ("ffmpeg", "ffprobe"):
        assert refresh_pins._is_mirror_url(arm[tool]["url"])
        assert arm[tool]["sha256"] == mac["arm64"][tool]["sha256"]
    assert len(changes) == 1
    assert [c[0] for c in mirror.writes()] == ["create", "upload"]


def test_mirror_unmirrored_arm64_zip_mismatch_fails(monkeypatch, tmp_path):
    """V6: zip の sha256 が台帳と合わなければ、置かずに失敗する。"""
    mac, contents = _unmirrored_mac(arm_verify="zip")
    mac["arm64"]["ffprobe"]["sha256"] = "0" * 64
    monkeypatch.setattr(refresh_pins, "_fetch", FakeFetch(contents))
    mirror = FakeMirror()
    with pytest.raises(RuntimeError, match="sha256"):
        refresh_pins.mirror_unmirrored(
            {"ffmpeg-mac": {"arm64": mac["arm64"]}}, mirror, str(tmp_path)
        )
    assert mirror.writes() == []


def test_mirror_body_mac_arm64_points_to_martin_riedl():
    """M1: arm64 のミラーの本文は配布元とビルドスクリプトを案内する。"""
    body = refresh_pins._mirror_body(
        "mac-arm64",
        "9.1",
        {"ffmpeg.zip": _mr_url(_ARM_ID, "9.1", "ffmpeg")},
        {"ffmpeg.zip": "1" * 64},
    )
    lines = body.splitlines()
    assert (
        "- FFmpeg のその版のソース: https://github.com/FFmpeg/FFmpeg/tree/n9.1" in lines
    )
    assert (
        "- 配布元が示すソースの案内: https://ffmpeg.martin-riedl.de/ "
        "（ビルドスクリプト: https://git.martin-riedl.de/ffmpeg/build-script 。"
        "版ごとの commit は配布元が示していない）"
    ) in lines
    assert "osxexperts" not in body


# --- 古いミラーの削除（C6） ----------------------------------------------------


def _rel(tag, published, *, prerelease=True, draft=False):
    return {
        "tag_name": tag,
        "prerelease": prerelease,
        "draft": draft,
        "published_at": published,
    }


def _win_tag(i: int) -> str:
    return f"bin-ffmpeg-win-n9.{i}-{i:08x}"


def test_select_prunable_keeps_newest_three_per_component():
    rels = [_rel(_win_tag(i), f"2026-0{i}-01T00:00:00Z") for i in range(1, 5)]
    assert refresh_pins._select_prunable(rels, 3, set()) == [_win_tag(1)]


def test_select_prunable_orders_by_published_at_not_name():
    rels = [
        _rel(_win_tag(9), "2026-01-01T00:00:00Z"),
        _rel(_win_tag(1), "2026-05-01T00:00:00Z"),
        _rel(_win_tag(2), "2026-04-01T00:00:00Z"),
        _rel(_win_tag(3), "2026-03-01T00:00:00Z"),
    ]
    assert refresh_pins._select_prunable(rels, 3, set()) == [_win_tag(9)]


def test_select_prunable_keeps_protected_even_if_old():
    rels = [_rel(_win_tag(i), f"2026-0{i}-01T00:00:00Z") for i in range(1, 6)]
    got = refresh_pins._select_prunable(rels, 3, {_win_tag(1)})
    assert got == [_win_tag(2)]


def test_select_prunable_counts_each_component_separately():
    rels = [_rel(_win_tag(i), f"2026-0{i}-01T00:00:00Z") for i in range(1, 4)]
    rels += [
        _rel(f"bin-ffmpeg-linux-n9.{i}-{i:08x}", f"2026-0{i}-02T00:00:00Z")
        for i in range(1, 4)
    ]
    rels += [
        _rel(f"bin-ffmpeg-mac-x86_64-9.{i}-{i:08x}", f"2026-0{i}-03T00:00:00Z")
        for i in range(1, 3)
    ]
    assert refresh_pins._select_prunable(rels, 3, set()) == []


def test_select_prunable_ignores_other_tags_drafts_and_releases():
    rels = [_rel(_win_tag(i), f"2026-0{i}-01T00:00:00Z") for i in range(5, 8)]
    rels += [
        _rel("v0.1.0", "2020-01-01T00:00:00Z", prerelease=False),
        _rel("bin-test-spike", "2020-01-01T00:00:00Z"),
        _rel("bin-ffmpeg-win-arm64-n9.1-0123abcd", "2020-01-01T00:00:00Z"),
        _rel(_win_tag(1), "2020-01-01T00:00:00Z", draft=True),
        _rel(_win_tag(2), "2020-01-01T00:00:00Z", prerelease=False),
    ]
    assert refresh_pins._select_prunable(rels, 3, set()) == []


def test_mirror_tags_in_pins(monkeypatch, tmp_path):
    pins, mirror = _all_mirrored(monkeypatch, tmp_path)
    tags = refresh_pins._mirror_tags_in(pins)
    assert tags == set(mirror.releases)
    assert len(tags) == 4


def _win_mirror(n: int, **kw) -> FakeMirror:
    return FakeMirror(
        [
            _mirror_release(_win_tag(i), {}, published=f"2026-0{i}-01T00:00:00Z")
            for i in range(1, n + 1)
        ],
        **kw,
    )


def test_prune_old_mirrors_deletes_and_protects_main_pins():
    mirror = _win_mirror(
        6, main_pins={"ffmpeg-win": {"url": f"{_MIRROR_BASE}{_win_tag(1)}/f.zip"}}
    )
    new_pins = {"ffmpeg-win": {"url": f"{_MIRROR_BASE}{_win_tag(2)}/f.zip"}}
    warnings = refresh_pins.prune_old_mirrors(mirror, new_pins)
    assert warnings == []
    deleted = [c[1] for c in mirror.writes() if c[0] == "delete"]
    assert sorted(deleted) == [_win_tag(3)]


def test_prune_old_mirrors_stops_when_list_fails():
    mirror = _win_mirror(5, main_pins={})
    mirror.fail_list = True
    warnings = refresh_pins.prune_old_mirrors(mirror, {})
    assert warnings and mirror.writes() == []


def test_prune_old_mirrors_stops_when_main_pins_unreadable():
    mirror = _win_mirror(5, main_pins=None)
    warnings = refresh_pins.prune_old_mirrors(mirror, {})
    assert warnings and mirror.writes() == []


def test_prune_old_mirrors_delete_failure_is_warning():
    mirror = _win_mirror(5, main_pins={})
    mirror.fail_delete = {_win_tag(1)}
    warnings = refresh_pins.prune_old_mirrors(mirror, {})
    assert len(warnings) == 1 and _win_tag(1) in warnings[0]
    assert ("delete", _win_tag(2)) in mirror.writes()


# --- 配布元からの取得（C9）と GitHub API のトークン（C10） ----------------------


def test_fetch_goes_through_download_retrying(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        refresh_pins.db,
        "_download_retrying",
        lambda url, dest, label, **kw: calls.append((url, dest, label)),
    )
    url = "https://evermeet.cx/ffmpeg/ffmpeg-9.1.zip"
    refresh_pins._fetch(url, str(tmp_path / "x"), "l")
    assert calls == [(url, str(tmp_path / "x"), "l")]


class _CapturedResp:
    def read(self):
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize(
    ("url", "expect_auth"),
    [
        ("https://api.github.com/repos/BtbN/FFmpeg-Builds/releases?per_page=20", True),
        ("https://api.github.com/repos/denoland/deno/releases/latest", True),
        ("https://evermeet.cx/ffmpeg/info/ffmpeg/release", False),
        ("https://api.github.com.evil.example/x", False),
    ],
)
def test_http_json_sends_token_only_to_github_api(monkeypatch, url, expect_auth):
    seen = []

    def fake_urlopen(req, timeout=None):
        seen.append(req)
        return _CapturedResp()

    monkeypatch.setenv("GH_TOKEN", "tok123")
    monkeypatch.setattr(refresh_pins.urllib.request, "urlopen", fake_urlopen)
    refresh_pins._http_json(url)
    auth = seen[0].get_header("Authorization")
    assert (auth == "Bearer tok123") if expect_auth else (auth is None)


def test_http_json_without_token_sends_no_auth(monkeypatch):
    seen = []

    def fake_urlopen(req, timeout=None):
        seen.append(req)
        return _CapturedResp()

    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr(refresh_pins.urllib.request, "urlopen", fake_urlopen)
    refresh_pins._http_json("https://api.github.com/repos/x/y")
    assert seen[0].get_header("Authorization") is None


# --- arm64 の自動追従（refresh_ffmpeg_mac_arm64。#430） ------------------------
# 仕様: docs/build.md「macOS arm64 の自動追従と署名の確認」。配布元との通信
# （`_http_location`・`_http_text`・`_fetch_verified`）と gh（Mirror）は偽物にする。

_TOOLS = ("ffmpeg", "ffprobe")


def _latest_url(tool: str) -> str:
    return str(refresh_pins._MR_LATEST.format(tool=tool))


def _rel_location(id_: int, version: str, tool: str) -> str:
    return f"/download/macos/arm64/{id_}_{version}/{tool}.zip"


class _MrWorld:
    """martin-riedl.de と gh の偽物をまとめて差し込む。

    `answers`・`texts` は URL → 応答の列。取り出すたびに先頭を消し、最後の 1 つは
    繰り返す（応答は `(状態, Location)` か `str` か、送出する例外）。
    """

    def __init__(self, monkeypatch, *, latest=(1799999999, "9.1"), mirror=None):
        self.sleeps: list[float] = []
        self.mirror = mirror if mirror is not None else FakeMirror()
        self.contents: dict[str, bytes] = {}
        self.answers: dict[str, list] = {}
        self.texts: dict[str, list] = {}
        self.loc_calls: list[str] = []
        self.text_calls: list[str] = []
        self.fetch_calls: list[tuple[str, str]] = []
        self.check_fetch = True
        # URL → 取得（`_fetch_verified`）で送出する例外。取り直し尽くした後の最後の
        # 例外がそのまま出る（`db._download_verified` の振る舞い）
        self.fetch_raises: dict[str, BaseException] = {}
        if latest is not None:
            for tool in _TOOLS:
                self.set_tool(tool, *latest)
        monkeypatch.setattr(refresh_pins, "_http_location", self._location)
        monkeypatch.setattr(refresh_pins, "_http_text", self._text)
        monkeypatch.setattr(refresh_pins, "_fetch_verified", self._fetch)

    def set_tool(self, tool: str, id_: int, version: str) -> None:
        base = _mr_url(id_, version, tool)
        content = f"{tool}-{id_}_{version}".encode()
        self.contents[base] = content
        self.answers[_latest_url(tool)] = [(307, _rel_location(id_, version, tool))]
        self.texts[base + ".sha256"] = [f"{_sha(content)}  {tool}.zip\n"]

    def sha_of(self, tool: str, id_: int, version: str) -> str:
        return _sha(self.contents[_mr_url(id_, version, tool)])

    @staticmethod
    def _next(table: dict[str, list], url: str):
        if url not in table:
            raise AssertionError(f"想定外の通信: {url}")
        seq = table[url]
        value = seq.pop(0) if len(seq) > 1 else seq[0]
        if isinstance(value, BaseException):
            raise value
        return value

    def _location(self, url):
        self.loc_calls.append(url)
        return self._next(self.answers, url)

    def _text(self, url, headers=None):
        self.text_calls.append(url)
        return self._next(self.texts, url)

    def _fetch(self, url, dest, expected, label):
        self.fetch_calls.append((url, expected))
        if url in self.fetch_raises:
            raise self.fetch_raises[url]
        content = self.contents.get(url, b"opaque")
        if self.check_fetch and url not in self.contents:
            raise AssertionError(f"想定外の取得: {url}")
        with open(dest, "wb") as f:
            f.write(content)
        if self.check_fetch and _sha(content) != expected:
            raise RuntimeError("sha256 が合わない")

    def urls(self) -> list[str]:
        return self.loc_calls + self.text_calls + [u for u, _e in self.fetch_calls]

    def run(self, pin: dict, tmp_path):
        return refresh_pins.refresh_ffmpeg_mac_arm64(
            pin, self.mirror, str(tmp_path), sleep=self.sleeps.append
        )


def test_arm64_same_build_fetches_nothing(monkeypatch, tmp_path):
    """A1: 最新がピンと同じなら、何も取得せず、ピンもそのまま。"""
    w = _MrWorld(monkeypatch, latest=(_ARM_ID, "9.1"))
    pin = _arm_pin_91()
    before = json.loads(json.dumps(pin))
    new, status, alerts = w.run(pin, tmp_path)
    assert w.fetch_calls == [] and w.text_calls == []
    assert w.mirror.writes() == []
    assert new == before and alerts == []
    assert (
        status == f"ffmpeg-mac arm64: 9.1（{_ARM_ID}_9.1。変更なし・martin-riedl.de）"
    )
    assert w.loc_calls == [_latest_url("ffmpeg"), _latest_url("ffprobe")]


def test_arm64_new_build_same_version_is_taken(monkeypatch, tmp_path, capsys):
    """A2: 版が同じで ID だけ新しい作り直しも、ビルド単位で取り込む。"""
    w = _MrWorld(monkeypatch, latest=(1799999999, "9.1"))
    # .sha256 は大文字・改行つきで返ってくる（小文字にして台帳へ書く）
    for tool in _TOOLS:
        base = _mr_url(1799999999, "9.1", tool)
        sha = w.sha_of(tool, 1799999999, "9.1")
        w.texts[base + ".sha256"] = [f"{sha.upper()}  {tool}.zip\n\n"]
    pin = _arm_pin_91()
    before = json.loads(json.dumps(pin))
    new, status, alerts = w.run(pin, tmp_path)
    assert alerts == []
    assert pin == before  # 入力は書き換えない
    assert new is not pin
    tags = set()
    for tool in _TOOLS:
        base = _mr_url(1799999999, "9.1", tool)
        assert new[tool]["upstream_url"] == base
        sha = w.sha_of(tool, 1799999999, "9.1")
        assert new[tool]["sha256"] == sha
        assert (base, sha) in w.fetch_calls  # 取得は小文字の期待値で照合する
        assert refresh_pins._is_mirror_url(new[tool]["url"])
        assert new[tool]["url"].endswith(f"/{tool}.zip")
        tags.add(refresh_pins._tag_of_url(new[tool]["url"]))
    assert len(tags) == 1
    tag = tags.pop()
    assert refresh_pins._parse_mirror_tag(tag)[:2] == ("mac-arm64", "9.1")
    assert new["version"] == "9.1"
    for key in ("verify", "team_id", "source", "comment"):
        assert new[key] == pin[key]
    assert f"{_ARM_ID}_9.1" in status and "1799999999_9.1" in status
    assert status.startswith(
        f"ffmpeg-mac arm64: 9.1（{_ARM_ID}_9.1）→ 9.1（1799999999_9.1）"
        "（martin-riedl.de の .sha256 と照合・"
    )
    assert tag in status
    assert [c[0] for c in w.mirror.writes()] == ["create", "upload"]
    assert capsys.readouterr().out.count("[arm64] ") == 1


def test_arm64_new_version_is_taken(monkeypatch, tmp_path):
    """A3: 版が上がれば取り込み、version も上がる。"""
    w = _MrWorld(monkeypatch, latest=(1800000000, "9.2"))
    new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == [] and new["version"] == "9.2"
    tag = refresh_pins._tag_of_url(new["ffmpeg"]["url"])
    assert refresh_pins._parse_mirror_tag(tag)[:2] == ("mac-arm64", "9.2")
    assert new["ffprobe"]["upstream_url"] == _mr_url(1800000000, "9.2", "ffprobe")


def test_arm64_versions_are_compared_numerically(monkeypatch, tmp_path):
    """版は `.` で分けた整数で比べる（9.10 は 9.9 より新しい）。"""
    w = _MrWorld(monkeypatch, latest=(1800000000, "9.10"))
    new, _status, alerts = w.run(_arm_pin_91(1700000000, "9.9"), tmp_path)
    assert alerts == [] and new["version"] == "9.10"


def test_arm64_mismatch_unresolved_is_skipped(monkeypatch, tmp_path):
    """A4: ffmpeg と ffprobe の行き先が、読み直してもそろわなければ取り込まない。"""
    w = _MrWorld(monkeypatch)
    w.set_tool("ffprobe", 1799999998, "9.1")
    new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert new == _arm_pin_91()
    assert len(alerts) == 1
    assert alerts[0].startswith("arm64 のピンを更新できなかった")
    assert w.fetch_calls == [] and w.text_calls == [] and w.mirror.writes() == []
    for tool in _TOOLS:
        assert w.loc_calls.count(_latest_url(tool)) == 2


def test_arm64_mismatch_resolved_by_one_reread(monkeypatch, tmp_path):
    """A5: 公開と重なって 1 回目だけ食い違ったら、読み直してそろえば取り込む。"""
    w = _MrWorld(monkeypatch)
    w.answers[_latest_url("ffmpeg")] = [
        (307, _rel_location(1799999998, "9.1", "ffmpeg")),
        (307, _rel_location(1799999999, "9.1", "ffmpeg")),
    ]
    new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == []
    assert new["ffmpeg"]["upstream_url"] == _mr_url(1799999999, "9.1", "ffmpeg")
    for tool in _TOOLS:
        assert w.loc_calls.count(_latest_url(tool)) == 2


def test_arm64_accepts_absolute_location(monkeypatch, tmp_path):
    """Location が配布元の絶対 URL でも、同じ形なら受け入れる。"""
    w = _MrWorld(monkeypatch)
    for tool in _TOOLS:
        w.answers[_latest_url(tool)] = [(307, _mr_url(1799999999, "9.1", tool))]
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == []


def _bad_location(status, location):
    def mutate(w, pin):
        w.answers[_latest_url("ffmpeg")] = [(status, location)]

    return mutate


def _case_sha_mismatch(w, pin):
    # .sha256 の値と、取得した zip の sha が合わない
    base = _mr_url(1799999999, "9.1", "ffmpeg")
    w.texts[base + ".sha256"] = [f"{'0' * 64}  ffmpeg.zip\n"]


def _case_unresolved(w, pin):
    w.set_tool("ffprobe", 1799999998, "9.1")


def _case_rollback(w, pin):
    for tool in _TOOLS:
        w.set_tool(tool, 1700000000, "9.1")


def _case_version_down(w, pin):
    for tool in _TOOLS:
        w.set_tool(tool, 1799999999, "9.0")


def _case_same_id_other_version(w, pin):
    for tool in _TOOLS:
        w.set_tool(tool, _ARM_ID, "9.2")


def _case_pin_other_supplier(w, pin):
    pin["ffmpeg"]["upstream_url"] = "https://dist.example/ffmpeg91arm.zip"


def _case_pin_ids_differ(w, pin):
    pin["ffprobe"]["upstream_url"] = _mr_url(_ARM_ID - 1, "9.1", "ffprobe")


def _case_pin_other_host(w, pin):
    pin["ffmpeg"]["upstream_url"] = pin["ffmpeg"]["upstream_url"].replace(
        "https://ffmpeg.martin-riedl.de", "https://evil.example"
    )


def _case_pin_tool_swapped(w, pin):
    pin["ffmpeg"]["upstream_url"] = _mr_url(_ARM_ID, "9.1", "ffprobe")


def _case_pin_relative(w, pin):
    """ホストの無い（相対の）upstream_url は、版ごとの URL の形として認めない。

    Location の正規表現はホストを省いた形も受けるので、ピンの側はホストまで見る。
    """
    pin["ffmpeg"]["upstream_url"] = pin["ffmpeg"]["upstream_url"].removeprefix(
        "https://ffmpeg.martin-riedl.de"
    )


def _case_sha_file_404(w, pin):
    base = _mr_url(1799999999, "9.1", "ffprobe")
    w.texts[base + ".sha256"] = [_http_error(base + ".sha256", 404)]


def _case_sha_file_short(w, pin):
    base = _mr_url(1799999999, "9.1", "ffmpeg")
    w.texts[base + ".sha256"] = [f"{'a' * 63}  ffmpeg.zip\n"]


def _case_sha_file_wrong_name(w, pin):
    base = _mr_url(1799999999, "9.1", "ffmpeg")
    sha = w.sha_of("ffmpeg", 1799999999, "9.1")
    w.texts[base + ".sha256"] = [f"{sha}  ffprobe.zip\n"]


def _case_sha_file_two_lines(w, pin):
    base = _mr_url(1799999999, "9.1", "ffmpeg")
    sha = w.sha_of("ffmpeg", 1799999999, "9.1")
    w.texts[base + ".sha256"] = [f"{sha}  ffmpeg.zip\n{sha}  ffmpeg.zip\n"]


def _case_503_exhausted(w, pin):
    w.answers[_latest_url("ffmpeg")] = [_http_error("u", 503)]


def _case_unexpected(w, pin):
    w.answers[_latest_url("ffmpeg")] = [ValueError("secret detail")]


def _case_connection_failed(w, pin):
    # 接続できない（取り直しても直らないまま取り尽くす）
    w.answers[_latest_url("ffmpeg")] = [urllib.error.URLError("down")]


def _case_timeout(w, pin):
    w.answers[_latest_url("ffmpeg")] = [TimeoutError("slow")]


def _case_zip_http_404(w, pin):
    url = _mr_url(1799999999, "9.1", "ffmpeg")
    w.fetch_raises[url] = _http_error(url, 404)


def _case_zip_connection_failed(w, pin):
    url = _mr_url(1799999999, "9.1", "ffprobe")
    w.fetch_raises[url] = urllib.error.URLError("down")


def _case_zip_local_error(w, pin):
    # 取得でも照合でもない失敗（書き込み先の不具合など）は、照合の失敗と言わない
    url = _mr_url(1799999999, "9.1", "ffmpeg")
    w.fetch_raises[url] = OSError("secret detail")


def _case_draft_mirror(w, pin):
    shas = {f"{tool}.zip": w.sha_of(tool, 1799999999, "9.1") for tool in _TOOLS}
    tag = refresh_pins._mirror_tag("mac-arm64", "9.1", shas)
    w.mirror.releases[tag] = {
        "tag_name": tag,
        "prerelease": True,
        "draft": True,
        "published_at": "2026-01-01T00:00:00Z",
        "assets": [],
    }


_OK_LOC = _rel_location(1799999999, "9.1", "ffmpeg")
_FAIL_CASES = {
    "unresolved": _case_unresolved,
    "sha_mismatch": _case_sha_mismatch,
    "status_302": _bad_location(302, _OK_LOC),
    "no_location": _bad_location(307, None),
    "other_arch": _bad_location(
        307, "/download/macos/x86_64/1799999999_9.1/ffmpeg.zip"
    ),
    "other_host": _bad_location(
        307, "https://evil.example/download/macos/arm64/1799999999_9.1/ffmpeg.zip"
    ),
    "other_tool": _bad_location(307, _rel_location(1799999999, "9.1", "ffprobe")),
    "protocol_relative": _bad_location(
        307, "//ffmpeg.martin-riedl.de/download/macos/arm64/1799999999_9.1/ffmpeg.zip"
    ),
    "status_200": _bad_location(200, None),
    "rollback": _case_rollback,
    "version_down": _case_version_down,
    "same_id_other_version": _case_same_id_other_version,
    "pin_other_supplier": _case_pin_other_supplier,
    "pin_ids_differ": _case_pin_ids_differ,
    "pin_other_host": _case_pin_other_host,
    "pin_tool_swapped": _case_pin_tool_swapped,
    "pin_relative": _case_pin_relative,
    "sha_file_404": _case_sha_file_404,
    "sha_file_short": _case_sha_file_short,
    "sha_file_wrong_name": _case_sha_file_wrong_name,
    "sha_file_two_lines": _case_sha_file_two_lines,
    "http_503_exhausted": _case_503_exhausted,
    "unexpected_exception": _case_unexpected,
    "draft_mirror": _case_draft_mirror,
    "connection_failed": _case_connection_failed,
    "timeout": _case_timeout,
    "zip_http_404": _case_zip_http_404,
    "zip_connection_failed": _case_zip_connection_failed,
    "zip_local_error": _case_zip_local_error,
}

# 原因ごとの警告の理由（`arm64 のピンを更新できなかった: <理由>。<再実行の案内>`）。
# 期待値は設計（docs/build.md「失敗の扱いと知らせ方」）の「絞った値と固定の文言だけ」
# に照らして決めた。Location の生の文字列や例外の文言は入らない。
_BAD_PIN = (
    "ピンの ffmpeg の upstream_url が martin-riedl.de の版ごとの URL の形ではない"
)
_BAD_LOC = "ffmpeg: 最新のビルドの Location が想定の形に合わない（状態 307）"
_BAD_SHA_FILE = "ffmpeg: .sha256 の中身が想定の形（<64 桁の hex>  ffmpeg.zip）ではない"
_FAIL_REASONS = {
    "unresolved": "ffmpeg と ffprobe の最新のビルドが、読み直してもそろわない",
    "sha_mismatch": (
        "ffmpeg: zip の sha256 が配布元の .sha256 と合わない、または取得に失敗"
    ),
    "status_302": "ffmpeg: 最新のビルドの応答が想定と違う（状態 302）",
    "no_location": "ffmpeg: 最新のビルドの応答に Location が無い（状態 307）",
    "other_arch": _BAD_LOC,
    "other_host": _BAD_LOC,
    "other_tool": (
        "ffmpeg: 最新のビルドの Location のツール名が問い合わせと違う（状態 307）"
    ),
    "protocol_relative": _BAD_LOC,
    "status_200": "ffmpeg: 最新のビルドの応答が想定と違う（状態 200）",
    "rollback": (
        "巻き戻し: 最新のビルドの ID（1700000000）がピンの ID（1795207104）より"
        "小さい（配布元の誤りか差し替えの疑い）"
    ),
    "version_down": "最新のビルドの版（9.0）がピンの版（9.1）より下がる",
    "same_id_other_version": "ID（1795207104）が同じで版が違う（ピン 9.1 / 最新 9.2）",
    "pin_other_supplier": _BAD_PIN,
    "pin_ids_differ": "ピンの ffmpeg と ffprobe の ID と版がそろっていない",
    "pin_other_host": _BAD_PIN,
    "pin_tool_swapped": _BAD_PIN,
    "pin_relative": _BAD_PIN,
    "sha_file_404": "ffprobe: .sha256 を取得できない（HTTP 404）",
    "sha_file_short": _BAD_SHA_FILE,
    "sha_file_wrong_name": _BAD_SHA_FILE,
    "sha_file_two_lines": _BAD_SHA_FILE,
    "http_503_exhausted": "ffmpeg: 最新のビルドを問い合わせられない（HTTP 503）",
    "unexpected_exception": "想定外の例外（ValueError）",
    "draft_mirror": "ミラーの作成・照合に失敗",
    "connection_failed": "接続できない（URLError）",
    "timeout": "接続できない（TimeoutError）",
    "zip_http_404": "ffmpeg: zip を取得できない（HTTP 404）",
    "zip_connection_failed": "ffprobe: zip を取得できない（URLError）",
    "zip_local_error": "想定外の例外（OSError）",
}


def _expected_alert(case: str) -> str:
    hint = refresh_pins._RERUN_HINT
    if case == "draft_mirror":
        hint += f"。{refresh_pins._MIRROR_HINT}"
    return f"{refresh_pins._ALERT_ARM64}: {_FAIL_REASONS[case]}。{hint}"


def test_fail_reasons_cover_every_case():
    """期待の表と失敗ケースの一覧が一致する（表の漏れで比べずに通るのを防ぐ）。"""
    assert set(_FAIL_REASONS) == set(_FAIL_CASES)
    assert len(_FAIL_CASES) == 29


@pytest.mark.parametrize("case", sorted(_FAIL_CASES))
def test_arm64_failure_skips_arm64_with_one_single_line_alert(
    monkeypatch, tmp_path, case
):
    """A4・A6〜A11・A13〜A16: 失敗は arm64 だけ見送り、1 行の警告 1 件にする。

    ミラーには何も書かない。警告に Location の生の文字列や例外の文言を入れない。
    """
    w = _MrWorld(monkeypatch)
    pin = _arm_pin_91()
    replaced = _FAIL_CASES[case](w, pin)
    pin = replaced if replaced is not None else pin
    before = json.loads(json.dumps(pin))
    new, status, alerts = w.run(pin, tmp_path)
    assert new == before
    assert status == "ffmpeg-mac arm64: 見送り（警告を参照）"
    assert alerts == [_expected_alert(case)]
    alert = alerts[0]
    assert "\n" not in alert and "\r" not in alert
    assert "evil.example" not in alert and "secret detail" not in alert
    assert w.mirror.writes() == []


def test_arm64_alert_constant():
    assert refresh_pins._ALERT_ARM64 == "arm64 のピンを更新できなかった"


def test_arm64_rollback_alert_says_so(monkeypatch, tmp_path):
    """A8: 最新の ID がピンより小さいときは、巻き戻しと分かる警告にする。"""
    w = _MrWorld(monkeypatch)
    _case_rollback(w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert "巻き戻し" in alerts[0]
    assert w.fetch_calls == []


def test_arm64_version_down_fetches_nothing(monkeypatch, tmp_path):
    """A9: ID が大きくても版が下がるなら、何も取得しない。"""
    w = _MrWorld(monkeypatch)
    _case_version_down(w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts and w.fetch_calls == [] and w.text_calls == []


def test_arm64_alert_hides_location_but_keeps_state(monkeypatch, tmp_path):
    """A7: 警告には状態と、形に合ったかどうかだけを入れる。"""
    w = _MrWorld(monkeypatch)
    _bad_location(307, "https://evil.example/download/macos/arm64/1_9.1/ffmpeg.zip")(
        w, None
    )
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert "307" in alerts[0]
    assert "evil" not in alerts[0] and "download/macos" not in alerts[0]


def test_arm64_retries_transient_latest_then_succeeds(monkeypatch, tmp_path):
    """A12: 一時的な失敗は _PAGE_RETRY_WAITS の順で待って取り直す。"""
    w = _MrWorld(monkeypatch, latest=(_ARM_ID, "9.1"))
    url = _latest_url("ffmpeg")
    w.answers[url] = [
        _http_error(url, 503),
        _http_error(url, 503),
        (307, _rel_location(_ARM_ID, "9.1", "ffmpeg")),
    ]
    _new, status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == [] and "変更なし" in status
    assert w.sleeps == list(refresh_pins._PAGE_RETRY_WAITS)
    assert w.loc_calls.count(url) == 3


def test_arm64_retries_transient_sha_file_then_takes(monkeypatch, tmp_path):
    """.sha256 の取得も、一時的な失敗なら待って取り直す。"""
    w = _MrWorld(monkeypatch)
    base = _mr_url(1799999999, "9.1", "ffmpeg")
    good = w.texts[base + ".sha256"][0]
    w.texts[base + ".sha256"] = [_http_error(base, 503), good]
    new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == [] and new["ffmpeg"]["upstream_url"] == base
    assert w.sleeps == [refresh_pins._PAGE_RETRY_WAITS[0]]


def test_arm64_gives_up_after_transient_failures(monkeypatch, tmp_path):
    """A13: 待ち尽くしたら HTTP の状態を警告に入れる。"""
    w = _MrWorld(monkeypatch)
    _case_503_exhausted(w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == [_expected_alert("http_503_exhausted")]
    assert w.sleeps == list(refresh_pins._PAGE_RETRY_WAITS)
    assert w.loc_calls.count(_latest_url("ffmpeg")) == len(w.sleeps) + 1


def test_arm64_permanent_failure_is_not_retried(monkeypatch, tmp_path):
    """A13: 404 などは待っても直らないので取り直さない。"""
    w = _MrWorld(monkeypatch)
    url = _latest_url("ffmpeg")
    w.answers[url] = [_http_error(url, 404)]
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == [
        f"{refresh_pins._ALERT_ARM64}: ffmpeg: 最新のビルドを問い合わせられない"
        f"（HTTP 404）。{refresh_pins._RERUN_HINT}"
    ]
    assert w.sleeps == []


@pytest.mark.parametrize("case", ["connection_failed", "timeout"])
def test_arm64_connection_failure_is_retried_then_alerted(monkeypatch, tmp_path, case):
    """接続失敗・タイムアウトは待って取り直し、取り尽くしたら警告にする。"""
    w = _MrWorld(monkeypatch)
    _FAIL_CASES[case](w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts == [_expected_alert(case)]
    assert w.sleeps == list(refresh_pins._PAGE_RETRY_WAITS)
    assert w.loc_calls.count(_latest_url("ffmpeg")) == len(w.sleeps) + 1


def test_arm64_mirror_failure_adds_mirror_hint(monkeypatch, tmp_path):
    """A14: ミラーの失敗は、手元で置き直す案内（_MIRROR_HINT）を付ける。"""
    w = _MrWorld(monkeypatch)
    _case_draft_mirror(w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert alerts[0].endswith(refresh_pins._MIRROR_HINT)
    assert alerts[0].count(refresh_pins._MIRROR_HINT) == 1


def test_arm64_non_mirror_failure_has_no_mirror_hint(monkeypatch, tmp_path):
    w = _MrWorld(monkeypatch)
    _case_sha_mismatch(w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert refresh_pins._MIRROR_HINT not in alerts[0]
    assert alerts[0].endswith(refresh_pins._RERUN_HINT)


def test_arm64_unexpected_exception_is_alert_with_type_name(monkeypatch, tmp_path):
    """A15: 想定外の例外も外へ出さず、型名だけの警告にする。"""
    w = _MrWorld(monkeypatch)
    _case_unexpected(w, None)
    _new, _status, alerts = w.run(_arm_pin_91(), tmp_path)
    assert "想定外の例外（ValueError）" in alerts[0]


# 実物の応答（tests/data/martin_riedl_arm64_9.1/）との突き合わせ（A17）


class _ClaimedShaMirror(FakeMirror):
    """upload が実際の中身ではなく、申告された sha256 を digest にする偽物。

    実物の zip の sha256 になる中身は作れないので、digest だけ申告させる。
    """

    def __init__(self, claimed: dict[str, str]):
        super().__init__()
        self.claimed = claimed

    def upload(self, tag, files):
        self.calls.append(("upload", tag, [os.path.basename(f) for f in files]))
        for path in files:
            name = os.path.basename(path)
            self.releases[tag]["assets"].append(
                {
                    "name": name,
                    "state": "uploaded",
                    "digest": f"sha256:{self.claimed[name]}",
                }
            )


def _read_redirect_fixture(tool: str) -> tuple[int, str]:
    with open(os.path.join(_MR_DATA, f"redirect_{tool}.txt"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    status = int(lines[0].split()[1])  # `HTTP/1.1 307 Temporary Redirect`
    location = next(
        ln.split(":", 1)[1].strip()
        for ln in lines
        if ln.lower().startswith("location:")
    )
    return status, location


def _read_sha_fixture(tool: str) -> str:
    with open(os.path.join(_MR_DATA, f"{tool}.zip.sha256"), encoding="utf-8") as f:
        return f.read()


def test_arm64_takes_real_martin_riedl_responses(monkeypatch, tmp_path):
    """A17: 実物のリダイレクトと .sha256 の保存物で、古いピンから 9.1 を取り込む。"""
    claimed = {f"{tool}.zip": _read_sha_fixture(tool).split()[0] for tool in _TOOLS}
    w = _MrWorld(monkeypatch, latest=None, mirror=_ClaimedShaMirror(claimed))
    w.check_fetch = False  # 実物の zip は無い。照合に渡った期待値だけを見る
    for tool in _TOOLS:
        w.answers[_latest_url(tool)] = [_read_redirect_fixture(tool)]
        w.texts[_mr_url(_ARM_ID, "9.1", tool) + ".sha256"] = [_read_sha_fixture(tool)]
    pin = _arm_pin_91(1700000000, "9.1")
    for tool in _TOOLS:
        pin[tool]["sha256"] = "a" * 64
    new, _status, alerts = w.run(pin, tmp_path)
    assert alerts == []
    for tool, prefix in (("ffmpeg", "1f66e9a6"), ("ffprobe", "6ef2df5f")):
        assert new[tool]["upstream_url"] == _mr_url(_ARM_ID, "9.1", tool)
        assert new[tool]["sha256"] == claimed[f"{tool}.zip"]
        assert new[tool]["sha256"].startswith(prefix)
        assert (_mr_url(_ARM_ID, "9.1", tool), new[tool]["sha256"]) in w.fetch_calls
        assert refresh_pins._is_mirror_url(new[tool]["url"])


def test_real_pins_json_arm64_matches_martin_riedl_fixtures(monkeypatch, tmp_path):
    """実物の `bin/pins.json` の arm64 が、配布元の実物の応答の保存物と一致する。

    リダイレクトの Location が指すビルドとピンの `upstream_url`、`.sha256` の値と
    ピンの `sha256` を突き合わせ、実物のピンでは追従が「変更なし」になって
    何も取得しないことを確かめる（2026-12-16 に保存した応答。#430）。
    """
    arm = refresh_pins.db._load_pins()["ffmpeg-mac"]["arm64"]
    assert arm["verify"] == "zip"
    assert arm["team_id"] == "KU3N25YGLU"
    for tool in _TOOLS:
        status, location = _read_redirect_fixture(tool)
        assert status == 307
        assert arm[tool]["upstream_url"] == refresh_pins._MR_HOST + location
        hexdigest, name = _read_sha_fixture(tool).split()
        assert name == f"{tool}.zip"
        assert arm[tool]["sha256"] == hexdigest
        assert refresh_pins._is_mirror_url(arm[tool]["url"])
    w = _MrWorld(monkeypatch, latest=None)
    for tool in _TOOLS:
        w.answers[_latest_url(tool)] = [_read_redirect_fixture(tool)]
    new, status_line, alerts = w.run(arm, tmp_path)
    assert alerts == []
    assert new == arm
    assert w.fetch_calls == []
    assert "変更なし" in status_line


# `_http_location` 自体（ローカルの http.server で urllib の経路ごと通す。A18）


class _RedirectHandler(http.server.BaseHTTPRequestHandler):
    hits: ClassVar[list[str]] = []
    agents: ClassVar[list[str]] = []

    def do_GET(self):
        cls = type(self)
        cls.hits.append(self.path)
        cls.agents.append(self.headers.get("User-Agent", ""))
        if self.path == "/redirect/x":
            self.send_response(307)
            self.send_header("Location", "/download/final")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path == "/missing":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b"final body"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def _redirect_server(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("no_proxy", "*")
    _RedirectHandler.hits = []
    _RedirectHandler.agents = []
    server = http.server.HTTPServer(("127.0.0.1", 0), _RedirectHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_fetch_verified_checks_sha256_of_the_download(monkeypatch, tmp_path):
    """`_fetch_verified` は取得物の sha256 を期待値と照合する（合わなければ例外）。

    他のテストは `_fetch_verified` を偽物にするので、照合そのものはここで見る。
    取得（`db._download_retrying`）だけを偽物にし、渡された `check` を実際に通す。
    """
    calls = []

    def fake_retrying(url, dest, label, *, check=None, **_kw):
        calls.append(url)
        with open(dest, "wb") as f:
            f.write(b"zip-bytes")
        if check is not None:
            check()

    monkeypatch.setattr(refresh_pins.db, "_download_retrying", fake_retrying)
    dest = str(tmp_path / "ffmpeg.zip")
    url = "https://ffmpeg.martin-riedl.de/download/macos/arm64/1_9.1/ffmpeg.zip"
    refresh_pins._fetch_verified(url, dest, _sha(b"zip-bytes"), "label")
    with pytest.raises(RuntimeError):
        refresh_pins._fetch_verified(url, dest, "0" * 64, "label")
    assert calls == [url, url]


def test_http_location_returns_307_without_following(_redirect_server):
    """A18: 307 を追わずに状態と Location を返す。"""
    got = refresh_pins._http_location(_redirect_server + "/redirect/x")
    assert got == (307, "/download/final")
    assert _RedirectHandler.hits == ["/redirect/x"]  # 行き先は取りに行かない
    assert _RedirectHandler.agents == [refresh_pins._UA["User-Agent"]]


def test_http_location_does_not_change_global_opener(_redirect_server):
    """A18: install_opener を使わない（ほかの取得はリダイレクトを追い続ける）。"""
    import urllib.request

    before = getattr(urllib.request, "_opener", None)
    refresh_pins._http_location(_redirect_server + "/redirect/x")
    assert getattr(urllib.request, "_opener", None) is before
    with urllib.request.urlopen(_redirect_server + "/redirect/x", timeout=10) as resp:
        assert resp.read() == b"final body"  # 既定の opener は追う


def test_http_location_returns_2xx_and_raises_others(_redirect_server):
    import urllib.error

    assert refresh_pins._http_location(_redirect_server + "/ok") == (200, None)
    with pytest.raises(urllib.error.HTTPError) as info:
        refresh_pins._http_location(_redirect_server + "/missing")
    assert info.value.code == 404


# --- run() の統合（R1〜R7） ----------------------------------------------------


def _pins_for_run() -> dict:
    return {
        "deno": {"v": 1},
        "ffmpeg-win": {"v": 1},
        "ffmpeg-mac": {"x86_64": {"version": "9.1"}, "arm64": _arm_pin_91()},
        "ffmpeg-linux": {"v": 1},
    }


def _stub_run(
    monkeypatch, order=None, *, refresh=None, mirror_alerts=None, stub_arm=True
):
    order = order if order is not None else []

    def fake_arm(arm_pin, mirror, workdir, **kw):
        order.append(("arm64", {}))
        return arm_pin, "arm64 の状況", []

    def fake_refresh(p, mirror, workdir, **kw):
        order.append(("refresh", kw))
        if refresh is not None:
            return refresh(p)
        return p, [], []

    def fake_unmirrored(p, mirror, workdir, **kw):
        order.append(("unmirrored", kw))
        return p, []

    def fake_check_mirrors(p, mirror):
        order.append(("check_mirrors", {}))
        return list(mirror_alerts or [])

    if stub_arm:
        monkeypatch.setattr(refresh_pins, "refresh_ffmpeg_mac_arm64", fake_arm)
    monkeypatch.setattr(refresh_pins, "refresh_pins", fake_refresh)
    monkeypatch.setattr(refresh_pins, "mirror_unmirrored", fake_unmirrored)
    monkeypatch.setattr(refresh_pins, "check_mirrors", fake_check_mirrors)
    return order


def test_run_follows_arm64_then_checks_mirrors_then_writes_alerts_then_refreshes(
    monkeypatch, tmp_path
):
    """R2: arm64 の追従 → check_mirrors → 警告の書き出し → refresh_pins() の順。

    再ピンが例外になっても、arm64 とミラーの警告は先に書き出されている。
    """
    order: list = []
    arm_alert = f"{refresh_pins._ALERT_ARM64}: HTTP 404"
    mirror_alert = f"{refresh_pins._ALERT_MIRROR}: x"
    path = tmp_path / "alerts.txt"
    seen: dict = {}

    def fake_arm(arm_pin, mirror, workdir, **kw):
        order.append(("arm64", {}))
        return arm_pin, "見送り", [arm_alert]

    def boom(p):
        seen["file_at_refresh"] = path.read_text(encoding="utf-8")
        raise RuntimeError("BtbN down")

    _stub_run(monkeypatch, order, refresh=boom, mirror_alerts=[mirror_alert])
    monkeypatch.setattr(refresh_pins, "refresh_ffmpeg_mac_arm64", fake_arm)
    with pytest.raises(RuntimeError):
        refresh_pins.run(
            _pins_for_run(), FakeMirror(), alerts_out=str(path), workdir=str(tmp_path)
        )
    assert [o[0] for o in order] == ["arm64", "check_mirrors", "refresh"]
    expected = f"{arm_alert}\n{mirror_alert}\n"
    assert seen["file_at_refresh"] == expected
    assert path.read_text(encoding="utf-8") == expected


def test_run_passes_refresh_result_through_and_keeps_arm64(monkeypatch, tmp_path):
    """arm64 が変わらないとき、変更の一覧には足さず、状況の先頭に足す。"""
    pins = _pins_for_run()
    before = json.loads(json.dumps(pins))
    order = _stub_run(monkeypatch, refresh=lambda p: ({"new": True}, ["c"], ["s"]))
    new_pins, changes, statuses, alerts = refresh_pins.run(
        pins, FakeMirror(), workdir=str(tmp_path)
    )
    assert new_pins == {"new": True} and changes == ["c"]
    assert statuses == ["arm64 の状況", "s"]
    assert alerts == []
    assert pins == before
    assert [o[0] for o in order] == ["arm64", "check_mirrors", "refresh", "unmirrored"]
    assert order[3][1].get("repair") is False


def test_run_merges_unmirrored_changes(monkeypatch, tmp_path):
    _stub_run(monkeypatch, refresh=lambda p: (p, ["deno"], ["s"]))
    monkeypatch.setattr(
        refresh_pins,
        "mirror_unmirrored",
        lambda p, m, w, **kw: ({**p, "mirrored": True}, ["mac"]),
    )
    new_pins, changes, statuses, _a = refresh_pins.run(
        _pins_for_run(), FakeMirror(), workdir=str(tmp_path)
    )
    assert new_pins["mirrored"] is True
    assert changes == ["deno", "mac"]
    assert statuses == ["arm64 の状況", "s", "mac"]


def test_run_mirror_only_repairs_and_skips_arm64(monkeypatch, tmp_path):
    """R5: --mirror-only では arm64 を追わない（配布元にも触れない）。"""
    order = _stub_run(monkeypatch, stub_arm=False)
    w = _MrWorld(monkeypatch)
    refresh_pins.run(
        _pins_for_run(),
        FakeMirror(),
        workdir=str(tmp_path),
        mirror_only=True,
        force_btbn=True,
    )
    assert w.urls() == []
    assert "arm64" not in [o[0] for o in order]
    kinds = {o[0]: o[1] for o in order}
    assert kinds["refresh"] == {"force_btbn": True, "mirror_only": True}
    assert kinds["unmirrored"].get("repair") is True


def test_run_mirror_only_statuses_have_no_arm64_status(monkeypatch, tmp_path):
    _stub_run(monkeypatch, refresh=lambda p: (p, [], ["s"]), stub_arm=False)
    _w = _MrWorld(monkeypatch)
    _p, _c, statuses, _a = refresh_pins.run(
        _pins_for_run(), FakeMirror(), workdir=str(tmp_path), mirror_only=True
    )
    assert statuses == ["s"]


def _expected_taken(w, id_: int, version: str) -> tuple[dict, str]:
    """取り込んだときの arm64 のエントリ全体と、状況（変更の一覧）の 1 行。

    もとは `_arm_pin_91()`（1795207104_9.1）。両ツールの url・upstream_url・sha256 が
    新しくなり、version は最新の版、verify・team_id・source・comment は引き継ぐ。
    """
    old = _arm_pin_91()
    shas = {f"{tool}.zip": w.sha_of(tool, id_, version) for tool in _TOOLS}
    tag = refresh_pins._mirror_tag("mac-arm64", version, shas)
    entry = {**old, "version": version}
    for tool in _TOOLS:
        entry[tool] = {
            "url": refresh_pins._mirror_url(tag, f"{tool}.zip"),
            "sha256": shas[f"{tool}.zip"],
            "upstream_url": _mr_url(id_, version, tool),
        }
    status = (
        f"ffmpeg-mac arm64: 9.1（{_ARM_ID}_9.1）→ {version}（{id_}_{version}）"
        f"（martin-riedl.de の .sha256 と照合・{tag}）"
    )
    return entry, status


def _run_with_world(monkeypatch, tmp_path, pins, w, alerts_out=None, refresh=None):
    order = _stub_run(monkeypatch, refresh=refresh, stub_arm=False)
    result = refresh_pins.run(
        pins, w.mirror, alerts_out=alerts_out, workdir=str(tmp_path)
    )
    return result, order


def test_run_takes_arm64_into_a_copy_and_reports_it_first(monkeypatch, tmp_path):
    """R1・R6: 取り込んだ arm64 だけ差し替えた写しを渡し、もとの pins は変えない。"""
    w = _MrWorld(monkeypatch)
    pins = _pins_for_run()
    before = json.loads(json.dumps(pins))
    got: dict = {}

    def refresh(p):
        got["refresh"] = p
        return p, ["deno: 1 → 2"], ["deno の状況"]

    (new_pins, changes, statuses, alerts), _order = _run_with_world(
        monkeypatch, tmp_path, pins, w, refresh=refresh
    )
    assert pins == before  # もとの pins は書き換えない
    arm = new_pins["ffmpeg-mac"]["arm64"]
    entry, status = _expected_taken(w, 1799999999, "9.1")
    assert arm == entry  # 両ツールの url・upstream_url・sha256。版は 9.1 のまま
    assert got["refresh"]["ffmpeg-mac"]["arm64"] == arm
    assert alerts == []
    assert changes == [status, "deno: 1 → 2"]
    assert statuses[0] == changes[0]
    assert statuses[1:] == ["deno の状況"]
    # R6: arm64 の追従は x86_64 や他のコンポーネントを書き換えない
    assert new_pins["ffmpeg-mac"]["x86_64"] == before["ffmpeg-mac"]["x86_64"]
    for key in ("deno", "ffmpeg-win", "ffmpeg-linux"):
        assert new_pins[key] == before[key]


def test_run_takes_arm64_version_up(monkeypatch, tmp_path):
    """C3 (c): 版が上がったビルドも run() を通して取り込み、version も新しくなる。"""
    w = _MrWorld(monkeypatch, latest=(1800000000, "9.2"))
    pins = _pins_for_run()
    (new_pins, changes, statuses, alerts), _order = _run_with_world(
        monkeypatch, tmp_path, pins, w
    )
    entry, status = _expected_taken(w, 1800000000, "9.2")
    assert new_pins["ffmpeg-mac"]["arm64"] == entry
    assert entry["version"] == "9.2"
    assert alerts == []
    assert changes[0] == status and statuses[0] == status


def test_run_checks_mirrors_with_original_pins(monkeypatch, tmp_path):
    """点検はもとの pins で行う（新しい arm64 のミラーを先に置いていても）。"""
    w = _MrWorld(monkeypatch)
    pins = _pins_for_run()
    seen: dict = {}
    _stub_run(monkeypatch, stub_arm=False)

    def fake_check(p, mirror):
        seen["check"] = p
        return []

    monkeypatch.setattr(refresh_pins, "check_mirrors", fake_check)
    refresh_pins.run(pins, w.mirror, workdir=str(tmp_path))
    assert seen["check"] is pins
    assert seen["check"]["ffmpeg-mac"]["arm64"]["ffmpeg"]["upstream_url"] == _mr_url(
        _ARM_ID, "9.1", "ffmpeg"
    )


def test_run_unchanged_arm64_is_status_only(monkeypatch, tmp_path):
    """変更なしなら、変更の一覧には載せず、状況の先頭にだけ載せる。"""
    w = _MrWorld(monkeypatch, latest=(_ARM_ID, "9.1"))
    (new_pins, changes, statuses, alerts), _o = _run_with_world(
        monkeypatch, tmp_path, _pins_for_run(), w
    )
    assert changes == [] and alerts == []
    assert "変更なし" in statuses[0]
    assert new_pins["ffmpeg-mac"]["arm64"] == _arm_pin_91()


def test_run_writes_empty_alerts_file_when_no_alerts(monkeypatch, tmp_path):
    """警告が無いときも、run() は空の警告ファイルを作る。

    作らないと、ワークフローの失敗ステップが「成功したのにファイルが無い」と
    判定して、警告の無い週も毎週失敗する。
    """
    w = _MrWorld(monkeypatch, latest=(_ARM_ID, "9.1"))
    path = tmp_path / "alerts.txt"
    (_p, _c, _s, alerts), _o = _run_with_world(
        monkeypatch, tmp_path, _pins_for_run(), w, alerts_out=str(path)
    )
    assert alerts == []
    assert path.exists() and path.read_bytes() == b""


def test_run_does_not_alert_on_x86_arm_version_difference_alone(monkeypatch, tmp_path):
    w = _MrWorld(monkeypatch, latest=(_ARM_ID, "9.1"))
    pins = _pins_for_run()
    pins["ffmpeg-mac"]["x86_64"]["version"] = "9.2"
    (_p, _c, _s, alerts), _o = _run_with_world(monkeypatch, tmp_path, pins, w)
    assert alerts == []


def test_run_arm64_failure_writes_alert_and_still_refreshes(monkeypatch, tmp_path):
    """R3: arm64 の失敗は警告にして、他のピンの更新は続ける。"""
    w = _MrWorld(monkeypatch)
    url = _latest_url("ffmpeg")
    w.answers[url] = [_http_error(url, 404)]
    path = tmp_path / "alerts.txt"
    pins = _pins_for_run()
    before_arm = json.loads(json.dumps(pins["ffmpeg-mac"]["arm64"]))
    (new_pins, changes, statuses, alerts), order = _run_with_world(
        monkeypatch,
        tmp_path,
        pins,
        w,
        alerts_out=str(path),
        refresh=lambda p: ({**p, "deno": {"v": 2}}, ["deno: 1 → 2"], ["deno の状況"]),
    )
    expected = (
        f"{refresh_pins._ALERT_ARM64}: ffmpeg: 最新のビルドを問い合わせられない"
        f"（HTTP 404）。{refresh_pins._RERUN_HINT}"
    )
    assert path.read_text(encoding="utf-8") == expected + "\n"
    assert alerts == [expected]
    assert "refresh" in [o[0] for o in order]
    assert changes == ["deno: 1 → 2"]
    assert new_pins["deno"] == {"v": 2}
    assert new_pins["ffmpeg-mac"]["arm64"] == before_arm
    assert statuses[0] == "ffmpeg-mac arm64: 見送り（警告を参照）"


def _failing_world(monkeypatch, case):
    # run() は sleep を渡さないので、取り直しの待ちを 0 にする（実際に待たない）
    monkeypatch.setattr(refresh_pins, "_PAGE_RETRY_WAITS", (0.0, 0.0))
    w = _MrWorld(monkeypatch)
    pins = _pins_for_run()
    replaced = _FAIL_CASES[case](w, pins["ffmpeg-mac"]["arm64"])
    if replaced is not None:
        pins["ffmpeg-mac"]["arm64"] = replaced
    return w, pins


@pytest.mark.parametrize("case", sorted(_FAIL_CASES))
def test_run_each_arm64_failure_writes_its_alert_and_still_refreshes(
    monkeypatch, tmp_path, case
):
    """C4 (1)(2): 原因ごとに、警告ファイルにその 1 行が書かれ、他の更新は続く。"""
    w, pins = _failing_world(monkeypatch, case)
    before_arm = json.loads(json.dumps(pins["ffmpeg-mac"]["arm64"]))
    path = tmp_path / "alerts.txt"
    (new_pins, changes, statuses, alerts), order = _run_with_world(
        monkeypatch,
        tmp_path,
        pins,
        w,
        alerts_out=str(path),
        refresh=lambda p: ({**p, "deno": {"v": 2}}, ["deno: 1 → 2"], ["deno の状況"]),
    )
    assert path.read_text(encoding="utf-8") == _expected_alert(case) + "\n"
    assert alerts == [_expected_alert(case)]
    assert "refresh" in [o[0] for o in order]
    assert changes == ["deno: 1 → 2"]
    assert new_pins["deno"] == {"v": 2}
    assert new_pins["ffmpeg-mac"]["arm64"] == before_arm
    assert statuses == ["ffmpeg-mac arm64: 見送り（警告を参照）", "deno の状況"]


@pytest.mark.parametrize("case", sorted(_FAIL_CASES))
def test_run_each_arm64_failure_alert_survives_refresh_failure(
    monkeypatch, tmp_path, case
):
    """C4 (3): 他の配布元の例外で refresh_pins() が止まっても、警告ファイルは残る。"""
    w, pins = _failing_world(monkeypatch, case)
    path = tmp_path / "alerts.txt"

    def boom(p):
        raise RuntimeError("evermeet down")

    with pytest.raises(RuntimeError, match="evermeet down"):
        _run_with_world(
            monkeypatch, tmp_path, pins, w, alerts_out=str(path), refresh=boom
        )
    assert path.read_text(encoding="utf-8") == _expected_alert(case) + "\n"


def test_run_arm64_success_then_refresh_failure_keeps_empty_alerts_file(
    monkeypatch, tmp_path
):
    """R4: 他の配布元で例外になっても、警告ファイルはその前に書かれている。"""
    w = _MrWorld(monkeypatch)
    path = tmp_path / "alerts.txt"

    def boom(p):
        raise RuntimeError("evermeet down")

    with pytest.raises(RuntimeError, match="evermeet down"):
        _run_with_world(
            monkeypatch,
            tmp_path,
            _pins_for_run(),
            w,
            alerts_out=str(path),
            refresh=boom,
        )
    assert path.exists() and path.read_bytes() == b""


def test_run_arm64_alert_survives_refresh_failure(monkeypatch, tmp_path):
    """R4b: arm64 が失敗して refresh_pins() も例外のとき、arm64 の警告が残る。"""
    w = _MrWorld(monkeypatch)
    _bad_location(307, "https://evil.example/x")(w, None)
    path = tmp_path / "alerts.txt"

    def boom(p):
        raise RuntimeError("evermeet down")

    with pytest.raises(RuntimeError, match="evermeet down"):
        _run_with_world(
            monkeypatch,
            tmp_path,
            _pins_for_run(),
            w,
            alerts_out=str(path),
            refresh=boom,
        )
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert lines[0].startswith(f"{refresh_pins._ALERT_ARM64}: ")
    assert "evil.example" not in lines[0]


def test_run_talks_only_to_martin_riedl(monkeypatch, tmp_path):
    """R7: arm64 の追従が配布元として通信する先は martin-riedl.de だけ。"""
    w = _MrWorld(monkeypatch)
    _run_with_world(monkeypatch, tmp_path, _pins_for_run(), w)
    assert w.loc_calls and w.text_calls and w.fetch_calls
    assert all(u.startswith("https://ffmpeg.martin-riedl.de/") for u in w.urls())


def test_main_writes_pins_json_when_arm64_is_taken(monkeypatch, tmp_path):
    """R1: main() を通して、取り込んだ arm64 が pins.json に書かれる。

    run() が pins をその場で書き換えると、`new_pins != pins` が偽になって
    書かれなくなる。run() は偽物にせず、通信とミラーだけを偽物にする。
    """
    w = _MrWorld(monkeypatch)
    pins = _pins_for_run()
    pins_path = tmp_path / "pins.json"
    pins_path.write_text(json.dumps(pins), encoding="utf-8")
    seen: dict = {}
    _stub_run(monkeypatch, stub_arm=False)

    def fake_check(p, mirror):
        seen["check_arm"] = p["ffmpeg-mac"]["arm64"]
        return []

    monkeypatch.setattr(refresh_pins, "check_mirrors", fake_check)
    monkeypatch.setattr(refresh_pins.db, "_load_pins", lambda: pins)  # 同じ物を返す
    monkeypatch.setattr(refresh_pins.db, "PINS_PATH", str(pins_path))
    monkeypatch.setattr(refresh_pins, "Mirror", lambda: w.mirror)
    monkeypatch.delenv("GITHUB_REF", raising=False)
    summary = tmp_path / "body.md"
    alerts_out = tmp_path / "alerts.txt"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "refresh_pins.py",
            "--summary-out",
            str(summary),
            "--alerts-out",
            str(alerts_out),
        ],
    )
    assert refresh_pins.main() == 0
    written = json.loads(pins_path.read_text(encoding="utf-8"))
    entry, status = _expected_taken(w, 1799999999, "9.1")
    assert written["ffmpeg-mac"]["arm64"] == entry
    assert seen["check_arm"] == _arm_pin_91()  # 点検はもとの pins
    assert written["ffmpeg-mac"]["x86_64"] == _pins_for_run()["ffmpeg-mac"]["x86_64"]
    # PR 本文: 変更の一覧の行と、全コンポーネントの状況の行の両方に載る
    body_lines = summary.read_text(encoding="utf-8").splitlines()
    assert body_lines.count(f"- {status}") == 2
    assert alerts_out.read_bytes() == b""


def _main(monkeypatch, tmp_path, argv, *, github_ref=None, alerts=()):
    pins = _pins_for_run()
    pins_path = tmp_path / "pins.json"
    pins_path.write_text(json.dumps(pins), encoding="utf-8")
    rec: dict = {"prune_saw_written": None}

    def fake_run(p, mirror, alerts_out=None, **kw):
        rec["alerts_out"] = alerts_out
        rec["kw"] = kw
        rec["mirror"] = mirror
        new = json.loads(json.dumps(p))
        new["deno"] = {"v": 2}
        return new, ["deno: 1 → 2"], ["deno"], list(alerts)

    def fake_prune(mirror, new_pins, keep=3):
        written = json.loads(pins_path.read_text(encoding="utf-8"))
        rec["prune_saw_written"] = written == new_pins
        return ["warn"]

    monkeypatch.setattr(
        refresh_pins.db, "_load_pins", lambda: json.loads(json.dumps(pins))
    )
    monkeypatch.setattr(refresh_pins.db, "PINS_PATH", str(pins_path))
    monkeypatch.setattr(refresh_pins, "run", fake_run)
    monkeypatch.setattr(refresh_pins, "prune_old_mirrors", fake_prune)
    monkeypatch.setattr(refresh_pins, "Mirror", FakeMirror)
    if github_ref is None:
        monkeypatch.delenv("GITHUB_REF", raising=False)
    else:
        monkeypatch.setenv("GITHUB_REF", github_ref)
    monkeypatch.setattr(sys, "argv", ["refresh_pins.py", *argv])
    code = refresh_pins.main()
    return code, rec, pins_path


def test_main_exits_zero_with_alerts_and_wires_outputs(monkeypatch, tmp_path):
    """警告があっても main() は 0 で終わる（PR 作成を止めない）。

    止めるのはワークフローの最後のステップ。警告は PR 本文用サマリの先頭に載り、
    `--alerts-out` の指定は run() へ渡る。
    """
    summary_path = tmp_path / "body.md"
    alerts_path = tmp_path / "alerts.txt"
    alert = f"{refresh_pins._ALERT_ARM64}: HTTP 404。{refresh_pins._RERUN_HINT}"
    code, rec, _ = _main(
        monkeypatch,
        tmp_path,
        ["--summary-out", str(summary_path), "--alerts-out", str(alerts_path)],
        alerts=[alert],
    )
    assert code == 0
    assert rec["alerts_out"] == str(alerts_path)
    assert isinstance(rec["mirror"], FakeMirror)
    assert rec["kw"]["mirror_only"] is False and rec["kw"]["force_btbn"] is False
    body = summary_path.read_text(encoding="utf-8")
    assert "[!CAUTION]" in body and alert in body


def test_main_prunes_only_on_main_after_writing_pins(monkeypatch, tmp_path):
    _code, rec, pins_path = _main(
        monkeypatch, tmp_path, [], github_ref="refs/heads/main"
    )
    assert rec["prune_saw_written"] is True
    assert json.loads(pins_path.read_text(encoding="utf-8"))["deno"] == {"v": 2}


@pytest.mark.parametrize(
    ("argv", "ref"),
    [
        ([], "refs/heads/feature/x"),
        ([], None),
        (["--mirror-only"], "refs/heads/main"),
    ],
)
def test_main_does_not_prune_elsewhere(monkeypatch, tmp_path, argv, ref):
    _code, rec, _ = _main(monkeypatch, tmp_path, argv, github_ref=ref)
    assert rec["prune_saw_written"] is None


def test_main_mirror_only_and_force_btbn_flags(monkeypatch, tmp_path):
    _code, rec, pins_path = _main(
        monkeypatch, tmp_path, ["--mirror-only", "--force-btbn"]
    )
    assert rec["kw"]["mirror_only"] is True and rec["kw"]["force_btbn"] is True
    assert json.loads(pins_path.read_text(encoding="utf-8"))["deno"] == {"v": 2}


def test_build_summary_mirror_alert_has_guidance():
    alerts = [f"{refresh_pins._ALERT_MIRROR}: ffmpeg-9.1.zip のアセットが無い"]
    out = refresh_pins._build_summary([], ["s"], alerts)
    assert "[!CAUTION]" in out and alerts[0] in out
    assert "--mirror-only" in out


def test_module_docstring_drops_weekly_forced_repin():
    """「バージョン不変でも毎回再ピン」の決まりは #419 でなくなった（C12）。"""
    doc = refresh_pins.__doc__ or ""
    assert "毎回行う" not in doc and "入れてはならない" not in doc
