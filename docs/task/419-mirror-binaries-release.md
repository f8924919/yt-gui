# 同梱バイナリをこのリポジトリの Release に置き、ビルドが配布元へアクセスしないようにする

> Issue: [#419](https://github.com/f8924919/yt-gui/issues/419)
> ステータス: 進行中
> ブランチ: `feature/419-mirror-binaries-release`
> 基点: `b991c51`

受け入れ条件の正本は Issue（2026-12-02 に criteria-review とユーザー確認を経て確定した C1〜C12）。設計は [build.md](../build.md) の「同梱バイナリのミラー」。前のタスクは [#412](archive/412-arm64-pin-staleness.md)・[#413](archive/413-download-retry-after.md)。

## 進捗

- [ ] C1 ミラーの Release（bin- のタグ・prerelease・配布元のファイル名・本文のライセンス案内） — 証跡: 未
- [ ] C2 版が変わったときだけ（BtbN はタグの版・evermeet は info API の版・同じ版なら取得しない） — 証跡: 未
- [ ] C3 冪等（アセットがあれば置き直さず sha256 を照合・不一致は失敗） — 証跡: 未
- [ ] C4 ミラーされていないピンのミラー（台帳の sha256 で照合・arm64 は展開後・手元からの実行・初回の移行の記録） — 証跡: 未
- [ ] C5 arm64 の古さの検査が upstream_url と比べる — 証跡: 未
- [ ] C6 古いアセット（直近 3 版・作業ツリーと main の pins が指す版は残す・bin-ffmpeg- 以外は対象外） — 証跡: 未
- [ ] C7 ビルドは配布元へアクセスしない（実物の pins の URL・ドライランのログ） — 証跡: 未
- [ ] C8 アプリのリリース・更新通知に影響しない（事前の確認・移行後の releases/latest） — 証跡: 未
- [ ] C9 Retry-After が 600 秒を超えたら諦める（境界・ピン更新の取得も同じリトライ） — 証跡: 未
- [ ] C10 トークン（Refresh pins に GH_TOKEN・contents: write） — 証跡: 未
- [ ] C11 テスト先行と変異 → red — 証跡: 未
- [ ] C12 docs（「毎週必ず再ピン」の書き換えと伝播） — 証跡: 未

## 事前の確認（2026-12-02、ユーザーの了承を得て実施）

試しの prerelease `bin-test-spike`（`spike.txt` のアセット 1 つ、`--target main`）を `gh release create --prerelease` で作り、確かめてから `gh release delete --cleanup-tag` で消した（観測時の main は `b991c51`）。

- `gh api repos/f8924919/yt-gui/releases/latest -q .tag_name`: 作る前 `v0.8.2`、作った後 `v0.8.2`
- `releases/tags/bin-test-spike`: `prerelease=True draft=False`、アセットの URL は `https://github.com/f8924919/yt-gui/releases/download/bin-test-spike/spike.txt`。認証なしの取得は HTTP 200
- `POST releases/generate-notes`（`tag_name=v9.9.9`・`target_commitish=main`）の本文の最後の行: `**Full Changelog**: https://github.com/f8924919/yt-gui/compare/v0.8.2...v9.9.9`（差分の起点は `v0.8.2` で、試しのタグは起点にならない）
- `gh run list` に、タグの作成で起動したワークフローは無い
- 消した後、`git ls-remote --tags origin "refs/tags/bin-*"` は空、Release の一覧に `bin-` は無い、`releases/latest` は `v0.8.2`

## 設計（2026-12-02）

ユーザー確認で決めたこと: 対象は ffmpeg すべて（deno は対象外）、BtbN はタグの版が変わったときだけ再ピン、ミラーは prerelease、古い版は直近 3 版まで残して自動で消す、ミラーの Release 本文にライセンスの案内を書く、Releases ページに並ぶ見た目は許容。

- `scripts/refresh_pins.py`
  - 定数: `_REPO = "f8924919/yt-gui"`、`_MIRROR_URL_PREFIX = f"https://github.com/{_REPO}/releases/download/bin-"`、`_MIRROR_KEEP = 3`。
  - 純関数: `_btbn_tag_version(token)`（`n9.1-7-gxxxx` → `n9.1`、`n9.1.1` → `n9.1.1`）、`_mirror_tag(component, version)`（`bin-ffmpeg-win-<版>` など）、`_is_mirror_url(url)`、`_mirror_body(component, version, assets)`（GPL・配布元・対応ソース・sha256）、`_select_prunable(releases, keep, protected_tags) -> list[tag]`（コンポーネントごとに作成日時の新しい順、`bin-ffmpeg-` で始まりコンポーネントの形に読めるものだけ、protected は残す）。
  - `Mirror`（`gh` の CLI を subprocess で呼ぶ薄い層。テストでは偽物に差し替える）: `release_assets(tag)`、`create(tag, title, body, files)`（`--prerelease`）、`upload(tag, files)`、`download(tag, name, dest)`、`list_releases()`、`delete(tag)`（`--cleanup-tag --yes`）。
  - `_ensure_mirrored(mirror, component, version, files_with_sha)`: Release が無ければ作る。アセットが無ければ置く。あれば落として台帳の sha256 と照合し、一致しなければ `RuntimeError`。
  - refresher（win / linux / mac x86_64）: 配布元の版を求め、今のピンと同じ版で `url` がミラーなら何もしない（取得しない）。違えば配布元から `download_binaries._download_retrying` で取得し、今までどおり確かめてから `_ensure_mirrored`、`url`・`upstream_url`・`sha256`・`version` を書き換える。
  - `mirror_unmirrored(pins, mirror)`: ffmpeg のピンで `url` がミラーでないものを、`upstream_url`（無ければ `url`）から取得し、台帳の sha256 で照合（arm64 は展開後のバイナリ）してからミラーし、`url`・`upstream_url` を書き換える。
  - `check_ffmpeg_mac_arm64`: 比べる相手を `arm_pin.get("upstream_url", arm_pin[tool]["url"])` に替える（ツールごと）。
  - `run(pins, ...)`: arm64 の検査 → 警告の書き出し → `refresh_pins()` → `mirror_unmirrored` → 古いミラーの削除（protected = 書き換え前と書き換え後の pins が指すタグ）。
  - `main()`: `--mirror-only`（手元用。ミラーされていないピンのミラーだけをして `pins.json` を書く）。
  - モジュールの docstring と `pins.json` の `comment` の「毎週必ず再ピン」を書き換える。
- `scripts/download_binaries.py`: `_THROTTLE_GIVE_UP_SEC = 600.0`。429 / 503 で `Retry-After` がこれを超えたら取り直さずに送出し、診断に出す。
- `.github/workflows/update-binaries.yml`: Refresh pins に `env: GH_TOKEN: ${{ github.token }}`。
- テスト: `tests/test_refresh_pins.py`（純関数・偽の `Mirror` での refresher・`mirror_unmirrored`・削除の選び方）、`tests/test_download_binaries.py`（閾値。`test_pins_json_is_valid_and_complete` の URL の前提をミラーに替える）、`tests/test_update_binaries_workflow.py`（GH_TOKEN）。
- 初回の移行: 実装をマージした後、手元のマシンから `--mirror-only` を実行して 4 コンポーネントをミラーし、`pins.json` の差分を PR にする（ランナーは evermeet に制限されている可能性があるため）。その後ドライランで C7 を確かめる。

## 訂正ログ

| 日付 | 誤って書いたこと | 正しくは | 原因と再発防止 |
|---|---|---|---|

## 次にやること

- design-review（investigate の推奨が yes）
- テスト先行

訂正ログ: 0 件
