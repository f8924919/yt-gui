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
- [ ] C12 docs（「毎週必ず再ピン」の書き換えと伝播・404 の記述・人手の更新の手順） — 証跡: 未
- [ ] C13 ミラーの点検と復旧（有無・state・digest の確認・--mirror-only での復旧・docs の手順） — 証跡: 未

## 事前の確認（2026-12-02、ユーザーの了承を得て実施）

試しの prerelease `bin-test-spike`（`spike.txt` のアセット 1 つ、`--target main`）を `gh release create --prerelease` で作り、確かめてから `gh release delete --cleanup-tag` で消した（観測時の main は `b991c51`）。

- `gh api repos/f8924919/yt-gui/releases/latest -q .tag_name`: 作る前 `v0.8.2`、作った後 `v0.8.2`
- `releases/tags/bin-test-spike`: `prerelease=True draft=False`、アセットの URL は `https://github.com/f8924919/yt-gui/releases/download/bin-test-spike/spike.txt`。認証なしの取得は HTTP 200
- `POST releases/generate-notes`（`tag_name=v9.9.9`・`target_commitish=main`）の本文の最後の行: `**Full Changelog**: https://github.com/f8924919/yt-gui/compare/v0.8.2...v9.9.9`（差分の起点は `v0.8.2` で、試しのタグは起点にならない）
- `gh run list` に、タグの作成で起動したワークフローは無い
- 消した後、`git ls-remote --tags origin "refs/tags/bin-*"` は空、Release の一覧に `bin-` は無い、`releases/latest` は `v0.8.2`

## 設計（2026-12-02。design-review の指摘とユーザー確認を反映）

ユーザー確認で決めたこと: 対象は ffmpeg すべて（deno は対象外）、BtbN はタグの版が変わったときだけ再ピン、ミラーは prerelease、古い版は直近 3 版だけ残す（v* の時点のピンは守らない）、ミラーの Release 本文にその版の正確な対応ソースを示す、Releases ページに並ぶ見た目は許容、タグ名に sha256 の先頭 8 桁を入れる、BtbN はミラーされていなければ最新の autobuild から取り直す。挙動の正本は [build.md](../build.md)「同梱バイナリのミラー」。

- `scripts/refresh_pins.py`
  - 定数: `_REPO = "f8924919/yt-gui"`、`_MIRROR_URL_PREFIX = f"https://github.com/{_REPO}/releases/download/bin-ffmpeg-"`、`_MIRROR_KEEP = 3`、コンポーネント名の一覧（`win`・`linux`・`mac-x86_64`・`mac-arm64`）。
  - 純関数: `_btbn_tag_version(token)`（`n9.1-7-gxxxx` → `n9.1`、`n9.1.1` → `n9.1.1`）、`_content_id(shas)`（名前順につないだ sha256 の sha256 の先頭 8 桁）、`_mirror_tag(component, version, shas)`、`_parse_mirror_tag(tag) -> (component, version, id) | None`（コンポーネントは一覧の最長一致、版はコンポーネントごとの正規表現に完全一致）、`_is_mirror_url(url)`、`_tag_of_url(url)`（`/releases/download/<tag>/` から取り出す）、`_mirror_body(...)`（GPL・配布元・その版の対応ソース・sha256）、`_select_prunable(releases, keep, protected_tags) -> list[tag]`（prerelease・非下書き・形に一致するものを、コンポーネントごとに `published_at` の新しい順に並べ、keep を超えた分から protected を除く）。
  - `Mirror`（読むのは `gh api`（`--paginate`）、書くのは `gh release`。`subprocess` は `encoding="utf-8"`、本文は `--notes-file`。404 とそれ以外の失敗を分ける。テストでは偽物に差し替える）: `get(tag) -> release | None`、`list() -> list[release]`（失敗は例外）、`create(tag, title, body_file)`（`--prerelease`。アセットなしで作り、`upload` で足す。作る前に同じタグの下書きが無いか一覧で確かめる）、`upload(tag, files)`（`--clobber` は使わない）、`delete(tag)`（`--cleanup-tag --yes`）、`main_pins()`（`gh api repos/.../contents/bin/pins.json?ref=main`）。
  - `_ensure_mirrored(mirror, component, version, files_with_sha)`: タグを決め、Release が無ければ作る。アセットが無ければ置く。あればアセットの `digest` を台帳の sha256 と比べ（arm64 は置いたときの zip の sha256 と比べる）、合わなければ `RuntimeError`。
  - refresher: win / linux は `refresh_pins()` が BtbN のリリースを 1 回だけ解決し、「タグの版が win / linux のどちらかと違う、またはどちらかがミラーでない、または `--force-btbn`」を 1 回だけ判断して両方に渡す（両方の `version` の一致も確かめる）。取り直すときは配布元から `download_binaries._download_retrying` で取得し、sha256 を算出して `_ensure_mirrored`、`url`・`upstream_url`・`sha256`・`version` を書き換える。mac x86_64 は info API の版が変わったときだけ同じ流れ。版が同じなら取得しない。
  - `mirror_unmirrored(pins, mirror)`: mac x86_64 / arm64 で、`url` がミラーでない、またはミラーのアセットが無い・壊れているピンを、`upstream_url`（無ければ `url`）から取得し、台帳の sha256 で照合（arm64 は展開後のバイナリ）してからミラーし、`url`・`upstream_url` を書き換える。
  - `check_mirrors(pins, mirror) -> list[str]`: `pins.json` が指すミラーのアセットの有無・`state`・`digest` を確かめ、警告を返す（arm64 の警告と同じ警告ファイルに書く）。
  - `check_ffmpeg_mac_arm64`: 比べる相手をツールごとの `upstream_url`（無ければ `url`）に替える。
  - `run(pins, ...)`: arm64 の検査とミラーの点検 → 警告の書き出し → `refresh_pins()`（BtbN・x86_64 の取り直しとミラー）→ `mirror_unmirrored` → （main での週次の実行のときだけ）古いミラーの削除（protected = 書き換え後の pins と main の pins が指すタグ。削除の失敗は警告）。
  - `main()`: `--mirror-only`（手元用。点検で見つかったものを含め、ミラーされていないピンのミラーだけをして `pins.json` を書く。削除はしない）、`--force-btbn`（BtbN を最新の autobuild から取り直す）。
  - モジュールの docstring と `pins.json` の `comment` の「毎週必ず再ピン」を書き換える。BtbN の API の呼び出しに `GH_TOKEN` があれば使う。
