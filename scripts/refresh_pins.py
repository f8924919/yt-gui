"""bin/pins.json を上流の最新版へ更新する（週次 Workflow / 手動から実行）。

各コンポーネントの上流最新を解決し、**上流チェックサム／署名で真正性を確認**してから
version / url / sha256 を更新する（docs/research/binary-supply-chain.md §5）。
更新があれば pins.json を書き換え、PR 本文用のサマリ（旧→新・検証根拠）を出力する。

- 検証に失敗した場合は例外で停止する（pins.json は書き換えない）。
- danmaku2ass は git の SHA 固定（内容アドレス性）のため対象外。
- ffmpeg / ffprobe は、配布元から取得して確かめたら、このリポジトリの Release
  （prerelease）にミラーし、`url` をミラーのアセット、`upstream_url` を配布元の URL に
  する（#419）。ビルドはミラーだけから取得する。仕様は docs/build.md「同梱バイナリの
  ミラー」。
- 再ピンは配布元で版が変わったときだけ行う。BtbN（ffmpeg の win / linux）はタグの版
  （`n9.1-7-gb19b76de55` の `n9.1`）で判断する。リリース一覧の解決と判断は
  `refresh_pins()` が 1 回だけ行い、win / linux を同じタグ・同じ版に揃える（#272）。
  ミラーした版は消えないので、BtbN が古い `autobuild-*` タグを消してもビルドは
  壊れない（版が同じでも週次で再ピンしていた決まりは #419 でやめた）。
- macOS arm64 は ffmpeg.martin-riedl.de の最新のリリースビルドを、ビルド単位
  （`<ID>_<版>`）で追う（#430）。配布元が zip ごとに公開する `.sha256` と照合して
  ミラーする。取得・照合できないときは arm64 だけ見送って警告にし、他のピンの更新は
  止めない。仕様は docs/build.md「macOS arm64 の自動追従と署名の確認」。
- `--mirror-only` は、ミラーされていない・壊れたピンのミラーだけを行う（手元の
  マシンからの初回の移行・復旧・人手の更新用。`gh` の認証を使う）。

`scripts/` はパッケージではないため download_binaries を同ディレクトリから import する。
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from typing import Any

import download_binaries as db

_GH_HEADERS = {"Accept": "application/vnd.github+json"}
_UA = {"User-Agent": "yt-gui-pin-refresh"}


# --- 純粋ヘルパー（単体テスト対象） ---------------------------------------


def _parse_sha256sum(text: str) -> str:
    """sha256sum 系ファイルの本文から 64 桁 hex を取り出す。

    deno は `<hash>  <path>` 形式と、Windows 版の `Hash : <HASH>` 形式の両方を返す。
    最初の 64 桁 hex を採用することでどちらにも対応する。
    """
    m = re.search(r"[0-9a-fA-F]{64}", text)
    if not m:
        raise RuntimeError("sha256sum を解析できませんでした")
    return m.group(0).lower()


def _select_latest_autobuild(releases: list[dict]) -> dict:
    """BtbN の releases 一覧から最新の不変 `autobuild-*` リリースを選ぶ。

    ローリングの `latest` タグは除外し、`autobuild-YYYY-MM-DD-HH-MM` のうち
    タグ名（ゼロ埋め日時のため辞書順 = 時系列順）が最大のものを返す。これにより
    取得 URL が日付固定タグ配下＝不変アセットを指すようになる（#72）。

    タグは不変（中身がすり替わらない）だが**永続ではなく**、古いものは上流が
    削除する。常に最新を選び直すことでピンを保持期間内に保つ（モジュール
    docstring 参照）。
    """
    autobuilds = [
        r for r in releases if str(r.get("tag_name", "")).startswith("autobuild-")
    ]
    if not autobuilds:
        raise RuntimeError("BtbN に autobuild-* リリースが見つかりません")
    return max(autobuilds, key=lambda r: r["tag_name"])


def _select_btbn_versioned_asset(
    assets: list[dict], variant: str, ext: str
) -> tuple[str, str]:
    """autobuild リリースのアセット一覧から最新の安定版 `<variant>` を選ぶ。

    autobuild タグのアセットは `ffmpeg-nX.Y.Z-<N>-g<hash>-<variant>-X.Y.<ext>`
    形式（正確なバージョン+commit 入り。`latest` タグの `-latest-` 名とは異なる）。
    variant は `win64-gpl` / `linux64-gpl` / `linuxarm64-gpl`、ext は `zip` /
    `tar.xz`。末尾のリリースブランチ `X.Y` が最大のものを採用し、`(version, url)`
    を返す。version はアセット名のバージョントークン（例 `n8.1.1-9-g58d4114d36`）。
    master ローリング・shared 版・lgpl は除外する。
    """
    pattern = re.compile(
        r"^ffmpeg-(n\d+\.\d+(?:\.\d+)?(?:-\d+-g[0-9a-f]+)?)-"
        + re.escape(variant)
        + r"-(\d+)\.(\d+)\."
        + re.escape(ext)
        + r"$"
    )
    best: tuple[tuple[int, int], str, str] | None = None
    for asset in assets:
        name = asset.get("name", "")
        m = pattern.match(name)
        if not m:
            continue
        branch = (int(m.group(2)), int(m.group(3)))
        if best is None or branch > best[0]:
            best = (branch, m.group(1), asset["browser_download_url"])
    if best is None:
        raise RuntimeError(f"autobuild に安定版 {variant} アセットが見つかりません")
    return best[1], best[2]


# --- ネットワーク（実機検証） ---------------------------------------------


def _http_text(url: str, headers: dict | None = None) -> str:
    req = urllib.request.Request(url, headers={**_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as resp:
        text: str = resp.read().decode("utf-8", "replace")
    return text


def _auth_headers(url: str) -> dict:
    """GitHub API（api.github.com）にだけ `GH_TOKEN` を付ける（回数制限を避ける）。

    配布元（evermeet など）やアセットの取得には付けない。
    """
    token = os.environ.get("GH_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        return {"Authorization": f"Bearer {token}"}
    return {}


def _http_json(url: str, headers: dict | None = None) -> Any:
    # GitHub API はエンドポイントにより dict（単一リリース）/ list（リリース一覧）の
    # 双方を返すため戻り値は Any とし、呼び出し側で適切に扱う。
    return json.loads(
        _http_text(url, {**_GH_HEADERS, **_auth_headers(url), **(headers or {})})
    )


def _fetch(url: str, dest: str, label: str) -> None:
    """配布元から取得する。ビルドと同じリトライ（429 / 503 の Retry-After を含む）。"""
    db._download_retrying(url, dest, label)


def _fetch_file(url: str, workdir: str, label: str) -> tuple[str, str]:
    """`url` を `workdir/<配布元のファイル名>` に取得し、`(パス, sha256)` を返す。"""
    os.makedirs(workdir, exist_ok=True)
    path = os.path.join(workdir, url.rsplit("/", 1)[-1])
    _fetch(url, path, label)
    return path, db._sha256_of(path)


# --- ミラー（このリポジトリの Release。#419） -------------------------------
# 仕様: docs/build.md「同梱バイナリのミラー」。

_REPO = "f8924919/yt-gui"
_MIRROR_URL_PREFIX = f"https://github.com/{_REPO}/releases/download/bin-ffmpeg-"
# コンポーネントごとに残すミラーの数（公開日時の新しい順）
_MIRROR_KEEP = 3
_BTBN_VERSION_RE = r"n\d+\.\d+(?:\.\d+)?(?:-\d+-g[0-9a-f]+)?"
_MAC_VERSION_RE = r"\d+(?:\.\d+)*"
# コンポーネント名 → 版の形
_MIRROR_COMPONENTS = {
    "win": _BTBN_VERSION_RE,
    "linux": _BTBN_VERSION_RE,
    "mac-x86_64": _MAC_VERSION_RE,
    "mac-arm64": _MAC_VERSION_RE,
}
_NO_ASSET = "アセットが無い"
_ALERT_MIRROR = "ミラーのアセットに問題"
_MIRROR_HINT = "手元で --mirror-only を実行して置き直す（docs/build.md の復旧の手順）"


def _btbn_tag_version(token: str) -> str:
    """BtbN の版のトークンからタグの版を取り出す（`n9.1-7-gxxxx` → `n9.1`）。"""
    m = re.fullmatch(r"(n\d+\.\d+(?:\.\d+)?)(?:-\d+-g[0-9a-f]+)?", token)
    if not m:
        raise ValueError(f"BtbN の版の形ではない: {token!r}")
    return m.group(1)


def _content_id(shas: dict[str, str]) -> str:
    """タグに入れる中身の識別子（8 桁）。

    アセットが 1 つならその sha256 の先頭 8 桁、複数なら名前順につないだ sha256 の
    sha256 の先頭 8 桁。
    """
    values = [shas[name].lower() for name in sorted(shas)]
    if len(values) == 1:
        return values[0][:8]
    return hashlib.sha256("".join(values).encode("ascii")).hexdigest()[:8]


def _parse_mirror_tag(tag: str) -> tuple[str, str, str] | None:
    """`bin-ffmpeg-<コンポーネント>-<版>-<8 桁>` を分解する。形が違えば `None`。

    コンポーネントは一覧の最長一致、版はコンポーネントごとの形に完全一致させる
    （`win` と将来の `win-arm64` のような名前を取り違えない）。
    """
    for component in sorted(_MIRROR_COMPONENTS, key=len, reverse=True):
        prefix = f"bin-ffmpeg-{component}-"
        if tag.startswith(prefix):
            m = re.fullmatch(
                f"({_MIRROR_COMPONENTS[component]})-([0-9a-f]{{8}})",
                tag[len(prefix) :],
            )
            return (component, m.group(1), m.group(2)) if m else None
    return None


def _mirror_tag(component: str, version: str, shas: dict[str, str]) -> str:
    tag = f"bin-ffmpeg-{component}-{version}-{_content_id(shas)}"
    if _parse_mirror_tag(tag) != (component, version, _content_id(shas)):
        raise ValueError(f"ミラーのタグの形にならない: {tag}")
    return tag


def _mirror_url(tag: str, name: str) -> str:
    return f"https://github.com/{_REPO}/releases/download/{tag}/{name}"


def _tag_of_url(url: str) -> str | None:
    """このリポジトリの Release のアセットの URL からタグを取り出す。"""
    m = re.fullmatch(
        r"https://github\.com/"
        + re.escape(_REPO)
        + r"/releases/download/([^/]+)/[^/]+",
        url,
    )
    return m.group(1) if m else None


def _is_mirror_url(url: str) -> bool:
    tag = _tag_of_url(url)
    return (
        tag is not None
        and url.startswith(_MIRROR_URL_PREFIX)
        and _parse_mirror_tag(tag) is not None
    )


def _ffmpeg_source_url(component: str, version: str) -> str:
    """その版の FFmpeg のソース（commit またはタグ）。"""
    base = "https://github.com/FFmpeg/FFmpeg"
    if component in ("win", "linux"):
        m = re.fullmatch(r"n[\d.]+-\d+-g([0-9a-f]+)", version)
        if m:
            return f"{base}/commit/{m.group(1)}"
        return f"{base}/tree/{version}"
    return f"{base}/tree/n{version}"


def _mirror_body(
    component: str,
    version: str,
    upstream: dict[str, str],
    shas: dict[str, str],
    build_commit: str | None = None,
) -> str:
    """ミラーの Release の本文（GPL・配布元・その版の対応ソース・sha256）。

    BtbN のビルドスクリプトは autobuild タグが指す commit（`build_commit`）で示す
    （BtbN はタグを約 2 週間で消すので、タグのリンクは 404 になる）。呼び出し側は
    commit を引けなければ Release を作らずに止める。`build_commit` が渡されない
    ときは、消えるタグのリンクは書かず、リポジトリとタグの名前だけを書く。
    """
    lines = [
        f"yt-gui のビルドが取得する ffmpeg / ffprobe（`{component}`・`{version}`）の"
        "ミラーです。アプリのリリースではありません（#419。"
        "docs/build.md「同梱バイナリのミラー」）。",
        "",
        "## ライセンス",
        "",
        "FFmpeg は GNU GPL で配布されています（このビルドは GPL の構成）。"
        "配布物は配布元のファイルのまま置いています。",
        "",
        "## 配布元",
        "",
        *[f"- `{name}`: {upstream[name]}" for name in sorted(upstream)],
        "",
        "## 対応するソース",
        "",
        f"- FFmpeg のその版のソース: {_ffmpeg_source_url(component, version)}",
    ]
    if component in ("win", "linux"):
        tags = sorted(
            {
                m.group(1)
                for u in upstream.values()
                if (m := re.search(r"/releases/download/(autobuild-[^/]+)/", u))
            }
        )
        repo = "https://github.com/BtbN/FFmpeg-Builds"
        link = f"{repo}/tree/{build_commit}" if build_commit else repo
        named = f" （autobuild タグ {'・'.join(tags)}）" if tags else ""
        lines.append(f"- ビルドスクリプト（BtbN/FFmpeg-Builds）: {link}{named}")
    elif component == "mac-x86_64":
        lines.append("- 配布元が示すソースの案内: https://evermeet.cx/ffmpeg/")
    else:
        lines.append(
            "- 配布元が示すソースの案内: https://ffmpeg.martin-riedl.de/ "
            "（ビルドスクリプト: https://git.martin-riedl.de/ffmpeg/build-script 。"
            "版ごとの commit は配布元が示していない）"
        )
    lines += ["", "## sha256", ""]
    lines += [f"- `{name}`: `{shas[name]}`" for name in sorted(shas)]
    return "\n".join(lines) + "\n"


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:200]


# Mirror.list がクラス内で組み込みの list を隠すので、型には別名を使う
_Releases = list[dict]
_Paths = list[str]


class Mirror:
    """ミラーの Release の読み書き（`gh`）。テストでは偽物に差し替える。

    読むのは `gh api`、書くのは `gh release`。`releases/tags/<tag>` の 404 は
    「無い」（`None`）、それ以外の失敗は例外にする。
    """

    def __init__(self, runner: Callable[..., Any] = subprocess.run) -> None:
        self.runner = runner

    def _gh(self, *args: str) -> Any:
        return self.runner(
            ["gh", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def _run(self, what: str, *args: str) -> Any:
        proc = self._gh(*args)
        if proc.returncode != 0:
            raise RuntimeError(
                f"{what} に失敗（gh の終了コード {proc.returncode}: "
                f"{_one_line(proc.stderr)}）"
            )
        return proc

    def get(self, tag: str) -> dict | None:
        proc = self._gh("api", f"repos/{_REPO}/releases/tags/{tag}")
        if proc.returncode != 0:
            # 実物の 404: 標準エラーに `gh: Not Found (HTTP 404)`（gh 2.104.0）
            if "(HTTP 404)" in (proc.stderr or ""):
                return None
            raise RuntimeError(
                f"Release {tag} の取得に失敗（{_one_line(proc.stderr)}）"
            )
        release: dict = json.loads(proc.stdout)
        return release

    def list(self) -> _Releases:
        proc = self._run(
            "Release の一覧の取得",
            "api",
            "--paginate",
            f"repos/{_REPO}/releases?per_page=100",
            "--jq",
            ".[] | {tag_name, prerelease, draft, published_at}",
        )
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def create(self, tag: str, title: str, body_file: str) -> None:
        # アセットなしで作り、upload で足す（下書きを経由させない）
        self._run(
            f"Release {tag} の作成",
            "release",
            "create",
            tag,
            "--repo",
            _REPO,
            "--target",
            "main",
            "--title",
            title,
            "--notes-file",
            body_file,
            "--prerelease",
        )

    def upload(self, tag: str, files: _Paths) -> None:
        # --clobber は使わない（既にあるアセットを黙って置き換えない）
        self._run(
            f"Release {tag} へのアップロード",
            "release",
            "upload",
            tag,
            *files,
            "--repo",
            _REPO,
        )

    def delete_asset(self, tag: str, name: str) -> None:
        self._run(
            f"Release {tag} のアセット {name} の削除",
            "release",
            "delete-asset",
            tag,
            name,
            "--repo",
            _REPO,
            "--yes",
        )

    def delete(self, tag: str) -> None:
        self._run(
            f"Release {tag} の削除",
            "release",
            "delete",
            tag,
            "--repo",
            _REPO,
            "--cleanup-tag",
            "--yes",
        )

    def main_pins(self) -> dict:
        proc = self._run(
            "main の pins.json の取得",
            "api",
            f"repos/{_REPO}/contents/bin/pins.json?ref=main",
            "-H",
            "Accept: application/vnd.github.raw+json",
        )
        pins: dict = json.loads(proc.stdout)
        return pins


def _asset_problem(release: dict | None, name: str, sha: str | None) -> str | None:
    """アセットの問題を返す（無ければ `None`）。

    `sha` が `None` なら digest は見ない（台帳が展開後の値の `verify: binary` のピン）。
    """
    if release is None:
        return "Release が無い"
    asset = next((a for a in release.get("assets", []) if a.get("name") == name), None)
    if asset is None:
        return _NO_ASSET
    state = str(asset.get("state"))
    if state != "uploaded":
        return f"state が {re.sub(r'[^a-z_]', '', state)[:20]}"
    if sha is not None and str(asset.get("digest") or "").lower() != (
        f"sha256:{sha.lower()}"
    ):
        return "digest が台帳の sha256 と合わない"
    return None


def _ensure_mirrored(
    mirror: Any,
    component: str,
    version: str,
    files: list[tuple[str, str]],
    upstream: dict[str, str],
    *,
    repair: bool = False,
    build_commit: str | None = None,
) -> dict[str, str]:
    """`files`（パスと sha256）をミラーに置き、アセット名 → ミラーの URL を返す。

    Release が無ければ prerelease で作る。アセットが既にあれば置き直さず、digest が
    sha256 と合うことだけ確かめる。壊れていれば失敗する（`repair` のときだけ、
    そのアセットを消して置き直す）。置いた後は読み直して確かめる。
    """
    shas = {os.path.basename(p): s.lower() for p, s in files}
    tag = _mirror_tag(component, version, shas)
    release = mirror.get(tag)
    if release is None:
        if any(r.get("tag_name") == tag for r in mirror.list()):
            raise RuntimeError(
                f"{tag}: 同じタグの下書きがある。手で確かめて消してから実行し直す"
            )
        with tempfile.TemporaryDirectory(prefix="pin-mirror-") as d:
            body = os.path.join(d, "body.md")
            with open(body, "w", encoding="utf-8", newline="\n") as f:
                f.write(_mirror_body(component, version, upstream, shas, build_commit))
            mirror.create(
                tag, f"ffmpeg {component} {version}（ビルド用のミラー）", body
            )
        release = {"assets": []}
    to_upload = []
    for path, sha in files:
        name = os.path.basename(path)
        problem = _asset_problem(release, name, sha)
        if problem is None:
            continue
        if problem != _NO_ASSET:
            if not repair:
                raise RuntimeError(f"{tag}/{name}: {problem}。{_MIRROR_HINT}")
            mirror.delete_asset(tag, name)
        to_upload.append(path)
    if to_upload:
        mirror.upload(tag, to_upload)
        after = mirror.get(tag)
        for path, sha in files:
            problem = _asset_problem(after, os.path.basename(path), sha)
            if problem is not None:
                raise RuntimeError(
                    f"{tag}/{os.path.basename(path)}: 置いた後に{problem}"
                )
    return {name: _mirror_url(tag, name) for name in shas}


def _mirror_groups(pins: dict) -> list[tuple[str, str, list[tuple[str, dict]]]]:
    """ピンをミラーの単位（コンポーネント）に分ける。

    `(コンポーネント, 版, [(表示名, url と sha256 を持つエントリ)])` のリスト。
    エントリは pins の中の dict そのもの（書き換えると pins に反映される）。
    """
    groups = []
    win = pins.get("ffmpeg-win")
    if isinstance(win, dict) and "url" in win:
        groups.append(("win", str(win.get("version")), [("ffmpeg-win", win)]))
    linux = pins.get("ffmpeg-linux")
    if isinstance(linux, dict) and linux.get("assets"):
        entries = [
            (f"ffmpeg-linux {arch}", e)
            for arch, e in linux["assets"].items()
            if isinstance(e, dict) and "url" in e
        ]
        if entries:
            groups.append(("linux", str(linux.get("version")), entries))
    mac = pins.get("ffmpeg-mac")
    for arch in ("x86_64", "arm64"):
        pin = mac.get(arch) if isinstance(mac, dict) else None
        if not isinstance(pin, dict):
            continue
        entries = [
            (f"ffmpeg-mac {arch} {tool}", pin[tool])
            for tool in ("ffmpeg", "ffprobe")
            if isinstance(pin.get(tool), dict) and "url" in pin[tool]
        ]
        if entries:
            groups.append((f"mac-{arch}", str(pin.get("version")), entries))
    return groups


def _mirror_tags_in(pins: dict) -> set[str]:
    """pins が指すミラーのタグ。"""
    return {
        tag
        for _c, _v, entries in _mirror_groups(pins)
        for _label, entry in entries
        if _is_mirror_url(str(entry["url"])) and (tag := _tag_of_url(entry["url"]))
    }


def _binary_sha_in_zip(path: str, tool: str) -> str:
    """zip の中のツールの実体の sha256（arm64 の台帳は展開後の値）。"""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if db._is_tool_entry(n, tool)]
        if len(names) != 1:
            raise RuntimeError(f"zip に {tool} の実体が {len(names)} 件")
        h = hashlib.sha256()
        with z.open(names[0]) as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def _btbn_commit_for_new_release(
    mirror: Any,
    component: str,
    version: str,
    files: list[tuple[str, str]],
    upstream: dict[str, str],
) -> str | None:
    """Release を作り直すときだけ、本文に書く BtbN の commit を引く。

    Release が既にあれば（置き直し・置き足し）本文は書かないので `None`。
    作り直すのに commit を引けなければ、対応ソースの無い本文で作らずに止める
    （週次の経路の `_btbn_build_commit` と同じ扱い。一時的な失敗なら実行し直す）。
    """
    shas = {os.path.basename(p): s.lower() for p, s in files}
    if mirror.get(_mirror_tag(component, version, shas)) is not None:
        return None
    tags = {
        m.group(1)
        for u in upstream.values()
        if (m := re.search(r"/releases/download/(autobuild-[^/]+)/", u))
    }
    if len(tags) != 1:
        raise RuntimeError(
            f"{component}: 配布元の URL から autobuild タグを 1 つに決められない"
            f"（{tags}）"
        )
    return _btbn_build_commit(tags.pop())


def _verify_of(pins: dict, component: str) -> str:
    """ピンの照合の方式（`zip`: zip の sha256 / `binary`: 展開後のバイナリの sha256）。

    `mac-<arch>` はピンの `verify`（キーが無ければ `zip`）、それ以外は `zip`。
    `zip` でも `binary` でもない値は設定の誤りとして `ValueError` にする。
    """
    verify = "zip"
    if component.startswith("mac-"):
        verify = pins["ffmpeg-mac"][component.removeprefix("mac-")].get("verify", "zip")
    if verify not in ("zip", "binary"):
        raise ValueError(f"{component}: verify の値が不正: {verify!r}")
    return str(verify)


def mirror_unmirrored(
    pins: dict, mirror: Any, workdir: str, *, repair: bool = False
) -> tuple[dict, list[str]]:
    """ミラーされていない（mac）・ミラーが無い / 壊れている（全部）ピンをミラーする。

    配布元（`upstream_url`、無ければ `url`）から取得し、台帳の sha256 と照合してから
    （`verify: binary` のピンは展開後のバイナリ）置く。BtbN でミラーされていないピンは
    `refresh_pins()` が最新の autobuild から取り直すので、ここでは扱わない。
    書き換えた pins の写しと、変更の説明を返す。
    """
    new = json.loads(json.dumps(pins))
    changes = []
    groups = _mirror_groups(new)
    # verify の値の誤りは、何かをミラーする前にすべて確かめる
    verifies = {component: _verify_of(new, component) for component, _v, _e in groups}
    for component, version, entries in groups:
        binary = verifies[component] == "binary"
        mirrored = [_is_mirror_url(str(e["url"])) for _label, e in entries]
        if component in ("win", "linux") and not all(mirrored):
            continue
        needs = not all(mirrored)
        if not needs:
            cache: dict[str, dict | None] = {}
            for _label, e in entries:
                tag = _tag_of_url(e["url"])
                assert tag is not None
                if tag not in cache:
                    cache[tag] = mirror.get(tag)
                sha = None if binary else e.get("sha256")
                if _asset_problem(cache[tag], e["url"].rsplit("/", 1)[-1], sha):
                    needs = True
        if not needs:
            continue
        files = []
        upstream = {}
        for label, e in entries:
            src = e.get("upstream_url") or e["url"]
            if _is_mirror_url(src):
                raise RuntimeError(f"{label}: 配布元の URL（upstream_url）が無い")
            path, sha = _fetch_file(src, os.path.join(workdir, component), label)
            if binary:
                tool = label.rsplit(" ", 1)[-1]
                actual = _binary_sha_in_zip(path, tool)
            else:
                actual = sha
            if actual.lower() != str(e.get("sha256")).lower():
                raise RuntimeError(
                    f"{label}: 配布元の取得物が台帳の sha256 と合わない"
                    f"（台帳 {e.get('sha256')} / 取得 {actual}）。ミラーしない"
                )
            files.append((path, sha))
            upstream[os.path.basename(path)] = src
        build_commit = None
        if component in ("win", "linux"):
            build_commit = _btbn_commit_for_new_release(
                mirror, component, version, files, upstream
            )
        urls = _ensure_mirrored(
            mirror,
            component,
            version,
            files,
            upstream,
            repair=repair,
            build_commit=build_commit,
        )
        changed = False
        for (_label, e), (path, _sha) in zip(entries, files, strict=True):
            src = upstream[os.path.basename(path)]
            url = urls[os.path.basename(path)]
            changed = changed or e["url"] != url or e.get("upstream_url") != src
            e["url"] = url
            e["upstream_url"] = src
        if changed:
            tag = _tag_of_url(next(iter(urls.values())))
            changes.append(
                f"{component} {version}: ミラーした（{tag}。台帳の sha256 と照合）"
            )
    return new, changes


def check_mirrors(pins: dict, mirror: Any) -> list[str]:
    """pins が指すミラーのアセットの有無・state・digest を確かめ、警告を返す。

    台帳が展開後の値の `verify: binary` のピンは digest を比べない（存在と state
    だけ見る）。ミラーでないピンは `mirror_unmirrored()` が扱うので見ない。例外は型名
    だけの警告に変える。ただし `verify` の値の誤りは設定の誤りなので、警告に変えず
    `ValueError` のまま送出する。
    """
    alerts = []
    cache: dict[str, Any] = {}
    for component, _version, entries in _mirror_groups(pins):
        binary = _verify_of(pins, component) == "binary"
        for label, e in entries:
            url = str(e["url"])
            if not _is_mirror_url(url):
                continue
            tag = _tag_of_url(url)
            assert tag is not None
            name = url.rsplit("/", 1)[-1]
            try:
                if tag not in cache:
                    cache[tag] = mirror.get(tag)
                sha = None if binary else str(e.get("sha256"))
                problem = _asset_problem(cache[tag], name, sha)
            except Exception as exc:
                problem = f"点検できなかった（{type(exc).__name__}）"
            if problem:
                alerts.append(
                    f"{_ALERT_MIRROR}: {label} の {name}（{tag}）: {problem}。"
                    f"{_MIRROR_HINT}"
                )
    return alerts


def _select_prunable(releases: list[dict], keep: int, protected: set[str]) -> list[str]:
    """消してよいミラーのタグ（コンポーネントごとに新しい順に `keep` 個を残す）。

    対象は prerelease で下書きでない、タグがミラーの形に完全に一致するものだけ。
    `protected`（pins が指すタグ）は数にかかわらず残す。
    """
    by_component: dict[str, list[dict]] = {}
    for r in releases:
        if not r.get("prerelease") or r.get("draft"):
            continue
        parsed = _parse_mirror_tag(str(r.get("tag_name", "")))
        if parsed is None:
            continue
        by_component.setdefault(parsed[0], []).append(r)
    out = []
    for rels in by_component.values():
        rels.sort(key=lambda r: str(r.get("published_at") or ""), reverse=True)
        out += [r["tag_name"] for r in rels[keep:] if r["tag_name"] not in protected]
    return out


def prune_old_mirrors(mirror: Any, pins: dict, keep: int = _MIRROR_KEEP) -> list[str]:
    """古いミラーの Release とタグを消す。失敗は警告（文字列）にして返す。

    書き換え後の pins と main の pins が指すタグは残す。一覧や main の pins を
    読めなければ何も消さない。
    """
    try:
        releases = mirror.list()
        protected = _mirror_tags_in(pins) | _mirror_tags_in(mirror.main_pins())
        targets = _select_prunable(releases, keep, protected)
    except Exception as exc:
        return [f"古いミラーの削除をやめた（{type(exc).__name__}）"]
    warnings = []
    for tag in targets:
        try:
            mirror.delete(tag)
            print(f"[prune] 古いミラー {tag} を消しました")
        except Exception as exc:
            warnings.append(f"古いミラー {tag} を消せなかった（{type(exc).__name__}）")
    return warnings


# --- コンポーネント別リフレッシュ -----------------------------------------
# 各関数は (新コンポーネント dict, 旧→新サマリ用 dict) を返す。変更有無は呼び出し側で
# 旧 dict との比較により判定する。


def refresh_deno(old: dict) -> tuple[dict, str]:
    rel = _http_json("https://api.github.com/repos/denoland/deno/releases/latest")
    tag = rel["tag_name"]
    base = f"https://github.com/denoland/deno/releases/download/{tag}"
    new = dict(old)
    new["version"] = tag
    new["base_url"] = base
    if tag == old["version"]:
        return new, f"deno: {tag}（変更なし）"
    assets = {}
    for asset in old["assets"]:
        text = _http_text(f"{base}/{asset}.sha256sum")
        assets[asset] = _parse_sha256sum(text)
    new["assets"] = assets
    return new, f"deno: {old['version']} → {tag}（上流 .sha256sum と照合）"


def refresh_ffmpeg_win(
    old: dict,
    release: dict,
    mirror: Any,
    workdir: str,
    build_commit: str | None = None,
) -> tuple[dict, str]:
    # 不変な `autobuild-*` タグの最新リリースから取り直してミラーする（#72・#419）。
    # release は refresh_pins() が 1 回だけ解決した共有リリース（linux と同一タグ・
    # 同一バージョンに揃えるため。#272）。取り直すかの判断は refresh_pins() が行う。
    version, url = _select_btbn_versioned_asset(
        release.get("assets", []), "win64-gpl", "zip"
    )
    path, sha = _fetch_file(url, os.path.join(workdir, "win"), "ffmpeg-win")
    name = os.path.basename(path)
    urls = _ensure_mirrored(
        mirror,
        "win",
        version,
        [(path, sha)],
        {name: url},
        build_commit=build_commit,
    )
    new = dict(old)
    new["version"] = version
    new["url"] = urls[name]
    new["upstream_url"] = url
    new["sha256"] = sha
    return new, (
        f"ffmpeg-win: {old.get('version')} → {version}"
        f"（不変タグ {release['tag_name']} のアセットを取得し sha256 算出・"
        f"ミラー {_tag_of_url(urls[name])}）"
    )


def refresh_ffmpeg_mac(old: dict, mirror: Any, workdir: str) -> tuple[dict, str]:
    # x86_64 は evermeet.cx の info API の版が変わったときだけ取得してミラーする。
    # 版が同じなら取得せず、ピンも書き換えない（#419）。arm64 は
    # `refresh_ffmpeg_mac_arm64` が扱う（#430）。ここでは引き継ぐだけ。
    new = dict(old)
    old_x86 = old["x86_64"]
    infos = {
        tool: _http_json(f"https://evermeet.cx/ffmpeg/info/{tool}/release")
        for tool in ("ffmpeg", "ffprobe")
    }
    versions = {tool: str(info["version"]) for tool, info in infos.items()}
    if versions["ffmpeg"] != versions["ffprobe"]:
        raise RuntimeError(
            f"ffmpeg-mac: evermeet の ffmpeg と ffprobe の版が違う（{versions}）"
        )
    version = versions["ffmpeg"]
    arm_version = old["arm64"]["version"]
    arm_note = f"arm64={arm_version}（martin-riedl.de）"
    if not _same_version(version, arm_version):
        # 版の差は判定に使わない（配布元ごとに追従の時期が違うので正当にずれる）
        arm_note += "（x86_64 と版が異なる）"
    need = version != old_x86.get("version") or any(
        not old_x86.get(tool, {}).get("sha256") for tool in ("ffmpeg", "ffprobe")
    )
    if not need:
        return (
            new,
            f"ffmpeg-mac: x86_64={old_x86.get('version')}（変更なし） / {arm_note}",
        )
    files = []
    upstream = {}
    detail = []
    for tool, info in infos.items():
        entry = info["download"]["zip"]
        url = entry["url"]
        path, sha = _fetch_file(
            url, os.path.join(workdir, "mac-x86_64"), f"ffmpeg-mac x86_64 {tool}"
        )
        files.append((path, sha))
        upstream[os.path.basename(path)] = url
        ok = os.path.getsize(path) == entry.get("size")
        detail.append(
            f"{tool} {version}（sig: {'有' if entry.get('sig') else '無'} / "
            f"info size 一致: {'OK' if ok else 'NG'}）"
        )
    urls = _ensure_mirrored(mirror, "mac-x86_64", version, files, upstream)
    x86 = dict(old_x86)
    x86["version"] = version
    for tool, (path, sha) in zip(infos, files, strict=True):
        name = os.path.basename(path)
        x86[tool] = {
            **old_x86.get(tool, {}),
            "url": urls[name],
            "upstream_url": upstream[name],
            "sha256": sha,
        }
    new["x86_64"] = x86
    return new, (
        f"ffmpeg-mac: x86_64 {old_x86.get('version')} → {version}"
        f"（TOFU: 別経路確認推奨） " + " / ".join(detail) + f" / {arm_note}"
    )


# pins.json の arch キーと BtbN アセットの variant の対応
_BTBN_LINUX_VARIANTS = {"amd64": "linux64-gpl", "arm64": "linuxarm64-gpl"}


def refresh_ffmpeg_linux(
    old: dict,
    release: dict,
    mirror: Any,
    workdir: str,
    build_commit: str | None = None,
) -> tuple[dict, str]:
    # win と同じ不変 `autobuild-*` タグから取り直し、amd64 / arm64 を 1 つの Release に
    # ミラーする（#272・#419）。release は refresh_pins() が 1 回だけ解決した共有
    # リリース（win と同一タグ保証）。
    assets = release.get("assets", [])
    selected = {
        arch: _select_btbn_versioned_asset(assets, variant, "tar.xz")
        for arch, variant in _BTBN_LINUX_VARIANTS.items()
    }
    versions = {arch: version for arch, (version, _url) in selected.items()}
    if len(set(versions.values())) != 1:
        raise RuntimeError(
            f"ffmpeg-linux: amd64 / arm64 のバージョンが不一致です（{versions}）。"
            f"タグ {release.get('tag_name')} のアセットを確認してください。"
        )
    version = versions["amd64"]
    files = {}
    for arch, (_version, url) in selected.items():
        files[arch] = (
            *_fetch_file(url, os.path.join(workdir, "linux"), f"ffmpeg-linux {arch}"),
            url,
        )
    urls = _ensure_mirrored(
        mirror,
        "linux",
        version,
        [(path, sha) for path, sha, _url in files.values()],
        {os.path.basename(path): url for path, _sha, url in files.values()},
        build_commit=build_commit,
    )
    new = dict(old)
    new["version"] = version
    new["assets"] = {}
    for arch, (path, sha, url) in files.items():
        new["assets"][arch] = {
            **old.get("assets", {}).get(arch, {}),
            "url": urls[os.path.basename(path)],
            "upstream_url": url,
            "sha256": sha,
        }
    tag = _tag_of_url(next(iter(urls.values())))
    return new, (
        f"ffmpeg-linux: {old.get('version')} → {version}"
        f"（不変タグ {release['tag_name']} のアセットを取得し sha256 算出・"
        f"ミラー {tag}）"
    )


# --- macOS arm64（ffmpeg.martin-riedl.de）の自動追従（#430） ----------------------
# 仕様: docs/build.md「macOS arm64 の自動追従と署名の確認」。最新のリリースビルドを
# ビルド単位（`<ID>_<版>`）で追い、配布元が zip ごとに公開する `.sha256` と照合して
# ミラーし、ピンを新しい dict にして返す。取得・照合できないときは arm64 だけ見送り、
# 警告にする（他のピンの更新は止めない）。
#
# 警告文には、正規表現で絞った値（版・ID・固定ホストの URL・HTTP の状態・例外の型名）と
# 固定の文言だけを入れる。第三者の応答の本文や、例外メッセージの生の文字列は、
# ジョブログ（`::error::`）と PR 本文に流れるので入れない。

_MR_HOST = "https://ffmpeg.martin-riedl.de"
_MR_LATEST = _MR_HOST + "/redirect/latest/macos/arm64/release/{tool}.zip"
# 実物の Location は相対パス（`/download/macos/arm64/<ID>_<版>/<tool>.zip`）
_MR_LOCATION_RE = re.compile(
    r"(?:https://ffmpeg\.martin-riedl\.de)?/download/macos/arm64/(\d+)_("
    + _MAC_VERSION_RE
    + r")/(ffmpeg|ffprobe)\.zip"
)
_ARM64_TOOLS = ("ffmpeg", "ffprobe")
_ALERT_ARM64 = "arm64 のピンを更新できなかった"
_RERUN_HINT = "一時的な失敗なら workflow_dispatch で再実行して再現するか確認する"
# 一時的な失敗（5xx・429・接続失敗）で取得し直すまでの待ち秒数（計 3 回）
_PAGE_RETRY_WAITS = (10.0, 30.0)


class _ArmError(RuntimeError):
    """arm64 の追従の失敗。メッセージは自分で組み立てた文言（警告にそのまま入れる）。"""


class _ArmMirrorError(_ArmError):
    """arm64 のミラーの作成・照合の失敗。"""


def _strip_trailing_zero(version: str) -> str:
    return version[:-2] if version.endswith(".0") else version


def _same_version(a: str, b: str) -> bool:
    """末尾の `.0` の有無を区別せずに版を比べる（9 と 9.0 は同じ）。"""
    return _strip_trailing_zero(a) == _strip_trailing_zero(b)


def _is_transient(e: BaseException) -> bool:
    """取得し直せば直りうる失敗か（5xx・429・接続失敗・タイムアウト）。"""
    if isinstance(e, urllib.error.HTTPError):
        return e.code == 429 or e.code >= 500
    return isinstance(e, (urllib.error.URLError, OSError))


def _retrying(call: Callable[[], Any], sleep: Callable[[float], None]) -> Any:
    """`call()` を実行する。一時的な失敗だけ、待って取得し直す。

    `_PAGE_RETRY_WAITS` の秒数だけ待って、最大 3 回まで取得する。404 などの恒久的な
    失敗と、待ち尽くした最後の失敗はそのまま送出する。
    """
    for wait in (*_PAGE_RETRY_WAITS, None):
        try:
            return call()
        except Exception as e:
            if wait is None or not _is_transient(e):
                raise
            sleep(wait)
    raise AssertionError("unreachable")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """リダイレクトを追わない（`redirect_request` が `None` を返す）。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_location(url: str) -> tuple[int, str | None]:
    """リダイレクトを追わずに GET し、`(状態, Location)` を返す。

    3xx は `(状態, Location)`、2xx は `(状態, None)`。それ以外の `HTTPError`
    （4xx / 5xx）は送出する。この関数の中の opener だけがリダイレクトを追わない
    （`install_opener` は使わない。zip の取得までリダイレクトを追わなくなる）。
    """
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers=_UA)
    try:
        with opener.open(req, timeout=60) as resp:
            return int(resp.status), None
    except urllib.error.HTTPError as e:
        try:
            if 300 <= e.code < 400:
                return e.code, e.headers.get("Location")
            raise
        finally:
            e.close()


