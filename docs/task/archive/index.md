# 完了タスク アーカイブ

完了済みタスクの記録です。テーマ別に分類しています。進行中・未着手のタスクは [../index.md](../index.md) を参照してください。

> 各タスクの正式な仕様・実装説明は完了時に `docs/spec/` / `docs/arch/` へ転記済みです。ここに残るのは作業中の設計・進捗メモです。

完了タスクの経緯・分割の理由・**着手が保留されている項目への申し送り**は、末尾の[完了タスクの経緯・申し送り](#完了タスクの経緯申し送り)にまとめています。

## 機能追加・改善

| タスク | 概要 | 更新日 |
|---|---|---|
| [yt-dlp-output-template.md](yt-dlp-output-template.md) | 設定画面へのOUTPUT TEMPLATE設定UIの追加 | 2026-05-16 |
| [original-audio-only.md](original-audio-only.md) | オリジナル形式パネルの出力形式に「音声のみ」選択肢を追加 | 2026-05-17 |
| [multi-audio-download.md](multi-audio-download.md) | オリジナル形式パネルの音声を multi-select 化し、複数音声トラックを MKV にマージできるようにする（フェーズ 1） | 2026-05-20 |
| [proxy-settings.md](proxy-settings.md) | 設定ダイアログにプロキシタブを追加し、yt-dlp の `proxy` オプションを GUI から設定可能にする | 2026-05-22 |
| [concurrent-fragments.md](concurrent-fragments.md) | 設定ダイアログに「ダウンロード」タブを新設し、並列フラグメント DL（`concurrent-fragments`）を指定可能にする（Issue #53 / PR #54） | 2026-05-31 |
| [57-sponsorblock.md](57-sponsorblock.md) | 設定ダイアログに「SponsorBlock」タブを新設し、スポンサー区間の印付け（mark）/ 除去（remove）に対応（Issue #57 / PR #58） | 2026-06-01 |
| [original-format-dialog.md](original-format-dialog.md) | オリジナル形式パネルをモーダルダイアログへ分離。メイン QSplitter 撤去・幅縮小・ニコ動コメント設定の折り返しも実施（Issue #61 / PR #62） | 2026-06-02 |
| [limit-rate.md](limit-rate.md) | 設定ダイアログの「ダウンロード」タブに速度制限（`--limit-rate` / `ratelimit`）を追加。値 + 単位（KB/s・MB/s）、0 で無制限（Issue #64 / PR #65） | 2026-06-02 |
| [67-cancel-downloading.md](67-cancel-downloading.md) | 「一時停止」で進行中ダウンロードを即中断し `waiting` へ戻す。中断時に部分ファイル・字幕サイドカーを削除（Issue #67 / PR #68） | 2026-06-02 |
| [75-download-archive.md](75-download-archive.md) | ダウンロードアーカイブ（`--download-archive` 相当）を追加。差分取得・再 DL 防止、新ステータス `skipped`。アイテム単位再取得は #76 へ分離（Issue #75 / PR #77） | 2026-06-03 |
| [81-download-sections.md](81-download-sections.md) | 区間ダウンロード（時間範囲の切り出し）を追加。安定性優先でフル取得→ローカル ffmpeg 切り出し方式。チャプター指定は #83、通信量節約版は #84 へ分離（Issue #81 / PR #82） | 2026-06-04 |
| [76-ignore-archive-refetch.md](76-ignore-archive-refetch.md) | アイテム単位でダウンロードアーカイブを無視して再取得する手段を追加。右クリック「アーカイブを無視して再取得」、再記録せず既存記録は保持（Issue #76 / PR #91） | 2026-06-07 |
| [108-parallel-downloads.md](108-parallel-downloads.md) | 並列ダウンロード（複数アイテム同時実行）＋キュー行単位の進捗表示。Downloader を N プール化・ステータス列に進捗 %・ステータスバーを全体進捗に変更（Issue #108 / PR #110） | 2026-06-08 |
| [120-recode-video.md](120-recode-video.md) | 互換性優先の H.264 MP4 再エンコード出力を追加（`FFmpegVideoConvertor` で H.264/AAC 強制・中間 mkv 固定）。#120 Phase 1（Issue #120 / PR #121） | 2026-06-09 |
| [120-nico-hardsub.md](120-nico-hardsub.md) | ニコニコ動画コメントの焼きこみ（ハードサブ）出力を追加（`ass` フィルタで H.264/AAC MP4 を別生成・ソフトサブ MKV と併設）。#120 Phase 2＝#120 完結（Issue #120 / PR #123） | 2026-06-09 |
| [browser-extension.md](browser-extension.md) | ブラウザ拡張から URL + Cookie をワンクリックでキュー追加（ローカル受信サーバー・アイテム単位 Cookie・設定タブ・MV3 拡張）。途中で `cookiefile` キー誤りの pre-existing バグも修正、CI lint を `ruff check .` に拡張（Issue #140 / PR #141） | 2026-06-13 |
| [143-extension-enhancements.md](143-extension-enhancements.md) | ブラウザ拡張の改善: オプション画面の多言語化（`_locales` + `chrome.i18n` でブラウザ言語追従）・manifest 英語化・バージョン同期（`sync_extension_version.py`）・アイコン統一（`build_extension_icons.py`）・リリース zip 生成。README も現状反映（Issue #143 / PR #144） | 2026-06-13 |
| [149-extension-format-selection.md](149-extension-format-selection.md) | ブラウザ拡張のポップアップで形式選択（最高画質/解像度/音声/アプリ既定）に対応。案A＝拡張はコンテナ非依存で意味のみ送り形式解決はアプリ側に一任、`resolve_extension_format` でクランプ。オリジナル形式は #151 へ分離（Issue #149 / PR #150） | 2026-06-14 |
| [151-extension-original-format-dialog.md](151-extension-original-format-dialog.md) | 拡張から `kind:"original"` を送るとアプリ側で `OriginalFormatDialog` を開く導線。`resolve_extension_format` を 3 状態化（`OriginalIntent` センチネル）、pending キュー＋`QTimer.singleShot` で直列起動（多重モーダル防止）・ウィンドウ前面化・アイテム単位 Cookies 引き回し・キャンセル時は非追加（Issue #151 / PR #153） | 2026-06-14 |
| [157-settings-sidebar-nav.md](157-settings-sidebar-nav.md) | 設定ダイアログを上部横並びタブから左サイドバー型（`QListWidget`＋`QStackedWidget` のラッパー `_SidebarNav`）へ刷新し、macOS でタブが窮屈に潰れる問題を解消。固定サイズを 700×520 に拡大・`QTabWidget` 互換 API でページ切替を維持（Issue #157 / PR #158） | 2026-06-15 |
| [164-extension-chrome-ui.md](164-extension-chrome-ui.md) | ブラウザ拡張の popup/options を Material 3（現行 Chrome 風）デザインへ刷新。アクセント `#0b57d0`・ピル型ボタン・`prefers-color-scheme` でダーク追従、色/角丸/余白を CSS カスタムプロパティに集約。既存 JS 参照の id/`.hidden`/`data-i18n` は非破壊（Issue #164 / PR #165） | 2026-06-15 |
| [168-bilibili-danmaku-comments.md](168-bilibili-danmaku-comments.md) | ニコニコ動画コメント機能を一般化し、ビリビリ動画の弾幕（yt-dlp `danmaku` lang / Bilibili XML）も ASS 変換・MKV ソフトサブ統合・ハードサブ焼き込みに対応。サイドカー専用字幕を `_SIDECAR_ONLY_SUB_LANGS` に汎用化、lang→形式マップで `-f Bilibili` に分岐、UI グループも `comments`/`danmaku` 双方で表示（Issue #168 / PR #169） | 2026-06-16 |
| [119-yt-dlp-update-design.md](119-yt-dlp-update-design.md) | yt-dlp 本体更新の実装方式を決定（A→B 段階導入：更新チェック＋通知→side-load 実体更新、C は不採用）。採用方式の spec/arch を新規作成し、実装は Phase A=#178 / Phase B=#179 へ分離（Issue #119 / PR #180） | 2026-06-20 |
| [178-ytdlp-update-phase-a.md](178-ytdlp-update-phase-a.md) | yt-dlp 更新 Phase A: ヘルプメニューに「バージョン情報 / 更新を確認」を追加。yt-gui/yt-dlp 版を併記し、PyPI JSON API 照会で最新版と比較・通知（古い場合は GitHub releases 導線）。照会は純関数 `yt_dlp_update.py`（HTTP 差し替え可）＋ `run_in_thread` でバックグラウンド実行（Issue #178 / PR #182） | 2026-06-20 |
| [83-section-chapter-regex.md](83-section-chapter-regex.md) | 区間ダウンロードにチャプター名の正規表現指定モードを追加。フル取得→ローカル ffmpeg 切り出し方式を踏襲し、ドライラン info の chapters から `re.search` で区間解決・マッチ毎に個別ファイル分割出力・時間範囲と排他 UI（Issue #83） | 2026-07-11 |
| [198-app-update-phase-a.md](198-app-update-phase-a.md) | アプリ更新 Phase A: yt-gui 本体の更新チェック＋通知。GitHub Releases API 照会の純関数 `app_update.py`（yt_dlp_update 同型）、起動時自動チェック＋オプトアウト設定（既定オン）、バージョン情報ダイアログに「yt-gui の更新を確認」追加・既存ボタンは「yt-dlp の更新を確認」へ改称。Phase B 方式調査は research/app-update.md に記録（Issue #198 / PR #199） | 2026-07-05 |
| [app-update-phase-b.md](app-update-phase-b.md) | アプリ更新 Phase B の方式設計を確定する調査タスク。追加調査で tufup を棄却（timestamp 失効・鍵管理・macOS 非対応）し、自前アップデータ（Releases ＋ Sigstore attestation のアプリ内検証）・Windows 先行・手動適用を決定。design-review 反映の設計詳細を research/app-update.md に記録し、実装 Issue #252（B-1: コア PoC）/ #253（B-2: 差し替え・UI）を起票 | 2026-07-16 |
| [252-self-update-core.md](252-self-update-core.md) | アプリ更新 Phase B-1: 実体更新コア `self_update.py` を新規実装（DL 進捗/キャンセル・attestation の fail-closed 検証・zip slip 対策付き展開・正規化結果型・sigstore 遅延 import）。PoC で sigstore の PyInstaller 同梱（+21.4 MB）・オフライン検証・実リリース E2E の成立を確認し、identity ピンを refs/heads/main 固定に修正（Issue #252） | 2026-07-16 |
| [253-self-update-apply.md](253-self-update-apply.md) | アプリ更新 Phase B-2: Windows 実体更新の適用を実装。新版検出ダイアログに「更新して再起動」（プリフライト＋キュー実行中無効化）、モーダル進捗＋daemon ワーカー、差し替え PowerShell スクリプト（PID 名照合待機・指数バックオフ rename・.bak ロールバック・自己削除）、起動時の残骸掃除。実 PowerShell 実行テストと実リリース E2E（spawn フラグ不具合を検出・修正）で成立を確認（Issue #253 / PR #256） | 2026-07-17 |
| [84-native-download-ranges.md](84-native-download-ranges.md) | 区間ダウンロードのネイティブ `download_ranges` 経路（通信量節約版）を再検討し、今のフル取得→ローカル ffmpeg 切り出しを正式採用として確定。旧 ffmpeg ではハングを再現しピン版 n9.0.2 では成功したが、取得中に一時停止・中止・進捗が効かず速度もビットレート並みのため不採用（ユーザー判断）。コード変更なし（Issue #84） メトリクス: コミット 3（PR #398）・訂正ログ 0 件・evaluator 0 巡 | 2026-11-15 |

## バグ修正

| タスク | 概要 | 更新日 |
|---|---|---|
| [fix-original-format-no-codec.md](fix-original-format-no-codec.md) | codec 情報を返さない抽出器（xvideos 等）でオリジナル形式が「プレイリスト」誤判定される不具合の修正 | 2026-05-17 |
| [160-settings-menu-role.md](160-settings-menu-role.md) | macOS で設定メニュー項目の置き場所が言語で異なる不具合（`menuRole` 未指定＝英語テキスト依存マージ）を、`_act_settings` に `PreferencesRole` を明示して言語非依存にアプリメニュー配下へ統一（Issue #160 / PR #161） | 2026-06-15 |
| [175-extension-original-label.md](175-extension-original-label.md) | 拡張から `kind:"original"` 送信時にキュー表示が「最高画質」に化けるバグを修正。`_build_original_job` のラベル基点をコンボの `currentText()` から `_format_display[FORMAT_KEYS.index(fmt_original)]` 固定へ（拡張フローはコンボ非操作のため既定 fmt_best_mp4 に化けていた偶発結合を解消）（Issue #175 / PR #176） | 2026-06-19 |
| [201-extension-port-exclusive-bind.md](201-extension-port-exclusive-bind.md) | Windows で拡張連携サーバーのポートフォールバックが発動しない不具合を修正。Windows の SO_REUSEADDR 仕様差（LISTEN 中ポートへの bind が成功）が原因。`resolve_allow_reuse_address` 純関数＋`_ExclusiveBindHTTPServer` サブクラスで win32 のみ排他 bind 化、POSIX は TIME_WAIT 再バインドのため維持（Issue #201 / PR #202） | 2026-07-05 |
| [238-section-ui-retranslate.md](238-section-ui-retranslate.md) | 区間ダウンロード UI の言語切替即時反映漏れを修正。`_retranslate_ui()`（手動列挙方式）に区間 UI 7 ウィジェットを登録、匿名 QLabel 3 つをインスタンス属性へ昇格（Issue #238 / PR #239） | 2026-07-11 |
| [240-hook-cross-repo.md](240-hook-cross-repo.md) | main 保護 hook のクロスリポジトリ誤ブロックを修正。複合コマンドの `cd` 追跡＋実効ディレクトリでのブランチ判定・`-C <path>` の累積解決（検出漏れも解消）・`--git-dir`/`--work-tree` 等はフェイルオープン。hook を mypy 対象化し policy.md スコープ表へ追記（Issue #240 / PR #241） | 2026-07-12 |
| [262-attestation-bundle-url.md](262-attestation-bundle-url.md) | GitHub attestations API の破壊的変更（`bundle` 埋め込み廃止 → `bundle_url` + snappy）で自己更新の attestation 検証が常に失敗する問題を修正。バンドル解決を 2 経路化し、純 Python の snappy デコーダ（依存追加なし・10 MB 上限・fail-closed）を追加（Issue #262 / PR #263） | 2026-07-18 |
| [268-progress-dialog-cancel.md](268-progress-dialog-cancel.md) | 進捗ダイアログ `close()` の `canceled` 発火で自己更新の適用・失敗通知がサイレント放棄されるバグを修正（close 前にキャンセル判定＋`disconnect` の二重防御）。完了ハンドラ系テスト 6 件を実ダイアログ配線へ更新し、v0.6.4 バイナリ起点の実 GUI E2E で差し替え〜自動再起動の成立を確認（Issue #268 / PR #269） | 2026-07-18 |
| [276-remove-self-update.md](276-remove-self-update.md) | 自己更新（Phase B）を撤去し、更新通知＋リリースページ誘導（Phase A）のみへ戻す。外部要因・実装不具合の連続（#262/#268/#275・python-tuf の Windows symlink 特権問題ほか）で一般ユーザー環境の安定稼働に至らなかったため。sigstore 依存も削除し配布サイズ約 45 MB 減（Issue #276 / PR #277） | 2026-07-18 |
| [243-retranslate-registry.md](243-retranslate-registry.md) | 再翻訳の手動列挙方式を生成時登録のバインディングレジストリへ置き換え（#238 の恒久対策）。`_TranslationBinding`＋`_bind_text` 系ヘルパで static 26 箇所を生成時バインド化、レジストリ全件検証＋ja 残留セーフティネットの 2 段テストを新設。調査で発見した複数選択編集時 `edit_multiple_selected` の再翻訳漏れも解消（Issue #243 / PR #245） | 2026-07-12 |
| [246-flaky-qt-teardown.md](246-flaky-qt-teardown.md) | CI の非決定的 SIGABRT（先行テストのウィジェット遅延破棄が後続テストのイベントループ中に実行される テスト間リーク）対策。conftest の autouse フィクスチャ（qt マーカー限定）が teardown で `sendPostedEvents(None, DeferredDelete)` を呼び遅延破棄をテスト境界内で消化、flush 機構の決定論的テストを新設。補助として `_bind_header_column` のヘッダー項目参照を都度取得化（Issue #246 / PR #247） | 2026-07-12 |
| [244-btn-adding-state.md](244-btn-adding-state.md) | URL タイトル取得中の add_button 状態消失を修正。`_fetching` フラグ＋テキスト解決の `_refresh_add_button_text()` 集約（優先順位 fetching > edit_mode > 通常）で、言語切替・編集モードの出入りの 3 経路すべてで「取得中...」表示が維持されるようにした。`add_button.setText` の直接呼び出しは同メソッド 1 箇所のみの規約に（Issue #244） | 2026-07-12 |
| [249-parallel-filename-race.md](249-parallel-filename-race.md) | 並列 DL 時の同名ファイル衝突（TOCTOU レース）をパス予約方式で修正。`(n)` 決定を「存在 or 予約中」のロック内原子判定に変更・中間パスも単一 n で予約・try/finally で全経路解除・キャンセル掃除 glob を `stem + ".*"` に厳密化（design-review で発見した兄弟アイテム巻き込みも解消）（Issue #249 / PR #250） | 2026-07-13 |
| [372-comment-font-ratio.md](372-comment-font-ratio.md) | コメント・弾幕の ASS フォントサイズを動画の高さに対する比率で決める（ニコニコ 0.09 / ビリビリ 0.045）。px 指定を倍率指定へ置き換え、映像「自動」でも実ダウンロードの解像度を使う。実動画と Web の見比べで比率を確定（Issue #372 / PR #374）。メトリクス: コミット 11（PR #374）・訂正ログ 0 件・evaluator 4 巡 | 2026-11-01 |
| [373-bilibili-danmaku-decision.md](373-bilibili-danmaku-decision.md) | ビリビリの弾幕の取得元を Web と同じ窓口へ変える案を調査し、非公開 API への依存を避けるため実装を見送った。yt-dlp の XML のままとし、制約を spec に記載（Issue #373 / PR #376）。メトリクス: コミット 2（PR #376）・訂正ログ 0 件・evaluator 0 巡 | 2026-11-03 |
| [395-hide-subprocess-console.md](395-hide-subprocess-console.md) | Windows の配布用ビルドで ffmpeg・danmaku2ass の起動時（焼きこみなど）にコンソールウィンドウが開く不具合を修正。5 か所の `subprocess.run` を `_run_external` にまとめ、win32 でだけ `CREATE_NO_WINDOW` を単独で付ける。直接の起動を ast で禁じるテストと、`pythonw` を親にした実プロセスのテストを足した（Issue #395 / PR #396）。メトリクス: コミット 4（PR #396）・訂正ログ 0 件・evaluator 1 巡 | 2026-11-15 |

## ニコニコ動画コメント取得

| タスク | 概要 | 更新日 |
|---|---|---|
| [niconico-comments-verify.md](niconico-comments-verify.md) | フェーズ 0: yt-dlp の `comments` JSON が danmaku2ass で変換可能かを事前検証する Go/NoGo ゲート | 2026-05-24 |
| [niconico-comments-phase1.md](niconico-comments-phase1.md) | フェーズ 1: `comments` lang を字幕リストに追加し JSON ファイルとして保存可能にする | 2026-05-24 |
| [niconico-comments-phase2.md](niconico-comments-phase2.md) | フェーズ 2: danmaku2ass を PyInstaller でビルドして `bin/` に同梱し、コメント JSON を ASS に変換する | 2026-05-24 |
| [niconico-comments-phase3.md](niconico-comments-phase3.md) | フェーズ 3: ffmpeg で動画 + ASS を MKV ソフトサブとして統合する | 2026-05-24 |
| [387-nico-ass-converter.md](387-nico-ass-converter.md) | ニコニコのコメントの ASS 変換を自作し（niconicomments の HTML5 描画を移植）、コマンド・表示時間・衝突判定・上下固定の縮小・フォントの寸法からの文字サイズを Web に合わせる。danmaku2ass は失敗時とビリビリだけ。実動画と Web の見比べで確定し、MS Pゴシックの幅の差と `_live` は #391 へ（Issue #387 / PR #392）。メトリクス: コミット 18（PR #392）・訂正ログ 0 件・evaluator 3 巡 | 2026-11-14 |
| [391-nico-pseudo-bold-width.md](391-nico-pseudo-bold-width.md) | ニコニコのコメントの MS Pゴシック（太さ 600）に、Windows の Chrome の擬似ボールドの送り幅の増分（22px 以下は 1px、23px 以上は 大きさ × 5/256）を幅の測定と ASS の `\fsp` に足し、Web との幅の差を 1% 前後に縮める。`_live` の見え方と流れるコメントの段も Web と見比べた（Issue #391 / PR #393）。メトリクス: コミット 10（PR #393）・訂正ログ 1 件・evaluator 2 巡 | 2026-11-14 |
| [388-nico-resize-full-ender.md](388-nico-resize-full-ender.md) | ニコニコのコメントの複数行の自動縮小（big 3 / medium 5 / small 7 行以上）と `ender` / `full`（上下固定の幅の上限 683）を niconicomments から移植する。2 つの縮小が両方かかると画面からはみ出す描き方も、投稿したコメントで Web と見比べて式どおりにした。古い描画方式（Flash）とコメントアートの層の分離は対象外（Issue #388 / PR #394）。メトリクス: コミット 8（PR #394）・訂正ログ 2 件・evaluator 2 巡 | 2026-11-15 |

## リファクタリング（フェーズ 1–7）

| タスク | 概要 | 更新日 |
|---|---|---|
| [refactor-overview.md](refactor-overview.md) | リファクタリング全体計画（フェーズ 1–7 の進行管理） | 2026-05-26 |
| [refactor-job-spec.md](refactor-job-spec.md) | フェーズ 1: `JobSpec` dataclass + `build_job_spec` 集約 + テスト先行（候補 A/B/C） | 2026-05-25 |
| [refactor-app-split.md](refactor-app-split.md) | フェーズ 2: `App` を `ThumbnailCache` / `QueueController` に分割（候補 D） | 2026-05-25 |
| [refactor-nico-comments-group.md](refactor-nico-comments-group.md) | フェーズ 3: `_NicoCommentsGroup` を子ウィジェットに切り出し（候補 E） | 2026-05-26 |
| [refactor-thread-signal-helper.md](refactor-thread-signal-helper.md) | フェーズ 4: バックグラウンドスレッド + シグナルの共通化（候補 F） | 2026-05-26 |
| [refactor-i18n-combo-sentinel.md](refactor-i18n-combo-sentinel.md) | フェーズ 5: コンボの sentinel 化 + AUTO/SKIP オフセット隠蔽（候補 G/H） | 2026-05-26 |
| [refactor-downloader-split.md](refactor-downloader-split.md) | フェーズ 6: `download_video` 分割 + 依存チェック公開化（候補 I/J） | 2026-05-26 |
| [refactor-misc-cleanup.md](refactor-misc-cleanup.md) | フェーズ 7: 小規模クリーンアップ（候補 K/L） | 2026-05-26 |

## リリース・配布基盤

| タスク | 概要 | 更新日 |
|---|---|---|
| [linux-appimage-build.md](linux-appimage-build.md) | Linux 向け PyInstaller ビルド時の AppImage 自動生成 | 2026-05-17 |
| [version-single-source.md](version-single-source.md) | バージョンを `pyproject.toml` に単一ソース化（spec へ tomllib 注入 + UI 表示 + copy_metadata 同梱） | 2026-05-29 |
| [release-workflow.md](release-workflow.md) | GitHub Actions でバージョン更新時にタグ作成・3 OS リリースバイナリを自動ビルド（Issue #5） | 2026-05-29 |
| [bundle-third-party-licenses.md](bundle-third-party-licenses.md) | GPL/MIT 同梱バイナリのライセンス・対応ソースをリリース成果物に同梱（Issue #12） | 2026-05-29 |
| [actions-node24.md](actions-node24.md) | GitHub Actions を Node24 メジャーへ更新（checkout v6・setup-uv v7・upload v7・download v8）。`test.yml` / `release.yml`（Issue #24 / PR #28） | 2026-05-30 |
| [intel-mac-build.md](intel-mac-build.md) | リリース CI に `macos-15-intel` を追加し x86_64 成果物を配布・macOS パッケージ名の arch 動的化（Issue #41 / PR #43） | 2026-05-30 |
| [macos-arm64-ffmpeg.md](macos-arm64-ffmpeg.md) | arm64 リリースの ffmpeg を osxexperts.net 由来の Apple Silicon ネイティブ版に変更し Rosetta 依存を解消（Issue #42 / PR #44） | 2026-05-30 |
| [265-download-retry.md](265-download-retry.md) | 同梱バイナリ取得にリトライ（指数バックオフ・sha256 未設定は即時中断）と診断情報を追加。`_download` を urlopen＋timeout＋UA へ堅牢化し、リリース CI の一時的な取得破損（v0.6.1/v0.6.2 で計 3 回失敗）へ対策（Issue #265 / PR #266） | 2026-07-18 |
| [272-ffmpeg-linux-btbn.md](272-ffmpeg-linux-btbn.md) | ffmpeg-linux の取得元を johnvansickle（CI ブロック・更新停止）から BtbN の不変 `autobuild-*` タグへ切替。win と同一タグ・同一バージョンを構造的に保証（共有リリース注入）、release.yml に workflow_dispatch ドライラン＋ffmpeg スモーク（glibc コア whitelist）を恒久追加（Issue #272） | 2026-07-20 |
| [284-pin-update-pr-ci.md](284-pin-update-pr-ci.md) | ピン更新 PR で必須 CI が発火せずマージできない問題を fine-grained PAT（secret `PIN_UPDATE_TOKEN`）で解消。未設定・失効時は `GITHUB_TOKEN` へフォールバックしつつ `::warning::` と PR 本文注記で可視化（静かな再発防止）。workflow yml を検証する回帰テストを新設し 9 変異で検証力を実測（Issue #284 / PR #291） | 2026-08-04 |
| [412-arm64-pin-staleness.md](412-arm64-pin-staleness.md) | macOS arm64 の ffmpeg ピン（osxexperts.net）の古さを週次で検知する。ページのリンクと文言の両方から Apple Silicon 版を読み（末尾 `.0` の省略を許す）、版・URL・sha256 の掲載・URL の生存をピンと比べる。警告があっても他のピンの PR は作り、最後のステップでジョブを失敗させる。検知はページ上の表示とピンの比較だけで、真正性は人が確認する（Issue #412 / PR #415）。メトリクス: コミット 17（PR #415）・訂正ログ 2 件・evaluator 3 巡 | 2026-11-28 |
| [413-download-retry-after.md](413-download-retry-after.md) | 同梱バイナリの取得のリトライを `_download_retrying` に切り出し、HTTP 429 / 503 は既定の待ちと Retry-After（秒数・HTTP 日付）の長いほうだけ待って（1 回 120 秒まで）最大 5 回取り直す。他の失敗は今の短いリトライのまま。sha256 未設定は `PinConfigError` で即時中断。macOS arm64 も同じリトライを通し、転送中に壊れた zip は取り直し、展開後の sha256 不一致は取り直さない（Issue #413 / PR #417）。メトリクス: コミット 8（PR #417）・訂正ログ 0 件・evaluator 2 巡 | 2026-11-28 |
| [419-mirror-binaries-release.md](419-mirror-binaries-release.md) | 同梱の ffmpeg / ffprobe（win・linux・mac-x86_64・mac-arm64）を、ピン更新のときに一度だけ配布元から取得して確かめ、このリポジトリの Release（prerelease、タグ `bin-ffmpeg-<コンポーネント>-<版>-<内容 id>`）にミラーする。ビルドはミラーだけから取得する。再ピンは版が変わったときだけ（BtbN はタグの版）にし、「毎週必ず再ピン」をやめた。ミラーの点検・古いミラーの削除（main だけ・直近 3 版）・手元用の `--mirror-only` / `--force-btbn`、`Retry-After` が 600 秒を超えたら諦める処理を足した。初回の移行はブランチ内で行った（Issue #419 / PR #421）。メトリクス: コミット 14（PR #421）・訂正ログ 0 件・evaluator 4 巡 | 2026-12-02 |
| [430-arm64-ffmpeg-source.md](430-arm64-ffmpeg-source.md) | macOS arm64 の ffmpeg / ffprobe の入手元を、止まった osxexperts.net から ffmpeg.martin-riedl.de（Developer ID 署名つき・minos 12.0）へ切り替えた。週次のピン更新でビルド単位に自動で追い（配布元の `<zip>.sha256` と照合・ミラーしてから書き換え）、失敗は原因ごとに 1 行の警告にして arm64 だけ見送る。署名（要件式で Apple の鎖と Team ID）・arch・minos・変換のスモークを、`pins.json` を変える PR の check-mac-ffmpeg と macOS arm64 のリリースのビルドで確かめる（Issue #430 / PR #432）。メトリクス: コミット 18（PR #432）・訂正ログ 0 件・evaluator 3 巡 | 2026-12-16 |

## テスト基盤

| タスク | 概要 | 更新日 |
|---|---|---|
| [qt-ui-test-ci.md](qt-ui-test-ci.md) | Qt UI テスト導入 (1): `test.yml` 新設で PR/push に ruff・mypy・pytest の CI を追加、Qt offscreen の土台も先行投入（Issue #17） | 2026-05-30 |
| [qt-ui-test-policy.md](qt-ui-test-policy.md) | Qt UI テスト導入 (2): `policy.md` の Qt UI 行を `△` に格上げ・実行要件（§2.5）を明文化・spec 整合を確認（PR #19） | 2026-05-30 |
| [qt-ui-test-harness.md](qt-ui-test-harness.md) | Qt UI テスト導入 (3): `pytest-qt` 導入・conftest 整備（offscreen / QMessageBox 抑制 / importorskip）・`threading_utils` / `queue_controller` のテスト追加（Issue #20 / PR #21） | 2026-05-30 |
| [original-format-panel-tests.md](original-format-panel-tests.md) | Qt UI テスト: `_AudioListWidget` の AUTO/SKIP/音声 ID 排他ロジックのテスト追加（Issue #22 / PR #26） | 2026-05-30 |
| [app-ui-logic-tests.md](app-ui-logic-tests.md) | Qt UI テスト: `_QueueTree._edit_targets` の編集対象判定・`_refresh_format_labels` の言語追従のテスト追加（モーダル QMenu.exec 回避のため `_edit_targets` を抽出）（Issue #23 / PR #27） | 2026-05-30 |
| [132-modal-driven-qt-tests.md](132-modal-driven-qt-tests.md) | Qt UI テスト: モーダル経路を手段B（offscreen + `QTimer`/静的メソッド固定）で検証。設定ダイアログの `_clear_archive`/`_save` 確認・検証分岐、`_open_original_dialog` 追加フロー、`_open_settings` 反映ループ。omit 解除は #134 へ分離（Issue #132 / PR #133） | 2026-06-12 |
| [137-medium-qt-tests.md](137-medium-qt-tests.md) | Qt UI テスト（優先度中・手段A）: 設定ダイアログの `_browse_*` ファイル選択反映・`_on_archive_toggled` 活性連動、`_open_log_dialog` 起動/再利用、`LogDialog.load`/`append`。`log_dialog.py` を ×→△ 格上げ（Issue #137 / PR #138） | 2026-06-12 |
| [134-coverage-omit-release.md](134-coverage-omit-release.md) | coverage の `omit` から `app.py` / `settings_dialog.py` を解除し計測対象化。TOTAL 92%→85%（app.py 66% / settings_dialog.py 96%）。policy §1・§5、testing/index を実態へ更新（Issue #134 / PR #147） | 2026-06-14 |
| [lint-strictness.md](lint-strictness.md) | ruff ルールセット追加（B/SIM/C4/RUF、RUF001-003 は日本語誤検知のため恒久 ignore）と mypy 厳格化（check_untyped_defs / warn_unreachable / strict_equality / warn_unused_ignores）。違反 109 件を挙動不変で修正、disallow_untyped_defs は費用対効果から見送り（Issue #212 / PR #218） | 2026-07-11 |

## ドキュメント整備

| タスク | 概要 | 更新日 |
|---|---|---|
| [refine-docs.md](refine-docs.md) | CLAUDE.md と docs 構成の改善（言語ルール追加・arch/build ハブ新設・双方向リンク） | 2026-05-16 |
| [evaluator-agent.md](evaluator-agent.md) | evaluator サブエージェント新設（計画・生成・評価の3分離）。受け入れ条件・spec の充足を独立評価（Opus）、feature/bugfix/hotfix で必須（Issue #99 / PR #100） | 2026-06-07 |
| [skill-layer.md](skill-layer.md) | Skills 層の新設。PR 前検証ゲート `/verify-gate` とマージ後処理 `/finish-task` を追加し git-workflow §5.3 に位置づけ。skill はルールを再定義せず正本を参照（Issue #102 / PR #103） | 2026-06-07 |
| [start-task-skill.md](start-task-skill.md) | ワークフロー前半（§5 step 1-6）の入口 skill `/start-task` を新設。docs 先・テスト先の順序ゲートで実装先行を防止。判断ステップは確認ゲートに留め自動化しない（Issue #105 / PR #106） | 2026-06-07 |
| [claude-rules-layer.md](claude-rules-layer.md) | `.claude/rules/` path-scoped ルール層を新設。テスト/docs 編集時に遵守事項を再注入（`testing.md` / `docs-upkeep.md`）。薄いポインタに徹し正本を参照、git-workflow §5.4 を新設（Issue #125 / PR #126） | 2026-06-11 |
| [191-criteria-review-agent.md](191-criteria-review-agent.md) | 実装前に受け入れ条件・spec そのものの妥当性（テスト可能・網羅的・非曖昧・Issue 意図整合）を点検する助言エージェント `criteria-review`（Sonnet・read-only）を新設し、start-task の step 3.5 に組み込む。evaluator（実装後・適合性・ゲート）と対象が逆で補完関係、ゲート化せず助言に留める。step 番号は renumber せず 3.5 挿入。docs-guide §4.1 にエージェント/スキル変更行も追記（Issue #191 / PR #192） | 2026-07-04 |
| [194-design-review-agent.md](194-design-review-agent.md) | 設計案の妥当性（アーキ整合・代替案・結合/スコープ・リスク・docs 整合）を実装前に点検する助言エージェント `design-review`（Opus・read-only）を新設し、start-task の step 4.5 に組み込む。発火は主観でなく §5.5 の客観トリガで機械的判定（investigate が推奨 yes/no を出力）、推奨 yes の主観スキップは禁止しユーザー承認必須。criteria-review（step 3.5）の初運用で受け入れ条件を強化（Issue #194 / PR #195） | 2026-07-04 |
| [workflow-improvement-survey.md](workflow-improvement-survey.md) | 開発ワークフロー改善調査（効率・品質観点の棚卸し）。A-1〜A-5（CI カバレッジ #210 / lint 範囲 #211 / lint 厳格化 #212 / uv キャッシュ #213 / docs-check 観点 #214）、B-1 archive 同梱運用 #222、C-3 omit 解除 #224、C-2 Windows CI #227、C-4 CodeQL #229、C-1 残 main 保護強制 #232 を実施。B-2 は保留・D 群は見送りで完了 | 2026-07-11 |
| [285-template-backport.md](285-template-backport.md) | 雛形 claude-templates の改良を逆輸入。PR1 hooks 層（SessionStart のタスク注入・main 編集ブロック・編集後整形・ブランチ削除の除外・§5.6 新設 / PR #287）、PR2 権限ルールと effort / permissionMode の固定（§5.7 新設 / PR #288）、PR3 評価ゲート・設計レビューのモード制（evaluator=always / design-review=auto）。evaluator が上流由来の不具合 2 件（NotebookEdit 未ブロック・`allowed-tools` の意味論誤り）を検出し、発生源の qemu-gui#124・雛形の claude-templates#12 へ横展開を起票（Issue #285） | 2026-07-31 |
| [326-template-backport.md](326-template-backport.md) | 雛形 claude-templates の更新（上流 #20〜#79）を 4 本の PR で逆輸入。PR1 安全網（SessionStart hook の見出し欠落通知・ネストしたリポジトリの除外・finish-task の Issue close / PR #327）、PR2 評価ゲートの規律（policy §8・evaluator 軸 5 / 6・指摘区分と止め時・§5.8 通知・rules/harness.md / PR #328）、PR3 タスクメモのライフサイクル（進行中メモの注入・見出し規約・訂正ログ・分割点）と harness-retro（§5.9 / PR #329）、PR4 実装の委譲（implementer・ブリーフ・§5.2）と長いジョブの起こし方（§5.1 / PR #330）。scripts 群・代表操作ゲート・長いジョブの hook 本体は取り込まない（Issue #326）。メトリクス: コミット 5・7・8・7（PR #327・#328・#329・#330）・訂正ログ 3 件・evaluator 1・4・1・3 巡 | 2026-09-19 |
| [333-template-backport.md](333-template-backport.md) | 雛形 claude-templates の更新（上流 #82〜#99）から docs 3 点を逆輸入（PR #335）。§8.3 C6 の母集団から出所の限定を外し（自分が書く数も対象）数え方の道具を性質と確かめ方で書く（上流 #87 / #92）、訂正ログの止め規則に「誤って書いた値そのもの・改名した識別子の語で伝播先を洗う」箇条を新設（上流 #86）、§8.1 に A12「docs が約束した挙動にテストの錨があるか」を追加（上流 #98 の A12 のみ。A11 は雛形固有なので理由つきの欠番）。#80 の参照様式と `consistency.py refs`・#81・`adopter_tree.py`・§5.10 ほか 7 項目は取り込まない（Issue #333）。A12 の実例として見つけた穴は follow-up #334 へ。メトリクス: コミット 8（PR #335）・訂正ログ 3 件・evaluator 1 巡 | 2026-09-22 |
| [334-hook-failopen-tests.md](334-hook-failopen-tests.md) | `format_edited_file` hook のフェイルオープン 2 分岐（整形コマンドが見つからない・整形の起動が失敗する）にテストを足した（PR #338）。#333 で policy §8.1 に A12「docs が約束した挙動にテストの錨があるか」を入れたときの**実例として挙げた穴そのもの**。どちらの分岐も無出力・例外なしで終わるので、差し替えた `shutil.which` / `subprocess.run` の**呼び出し記録**まで見る（§8.1 A2）。整形の失敗は `OSError` 系と `subprocess.SubprocessError` 系の 2 ケースを持つ — 実装が 1 つの except 節で 2 型を束ねており、tuple から片方を落とす変異は 1 ケースだけでは生き残るため。「黙って通す」に **stderr** を含める判断をし、リポジトリで初めて stderr を assert した。hook 本体は変更なし。policy §1 の「hook は subprocess 実行で検証する」との乖離は #337 へ分離。メトリクス: コミット 3（PR #338）・訂正ログ 0 件・evaluator 1 巡 | 2026-09-22 |
| [337-hook-test-method.md](337-hook-test-method.md) | policy §1 の hook のテスト方式の記述を実態に合わせた。**2 行とも実態と食い違っていて、しかも逆方向**だった — `block_main_commit.py` の行は「`importlib` で読み込み」と書いていたが `importlib` は 0 件で全件スクリプト起動、他 3 本の行は「subprocess 実行で検証する」と書いていたが起動は `block_main_edit.py` の 2 本だけ。ファイル名で名指しし、**新規の hook テストは原則 in-process**（全件起動は歴史的経緯であって模範ではない）と、**`settings.json` の `uv run …` の起動形式そのものはどのテストも検証していない**ことを明記した。**方式を選んだ理由は一次資料のどれも実態と合っていない**ため書かない判断（#232 が挙げた前例は in-process・PR #233 の疎通確認は手動 smoke）。具体数は policy.md に置かない（§8.1 A9）。テスト本体は無変更（docstring のみ追従）。メトリクス: コミット 4（PR #339）・訂正ログ 0 件・evaluator 2 巡 | 2026-09-22 |
| [prompt-audit-cleanup.md](prompt-audit-cleanup.md) | `/claude-api prompt-audit` でハーネスのプロンプト面 19 ファイルを監査し、**事実を削らない文言変更だけ**を反映した。移行相対の言い回し（「従来どおり」「従来挙動」）を git-workflow 4 箇所・policy 1 箇所から削除、`implementer.md` にあった留保の blockquote（git-workflow §5.2 と一字一句同じ）を削除、`CLAUDE.md` の「絶対に守るルール」→「中核ルール」（main 保護は hook ＋ branch protection で機構化済みなのでブースターが情報を持たない）、「思考は英語で行う」→「行ってよい」（サブエージェント 7 本の文言に統一）。**構造で判定できる `docs-check` の観点 5 つを pytest へ移す案は、テスト先行が要るので別 Issue へ分離**。強調密度・`effort: low`・トークン会計・agent 2 本の骨格の近さは実害の実例が無いため `/harness-retro` の候補表へ回した。`evaluator` 軸 6 / `docs-check` 観点 9 の出典括弧は、同じ文の主張に付いた**限定句**なので意図的に残した。メトリクス: コミット 3（PR #340）・訂正ログ 0 件・evaluator 0 巡 | 2026-09-24 |
| [357-template-backport.md](357-template-backport.md) | 雛形 claude-templates の更新（上流 #100〜#111）から 3 点を逆輸入。policy §8.3 に C7〜C9（出力の並びとラベル・否定形と主張の範囲・値を作る行）を追加（上流 #107）、訂正ログの止め規則に「書き換えたときも洗う」を新設（上流 #104）、policy §8.0「探索の段と証跡の段」を yt-gui 向けに新設（上流 #110。A1 の対象の 1 行目を性質で定義し、2・3 行目を段で分ける。プローブの証跡は本文と `git hash-object`）。#102 / #106 / #101 / #100 は取り込まない（Issue #357・PR #358）。メトリクス: コミット 4（PR #358）・訂正ログ 0 件・evaluator 1 巡 | 2026-10-23 |

## 完了タスクの経緯・申し送り

複数タスクにまたがる経緯・分割の理由・**着手が保留されている項目への申し送り**をテーマ別にまとめます。個々のタスクの詳細は上の表と各タスクメモにあります。

> ここは [../index.md](../index.md) から溢れた記述の置き場です。`docs/task/index.md` はセッション開始時に毎回読み込まれる（[SessionStart hook](../../../.claude/hooks/session_task_status.py) が表を注入する。[git-workflow.md](../../git-workflow.md) §5.6）ため「今なにが残っているか」だけに絞り、完了した経緯はこちらへ置きます。

**ここに書くこと**

- なぜそのタスクを複数に分割したか / 順序に依存があったか
- 一度決めた方針を覆した場合の理由（旧決定は取り消し線で残す）
- 保留・先送りにした項目と**その判断根拠**、着手時に最初に読み直すべきもの
- `../index.md` の「起票済み・未着手の Issue」から参照される申し送り（各行の「着手時に読むもの」列からリンクする）

### アプリ自己更新

自己更新は Phase A（更新通知）と Phase B（アプリ本体の自動更新）に分けて進めたが、**Phase B は不具合 3 連発（#262 / #268 / #275）を受けて v0.7.0 で撤去**した。現在の更新導線は「通知 + 手動ダウンロード」のみ。再検討する場合は winget / Scoop などのパッケージマネージャ配布を優先候補とする（自前更新経路は失敗時に自己修復できず、要求信頼性が桁違いに高い）。経緯と判断根拠は [../../research/app-update.md](../../research/app-update.md) の Phase B 撤去節、そこから一般化した再発防止ルールは [git-workflow.md](../../git-workflow.md) §5.5 の下 3 トリガと [testing/policy.md](../../testing/policy.md) §7。

### ハーネス（`.claude/` + `docs/`）の逆輸入

[285-template-backport.md](285-template-backport.md) で雛形 `claude-templates` の改良を取り込んだ。伝播経路は **qemu-gui → claude-templates → yt-gui** で、**バグも同じ経路で伝播していた**。yt-gui 側で hooks のテストを整備したことで、上流由来の不具合 2 件（`NotebookEdit` が実際にはブロックされない・skill の `allowed-tools` を事前承認と取り違えていた）を検出している。

**上流の修正は未着手**で、着手時は次の順（発生源 → 雛形）で回すこと。yt-gui 側の修正は実物として参照できる（PR #287 / #288）。

- 発生源: [f8924919/qemu-gui#124](https://github.com/f8924919/qemu-gui/issues/124)
- 雛形: [f8924919/claude-templates#12](https://github.com/f8924919/claude-templates/issues/12)

**教訓**: 雛形から輸入したものをそのまま信用しない。hook のように「効いていないことが観測できない」機構は、輸入時にテストを書いて実挙動を確認する。実際、2 件とも「設定を写しただけ」に見える PR で見つかっている。

[326-template-backport.md](326-template-backport.md) で、前回の取り込み（#285・#297）以降の雛形の更新（上流 #20〜#79）を取り込んだ。取り込まなかったもの（scripts 群・代表操作ゲート・長いジョブの hook 本体・#49 ほか）とその理由は Issue #326 の本文が正本。申し送り:

- **SessionStart hook が進行中メモを注入するかの、新しいセッションでの実地確認は未**（PR3 マージ後の `main` で hook を直接実行して注入を確かめたところまで）。次に `進行中` のタスクメモを持つタスクで、新しいセッション（または `/clear`）の冒頭に「進行中タスクメモ」の節が出るかを見る。
- **follow-up 候補**（起票していない）: mypy の対象に `block_main_edit.py`・`format_edited_file.py` を足す／`docs/arch/` のうち `entry.md`・`index.md`・`threading_utils.md`・`thumbnail_cache.md`・`utils.md` に「関連仕様」の行が無い（docs-check が PR3 で報告。本 Issue の範囲外の既存差分）。
- **雛形との差分**（次回の取り込みで突き合わせるとき用）: policy §8 の項目番号は雛形と揃え、読み替えた項目（A1・A6・A7・A10）は §8.1 の「雛形との違い」注記にある。yt-gui で足したもの — finish-task B-2 の分割 PR 条項、§5.2 止め時の規則 3〜5、hook のリンクの無い進行中の行・UTF-8 でない index の扱い、実装の委譲の義務 6、長いジョブの正本を §5.1 に。

[333-template-backport.md](333-template-backport.md) で、上流 #82〜#99 のうち docs だけで完結する 3 点（#87 / #92・#86・#98 の A12）を取り込んだ。取り込まなかった 7 項目とその理由は Issue #333 の本文と PR #335 の本文が正本。申し送り:

- **雛形の clone は `C:\Users\f8924\Documents\claude\claude-templates`**（[claude-rules-layer.md](claude-rules-layer.md) の `~/workspace/claude-templates` は古い）。**ローカルの作業ツリーは origin より遅れていることがある**ので、次回の突き合わせは必ず `git diff <基点> origin/main` で採る（今回は 13 コミット遅れていた）。**次回の基点は上流 `5b262d0`（= PR #99 マージ）**。
- **雛形との差分**（次回の突き合わせ用）: policy §8.1 の **A11 は欠番**（雛形の A11 と `scripts/adopter_tree.py` は雛形固有なので取り込まない）。A12 の「A11 と対」は「**A8 と対**」に読み替えた。いずれも §8.1 の「雛形との違い」注記が正本。上流 C6 の `consistency.py refs` の除外注記と、止め規則 箇条 5 の WARN の一文も落としてある。
- **上流 #80（記述を名指しで指す参照の様式と機械検査）は保留**。現行 docs の `.md:<行>` 参照が 0 件で動機が弱く、検査本体が `scripts/consistency.py`（yt-gui は非採用）だったため。**再検討する条件**は「恒久 docs に `.md:<行>` 参照が増えてきたとき」で、そのときは検査を `tests/` の pytest として書く（`tests/test_session_task_status.py` の前例）。上流側はこの機能で #90 / #91 / #92 の 3 本の修正を出しているので、取り込むならそれらを含めた版を見ること。
- **#326 の follow-up 候補のうち「mypy の対象に `block_main_edit.py`・`format_edited_file.py` を足す」は解決済み**（`pyproject.toml` の `[tool.mypy] files` に両方入っている）。
- **訂正ログの止め規則が実地で 2 回発火した**（訂正 3 件・箇条 1 と箇条 3）。3 件とも「自分が書く数・主張を、添えた手段で確かめずに書いた」型で、**まさにこの PR が強化した §8.3 C6 / §8.1 A1 の対象**だった。新設した箇条 4（当該タスクのメモを除外せずに洗う）は、メモ自身に残った 1 件まで見えたので設計どおり効いている。

[334-hook-failopen-tests.md](334-hook-failopen-tests.md) は [333-template-backport.md](333-template-backport.md) の follow-up。**A12 を入れた PR で見つけた穴を、次の PR で塞いだ**形になっている。申し送り:

- **A12 の実例は「塞いだら書き換える」。** `docs/testing/policy.md` の A12 の実例は、穴が未修理である前提の現在形で書いていたため、塞ぐ PR のマージで偽になるところだった（`evaluator` が検出）。**過去形にして、足したテスト名を添える**形に直してある。docs の実例は**実装が動けば腐る**ので、A12 の項目自体がその管理対象になる。
- **約束の言葉づかいまで錨にする。** docstring の「**黙って**通す」を stdout だけと読むと、stderr へ書く退行が素通りする（`evaluator` の変異で生き残りが判明）。stdout / stderr の両方を見る `_assert_silent` を入れた。**リポジトリで初めての stderr の assert**。
- **1 つの except 節で複数の型を束ねているコードは、型ごとにケースが要る。** `except OSError, subprocess.SubprocessError:` の tuple から片方を落とす変異は、残った型のケースしか無いと生き残る（`criteria-review` の指摘で条件に入れ、変異 M3 / M4 で実証した）。**同じ形は他の hook にもある**（`format_edited_file.py` の `except OSError, ValueError:`・`except json.JSONDecodeError, ValueError:`）ので、そこにテストを足すときも同じ観点で見ること。

**[240-hook-cross-repo.md](240-hook-cross-repo.md) の記述の訂正**: 同メモの「`tests/test_block_main_commit.py` 新設（**importlib 読込**・一時 git リポジトリで検証）」は**誤り**。同ファイルは初版から一貫して `sys.executable` で hook を**スクリプトとして起動**しており、`importlib` は使っていない（`grep -c "importlib" tests/test_block_main_commit.py` → 0）。**archive のメモ本文はその時点の記録として書き直さず、訂正はここと [testing/policy.md](../../testing/policy.md) §1 の hook の行に置く**（[#337](https://github.com/f8924919/yt-gui/issues/337) / [337-hook-test-method.md](337-hook-test-method.md)）。

[337-hook-test-method.md](337-hook-test-method.md) は [334-hook-failopen-tests.md](334-hook-failopen-tests.md) の着手前レビューが見つけた乖離。申し送り:

- **hook のテストは原則 in-process**（`importlib` + `monkeypatch`）。`block_main_commit.py` の全件スクリプト起動は**歴史的経緯であって模範ではない**（正本は [testing/policy.md](../../testing/policy.md) §1 の hook の行と直後の注記）。
- **`settings.json` に登録された `uv run …` の起動形式そのものは、どのテストも検証していない。** #235 の不発火（shell form で素の `git commit` が deny されなかった）は pytest ではなく**セッション内の実地 smoke** で見つかった。**疎通テストを足すかは今回見送った**（ユーザー判断 2026-09-22）ので、hook の登録形式を変えるときは実地確認を忘れないこと。
- **docs の記述を直すタスクで、直した本人が同じ型の誤りを 2 度入れた。** ① `policy.md` の同じ節に矛盾する 2 文を 9 行差で置いた（`evaluator` が一次資料を読んで検出）② 数を書かないと決めた節に数を残した（`docs-check` が検出）。**いずれも「書いた節を通しで読み直す」「数の単位を列挙で当てにいかない」で捕まる型**。
- **洗い出しの語は語形の揺れまで広げる。** `importlib で読み込み`（助詞あり）で引いて `importlib 読込` を取りこぼした（`evaluator` が検出）。

[357-template-backport.md](357-template-backport.md) で、上流 #100〜#111 のうち 3 点（#107・#104・#110）を取り込んだ。取り込まなかったものとその理由は Issue #357 の C7 と PR 本文が正本。申し送り:

- **次回の突き合わせの基点は上流 `06ec996`（= PR #111 マージ）。**
- **雛形との差分**（次回の突き合わせ用）: policy §8.0 の「A1 の対象」は、雛形が置き場（`scripts/` の測定器か否か）で分けるのに対し、yt-gui は 1 行目を性質（追跡下に残して繰り返し走らせる検出器）で定義し、2・3 行目を段で分けた。プローブの証跡は雛形の死因マッピングの md5 ではなく本文の `git hash-object`。段の表の A11 は欠番行、shell の罠の行は置かない。理由は policy §8.1 の「雛形との違い」注記。
- **上流 #100 の残り**（`evaluator.md` / `design-review.md` の Opus を使う理由の注記、`finish-task` / `harness-retro` の長い description、`git-workflow.md` の「1 時間以上を失った実例」）は取り込んでいない。次の `/harness-retro extract` の候補。
- **新規のタスクメモは `git add` するまで `git grep` に入らない。** 書き換えの洗い出し（git-workflow §5.2）を、メモが追跡外の新規ファイルのうちに流してメモ自身の当たりを落とし、旧定義の 1 行が残った（evaluator 1 巡目が指摘）。§5.2「当該タスクのメモは除外しない」は `:!` の除外にしか触れていないので、次の `/harness-retro` の候補。
- **§8.0 は yt-gui にプローブの運用実績が無い状態での導入**。実際に探索の段・証跡の段を踏むタスク（#84 のハング調査など）で、段の境とプローブの定義が判定できるかを見る。

### 区間ダウンロード

[81-download-sections.md](81-download-sections.md) は ffmpeg による後処理切り出しで完了した。通信量を節約できるネイティブ `download_ranges` 経路は [84-native-download-ranges.md](84-native-download-ranges.md) で再検討し、**採用しないことを確定した**（取得中に一時停止・中止・進捗が効かない）。再検討するのは yt-dlp の `FFmpegFD` が取得中に進捗を返すようになったときで、そのときは同メモの試しの run（旧 ffmpeg との対照・速度・精度）から読み直すこと。

### 同梱バイナリのピン自動更新

[284-pin-update-pr-ci.md](284-pin-update-pr-ci.md) で、自動起票された PR に必須 CI が発火しない問題を fine-grained PAT（secret `PIN_UPDATE_TOKEN`）で解消した。PAT 発行はオーナーの手作業で AI が代行できないため、**実装 PR のマージ（#291）と Issue のクローズ（PAT 登録＋実地確認）を二段階に分けて**進めている。同種の「人間の作業に依存する受け入れ条件」を持つタスクでは同じ切り分けが使える。

**申し送り**: PAT には有効期限がある。失効すると `GITHUB_TOKEN` にフォールバックし、**PR 本文の冒頭に警告注記が入った状態**でピン更新 PR が作られる。この注記を見たら PAT を再発行して secret を更新すること（手順は [build.md](../../build.md)「PR 作成トークン」）。期限管理が負担になったら GitHub App トークン（`actions/create-github-app-token`）への移行を検討する。

**訂正（2026-10-25）**: 上記の「失効すると `GITHUB_TOKEN` にフォールバックし、注記入りの PR が作られる」は誤りだった。フォールバックの判定は secret が空かどうかだけを見るので、失効した PAT ではフォールバックせず、PR 作成ステップが失敗する（注記も PR も出ない）。気づく手段はワークフローの失敗通知と、GitHub から届く期限切れの予告。正本は [build.md](../../build.md)「失効時の挙動と対応」。

~~**未解決**: `_select_latest_autobuild` が最新 autobuild タグへ無条件に再ピンするため、バージョン不変でも更新 PR が生成される。バージョン不変時は再ピンしない条件を入れるべきか判断が要る。~~

**訂正（2026-08-04）**: 上記は誤りだった。**バージョン不変でも毎回再ピンするのは意図的で、必要な動作**である。BtbN は古い `autobuild-*` タグを削除する（保持は直近約 2 週間の日次＋それ以前は月 1 本。3 週間前の日次タグは実際に 404）ため、週次で再ピンし続けないとピン URL が失効してリリースビルドが壊れる。同一バージョンのまま sha256 だけ変わる PR（#290 の翌日の #292）は無駄な churn ではなく、ピン先を生存させるための正常な動作。**「バージョンが変わらない限り再ピンしない」最適化を入れてはならない。** 誤解の原因だった `pins.json` / `refresh_pins.py` のコメントは実態と保持ポリシーの根拠を明記する形に修正済み（PR #294）。詳細は [build.md](../../build.md)「再ピンは『ffmpeg のバージョンが変わったとき』だけではない」。

派生する運用上の注意として、**週次 cron が 2 週間以上止まるとピンが失効しうる**。長期間止めた後はリリース前に `update-binaries.yml` を手動実行すること。

**macOS arm64 のピンの古さの検知（#412）**: [412-arm64-pin-staleness.md](412-arm64-pin-staleness.md)。arm64 は再ピンを人手のまま残し、古さだけを週次で検知して、ジョブの失敗で知らせる（直すまで毎週失敗する）。

**申し送り**:
- マージ時点では GitHub のランナーから一度も動かしていない。マージ後に main で `update-binaries.yml` を 1 回手動実行し、ランナーからの検査が警告 0 件で通ることを確かめる。ランナーで「検査できなかった」（構造の変化またはブロック）が出たら、それはピンではなく検査の作りの問題なので、すぐ直す。
- 失敗の通知を見て arm64 のピンを手で更新するときは、同じ PR でテストのフィクスチャ `tests/data/osxexperts_arm64_<版>.html` を実物から切り出し直す（`test_real_pins_json_arm64_matches_fixture_page` が落ちる）。
- ページ取得は一時的な失敗のときだけ取得し直す（10 秒・30 秒）。配布元は、キャッシュが切れたときに 503 を返すことがあるとみられる。同梱バイナリの取得側（`download_binaries.py`）の 429 / 503 への対応は #413 で扱う。

**取得の 429 / 503 への対応（#413）**: [413-download-retry-after.md](413-download-retry-after.md)。v0.8.2 のリリースで evermeet.cx の 429 を受けてビルドが落ちた件への対策。**申し送り**: 実際の配布元が `Retry-After` を返すかは確かめていない（配布元に 429 を出させることはできない）。次に 429 / 503 でリトライが走ったら、ジョブのログの診断の行（`状態=429 Retry-After=…`）で、ヘッダの有無と回復までの待ちを確かめる。待ちの上限を超えて制限が続くと回復しないので、そのときは手で再実行する。取得物を Actions のキャッシュで使い回して配布元へのアクセスを減らす案は、設計レビューで出たが今回の範囲外。

**同梱バイナリのミラー（#419）**: [419-mirror-binaries-release.md](419-mirror-binaries-release.md)。#418 のドライランで evermeet.cx が `Retry-After: 86400` の 429 を返した件と、BtbN の古いタグの削除への対策。**申し送り**: 初回の移行は手元から行い、osxexperts.net が手元のマシン（IPv6 は Cloudflare 経由）にも 429 を返した。名前解決を IPv4 に限ると通ったが、IPv6 が原因かは切り分けていない。手元から `--mirror-only` を実行して osxexperts で止まったら、時間を置くか IPv4 で実行し直す（タスクメモの「初回の移行の記録」）。マージ後の最初の週次の実行で、点検が警告なしで通ること・取得が走らないことを確かめる。

**入手元の切り替え（#430）**: [430-arm64-ffmpeg-source.md](430-arm64-ffmpeg-source.md)。osxexperts.net が 2026-11 末から 404 / 503、12/5 ごろから名前解決できなくなった件への対応。#412 の古さの検知は外し、arm64 も自動追従にした。**申し送り**:
- マージ時点では、ピン更新のワークフロー（`update-binaries.yml`）を新しい arm64 の追従でランナーから動かしていない（PR の作成先が main に固定でブランチから試せない）。マージ後に main で 1 回手動実行し、arm64 が「変更なし」で警告 0 件になることを確かめる（C5）。
- ランナーから `.sha256` と zip を取る経路は、新しいビルドが出た週に初めて通る。その週の PR で check-mac-ffmpeg が green になるかを見る。
- 旧ミラー `bin-ffmpeg-mac-arm64-9.1-b7f34412`（osxexperts 由来）は消していない。直近 3 版の削除は main の週次で働く。
- 公証（notarization）は確かめていない（[#39](https://github.com/f8924919/yt-gui/issues/39) の範囲）。
