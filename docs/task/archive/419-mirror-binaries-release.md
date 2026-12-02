# 同梱バイナリをこのリポジトリの Release に置き、ビルドが配布元へアクセスしないようにする

> Issue: [#419](https://github.com/f8924919/yt-gui/issues/419)
> ステータス: 完了（PR #421）
> ブランチ: `feature/419-mirror-binaries-release`
> 基点: `b991c51`

受け入れ条件の正本は Issue（2026-12-02 に criteria-review とユーザー確認を経て確定した C1〜C12）。設計は [build.md](../../build.md) の「同梱バイナリのミラー」。前のタスクは [#412](412-arm64-pin-staleness.md)・[#413](413-download-retry-after.md)。

## 進捗

- [x] C1 ミラーの Release（bin- のタグ・prerelease・配布元のファイル名・本文のライセンス案内） — 証跡: `test_mirror_tag_*`・`test_parse_mirror_tag*`・`test_mirror_body_*`・`test_mirror_create_makes_prerelease_without_assets`・`test_ensure_mirrored_creates_prerelease_and_uploads`。実物: 移行で 4 つの prerelease を作成（下の「初回の移行の記録」）
- [x] C2 版が変わったときだけ（BtbN はタグの版・evermeet は info API の版・同じ版なら取得しない） — 証跡: `test_btbn_tag_version*`・`test_btbn_same_tag_version_does_not_fetch`・`test_btbn_new_tag_version_refetches_and_mirrors_both`・`test_evermeet_same_version_does_not_fetch_or_touch_pin`・`test_evermeet_new_version_fetches_and_mirrors`。変異 M1・M2・M4
- [x] C3 冪等（アセットがあれば置き直さず sha256 を照合・不一致は失敗） — 証跡: `test_ensure_mirrored_*`（冪等・足りない分だけ置く・壊れていれば失敗・下書きがあれば止まる・置いた後に読み直す）。実物: 2 回目の移行で既存の 3 つを置き直さなかった。変異 M5・M6・M14
- [x] C4 ミラーされていないピンのミラー（台帳の sha256 で照合・arm64 は展開後・手元からの実行・初回の移行の記録） — 証跡: `test_btbn_refetches_when_either_pin_is_not_mirrored`・`test_mirror_only_*`・`test_mirror_unmirrored_*`・`test_main_mirror_only_and_force_btbn_flags`。初回の移行の記録（下）。変異 M3・M17・M22
- [x] C5 arm64 の古さの検査が upstream_url と比べる — 証跡: `test_check_arm64_compares_upstream_url_after_mirroring`・`test_check_arm64_upstream_url_differing_from_page_is_stale`・`test_real_pins_json_arm64_matches_fixture_page`（移行後の実物）。変異 M15
- [x] C6 古いアセット（直近 3 版・作業ツリーと main の pins が指す版は残す・bin-ffmpeg- 以外は対象外） — 証跡: `test_select_prunable_*`（5）・`test_prune_old_mirrors_*`（4）・`test_main_prunes_only_on_main_after_writing_pins`・`test_main_does_not_prune_elsewhere`。変異 M7〜M10・M19
- [x] C7 ビルドは配布元へアクセスしない（実物の pins の URL・ドライランのログ） — 証跡: `test_pins_json_is_valid_and_complete`（実物の 7 つの url がミラー）。ドライラン: 下の「ドライランの記録」
- [x] C8 アプリのリリース・更新通知に影響しない（事前の確認・移行後の releases/latest） — 証跡: 事前の確認（上）・移行後の `releases/latest` は `v0.8.2`（初回の移行の記録）
- [x] C9 Retry-After が 600 秒を超えたら諦める（境界・ピン更新の取得も同じリトライ） — 証跡: `test_throttle_give_up_constant`・`test_retry_after_at_limit_still_retries`・`test_retry_after_over_limit_gives_up_immediately`・`test_retry_after_unreadable_does_not_give_up`・`test_over_limit_on_later_attempt_gives_up_then`・`test_fetch_goes_through_download_retrying`。変異 M20・M21
- [x] C10 トークン（Refresh pins に GH_TOKEN・contents: write） — 証跡: `test_refresh_step_gets_github_token`・`test_github_token_is_not_exposed_to_whole_job`・`test_workflow_can_write_contents`・`test_http_json_sends_token_only_to_github_api`。変異 M18
- [x] C11 テスト先行と変異 → red — 証跡: 上の「テスト先行の red」と下の「変異 → red」
- [x] C12 docs（「毎週必ず再ピン」の書き換えと伝播・404 の記述・人手の更新の手順） — 証跡: build.md（復旧の手順）・pins.json の comment・モジュールの docstring（`test_module_docstring_drops_weekly_forced_repin`）。docs-check（指摘 2 件を `d501385` で修正）。research §4 の表（平常時・定期・緊急時）をミラーに合わせた
- [x] C13 ミラーの点検と復旧（有無・state・digest の確認。arm64 は台帳が展開後の値なので digest では比べず、有無と state だけ・--mirror-only での復旧・docs の手順） — 証跡: `test_check_mirrors_*`（6）・`test_run_checks_and_writes_alerts_before_refresh`・`test_build_summary_mirror_alert_has_guidance`・`test_mirror_unmirrored_reuploads_missing_asset_from_upstream`・`test_mirror_unmirrored_repairs_btbn_mirror_from_upstream`。変異 M16

## 事前の確認（2026-12-02、ユーザーの了承を得て実施）

試しの prerelease `bin-test-spike`（`spike.txt` のアセット 1 つ、`--target main`）を `gh release create --prerelease` で作り、確かめてから `gh release delete --cleanup-tag` で消した（観測時の main は `b991c51`）。

- `gh api repos/f8924919/yt-gui/releases/latest -q .tag_name`: 作る前 `v0.8.2`、作った後 `v0.8.2`
- `releases/tags/bin-test-spike`: `prerelease=True draft=False`、アセットの URL は `https://github.com/f8924919/yt-gui/releases/download/bin-test-spike/spike.txt`。認証なしの取得は HTTP 200
- `POST releases/generate-notes`（`tag_name=v9.9.9`・`target_commitish=main`）の本文の最後の行: `**Full Changelog**: https://github.com/f8924919/yt-gui/compare/v0.8.2...v9.9.9`（差分の起点は `v0.8.2` で、試しのタグは起点にならない）
- `gh run list` に、タグの作成で起動したワークフローは無い
- 消した後、`git ls-remote --tags origin "refs/tags/bin-*"` は空、Release の一覧に `bin-` は無い、`releases/latest` は `v0.8.2`

## 設計（2026-12-02。design-review の指摘とユーザー確認を反映）

ユーザー確認で決めたこと: 対象は ffmpeg すべて（deno は対象外）、BtbN はタグの版が変わったときだけ再ピン、ミラーは prerelease、古い版は直近 3 版だけ残す（v* の時点のピンは守らない）、ミラーの Release 本文にその版の正確な対応ソースを示す、Releases ページに並ぶ見た目は許容、タグ名に sha256 の先頭 8 桁を入れる、BtbN はミラーされていなければ最新の autobuild から取り直す。挙動の正本は [build.md](../../build.md)「同梱バイナリのミラー」。

- `scripts/refresh_pins.py`
  - 定数: `_REPO = "f8924919/yt-gui"`、`_MIRROR_URL_PREFIX = f"https://github.com/{_REPO}/releases/download/bin-ffmpeg-"`、`_MIRROR_KEEP = 3`、コンポーネント名の一覧（`win`・`linux`・`mac-x86_64`・`mac-arm64`）。
  - 純関数: `_btbn_tag_version(token)`（`n9.1-7-gxxxx` → `n9.1`、`n9.1.1` → `n9.1.1`）、`_content_id(shas)`（名前順につないだ sha256 の sha256 の先頭 8 桁）、`_mirror_tag(component, version, shas)`、`_parse_mirror_tag(tag) -> (component, version, id) | None`（コンポーネントは一覧の最長一致、版はコンポーネントごとの正規表現に完全一致）、`_is_mirror_url(url)`、`_tag_of_url(url)`（`/releases/download/<tag>/` から取り出す）、`_mirror_body(...)`（GPL・配布元・その版の対応ソース・sha256）、`_select_prunable(releases, keep, protected_tags) -> list[tag]`（prerelease・非下書き・形に一致するものを、コンポーネントごとに `published_at` の新しい順に並べ、keep を超えた分から protected を除く）。
  - `Mirror`（読むのは `gh api`（`--paginate`）、書くのは `gh release`。`subprocess` は `encoding="utf-8"`、本文は `--notes-file`。404 とそれ以外の失敗を分ける。テストでは偽物に差し替える）: `get(tag) -> release | None`、`list() -> list[release]`（失敗は例外）、`create(tag, title, body_file)`（`--prerelease`。アセットなしで作り、`upload` で足す。作る前に同じタグの下書きが無いか一覧で確かめる）、`upload(tag, files)`（`--clobber` は使わない）、`delete(tag)`（`--cleanup-tag --yes`）、`main_pins()`（`gh api repos/.../contents/bin/pins.json?ref=main`）。
  - `_ensure_mirrored(mirror, component, version, files_with_sha)`: タグを決め、Release が無ければ作る。アセットが無ければ置く。あればアセットの `digest` を台帳の sha256 と比べ（arm64 は置いたときの zip の sha256 と比べる）、合わなければ `RuntimeError`。
  - refresher: win / linux は `refresh_pins()` が BtbN のリリースを 1 回だけ解決し、「タグの版が win / linux のどちらかと違う、またはどちらかがミラーでない、または `--force-btbn`」を 1 回だけ判断して両方に渡す（両方の `version` の一致も確かめる）。取り直すときは配布元から `download_binaries._download_retrying` で取得し、sha256 を算出して `_ensure_mirrored`、`url`・`upstream_url`・`sha256`・`version` を書き換える。mac x86_64 は info API の版が変わったときだけ同じ流れ。版が同じなら取得しない。
  - `mirror_unmirrored(pins, mirror)`: mac x86_64 / arm64 で、`url` がミラーでない、またはミラーのアセットが無い・壊れているピンを、`upstream_url`（無ければ `url`）から取得し、台帳の sha256 で照合（arm64 は展開後のバイナリ）してからミラーし、`url`・`upstream_url` を書き換える。
  - `check_mirrors(pins, mirror) -> list[str]`: `pins.json` が指すミラーのアセットの有無・`state`・`digest`（arm64 は有無と `state` だけ）を確かめ、警告を返す（arm64 の警告と同じ警告ファイルに書く）。
  - `check_ffmpeg_mac_arm64`: 比べる相手をツールごとの `upstream_url`（無ければ `url`）に替える。
  - `run(pins, ...)`: arm64 の検査とミラーの点検 → 警告の書き出し → `refresh_pins()`（BtbN・x86_64 の取り直しとミラー）→ `mirror_unmirrored` → （main での週次の実行のときだけ）古いミラーの削除（protected = 書き換え後の pins と main の pins が指すタグ。削除の失敗は警告）。
  - `main()`: `--mirror-only`（手元用。点検で見つかったものを含め、ミラーされていないピンのミラーだけをして `pins.json` を書く。削除はしない）、`--force-btbn`（BtbN を最新の autobuild から取り直す）。
  - モジュールの docstring と `pins.json` の `comment` の「毎週必ず再ピン」を書き換える。BtbN の API の呼び出しに `GH_TOKEN` があれば使う。
- `scripts/download_binaries.py`: `_THROTTLE_GIVE_UP_SEC = 600.0`。429 / 503 で `Retry-After` がこれを超えたら取り直さずに送出し、診断に出す。
- `.github/workflows/update-binaries.yml`: Refresh pins に `env: GH_TOKEN: ${{ github.token }}`。削除を main の実行だけにするため、`GITHUB_REF` を見る。
- テスト: `tests/test_refresh_pins.py`（純関数・偽の `Mirror` での refresher・win / linux の同期・`mirror_unmirrored`・`check_mirrors`・削除の選び方・`gh api` の実際の出力を保存した断片での 404 の分類）、`tests/test_download_binaries.py`（閾値。`test_pins_json_is_valid_and_complete` の URL の前提をミラーに替える）、`tests/test_update_binaries_workflow.py`（GH_TOKEN）。
- 初回の移行: 実装をマージした後、手元のマシンから `--mirror-only` を実行して 4 コンポーネントをミラーし（BtbN は最新の autobuild から取り直す）、`pins.json` の差分を PR にする。その後ドライランで C7 を、`releases/latest` で C8 を確かめる。
## 実装時の判断（2026-12-02）

- **初回の移行はブランチ内で行う**（ユーザー確認）。設計では「マージ後に `--mirror-only`」だったが、C7 のテスト（実物の `pins.json` の `url` がミラー）を実装の PR に入れるとその PR の CI が移行前の台帳で落ちるため。実装が green になった後、PR を出す前に手元から `--mirror-only` を実行し、`pins.json` の差分もこの PR に含める（1 PR で完結）
- **壊れたアセット**（`digest` が合わない・`state` が uploaded でない。arm64 は台帳が展開後の値なので `digest` では比べず、`state` と有無だけ）は、`--mirror-only` のときだけ**そのアセット 1 つを消して置き直す**（ユーザー確認）。週次の実行では直さずに失敗する（無いアセットを置き足すことだけはする）。build.md の復旧の手順に反映
- BtbN の取り直しでは、取得の前に win・linux（amd64・arm64）の版が揃うことを確かめる（win だけミラーしてから止まらないように。テストを先に書いて red になったので実装を直した）
- ミラーのタグの内容 id: アセットが 1 つならその sha256 の先頭 8 桁（build.md の例 `9eed0a1d` どおり）、複数なら名前順につないだ sha256 の sha256 の先頭 8 桁
- `--mirror-only` は arm64 のページ（osxexperts）を見ない（手元の実行でページの古さは関係ないため）

## テスト先行の red（実装前。基点 `2131de2`）

`uv run pytest tests/test_refresh_pins.py tests/test_download_binaries.py tests/test_update_binaries_workflow.py -q -p no:randomly`（テストだけを書いた作業ツリー、実装前）: **145 failed, 162 passed**。落ちたテストの関数（パラメータを除いて 86 件）:

- `test_download_binaries.py`（4）: `throttle_give_up_constant`・`retry_after_over_limit_gives_up_immediately`・`over_limit_on_later_attempt_gives_up_then`・`pins_json_is_valid_and_complete`（C7）
- `test_update_binaries_workflow.py`（1）: `refresh_step_gets_github_token`
- `test_refresh_pins.py`（81）: 純関数（`btbn_tag_version`・`content_id_*`・`mirror_tag_*`・`parse_mirror_tag*`・`tag_of_url_and_is_mirror_url`・`is_mirror_url_rejects_others`・`mirror_constants`・`mirror_body_*`）、`ensure_mirrored_*`（7）、`Mirror`（`mirror_get_*`・`mirror_list_*`・`mirror_create_*`・`mirror_upload_*`・`mirror_delete_*`・`mirror_write_failures_raise`・`mirror_main_pins_*`）、BtbN（`btbn_*` 7・`mirror_only_*` 2）、evermeet（2）、`mirror_unmirrored_*`（6）、`check_mirrors_*`（6）、削除（`select_prunable_*` 5・`mirror_tags_in_pins`・`prune_old_mirrors_*` 4）、C5（`check_arm64_compares_upstream_url_after_mirroring`・`check_arm64_upstream_url_differing_from_page_is_stale`）、C9・C10（`fetch_goes_through_download_retrying`・`http_json_sends_token_only_to_github_api` の GitHub API の 2 件）、`run_*`（7）・`main_*`（4）、`build_summary_mirror_alert_has_guidance`・`module_docstring_drops_weekly_forced_repin`

実装前から通ったもの（守りの確認で、実装前も成り立つ。evaluator の指摘で、このうち 4 本は後で変異 M23〜M26 で red を確かめた）: `http_json_sends_token_only_to_github_api` の evermeet・偽ホストの 2 件、`http_json_without_token_sends_no_auth`、`retry_after_at_limit_still_retries`（600・600 秒後の日付）、`retry_after_unreadable_does_not_give_up`、`github_token_is_not_exposed_to_whole_job`、`workflow_can_write_contents`

## 初回の移行の記録

- **1 回目（2026-12-02 04:56:50Z 開始、手元の Windows マシン、作業ツリーは `2131de2` ＋未コミットの実装。動いた `scripts/` は、後のコミット `a8ff295` と比べて `main()` の `pins.json` の書き込みに `newline="\n"` が無いことだけが違う）**: `uv run python scripts/refresh_pins.py --mirror-only` → 終了コード 1。BtbN（最新の autobuild は `autobuild-2026-11-30-12-45` のままで、取り直した中身は今の台帳と同じ）と evermeet は取得・照合・ミラーまで済んだが、osxexperts.net（arm64 の ffmpeg）が 5 回とも `429`（`Retry-After: 5`）で、待ち合計 330 秒の後に断念。`pins.json` は書かれていない（設計どおり）。作られた Release（すべて prerelease・下書きでない、アセットは `state=uploaded`）と、`digest` と台帳の sha256 の照合:
  - `bin-ffmpeg-win-n9.1-7-gb19b76de55-9eed0a1d`: `ffmpeg-n9.1-7-gb19b76de55-win64-gpl-9.1.zip` = `9eed0a1d…0204a14`（台帳と一致）
  - `bin-ffmpeg-linux-n9.1-7-gb19b76de55-350f0fe9`: linux64 = `1baa4ab4…fdf173`、linuxarm64 = `4d126910…88c0f`（台帳と一致）
  - `bin-ffmpeg-mac-x86_64-9.1-8fae801e`: `ffmpeg-9.1.zip` = `9962f7b3…20598a`、`ffprobe-9.1.zip` = `fe81b028…573918`（台帳と一致）
  - 作った後の `releases/latest` は `v0.8.2`（C8）
- **2 回目（2026-12-02、arm64 の Release の作成は 05:11:32Z（`published_at`）。同じマシン・同じ作業ツリー（1 回目と同じコード））**: 手元の IPv6 が Cloudflare 経由（共有の出口）になっていることが原因かもしれないとのユーザーの指摘を受け、ユーザーの了承を得て、名前解決を IPv4 に限る一度きりのラッパー（リポジトリ外）から `--mirror-only` を実行 → 終了コード 0。osxexperts の `ffmpeg91arm.zip` は 1 回目で取得でき、`ffprobe91arm.zip` は `429`（`Retry-After: 5`）が 3 回続いた後に取得できた（IPv6 が原因かは切り分けられていない。連続した取得への制限の可能性もある）。BtbN と evermeet の 3 つの Release は置き直さず、digest の照合だけで済んだ（C3 の冪等）。arm64 は展開後の sha256 を台帳（`f3cc9de0…` / `a663dbfa…`）と照合してからミラー:
  - `bin-ffmpeg-mac-arm64-9.1-b7f34412`（prerelease・下書きでない）: `ffmpeg91arm.zip` = `2d645bb6…b59d5a`、`ffprobe91arm.zip` = `32e8c86f…979c7e`（zip の sha256。台帳は展開後の値なので digest とは比べない）
  - `pins.json` の 7 つの `url` がミラーに、`upstream_url` に配布元の URL が入った（`version`・`sha256` は変わらない）。作った後の `releases/latest` は `v0.8.2`
  - 移行中に、`main()` が Windows で `pins.json` を CRLF で書くこと（既存の挙動）に気づき、LF で書くよう直した

## ドライランの記録（C7）

- run [46815743132](https://github.com/f8924919/yt-gui/actions/runs/46815743132)（`workflow_dispatch`、`5d43bef`）: version-gate と 4 OS のビルド（macos-15-intel x86_64・macos-latest arm64・ubuntu-22.04・windows-latest）がすべて success（tag・release はドライランなので skipped）。`5d43bef` の後のコミットは `refresh_pins.py`・テスト・docs・ワークフローのコメントだけで、ビルドが使う `download_binaries.py` と `pins.json` は変わっていない
- ログの ffmpeg / ffprobe の取得先（`download_binaries.py` が出す `-> <url>`）は次の 6 本で、すべて `https://github.com/f8924919/yt-gui/releases/download/bin-ffmpeg-…`（ubuntu は amd64 だけを取得する）: x86_64 の `ffmpeg-9.1.zip`・`ffprobe-9.1.zip`、arm64 の `ffmpeg91arm.zip`・`ffprobe91arm.zip`、linux64 の tar.xz、win64 の zip。ログ全体に `evermeet`・`osxexperts`・`BtbN`・`FFmpeg-Builds` は 0 件
- 限定: ログが示すのは要求した URL で、リダイレクト先までは示さない。deno は対象外で、今までどおり `denoland/deno` の Release から取得している

## 変異 → red（C11）

壊す前のコミット: **`58f1bc7`**（evaluator の 3 回目の指摘の修正の後、全変異をこの HEAD で取り直した。以前の記録は `a8ff295`・`1273a63`・`ab71e1f`・`a17b0d1`）。scratchpad の一度きりのスクリプトで、置換がちょうど 1 回当たることを確かめてから `tests/test_refresh_pins.py`・`tests/test_download_binaries.py`・`tests/test_update_binaries_workflow.py` を流し、`git checkout -- <file>` で戻して `git diff --quiet` を確かめた（無変異で green を先に確認）。全 33 個が red。M11 は `a8ff295` では生き残ったので、`1273a63` でタグの形が違う URL を拒む例を足した。M23〜M26 は、実装前から通っていた守りのテスト 4 本の red を示すために足した（evaluator の [欠陥] 1）。M27〜M29 は commit のリンクの修正（`64998c3`）の分、M30〜M32 は復旧で Release を作り直す経路（`a17b0d1`。evaluator の 2 回目の [欠陥] 1）の分、M33 はタグを決められないときに止める分岐（`58f1bc7`。evaluator の 3 回目の [欠陥] 1）の分。

| 変異 | 落ちたテスト |
|---|---|
| M1 タグの版を取り出さず全体を返す | `btbn_same_tag_version_does_not_fetch`・`btbn_tag_version` |
| M2 タグの版が違っても取り直さない | `btbn_new_tag_version_refetches_and_mirrors_both`・`btbn_refetches_when_linux_version_differs_from_win`・`btbn_mirror_failure_stops`・`btbn_linux_arch_version_mismatch_raises` |
| M3 ミラーされていなくても取り直さない | `btbn_refetches_when_either_pin_is_not_mirrored`・`mirror_only_refetches_unmirrored_btbn` |
| M4 evermeet の版が同じでも取得する | `evermeet_same_version_does_not_fetch_or_touch_pin` |
| M5 digest を比べない | `check_mirrors_reports_problem`・`ensure_mirrored_fails_on_broken_asset_without_repair`・`ensure_mirrored_repair_replaces_only_broken_asset`・`ensure_mirrored_verifies_after_upload`・`mirror_unmirrored_broken_asset_without_repair_fails`・`mirror_unmirrored_repairs_btbn_mirror_from_upstream` |
| M6 state を見ない | `check_mirrors_arm64_checks_presence_and_state`・`check_mirrors_reports_problem` |
| M7 残す数を 1 つ減らす | `select_prunable_*`（5）・`prune_old_mirrors_deletes_and_protects_main_pins` |
| M8 protected を無視する | `select_prunable_keeps_protected_even_if_old`・`prune_old_mirrors_deletes_and_protects_main_pins` |
| M9 公開日時の古い順に並べる | `select_prunable_keeps_newest_three_per_component`・`select_prunable_keeps_protected_even_if_old`・`select_prunable_orders_by_published_at_not_name`・`prune_old_mirrors_deletes_and_protects_main_pins`・`prune_old_mirrors_delete_failure_is_warning` |
| M10 main の pins を守らない | `prune_old_mirrors_deletes_and_protects_main_pins` |
| M11 ミラーの URL の判定でタグの形を見ない | `is_mirror_url_rejects_others` |
| M12 内容 id の桁数を 7〜9 で受ける | `parse_mirror_tag_rejects_other_forms`・`is_mirror_url_rejects_others` |
| M13 内容 id を名前順でなくつなぐ | `content_id_multiple_assets_hashes_shas_in_name_order` |
| M14 repair でなくても壊れたアセットを置き直す | `ensure_mirrored_fails_on_broken_asset_without_repair`・`mirror_unmirrored_broken_asset_without_repair_fails` |
| M15 arm64 の古さの検査で url と比べる | `check_arm64_compares_upstream_url_after_mirroring`・`check_arm64_upstream_url_differing_from_page_is_stale`・`real_pins_json_arm64_matches_fixture_page` |
| M16 arm64 の digest も台帳と比べる | `check_mirrors_arm64_does_not_compare_digest_with_binary_sha`・`check_mirrors_ok`・`check_mirrors_reports_problem` |
| M17 mac の取得物を台帳と照合しない | `mirror_unmirrored_fails_on_ledger_mismatch` |
| M18 トークンをどこにでも付ける | `http_json_sends_token_only_to_github_api` |
| M19 削除を main 以外でもする | `main_does_not_prune_elsewhere` |
| M20 Retry-After の閾値を「以上」にする | `retry_after_at_limit_still_retries`・`throttle_wait_cap_applies_to_http_date` |
| M21 閾値を超えても取り直す | `retry_after_over_limit_gives_up_immediately`・`over_limit_on_later_attempt_gives_up_then` |
| M22 取得前の版の揃いを見ない | `btbn_linux_arch_version_mismatch_raises` |
| M23 ワークフローの contents を read にする | `workflow_can_write_contents` |
| M24 GH_TOKEN をジョブ全体の env にも載せる | `github_token_is_not_exposed_to_whole_job` |
| M25 読めない Retry-After でも諦める | `retry_after_unreadable_does_not_give_up` ほか 10（`retry_after_unparseable_uses_default`・`throttle_default_waits` など既存の 429 / 503 のテスト） |
| M26 GH_TOKEN が無くてもトークンを付ける | `http_json_without_token_sends_no_auth` |
| M27 注釈付きタグを辿らない | `btbn_build_commit_annotated_tag_is_dereferenced` |
| M28 commit でない object も受ける | `btbn_build_commit_rejects_unexpected` |
| M29 ビルドスクリプトをタグで示す | `mirror_body_btbn_names_license_upstream_source_and_sha`・`mirror_body_btbn_without_commit_has_no_expiring_link`・`btbn_new_tag_version_refetches_and_mirrors_both`・`mirror_unmirrored_recreated_btbn_release_names_commit` |
| M30 作り直しで commit を引かない | `mirror_unmirrored_recreated_btbn_release_names_commit`・`mirror_unmirrored_recreate_stops_when_commit_unreadable`・`mirror_unmirrored_recreate_stops_when_autobuild_tag_unknown` |
| M31 commit を引けなくても黙って作る | `mirror_unmirrored_recreate_stops_when_commit_unreadable` |
| M32 Release があっても commit を引く | `mirror_unmirrored_existing_btbn_release_does_not_ask_commit`・`mirror_unmirrored_repairs_btbn_mirror_from_upstream`・`mirror_unmirrored_broken_asset_without_repair_fails` |
| M33 タグを決められなくても黙って作る | `mirror_unmirrored_recreate_stops_when_autobuild_tag_unknown` |

## 評価ゲート（evaluator）の指摘と閉じ方

1 回目（HEAD `d501385`）: FAIL、[欠陥] 2 件・[証跡・文言] 5 項目。

| 区分 | 指摘 | 閉じ方 | 証跡 |
|---|---|---|---|
| 欠陥 1 | 守りのテスト 4 本（`workflow_can_write_contents`・`github_token_is_not_exposed_to_whole_job`・`retry_after_unreadable_does_not_give_up`・`http_json_without_token_sends_no_auth`）の red が無い | この PR で直した（変異 M23〜M26） | 上の変異の表（記録時は `ab71e1f`、今は `a17b0d1` で取り直し） |
| 欠陥 2 | BtbN の本文のビルドスクリプトのリンクが autobuild タグ（約 2 週間で消える） | ユーザー確認で commit のリンクに替えた。既にある win・linux の 2 つの Release の本文も `gh release edit` で書き直した（ビルドスクリプトの行は `…/tree/c749f2e6531ef8ff4b83c5babe7af739d5243aa6 （autobuild タグ autobuild-2026-11-30-12-45）`） | `64998c3`・`ab71e1f`。テストの red: `d501385` で 9 failed（`mirror_body_btbn_*` 2・`btbn_build_commit_*` 5・`btbn_new_tag_version_refetches_and_mirrors_both` 2）。変異 M27〜M29 |
| 証跡 1 | C7 のドライランが未記録 | この PR で直した | 上の「ドライランの記録」 |
| 証跡 2 | research §4 が未更新・C12 の docs-check が「未」 | この PR で直した | research §4 の表、C12 の行 |
| 証跡 3 | 変異の記録が古いコミットのもの | この PR で直した（全部を `ab71e1f` で取り直し、その後 `a17b0d1` で再度取り直した） | 上の変異の表 |
| 証跡 4 | arm64 の限定句の欠け（build.md の復旧の手順・タスクメモ・ワークフローのコメント） | この PR で直した | build.md の復旧の手順、C13 の行・設計の `check_mirrors`、update-binaries.yml の最後のステップの前のコメント |
| 証跡 5 | 初回の移行の記録が粗い | この PR で直した | 上の「初回の移行の記録」（時刻・動いたコードと `a8ff295` の違い） |

2 回目（HEAD `a5be68d`）: FAIL、[欠陥] 1 件・[証跡・文言] 1 件。前回の 7 項目はすべて閉じていると確認された。

| 区分 | 指摘 | 閉じ方 | 証跡 |
|---|---|---|---|
| 欠陥 1 | 復旧で BtbN の Release を作り直す経路（`_btbn_commit_for_new_release`）にテストが無い。commit を引けないと黙って commit 無しの本文で作る | テストを足し、引けなければ止めるように直した（週次の経路と同じ扱い。この fallback は設計外で足したもので、仕様の「失敗の扱い」に揃えた） | `a17b0d1`、上の変異 M30〜M32。テストの red: `a5be68d` で `mirror_unmirrored_recreate_stops_when_commit_unreadable` が FAILED（他の 2 本は守りで、変異で red を示した） |
| 証跡 1 | arm64 の限定句の欠け（タスクメモの「実装時の判断」・ワークフローのコメント） | この PR で直した | 「実装時の判断」の壊れたアセットの行、update-binaries.yml の最後のステップの前のコメント |

3 回目（HEAD `baa3bd8`）: FAIL、[欠陥] 1 件・[証跡・文言] 1 件。2 回目の 2 項目は閉じていると確認された（欠陥 1 は主な経路で）。要判断は無し（止める扱いは仕様の「失敗の扱い」とユーザー確認の「本文は commit で示す」から決まる、との評価）。

| 区分 | 指摘 | 閉じ方 | 証跡 |
|---|---|---|---|
| 欠陥 1 | autobuild タグを 1 つに決められないときに止める分岐（`_btbn_commit_for_new_release` の `len(tags) != 1`）を検出するテストが無い | テスト `mirror_unmirrored_recreate_stops_when_autobuild_tag_unknown` を足した（実装は既に止める形なので、守りのテスト。red は変異 M33 で示した） | `58f1bc7`、上の変異 M33 |
| 証跡 1 | テストの docstring（`mirror_body_btbn_without_commit_has_no_expiring_link`）が古い | この PR で直した（関数の契約を述べる文に） | `58f1bc7` |

## 訂正ログ

| 日付 | 誤って書いたこと | 正しくは | 原因と再発防止 |
|---|---|---|---|

## 次にやること

- 完了（evaluator 4 巡目で PASS。PR #421 で archive へ移動）
- マージ後: 週次の `update-binaries.yml` の最初の実行で、ミラーの点検が警告なしで通ること・BtbN のタグの版が同じなら取得しないこと・main での古いミラーの削除（4 版目ができるまでは消すものが無い）をログで確かめる

訂正ログ: 0 件