def _fetch_verified(url: str, dest: str, expected: str, label: str) -> None:
    """配布元から zip を取得し、sha256 を照合する（取り直しはビルドと同じ）。"""
    db._download_verified(url, dest, expected, label)


def _version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def _mr_read_latest(tool: str, sleep: Callable[[float], None]) -> tuple[int, str]:
    """ツールの最新のリリースビルドの `(ID, 版)` を、Location から読む。"""
    url = _MR_LATEST.format(tool=tool)
    try:
        status, location = _retrying(lambda: _http_location(url), sleep)
    except urllib.error.HTTPError as e:
        raise _ArmError(
            f"{tool}: 最新のビルドを問い合わせられない（HTTP {e.code}）"
        ) from None
    if status != 307:
        raise _ArmError(f"{tool}: 最新のビルドの応答が想定と違う（状態 {status}）")
    if not location:
        raise _ArmError(
            f"{tool}: 最新のビルドの応答に Location が無い（状態 {status}）"
        )
    m = _MR_LOCATION_RE.fullmatch(location)
    if m is None:
        raise _ArmError(
            f"{tool}: 最新のビルドの Location が想定の形に合わない（状態 {status}）"
        )
    if m.group(3) != tool:
        raise _ArmError(
            f"{tool}: 最新のビルドの Location のツール名が問い合わせと違う"
            f"（状態 {status}）"
        )
    return int(m.group(1)), m.group(2)


