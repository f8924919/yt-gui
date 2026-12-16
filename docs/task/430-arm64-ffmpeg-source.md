# macOS arm64 の ffmpeg の入手元を osxexperts.net から切り替える

> Issue: [#430](https://github.com/f8924919/yt-gui/issues/430)
> ステータス: 進行中
> ブランチ: `feature/430-arm64-ffmpeg-source`
> 基点: `90126c1`

受け入れ条件の正本は Issue（2026-12-16 に criteria-review を経て C1〜C12 に確定。同日 C3 (f)・(i) を直し、design-review を受けて C3・C4・C6・C7・C8 を補い C13 を足した。Issue のコメント参照）。設計の正本は [build.md](../build.md)「macOS arm64 の自動追従と署名の確認」、入手元の根拠は [research/binary-supply-chain.md](../research/binary-supply-chain.md) §5 の 2026-12-16 の追記。前のタスクは [#412](archive/412-arm64-pin-staleness.md)・[#419](archive/419-mirror-binaries-release.md)。

## 進捗

- [ ] C1 入手元の根拠（sha256 の出どころ・Team ID と確かめ方・最低の macOS・構成。値を作った行の引用） — 証跡: 未（Windows で読んだ値は research に記入済み。macOS の `codesign -dv` の出力はドライランの後に足す）
- [ ] C2 ピンの差し替え（9.1 `1795207104_9.1`・`verify: zip`・ミラーは了承の後） — 証跡: 未
- [ ] C3 自動追従（`run()` を通す。分岐 (a)〜(j)） — 証跡: 未
- [ ] C4 失敗の扱い（警告の内容・他のピンは続く・警告ファイルが残る・ワークフローの構造） — 証跡: 未
- [ ] C5 osxexperts に依存しない（grep の結果・フィクスチャと検査の削除・通信先・週次の green） — 証跡: 未
- [ ] C6 ミラーの点検の分岐（3 か所を `verify` で分ける・未知の値は例外） — 証跡: 未
- [ ] C7 ビルドの取得（`verify: zip` で照合・`verify: binary` の経路は残す） — 証跡: 未
- [ ] C8 署名の確認とスモーク（判定の関数・実物の `codesign` の出力・合否の基準・YAML の順序・Team ID の置き場所・ドライラン） — 証跡: 未
- [ ] C9 GPL の対応ソースの案内（NOTICES とミラーの本文） — 証跡: 未
- [ ] C10 PR 本文のまとめ（`_build_summary`・`arm_note`） — 証跡: 未
- [ ] C11 docs（節の置き換えとリンク・grep・人手の更新・限定句） — 証跡: 未（build.md・research は設計として先に更新済み）
- [ ] C12 測定器の証跡（変異 → red の表・実物との突き合わせ・対象の列挙） — 証跡: 未
- [ ] C13 PR での確認（`check-mac-ffmpeg.yml`。paths・macos-latest・取得 → 確認の順。この PR で green） — 証跡: 未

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

## 訂正ログ

| 日付 | 誤っていた主張 | 正しい事実 | 洗った伝播先 |
|---|---|---|---|

## 次にやること

1. テスト先行と実装を `implementer` 2 本に委譲中（2026-12-16）。ブリーフは `.brief/430-arm64-ffmpeg-source.md`（A: refresh_pins・download_binaries・update-binaries）と `.brief/430-check-mac-ffmpeg.md`（B: check_mac_ffmpeg・release.yml・check-mac-ffmpeg.yml）。委譲時の HEAD は `2f261b4`。実物のフィクスチャ `tests/data/martin_riedl_arm64_9.1/`（.sha256 と 307 の Location）は主エージェントが取得済み
2. 報告を受けたら、検証を自分で回し直す → 1 コミット目（コード・テスト。`bin/pins.json` は osxexperts のまま）→ 変異 → red の表
3. ユーザーの了承を得てミラーを作り、ピンを差し替える（2 コミット目。実物のピンとフィクスチャの突き合わせのテストも足す）→ ドライラン（release・check-mac-ffmpeg・update-binaries）→ `codesign -dv` と `otool -l` の実物をフィクスチャに足す

訂正ログ: 0 件