- `scripts/download_binaries.py`: `_THROTTLE_GIVE_UP_SEC = 600.0`。429 / 503 で `Retry-After` がこれを超えたら取り直さずに送出し、診断に出す。
- `.github/workflows/update-binaries.yml`: Refresh pins に `env: GH_TOKEN: ${{ github.token }}`。削除を main の実行だけにするため、`GITHUB_REF` を見る。
- テスト: `tests/test_refresh_pins.py`（純関数・偽の `Mirror` での refresher・win / linux の同期・`mirror_unmirrored`・`check_mirrors`・削除の選び方・`gh api` の実際の出力を保存した断片での 404 の分類）、`tests/test_download_binaries.py`（閾値。`test_pins_json_is_valid_and_complete` の URL の前提をミラーに替える）、`tests/test_update_binaries_workflow.py`（GH_TOKEN）。
- 初回の移行: 実装をマージした後、手元のマシンから `--mirror-only` を実行して 4 コンポーネントをミラーし（BtbN は最新の autobuild から取り直す）、`pins.json` の差分を PR にする。その後ドライランで C7 を、`releases/latest` で C8 を確かめる。
## 訂正ログ

| 日付 | 誤って書いたこと | 正しくは | 原因と再発防止 |
|---|---|---|---|

## 次にやること

- 設計は確定（a66476b。design-review 済み）。ここから再開する
- テスト先行: `tests/test_refresh_pins.py`（純関数 `_btbn_tag_version`・`_content_id`・`_mirror_tag`・`_parse_mirror_tag`・`_is_mirror_url`・`_tag_of_url`・`_select_prunable`、偽の `Mirror` での refresher・win / linux の同期・`mirror_unmirrored`・`check_mirrors`・`check_ffmpeg_mac_arm64` の `upstream_url`）、`tests/test_download_binaries.py`（`_THROTTLE_GIVE_UP_SEC` の境界 600 / 601 / 86400 / 日付 / 読めない値、`test_pins_json_is_valid_and_complete` の URL の前提）、`tests/test_update_binaries_workflow.py`（GH_TOKEN）。実装前の red を記録する
- 実装 → 変異 → red → `/verify-gate` → archive 移動 → PR
- マージ後: 手元から `--mirror-only` で初回の移行（BtbN の今のピンは 12 月中旬に消えるが、最新の autobuild から取り直すので期限は無い）→ その PR → ドライランで C7、`releases/latest` で C8

訂正ログ: 0 件