def _mr_latest(sleep: Callable[[float], None]) -> tuple[int, str]:
    """ffmpeg と ffprobe の最新のビルドの `(ID, 版)`。そろわなければ 1 回読み直す。"""
    for _attempt in range(2):
        found = {tool: _mr_read_latest(tool, sleep) for tool in _ARM64_TOOLS}
        if len(set(found.values())) == 1:
            return found["ffmpeg"]
    raise _ArmError("ffmpeg と ffprobe の最新のビルドが、読み直してもそろわない")


def _mr_pin_build(arm_pin: dict) -> tuple[int, str]:
    """ピンの `upstream_url` から `(ID, 版)` を読む（2 つのツールでそろうこと）。"""
    found = set()
    for tool in _ARM64_TOOLS:
        try:
            url = str(arm_pin[tool]["upstream_url"])
        except KeyError, TypeError:
            raise _ArmError(f"ピンの {tool} に upstream_url が無い") from None
        m = _MR_LOCATION_RE.fullmatch(url)
        if m is None or not url.startswith(_MR_HOST + "/") or m.group(3) != tool:
            raise _ArmError(
                f"ピンの {tool} の upstream_url が martin-riedl.de の版ごとの URL "
                "の形ではない"
            )
        found.add((int(m.group(1)), m.group(2)))
    if len(found) != 1:
        raise _ArmError("ピンの ffmpeg と ffprobe の ID と版がそろっていない")
    return found.pop()


