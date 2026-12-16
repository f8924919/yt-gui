# macOS arm64 の ffmpeg の入手元を osxexperts.net から切り替える

> Issue: [#430](https://github.com/f8924919/yt-gui/issues/430)
> ステータス: 完了（PR #432。C5 はマージ後に main で確かめた）
> ブランチ: `feature/430-arm64-ffmpeg-source`
> 基点: `90126c1`

受け入れ条件の正本は Issue（2026-12-16 に criteria-review を経て C1〜C12 に確定。同日 C3 (f)・(i) を直し、design-review を受けて C3・C4・C6・C7・C8 を補い C13 を足した。Issue のコメント参照）。設計の正本は [build.md](../../build.md)「macOS arm64 の自動追従と署名の確認」、入手元の根拠は [research/binary-supply-chain.md](../../research/binary-supply-chain.md) §5 の 2026-12-16 の追記。前のタスクは [#412](412-arm64-pin-staleness.md)・[#419](419-mirror-binaries-release.md)。

## 進捗

- [x] C1 入手元の根拠 — 証跡: research の「追記（2026-12-16・#430）」。Windows で読んだ値に加え、macOS の実物（`codesign -dv` は run 49719152467、`otool -l` は run 49720321336）の行を引用
- [x] C2 ピンの差し替え — 証跡: 下の「ミラーの作成とピンの差し替え」。`3a6a32c`
- [x] C3 自動追従 — 証跡: `tests/test_refresh_pins.py` の `test_arm64_*`・`test_run_*`。run()・main() を通すテスト（`test_run_takes_arm64_into_a_copy_and_reports_it_first`・`test_run_takes_arm64_version_up`・`test_main_writes_pins_json_when_arm64_is_taken`）で arm64 のエントリ全体と PR 本文の行を期待値で比べる（`50c2af9`）。実物の配布元に対して書き込みなしで 1 回実行し「変更なし」（下の記録）
- [x] C4 失敗の扱い — 証跡: 原因 29 種（`_FAIL_CASES`。接続失敗・タイムアウト・zip の取得の失敗を含む）ごとの警告文の全文の表 `_FAIL_REASONS` で、`test_arm64_failure_skips_arm64_with_one_single_line_alert`・`test_run_each_arm64_failure_writes_its_alert_and_still_refreshes`（(1)(2)）・`test_run_each_arm64_failure_alert_survives_refresh_failure`（(3)）。取り直しは `test_arm64_connection_failure_is_retried_then_alerted`（`50c2af9`・`68d88c3`・`b5f9912`）・`tests/test_update_binaries_workflow.py`（ステップ名 `Fail if pins need attention`）
- [x] C5 osxexperts に依存しない — 証跡: 検査・フィクスチャ・テストは削除済み（`408e8c9`）。通信先は `test_run_talks_only_to_martin_riedl`。grep の結果は PR #432 の本文（`scripts/`・`.github/`・`bin/pins.json` は 0 件、`tests/` の 6 行は「含まない」の assert）。マージ後に main で `workflow_dispatch` した update-binaries（run 49728517538・`0e9fb94`）が success。arm64 は `ffmpeg-mac arm64: 9.1（1795207104_9.1。変更なし・martin-riedl.de）`、警告 0 件、ピンの差分なしで PR は作られなかった
- [x] C6 ミラーの点検の分岐 — 証跡: `_verify_of` と 3 か所。`test_verify_of_*`・`test_check_mirrors_*verify*`・`test_mirror_unmirrored_*verify*`・`test_mirror_unmirrored_arm64_zip_*`。変異 5a〜5c
- [x] C7 ビルドの取得 — 証跡: `test_mac_arm64_zip_verify_*`・`test_mac_arm64_unknown_verify_fails_before_any_download`・既存の `verify: binary` のテスト。変異 5d
- [x] C8 署名の確認とスモーク — 証跡: `tests/test_check_mac_ffmpeg.py`・`tests/test_release_workflow.py`。リリースのドライラン run 49719152467 の macos-latest arm64 で全検査が通過（下の記録）。`otool -l` の実物は run 49720321336（`test_real_otool_build_version_passes_minos_check`）。ad-hoc の対照は PR #432 の check-mac-ffmpeg（run 49725999678・`4f06bdb`）で「`[check] 対照: ad-hoc の署名は弾かれた（adhoc-ffmpeg: 署名が要件を満たさない（test-requirement: code failed to satisfy specified code requirement(s)））`」（下の記録）
- [x] C9 GPL の対応ソースの案内 — 証跡: `test_third_party_notices_ffmpeg_mac_arm64_points_to_martin_riedl`・`test_mirror_body_mac_arm64_points_to_martin_riedl`。実物のミラー `bin-ffmpeg-mac-arm64-9.1-71a65bb5` の本文も同じ
- [x] C10 PR 本文のまとめ — 証跡: `test_build_summary_arm64_alert_guidance_points_to_martin_riedl`・`test_build_summary_footer_without_alerts`（行単位の一致で比べる）、他の `test_build_summary_*`（部分一致）・`refresh_ffmpeg_mac` の `arm_note` のテスト
- [x] C11 docs — 証跡: build.md・research は設計として更新済み。grep の結果は PR #432 の本文（古い見出しは 0 件、osxexperts の残りはどれも経緯）
- [x] C12 測定器の証跡 — 証跡: 下の「証跡」の変異 → red の表（`b5f9912` で 44 個）・対象の列挙（下の「対象の列挙」）・実物との突き合わせ（`test_arm64_takes_real_martin_riedl_responses`・`test_real_pins_json_arm64_matches_martin_riedl_fixtures`・`test_real_codesign_dv_output_passes_signature_check`）
- [x] C13 PR での確認 — 証跡: `tests/test_check_mac_ffmpeg_workflow.py`。PR #432 で check-mac-ffmpeg が走り green（run 49725999678・`4f06bdb`。下の記録）

## 設計（2026-12-16。ユーザー確認と主エージェントの決定）

- ユーザー確認（4 点）: 追従は自動・ビルド単位、取得・照合できないときは警告にして他のピンは続ける、署名は macOS arm64 のビルドで確かめる、署名は `pins.json` を変える PR でも確かめる（design-review の指摘を受けて。リリースのビルドだけだとタグの push の後に止まる）
- 主エージェントの決定: ピンの `version` は `9.1` の形・ID は `upstream_url` で持つ、巻き戻しは警告、`--mirror-only` では追わない、直近 3 版はタグ単位のまま、GPL の案内は FFmpeg のタグとビルドスクリプトのリポジトリ、公証は確かめない
- design-review（2026-12-16）を受けた主エージェントの決定: `run()` では arm64 だけ差し替えた pins の写しを `refresh_pins()` に渡し、arm64 の変更は `run()` で足す（もとの dict を書き換えない）／arm64 の追従の中の例外はミラーの失敗も含めてすべて警告（#419 の例外）／`verify` は `_mirror_groups` から渡し、キーが無ければ `zip`、未知の値は例外（`check_mirrors` の try の外で）／署名は要件式（`-R`）で Apple の鎖と Team ID を縛る／arch と minos の検査を足す／`ass=` は字幕ありとなしの `framemd5` の違いと stderr の fontconfig の警告で見る／`.sha256` は版ごとの URL の隣から取り、一時的な失敗は取り直す／zip は `_download_verified`／ピンの形が違う・版が下がるときは警告／ffmpeg と ffprobe の食い違いは 1 回だけ読み直す／osxexperts の塊の中の `_PAGE_RETRY_WAITS`・`_is_transient`・`_RERUN_HINT`・`_write_alerts`・`_same_version` は残す
- 見送り（限定として docs に書いた）: ランナーから `.sha256` と zip を取る経路は、新しいビルドが出た週に初めて通る（ピン更新のワークフローは PR の作成先が main に固定で、ブランチから試せない）
- 実装の形（設計の正本は build.md）:
  - `scripts/refresh_pins.py`: osxexperts の検査（`_parse_osxexperts_arm64`・`check_ffmpeg_mac_arm64`・関連の定数と補助）を外し、arm64 の追従（リダイレクトの読み取り → `.sha256` → 取得 → 照合 → `_ensure_mirrored` → エントリの書き換え）を足す。`run()` で `refresh_pins()` より先に呼び、警告を先に書く。ミラーの点検の 3 か所（`mirror_unmirrored` の digest・展開後の照合、`check_mirrors` の digest）をピンの `verify` で分ける。`_mirror_body` の arm64 のソースの案内、`_build_summary`・`arm_note` の文言を直す
  - `scripts/check_mac_ffmpeg.py`（新規）: 署名の確認（`codesign --verify --strict`・`TeamIdentifier=`）とスモーク。`codesign` と ffmpeg の呼び出しは差し替えられる形にする
  - `bin/pins.json`: arm64 に `team_id` を足し、`verify: zip`・martin-riedl.de の 9.1 に差し替える（ミラーはユーザーの了承の後）
  - `scripts/download_binaries.py`: `THIRD-PARTY-NOTICES` の `distribution` を直す（arm64 は `verify: zip` の経路にそのまま乗る見込み）
  - `.github/workflows/release.yml`: macOS arm64 だけ、取得の直後・PyInstaller の前に `check_mac_ffmpeg.py` を実行する
  - `.github/workflows/update-binaries.yml`: 失敗のステップの名前を「Fail if pins need attention」にし、コメントを直す
  - `.github/workflows/check-mac-ffmpeg.yml`（新規）: `pins.json` 等を変える PR と `workflow_dispatch` で、macos-latest でミラーから取得して `check_mac_ffmpeg.py` を実行する
  - テストの新規ファイル: `tests/test_check_mac_ffmpeg.py`・release.yml と check-mac-ffmpeg.yml の構造のテスト
  - テスト: osxexperts のフィクスチャと検査のテストを外し、上の各条件のテストを足す。実物との突き合わせのフィクスチャ（`.sha256` の中身・リダイレクトの `Location`・macOS の `codesign -dv` の出力）を `tests/data/` に置く

## 調査の記録（2026-12-16）

- martin-riedl.de の実測（版ごとの URL が残る・リダイレクト・`.sha256`・zip の中身・Team ID・minos・構成）は research の追記と Issue の「入手元」節
- `Location` の実物は相対パス（`/download/macos/arm64/1795207104_9.1/ffmpeg.zip`）
- 対応 OS との整合: アプリは macOS 12 以上（`docs/spec/overview.md:50`）。osxexperts 版は minos 13.0 で食い違っていた。martin-riedl.de 版は 12.0

## ミラーの作成とピンの差し替え（2026-12-16）

- ユーザーの了承: 「作ってOK」（2026-12-16、このセッションのチャット）
- Release の作成 2026-12-16T03:32:07Z・公開 2026-12-16T04:31:40Z（`gh api` の `created_at`・`published_at`）
- `bin/pins.json` の arm64 を、版ごとの URL `https://ffmpeg.martin-riedl.de/download/macos/arm64/1795207104_9.1/{ffmpeg,ffprobe}.zip` と、配布元の `.sha256` の値に差し替えた。
  - ffmpeg.zip: `1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1`
  - ffprobe.zip: `6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd`
- 手元で `uv run python scripts/refresh_pins.py --mirror-only` を実行した。
  - 結果の行: `mac-arm64 9.1: ミラーした（bin-ffmpeg-mac-arm64-9.1-71a65bb5。台帳の sha256 と照合）`
  - 他のコンポーネントは「変更なし」
- `gh api .../releases/tags/bin-ffmpeg-mac-arm64-9.1-71a65bb5` の結果:
  - prerelease で、下書きではない。
  - アセット 2 件の `digest` が上の値と一致し、`state` は `uploaded`（ffmpeg.zip 28623086 バイト・ffprobe.zip 28541295 バイト）。
- 旧ミラー `bin-ffmpeg-mac-arm64-9.1-b7f34412`（osxexperts 由来）は消していない。
- コミット `3a6a32c`。差し替え前のピンで `test_real_pins_json_arm64_matches_martin_riedl_fixtures` が `assert 'binary' == 'zip'` で落ちることを確かめた（ピンを一時的に `HEAD` の版に戻して実行し、戻した）。

## 実物での確認（2026-12-16）

- **配布元への追従を書き込みなしで実行**: 実物のピンで `refresh_ffmpeg_mac_arm64` を呼んだ。ミラーにはどの属性に触れても例外にする偽物を渡した。
  - 結果は `ffmpeg-mac arm64: 9.1（1795207104_9.1。変更なし・martin-riedl.de）`、警告なし。
- **リリースのドライラン**（`gh workflow run release.yml --ref feature/430-arm64-ffmpeg-source`。run 49719152467・`3a6a32c`）: 全ジョブが success。tag と release は skipped。
  - macos-latest arm64 の `check_mac_ffmpeg.py` のログ:
    - 署名 OK（`TeamIdentifier=KU3N25YGLU`、Authority は Developer ID Application: Martin Riedl (KU3N25YGLU) → Developer ID Certification Authority → Apple Root CA）。
    - arm64 のみ、minos 12.0（ffmpeg・ffprobe とも）。
    - スモークは version・mp4・mp3・flac・ass のすべてが OK。
    - `fontselect: (Hiragino Sans, 400, 0) -> /System/Library/Fonts/ヒラギノ角ゴシック W4.ttc, -1, HiraginoSans-W4`
  - `codesign -dv` の行をフィクスチャ `tests/data/martin_riedl_arm64_9.1/codesign_dv_*.txt` に保存した（ログの接頭辞を除いた行そのもの）。
- **PR #432 の check-mac-ffmpeg**（run 49725999678・`4f06bdb`・job 153180544131）: success。ミラーから取得し、ffmpeg・ffprobe とも署名 OK（`TeamIdentifier=KU3N25YGLU`、Authority は Martin Riedl → Developer ID Certification Authority → Apple Root CA）・arm64 のみ・minos 12.0。対照の行は上の C8 のとおりで、スモークは version・mp4・mp3・flac・ass が OK、最後に `[check] すべて OK`。
- **2 回目のリリースのドライラン**（run 49720321336・`635fa3e`）: 全ジョブが success。`otool -l` の `LC_BUILD_VERSION` の塊（`minos 12.0`・`sdk 12.3`）を `tests/data/martin_riedl_arm64_9.1/otool_l_build_version_*.txt` に保存した。

## 証跡（2026-12-16）

### 実装前の red（テスト先行。基点 `2f261b4`）

`implementer` 2 本の報告にある実際の出力。数は pytest の集計行。

- A（`refresh_pins`・`download_binaries`・`update-binaries.yml`）: `77 failed, 257 passed, 9 errors`。
  - 新しい名前が無いことでの AttributeError が多い（`_MR_LATEST` で 52 本）。
  - 狙った検査で落ちたもの:
    - 未知の `verify` の `DID NOT RAISE ValueError`（3 本）
    - arm64 の zip 照合の `BadZipFile`（3 本）
    - `DID NOT RAISE PinConfigError`（1 本）
    - NOTICES・ミラーの本文・`arm_note`・まとめの文言の不一致
    - 「Fail if pins need attention」のステップが無い（9 ERROR）
  - 実装前から通っていたもの（特性の確認）: D1・D2・V2・V3・警告なしのまとめ・ミラーのヒントが付かない警告。
- B（`check_mac_ffmpeg`・ワークフロー）:
  - `tests/test_check_mac_ffmpeg.py` は収集時に `FileNotFoundError`（スクリプトが無い）。
  - `tests/test_release_workflow.py` は 2 件が `assert 0 == 1`（ステップが無い）。
  - `tests/test_check_mac_ffmpeg_workflow.py` は 6 件が setup で `FileNotFoundError`。

### 実装後

コミット `408e8c9`（実装）と `5bdc19b`（変異で生き残った 2 つを落とすテスト）。全体の `uv run pytest -q -rs` は `1312 passed`、ruff・format・mypy は通過（408e8c9 の時点で主エージェントが実行）。

### 変異 → red（C12）

方法:
- ハーネスは scratchpad の使い捨てのスクリプト。各変異では、対象の 1 か所がちょうど 1 回現れることを確かめてから置き換え、該当のテストファイルを pytest で流す。
- 流した後は `git checkout --` で戻し、`git diff --quiet` で戻ったことを確かめる。
- 当たらない・収集 0 件・戻せないときは止める。
- 経緯: 最初の回は 7a で「対象 0 件」で止まった（CRLF の作業コピーのため。LF に直して最初からやり直した）。`5bdc19b` の前の回では 3b（`_fetch_verified` から照合を外す）と 1b の片方（`pin_other_host`）が生き残り、テストを足して閉じた。`f48d549` で N1〜N4 を足した。評価ゲート 1 巡目の指摘（下の巡回表）を受けて、接続失敗の経路 C1〜C3 を足し、検出器の変わった後の `HEAD` で全部をやり直した。2 巡目の指摘で zip の取得の失敗の Z1〜Z3 を足した。Z2（zip の照合の `except` を `Exception` に広げる）は `856bafe` で生き残り、取得でも照合でもない失敗のケース（`zip_local_error`）を足して `b5f9912` で閉じた。

下の表は `b5f9912` での結果で、44 個すべてが red、どれも狙ったテストを含む。無変異の green は先に確かめた（各ファイルの passed: check_mac_ffmpeg 65・そのワークフロー 7・download_binaries 91・refresh_pins 302・release 3）。

壊す前のコミット: `b5f9912`

| # | 観点 | ファイル | 結果 | 落ちたテスト | 狙ったテストを含む |
|---|---|---|---|---|---|
| 1a | (1) ピンと最新の比較 | `scripts/refresh_pins.py` | red（50 件） | test_arm64_new_build_same_version_is_taken, test_arm64_new_version_is_taken, test_arm64_versions_are_compared_numerically, test_arm64_mismatch_resolved_by_one_reread, test_arm64_failure_skips_arm64_with_one_single_line_alert[draft_mirror], test_arm64_failure_skips_arm64_with_one_single_line_alert[rollback] ほか 44 件 | ○ |
| 1b | (1) ピンの upstream_url の形 | `scripts/refresh_pins.py` | red（6 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[pin_relative], test_arm64_failure_skips_arm64_with_one_single_line_alert[pin_tool_swapped], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[pin_relative], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[pin_tool_swapped], test_run_each_arm64_failure_alert_survives_refresh_failure[pin_relative], test_run_each_arm64_failure_alert_survives_refresh_failure[pin_tool_swapped] | ○ |
| 1c | (1) Location の完全一致 | `scripts/refresh_pins.py` | red（7 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[other_host], test_arm64_failure_skips_arm64_with_one_single_line_alert[protocol_relative], test_arm64_alert_hides_location_but_keeps_state, test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[other_host], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[protocol_relative], test_run_each_arm64_failure_alert_survives_refresh_failure[other_host] ほか 1 件 | ○ |
| 1d | (1) Location のツール名 | `scripts/refresh_pins.py` | red（3 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[other_tool], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[other_tool], test_run_each_arm64_failure_alert_survives_refresh_failure[other_tool] | ○ |
| 2 | (2) ffmpeg と ffprobe の食い違い | `scripts/refresh_pins.py` | red（5 件） | test_arm64_mismatch_unresolved_is_skipped, test_arm64_mismatch_resolved_by_one_reread, test_arm64_failure_skips_arm64_with_one_single_line_alert[unresolved], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[unresolved], test_run_each_arm64_failure_alert_survives_refresh_failure[unresolved] | ○ |
| 3a | (3) .sha256 のファイル名 | `scripts/refresh_pins.py` | red（3 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[sha_file_wrong_name], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[sha_file_wrong_name], test_run_each_arm64_failure_alert_survives_refresh_failure[sha_file_wrong_name] | ○ |
| 3b | (3) zip の照合（_fetch_verified） | `scripts/refresh_pins.py` | red（1 件） | test_fetch_verified_checks_sha256_of_the_download | ○ |
| 3c | (3) 照合に渡す期待値 | `scripts/refresh_pins.py` | red（18 件） | test_arm64_new_build_same_version_is_taken, test_arm64_new_version_is_taken, test_arm64_versions_are_compared_numerically, test_arm64_mismatch_resolved_by_one_reread, test_arm64_accepts_absolute_location, test_arm64_failure_skips_arm64_with_one_single_line_alert[draft_mirror] ほか 12 件 | ○ |
| 4a | (4) 巻き戻し | `scripts/refresh_pins.py` | red（4 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[rollback], test_arm64_rollback_alert_says_so, test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[rollback], test_run_each_arm64_failure_alert_survives_refresh_failure[rollback] | ○ |
| 4b | (4) 版の後退 | `scripts/refresh_pins.py` | red（4 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[version_down], test_arm64_version_down_fetches_nothing, test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[version_down], test_run_each_arm64_failure_alert_survives_refresh_failure[version_down] | ○ |
| 4c | (4) 同じ ID で別の版 | `scripts/refresh_pins.py` | red（3 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[same_id_other_version], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[same_id_other_version], test_run_each_arm64_failure_alert_survives_refresh_failure[same_id_other_version] | ○ |
| 5a | (5) 未知の verify | `scripts/refresh_pins.py` | red（4 件） | test_verify_of_rejects_unknown_value, test_check_mirrors_unknown_verify_raises_instead_of_alerting, test_check_mirrors_unknown_verify_raises_even_if_unmirrored, test_mirror_unmirrored_unknown_verify_raises | ○ |
| 5b | (5) check_mirrors の分岐 | `scripts/refresh_pins.py` | red（3 件） | test_check_mirrors_arm64_zip_compares_digest, test_check_mirrors_unknown_verify_raises_instead_of_alerting, test_check_mirrors_unknown_verify_raises_even_if_unmirrored | ○ |
| 5c | (5) mirror_unmirrored の分岐 | `scripts/refresh_pins.py` | red（3 件） | test_check_mirrors_arm64_zip_compares_digest, test_mirror_unmirrored_arm64_zip_checks_zip_sha, test_mirror_unmirrored_arm64_zip_mismatch_fails | ○ |
| 5d | (5) 取得側の未知の verify | `scripts/download_binaries.py` | red（1 件） | test_mac_arm64_unknown_verify_fails_before_any_download | ○ |
| 6a | (6) arm64 の警告を加える | `scripts/refresh_pins.py` | red（61 件） | test_run_follows_arm64_then_checks_mirrors_then_writes_alerts_then_refreshes, test_run_arm64_failure_writes_alert_and_still_refreshes, test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[connection_failed], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[draft_mirror], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[http_503_exhausted], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[no_location] ほか 55 件 | ○ |
| 6b | (6) 失敗を警告に変える | `scripts/refresh_pins.py` | red（96 件） | test_arm64_mismatch_unresolved_is_skipped, test_arm64_failure_skips_arm64_with_one_single_line_alert[connection_failed], test_arm64_failure_skips_arm64_with_one_single_line_alert[http_503_exhausted], test_arm64_failure_skips_arm64_with_one_single_line_alert[no_location], test_arm64_failure_skips_arm64_with_one_single_line_alert[other_arch], test_arm64_failure_skips_arm64_with_one_single_line_alert[other_host] ほか 90 件 | ○ |
| 6c | (6) 警告を再ピンより先に書く | `scripts/refresh_pins.py` | red（64 件） | test_run_follows_arm64_then_checks_mirrors_then_writes_alerts_then_refreshes, test_run_writes_empty_alerts_file_when_no_alerts, test_run_arm64_failure_writes_alert_and_still_refreshes, test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[connection_failed], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[draft_mirror], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[http_503_exhausted] ほか 58 件 | ○ |
| 6d | (6) 取り込んだ arm64 を再ピンへ渡す | `scripts/refresh_pins.py` | red（3 件） | test_run_takes_arm64_into_a_copy_and_reports_it_first, test_run_takes_arm64_version_up, test_main_writes_pins_json_when_arm64_is_taken | ○ |
| 7a | (7) 要件式の Team ID | `scripts/check_mac_ffmpeg.py` | red（3 件） | test_k4_requirement_expression[KU3N25YGLU], test_k4_requirement_expression[ABCDE12345], test_negative_control_passes_when_adhoc_copy_is_rejected | ○ |
| 7b | (7) Team ID の照合 | `scripts/check_mac_ffmpeg.py` | red（3 件） | test_k5_team_identifier_mismatch[other], test_real_codesign_dv_output_passes_signature_check[ffmpeg], test_real_codesign_dv_output_passes_signature_check[ffprobe] | ○ |
| 7c | (7) Team ID は stderr から | `scripts/check_mac_ffmpeg.py` | red（1 件） | test_k6_team_identifier_only_on_stdout_is_not_enough | ○ |
| 7d | (7) codesign --verify の失敗 | `scripts/check_mac_ffmpeg.py` | red（1 件） | test_k3_verify_failure | ○ |
| 8a | (8) コーデックの違い | `scripts/check_mac_ffmpeg.py` | red（3 件） | test_k11_wrong_codec[mp4-mpeg4\naac\n-\u30b3\u30fc\u30c7\u30c3\u30af\u304c, test_k11_wrong_codec[mp3-mp2\n-\u30b3\u30fc\u30c7\u30c3\u30af\u304c, test_k11_wrong_codec[flac-pcm_s16le\n-\u30b3\u30fc\u30c7\u30c3\u30af\u304c | ○ |
| 8b | (8) 変換の失敗 | `scripts/check_mac_ffmpeg.py` | red（7 件） | test_k10_version_step[nonzero], test_k11_probe_failure_is_reported, test_k12_conversion_failure[mp4-mp4], test_k12_conversion_failure[mp3-mp3], test_k12_conversion_failure[flac-flac], test_k12_conversion_failure[ass_sub-ass] ほか 1 件 | ○ |
| 8c | (8) ass= の描画の有無 | `scripts/check_mac_ffmpeg.py` | red（2 件） | test_k13_same_frames_means_no_subtitle, test_k13_comment_lines_do_not_count_as_difference | ○ |
| 8d | (8) 書体の解決の失敗 | `scripts/check_mac_ffmpeg.py` | red（3 件） | test_k14_font_trouble_fails[fontconfig], test_k14_font_trouble_fails[fontselect_failed], test_k14_font_trouble_fails[mixed] | ○ |
| 8e | (8) -version | `scripts/check_mac_ffmpeg.py` | red（1 件） | test_k10_version_step[no_banner] | ○ |
| 9a | (9) arm64 のみ | `scripts/check_mac_ffmpeg.py` | red（2 件） | test_k7_not_arm64_only[universal], test_k7_not_arm64_only[x86_64] | ○ |
| 9b | (9) minos の上限 | `scripts/check_mac_ffmpeg.py` | red（5 件） | test_k9_minos_above_floor_or_unreadable[13.0], test_k9_minos_above_floor_or_unreadable[12.1], test_k9_minos_above_floor_or_unreadable[12.0.1], test_real_otool_build_version_passes_minos_check[ffmpeg], test_real_otool_build_version_passes_minos_check[ffprobe] | ○ |
| 9c | (9) LC_BUILD_VERSION の後の minos | `scripts/check_mac_ffmpeg.py` | red（2 件） | test_k18_parse_minos_ignores_lines_before_build_version, test_k18_parse_minos_requires_exact_cmd_line | ○ |
| 9d | (9) ランナーの arch | `scripts/check_mac_ffmpeg.py` | red（2 件） | test_k2_non_arm64_runner_fails_before_anything[x86_64], test_k2_non_arm64_runner_fails_before_anything[AMD64] | ○ |
| W1 | (8) release.yml の arm64 限定 | `.github/workflows/release.yml` | red（1 件） | test_check_step_runs_only_on_macos_arm64 | ○ |
| W2 | (8) PR の確認は取得してから | `.github/workflows/check-mac-ffmpeg.yml` | red（1 件） | test_check_step_downloads_and_comes_after_uv_sync | ○ |
| N1 | (7) 対照: コピーが通ったら失敗 | `scripts/check_mac_ffmpeg.py` | red（1 件） | test_negative_control_fails_when_adhoc_copy_passes | ○ |
| N2 | (7) 対照: ad-hoc の署名の失敗 | `scripts/check_mac_ffmpeg.py` | red（1 件） | test_negative_control_fails_when_adhoc_signing_fails | ○ |
| N3 | (7) PR で対照を走らせる | `.github/workflows/check-mac-ffmpeg.yml` | red（1 件） | test_check_step_runs_negative_control | ○ |
| N4 | (9) otool の塊の終わり | `scripts/check_mac_ffmpeg.py` | red（1 件） | test_build_version_block_is_the_load_command_only | ○ |
| C1 | (6) 接続失敗の警告 | `scripts/refresh_pins.py` | red（8 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[connection_failed], test_arm64_failure_skips_arm64_with_one_single_line_alert[timeout], test_arm64_connection_failure_is_retried_then_alerted[connection_failed], test_arm64_connection_failure_is_retried_then_alerted[timeout], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[connection_failed], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[timeout] ほか 2 件 | ○ |
| C2 | (6) 接続失敗の取り直し（_is_transient） | `scripts/refresh_pins.py` | red（2 件） | test_arm64_connection_failure_is_retried_then_alerted[connection_failed], test_arm64_connection_failure_is_retried_then_alerted[timeout] | ○ |
| C3 | (6) 問い合わせの HTTP の失敗の文言 | `scripts/refresh_pins.py` | red（6 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[http_503_exhausted], test_arm64_gives_up_after_transient_failures, test_arm64_permanent_failure_is_not_retried, test_run_arm64_failure_writes_alert_and_still_refreshes, test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[http_503_exhausted], test_run_each_arm64_failure_alert_survives_refresh_failure[http_503_exhausted] | ○ |
| Z1 | (6) zip の取得の HTTP の失敗 | `scripts/refresh_pins.py` | red（3 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[zip_http_404], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[zip_http_404], test_run_each_arm64_failure_alert_survives_refresh_failure[zip_http_404] | ○ |
| Z2 | (6) zip の照合の失敗と取得の失敗を分ける | `scripts/refresh_pins.py` | red（3 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[zip_local_error], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[zip_local_error], test_run_each_arm64_failure_alert_survives_refresh_failure[zip_local_error] | ○ |
| Z3 | (6) zip の取得の接続失敗 | `scripts/refresh_pins.py` | red（3 件） | test_arm64_failure_skips_arm64_with_one_single_line_alert[zip_connection_failed], test_run_each_arm64_failure_writes_its_alert_and_still_refreshes[zip_connection_failed], test_run_each_arm64_failure_alert_survives_refresh_failure[zip_connection_failed] | ○ |

#### PR の CodeQL への対応（`24ca090`）

PR #432 の CodeQL が、テストの `"https://ffmpeg.martin-riedl.de/" in text` を `py/incomplete-url-substring-sanitization`（high）として 2 件報告した（`tests/test_download_binaries.py:1073`・`tests/test_refresh_pins.py:1764`）。URL の検証ではなく本文の中身の確認なので誤検知だが、比べ方を行・区切り単位の全文に強めて消した（C9 のテスト）。壊す前のコミット `24ca090` で、ビルドスクリプトの URL を変える変異と配布元の URL の前に別のホストを足す変異を、`download_binaries.py`・`refresh_pins.py` のそれぞれに掛け、4 つとも対象のテスト 1 件が FAILED になった（手で掛け、`git checkout --` と `git diff --quiet` で戻した）。

#### 対象の列挙（A8）

- 署名の確認とスモークは macOS arm64 だけに当たる: `tests/test_release_workflow.py` の `test_check_step_runs_only_on_macos_arm64`（`if` が arm64 に限る）と `test_matrix_has_macos_arm64_entry`（matrix に arm64 の要素がある＝0 件でない）。x86_64・win・linux のジョブには当たらない（同じ `if`）。ランナーが arm64 でなければ何もせず失敗する: `test_k2_non_arm64_runner_fails_before_anything`。
- PR の確認は arm64 のピンを取る: `tests/test_check_mac_ffmpeg_workflow.py` の `test_check_step_downloads_and_comes_after_uv_sync`・`test_pull_request_paths`。
- 追従は arm64 だけを書き換える: `test_run_takes_arm64_into_a_copy_and_reports_it_first`（x86_64・deno・ffmpeg-win・ffmpeg-linux が変わらない）。通信先は `test_run_talks_only_to_martin_riedl`。

### 評価ゲートの巡回表

1 巡目（`99fe3e3`）: FAIL。[欠陥] 4 件 / [証跡・文言] 4 件。

| # | 区分 | 指摘（要約・`path:line` は 1 巡目の時点） | 閉じ方の種別 | 証跡 |
|---|---|---|---|---|
| 1 | 欠陥 | C4 接続失敗にテストが無い（変異 M3 `_is_transient` が生き残った。`tests/test_refresh_pins.py:2239-2270`） | コード修正（テスト追加・警告文を「接続できない（型名）」に） | `50c2af9`。`connection_failed`・`timeout` のケース、`test_arm64_connection_failure_is_retried_then_alerted`。変異 C1・C2 |
| 2 | 欠陥 | C4 原因ごとの警告文の内容と (1)〜(3) を run() で見ていない（`:2291`・`:2816`・`:2864`） | コード修正（テスト） | `50c2af9`。`_FAIL_REASONS`・`test_fail_reasons_cover_every_case`・`test_run_each_arm64_failure_*`。HTTP の失敗の文言を「どこで失敗したか」が分かる形にした（変異 C3） |
| 3 | 欠陥 | C8 (a) 原因の文言を比べていない（`tests/test_check_mac_ffmpeg.py:471-479`・`:489-498`・`:569-577`） | コード修正（テスト） | `50c2af9`。`test_k10_version_step`・`test_k11_wrong_codec`・`test_k14_font_trouble_fails`・`test_k16_missing_team_id` で `::error::` の行を比べる |
| 4 | 欠陥 | C3 run()・main() でエントリ全体と本文の行を見ていない（`tests/test_refresh_pins.py:2734-2761`・`:2896-2941`） | コード修正（テスト） | `50c2af9`。`_expected_taken`・`test_run_takes_arm64_version_up` |
| 5 | 証跡・文言 | 変異 → red の表が古い | 証跡の再取得 | この PR で直した。上の表（`50c2af9`・41 個） |
| 6 | 証跡・文言 | メモの「28 ケース」「全文で比べる」・C2 の日時が日付だけ | メモの修正 | この PR で直した（C4・C10 の行、「ミラーの作成とピンの差し替え」） |
| 7 | 証跡・文言 | C12 の対象の列挙が無い | メモの修正 | この PR で直した（上の「対象の列挙」） |
| 8 | 証跡・文言 | 署名を確かめる場所の限定句（`docs/build.md:73`・`:208`、research `:117`・`:124`） | docs の修正 | この PR で直した（`50c2af9`） |

2 巡目（`eab7bb6`）: FAIL。[欠陥] 1 件 / [証跡・文言] 2 件。1 巡目の 8 項目はすべて閉じていると確認された。

| # | 区分 | 指摘（要約・`path:line` は 2 巡目の時点） | 閉じ方の種別 | 証跡 |
|---|---|---|---|---|
| 1 | 欠陥 | C4 zip の取得の失敗（HTTP・接続失敗）の警告文にテストが無い（`scripts/refresh_pins.py:1208-1209` の汎用の HTTP の分岐に届く経路がテストに無い。変異 Z1・Z2 が生き残った） | コード修正（zip の取得の失敗を「<ツール>: zip を取得できない（…）」に包み、届かなくなった汎用の分岐を外す）＋テスト | `68d88c3`（`zip_http_404`・`zip_connection_failed`）・`b5f9912`（`zip_local_error`）。変異 Z1〜Z3 |
| 2 | 証跡・文言 | `bin/pins.json:23` の `_comment` に限定句が無い | docs（台帳のコメント）の修正 | この PR で直した（`68d88c3`） |
| 3 | 証跡・文言 | メモの C10 の「行単位の一致」が `test_build_summary_*` 全体を指している | メモの修正 | この PR で直した（`856bafe`） |

3 巡目（`829aec0`）: PASS。[欠陥] 0 件 / [証跡・文言] 0 件。2 巡目の 3 項目はすべて閉じていると確認された（変異 Z1〜Z3 を evaluator が掛け直して表と同じテストが落ちることも確認）。

## 訂正ログ

| 日付 | 誤っていた主張 | 正しい事実 | 洗った伝播先 |
|---|---|---|---|

## 次にやること

（なし。マージ後の C5 の確認と `/finish-task` は 2026-12-16 に済んだ）

訂正ログ: 0 件