def _mr_sha256(base: str, tool: str, sleep: Callable[[float], None]) -> str:
    """版ごとの URL の隣の `<zip>.sha256` から sha256（小文字）を読む。"""
    try:
        text = _retrying(lambda: _http_text(base + ".sha256"), sleep)
    except urllib.error.HTTPError as e:
        raise _ArmError(f"{tool}: .sha256 を取得できない（HTTP {e.code}）") from None
    m = re.fullmatch(r"([0-9a-fA-F]{64})\s+(\S+)", str(text).strip())
    if m is None or m.group(2) != f"{tool}.zip":
        raise _ArmError(
            f"{tool}: .sha256 の中身が想定の形（<64 桁の hex>  {tool}.zip）ではない"
        )
    return m.group(1).lower()


def _follow_arm64(
    arm_pin: dict, mirror: Any, workdir: str, sleep: Callable[[float], None]
) -> tuple[dict, str]:
    pin_id, pin_version = _mr_pin_build(arm_pin)
    latest_id, version = _mr_latest(sleep)
    if (latest_id, version) == (pin_id, pin_version):
        return arm_pin, (
            f"ffmpeg-mac arm64: {version}（{pin_id}_{version}。"
            "変更なし・martin-riedl.de）"
        )
    if latest_id < pin_id:
        raise _ArmError(
            f"巻き戻し: 最新のビルドの ID（{latest_id}）がピンの ID（{pin_id}）より"
            "小さい（配布元の誤りか差し替えの疑い）"
        )
    if latest_id == pin_id:
        raise _ArmError(
            f"ID（{latest_id}）が同じで版が違う（ピン {pin_version} / 最新 {version}）"
        )
    if _version_tuple(version) < _version_tuple(pin_version):
        raise _ArmError(
            f"最新のビルドの版（{version}）がピンの版（{pin_version}）より下がる"
        )

    bases = {
        tool: f"{_MR_HOST}/download/macos/arm64/{latest_id}_{version}/{tool}.zip"
        for tool in _ARM64_TOOLS
    }
    shas = {tool: _mr_sha256(bases[tool], tool, sleep) for tool in _ARM64_TOOLS}
    zip_dir = os.path.join(workdir, "mac-arm64")
    os.makedirs(zip_dir, exist_ok=True)
    files = []
    for tool in _ARM64_TOOLS:
        path = os.path.join(zip_dir, f"{tool}.zip")
        try:
            _fetch_verified(bases[tool], path, shas[tool], f"ffmpeg-mac arm64 {tool}")
        except urllib.error.HTTPError as e:
            raise _ArmError(f"{tool}: zip を取得できない（HTTP {e.code}）") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise _ArmError(
                f"{tool}: zip を取得できない（{type(e).__name__}）"
            ) from None
        except RuntimeError:
            raise _ArmError(
                f"{tool}: zip の sha256 が配布元の .sha256 と合わない、または取得に失敗"
            ) from None
        files.append((path, shas[tool]))
    try:
        urls = _ensure_mirrored(
            mirror,
            "mac-arm64",
            version,
            files,
            {f"{tool}.zip": bases[tool] for tool in _ARM64_TOOLS},
        )
    except RuntimeError:
        raise _ArmMirrorError("ミラーの作成・照合に失敗") from None
    new = {**arm_pin, "version": version}
    for tool in _ARM64_TOOLS:
        new[tool] = {
            **arm_pin[tool],
            "url": urls[f"{tool}.zip"],
            "upstream_url": bases[tool],
            "sha256": shas[tool],
        }
    tag = _tag_of_url(new["ffmpeg"]["url"])
    return new, (
        f"ffmpeg-mac arm64: {pin_version}（{pin_id}_{pin_version}）→ "
        f"{version}（{latest_id}_{version}）"
        f"（martin-riedl.de の .sha256 と照合・{tag}）"
    )


def refresh_ffmpeg_mac_arm64(
    arm_pin: dict,
    mirror: Any,
    workdir: str,
    *,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[dict, str, list[str]]:
    """macOS arm64 のピンを martin-riedl.de の最新のリリースビルドへ追う。

    `(新しいピン, 状況の 1 行, 警告のリスト)` を返す。ピンは新しい dict で、もとは
    書き換えない。失敗は例外にせず、arm64 だけ見送って（ピンはそのまま）警告にする。
    """
    try:
        new, status = _follow_arm64(arm_pin, mirror, workdir, sleep)
    except Exception as e:
        hint = _RERUN_HINT
        if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
            # 取り直しても接続できなかった（HTTP の失敗は取得した段で _ArmError にする）
            reason = f"接続できない（{type(e).__name__}）"
        elif isinstance(e, _ArmError):
            reason = str(e)
            if isinstance(e, _ArmMirrorError):
                hint = f"{_RERUN_HINT}。{_MIRROR_HINT}"
        else:
            reason = f"想定外の例外（{type(e).__name__}）"
        alert = f"{_ALERT_ARM64}: {reason}。{hint}"
        return arm_pin, "ffmpeg-mac arm64: 見送り（警告を参照）", [alert]
    print(f"[arm64] {status}")
    return new, status, []


def _write_alerts(path: str, alerts: list[str]) -> None:
    """警告を 1 行 1 件・LF 改行で書く。警告が無くても空ファイルを作る。"""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for alert in alerts:
            f.write(re.sub(r"[\r\n]+", " ", alert) + "\n")


_BTBN_API = "https://api.github.com/repos/BtbN/FFmpeg-Builds"


def _btbn_build_commit(tag: str) -> str:
    """BtbN の autobuild タグが指す commit（40 桁）。注釈付きタグは辿る。"""
    obj = _http_json(f"{_BTBN_API}/git/ref/tags/{tag}").get("object", {})
    if obj.get("type") == "tag":
        obj = _http_json(f"{_BTBN_API}/git/tags/{obj.get('sha')}").get("object", {})
    sha = str(obj.get("sha", ""))
    if obj.get("type") != "commit" or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError(f"BtbN のタグ {tag} の commit を読めない")
    return sha


_BTBN_RELEASES_URL = (
    "https://api.github.com/repos/BtbN/FFmpeg-Builds/releases?per_page=20"
)


def _btbn_mirror_reason(win: dict, linux: dict, force: bool) -> str | None:
    """版を見ずに取り直す理由（`--force-btbn`・ミラーされていない）。"""
    if force:
        return "--force-btbn"
    entries = [win, *linux.get("assets", {}).values()]
    if len(entries) < 3 or not all(_is_mirror_url(str(e.get("url"))) for e in entries):
        return "ミラーされていない"
    return None


def _btbn_version_reason(win: dict, linux: dict, latest: str) -> str | None:
    """タグの版が win / linux のどちらかと違えば、その説明を返す。"""
    latest_tv = _btbn_tag_version(latest)
    for key, pin in (("ffmpeg-win", win), ("ffmpeg-linux", linux)):
        try:
            tv = _btbn_tag_version(str(pin.get("version")))
        except ValueError:
            return f"{key} の版の形が違う"
        if tv != latest_tv:
            return f"タグの版が {tv} → {latest_tv}"
    return None


def _refresh_btbn(
    pins: dict, mirror: Any, workdir: str, *, force: bool, mirror_only: bool
) -> tuple[dict, dict, str, str]:
    """BtbN（win / linux）を取り直すかを 1 回だけ判断し、取り直すなら両方を揃える。"""
    win, linux = pins["ffmpeg-win"], pins["ffmpeg-linux"]
    reason = _btbn_mirror_reason(win, linux, force)
    if reason is None and mirror_only:
        return (
            win,
            linux,
            f"ffmpeg-win: {win.get('version')}（変更なし）",
            f"ffmpeg-linux: {linux.get('version')}（変更なし）",
        )
    release = _select_latest_autobuild(_http_json(_BTBN_RELEASES_URL))
    if reason is None:
        latest, _url = _select_btbn_versioned_asset(
            release.get("assets", []), "win64-gpl", "zip"
        )
        reason = _btbn_version_reason(win, linux, latest)
    if reason is None:
        return (
            win,
            linux,
            f"ffmpeg-win: {win.get('version')}（変更なし・タグの版が同じ）",
            f"ffmpeg-linux: {linux.get('version')}（変更なし・タグの版が同じ）",
        )
    # 取得とミラーの前に、win と linux（amd64 / arm64）の版が揃うことを確かめる
    # （揃わないのに win だけミラーしてから止まらないように）
    assets = release.get("assets", [])
    selected = [_select_btbn_versioned_asset(assets, "win64-gpl", "zip")[0]]
    selected += [
        _select_btbn_versioned_asset(assets, variant, "tar.xz")[0]
        for variant in _BTBN_LINUX_VARIANTS.values()
    ]
    if len(set(selected)) != 1:
        raise RuntimeError(
            f"BtbN のタグ {release.get('tag_name')} で win / linux の版が揃わない"
            f"（{selected}）"
        )
    commit = _btbn_build_commit(str(release["tag_name"]))
    new_win, s_win = refresh_ffmpeg_win(win, release, mirror, workdir, commit)
    new_linux, s_linux = refresh_ffmpeg_linux(linux, release, mirror, workdir, commit)
    if new_win["version"] != new_linux["version"]:
        raise RuntimeError(
            f"ffmpeg-win（{new_win['version']}）と ffmpeg-linux"
            f"（{new_linux['version']}）の版が揃わない"
        )
    return new_win, new_linux, f"{s_win}（{reason}）", f"{s_linux}（{reason}）"


def refresh_pins(
    pins: dict,
    mirror: Any,
    workdir: str,
    *,
    force_btbn: bool = False,
    mirror_only: bool = False,
) -> tuple[dict, list[str], list[str]]:
    """pins を更新した新 dict と、(変更サマリ, 全コンポーネントの状況) を返す。

    BtbN の autobuild リリースはここで 1 回だけ解決し、win / linux の取り直しを
    1 回だけ判断する（同一タグ・同一バージョンの構造的保証。#272）。
    `mirror_only` では版の更新（deno・evermeet・BtbN の版）をせず、ミラーされて
    いない BtbN の取り直しだけをする。
    """
    new_pins = dict(pins)
    changes: list[str] = []
    statuses: list[str] = []

    def record(key: str, new: dict, summary: str) -> None:
        statuses.append(summary)
        if new != pins[key]:
            changes.append(summary)
        new_pins[key] = new

    if not mirror_only:
        record("deno", *refresh_deno(pins["deno"]))
    new_win, new_linux, s_win, s_linux = _refresh_btbn(
        pins, mirror, workdir, force=force_btbn, mirror_only=mirror_only
    )
    record("ffmpeg-win", new_win, s_win)
    if not mirror_only:
        record("ffmpeg-mac", *refresh_ffmpeg_mac(pins["ffmpeg-mac"], mirror, workdir))
    record("ffmpeg-linux", new_linux, s_linux)
    return new_pins, changes, statuses


def run(
    pins: dict,
    mirror: Any,
    alerts_out: str | None = None,
    *,
    workdir: str,
    mirror_only: bool = False,
    force_btbn: bool = False,
) -> tuple[dict, list[str], list[str], list[str]]:
    """arm64 の追従 → ミラーの点検 → 警告の書き出し → 再ピン → ミラー、の順に行う。

    arm64 の追従（`refresh_ffmpeg_mac_arm64`）とミラーの点検を再ピンより先に行い、
    警告を先に書き出すので、他の配布元の障害で `refresh_pins()` が例外になった週でも
    警告は残る（#412・#419・#430）。arm64 を取り込んだときは、arm64 だけ差し替えた
    pins の写しを `refresh_pins()` に渡す（もとの `pins` は書き換えない）。点検は
    もとの `pins` で行う。`mirror_only`（手元の実行）では arm64 を追わず、壊れた
    ミラーも置き直す。
    """
    arm_status: str | None = None
    arm_changed = False
    alerts: list[str] = []
    pins_in = pins
    if not mirror_only:
        arm_pin = pins["ffmpeg-mac"]["arm64"]
        new_arm, arm_status, arm_alerts = refresh_ffmpeg_mac_arm64(
            arm_pin, mirror, workdir
        )
        alerts += arm_alerts
        if new_arm != arm_pin:
            arm_changed = True
            pins_in = {
                **pins,
                "ffmpeg-mac": {**pins["ffmpeg-mac"], "arm64": new_arm},
            }
    alerts += check_mirrors(pins, mirror)
    if alerts_out:
        _write_alerts(alerts_out, alerts)
    new_pins, changes, statuses = refresh_pins(
        pins_in, mirror, workdir, force_btbn=force_btbn, mirror_only=mirror_only
    )
    new_pins, mirrored = mirror_unmirrored(
        new_pins, mirror, workdir, repair=mirror_only
    )
    if arm_status is not None:
        statuses = [arm_status, *statuses]
        if arm_changed:
            changes = [arm_status, *changes]
    return new_pins, changes + mirrored, statuses + mirrored, alerts


def _build_summary(
    changes: list[str], statuses: list[str], alerts: list[str] | tuple = ()
) -> str:
    lines = ["## 同梱バイナリのピン更新", ""]
    if alerts:
        lines.append("> [!CAUTION]")
        lines.append(
            "> **同梱バイナリのピン（macOS arm64 の追従、またはミラーのアセット）に"
            "問題があります**。このワークフローは失敗として終わります。"
        )
        lines.append(">")
        lines += [f"> - {a}" for a in alerts]
        lines.append(">")
        lines.append(
            "> - arm64: 配布元（https://ffmpeg.martin-riedl.de/）の状況を確かめ、"
            "必要なら docs/build.md「同梱バイナリのミラー」の「人手の更新」で "
            "`bin/pins.json` の `ffmpeg-mac.arm64` を更新すること"
            "（docs/build.md「macOS arm64 の自動追従と署名の確認」）。"
        )
        lines.append(
            "> - ミラー: 手元で `uv run python scripts/refresh_pins.py --mirror-only` "
            "を実行して置き直すこと（docs/build.md「同梱バイナリのミラー」の"
            "復旧の手順）。"
        )
        lines.append("")
    if changes:
        lines.append(
            "以下のコンポーネントを更新しました。**マージ前に上流の真正性を確認してください**。"
        )
        lines.append("")
        lines += [f"- {c}" for c in changes]
    else:
        lines.append("更新はありません。")
    lines += ["", "<details><summary>全コンポーネントの状況</summary>", ""]
    lines += [f"- {s}" for s in statuses]
    lines += ["", "</details>", ""]
    lines.append(
        "検証根拠は docs/research/binary-supply-chain.md §5 を参照。"
        "evermeet（x86_64）は TOFU のため、別経路での再確認を推奨します。"
        "martin-riedl.de（arm64）は配布元の .sha256 と照合し、"
        "署名は PR の check-mac-ffmpeg で確かめます。"
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary-out", help="PR 本文用サマリ Markdown の出力先パス")
    parser.add_argument(
        "--alerts-out",
        help=(
            "macOS arm64 の追従とミラーの点検の警告（1 行 1 件）の出力先パス。"
            "警告が無くても空ファイルを作る"
        ),
    )
    parser.add_argument(
        "--mirror-only",
        action="store_true",
        help=(
            "版の更新をせず、ミラーされていない・壊れたピンのミラーだけを行う"
            "（手元のマシンから。gh の認証を使う。古いミラーは消さない）"
        ),
    )
    parser.add_argument(
        "--force-btbn",
        action="store_true",
        help="BtbN（win / linux）を最新の autobuild から取り直してミラーする",
    )
    args = parser.parse_args()

    pins = db._load_pins()
    mirror = Mirror()
    with tempfile.TemporaryDirectory(prefix="pin-refresh-") as workdir:
        new_pins, changes, statuses, alerts = run(
            pins,
            mirror,
            alerts_out=args.alerts_out,
            workdir=workdir,
            mirror_only=args.mirror_only,
            force_btbn=args.force_btbn,
        )
    for alert in alerts:
        # 行頭が `::` にならないよう前置きを付ける
        # （ワークフローコマンドとして解釈させない）
        print(f"[alert] {alert}")

    if new_pins != pins:
        with open(db.PINS_PATH, "w", encoding="utf-8", newline="\n") as f:
            json.dump(new_pins, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"[refresh] pins.json を更新しました（{len(changes)} 件）")
    else:
        print("[refresh] 更新はありません")

    # 古いミラーを消すのは main での実行だけ（pins.json を書いた後）
    if not args.mirror_only and os.environ.get("GITHUB_REF") == "refs/heads/main":
        for warning in prune_old_mirrors(mirror, new_pins):
            print(f"[prune] 警告: {warning}")

    summary = _build_summary(changes, statuses, alerts)
    print(summary)
    if args.summary_out:
        with open(args.summary_out, "w", encoding="utf-8") as f:
            f.write(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
