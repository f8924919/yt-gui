# 同梱バイナリのサプライチェーン対策と更新運用 設計メモ

[← 研究メモ目次](.)

> 本メモは `scripts/download_binaries.py` が取得する外部バイナリ（deno / ffmpeg / ffprobe / danmaku2ass）の
> 完全性検証とバージョン更新運用の方針を定める。**(b) ピン留め + sha256 検証・(c) 週次自動更新 Workflow とも
> 実装済み**（`bin/pins.json` + `download_binaries.py` の `_verify_sha256`、`scripts/refresh_pins.py` +
> `.github/workflows/update-binaries.yml`）。運用は [docs/build.md](../build.md) に転記済み。
> 本メモは設計経緯の記録として残す。

---

## 1. 背景

`download_binaries.py` は同梱バイナリを **無検証** かつ **可変参照** で取得しており、ビルド時の上流侵害が
そのまま配布物に混入するサプライチェーンリスクを抱えている。構成上、以下の点でリスクが増幅される。

- `bin/` は `.gitignore` 済み（`.gitignore:11`）→ バイナリはリポジトリに固定されず、**リリースのたびにネットから取り直す**。
- `release.yml` が `--yes`（GPL 同意プロンプト省略）で取得 → そのまま PyInstaller でバンドルし、**ユーザー配布物に同梱**される。

HTTPS は通信経路（中間者攻撃）は守るが、**上流アカウント・CDN・ビルドパイプラインが侵害された場合は無力**である。

---

## 2. 現状の確認

| コンポーネント | 取得元 | 参照の固定性 | 完全性検証 |
|---|---|---|---|
| deno | github.com/denoland（公式） | `latest`（**可変**） | なし |
| ffmpeg (Win) | BtbN/FFmpeg-Builds | `master-latest` autobuild（**可変**） | なし |
| ffmpeg (mac) | evermeet.cx（第三者・個人） | `getrelease`（**可変**） | なし |
| ffmpeg (Linux) | johnvansickle.com（第三者・個人） | `ffmpeg-git-*-static`（**可変**） | なし |
| danmaku2ass | github.com/m13253 | **コミット SHA 固定**（`DANMAKU2ASS_REF`） | git の内容アドレス性 |

danmaku2ass のみ SHA 固定で実質的な完全性がある（理論上 SHA-1 衝突の懸念は残るが現実的脅威は低い）。
**残り 4 つは可変参照かつ無検証**で、特に evermeet.cx / johnvansickle.com は個人運営の第三者ビルドである。

> **追記（2026-07-20・#272）**: 上表は本メモ執筆時点の記録。その後 ffmpeg (Win) は不変 `autobuild-*` タグへのピンに移行し（#72）、ffmpeg (Linux) は johnvansickle.com が GitHub ランナーからの取得をブロックする問題（#265 で特定）と上流の更新停止を受け、取得元自体を BtbN/FFmpeg-Builds（win と同一の不変 `autobuild-*` タグ・`linux64-gpl` / `linuxarm64-gpl`）へ切り替えた（#272）。現行の供給元・検証方式は [docs/build.md](../build.md) の台帳表を正とする。

---

## 3. 方針: ピン留め + ハッシュ検証

### 3.1 ハッシュ検証だけでは不十分

`latest` / `master-latest` のような **可変参照のままハッシュだけ足しても意味がない**（取得物が変わるたびに
ハッシュも変わり事前固定できない）。対策は必ず次の 2 点をセットで行う。

1. **バージョン（タグ／リリース）をピン留め**して取得物を不変にする。
2. その不変物の **既知ハッシュ（理想は署名）を検証**する。

### 3.2 単一の台帳を真実の源にする

コンポーネントごとに **バージョン・URL・sha256** をまとめた台帳（`bin/pins.json` 想定）を真実の源とする。
`download_binaries.py` はこの台帳だけを見て取得・検証する。**更新＝台帳の差分を含む PR** となり、レビュー対象が
「バージョン番号とハッシュの変化」という監査しやすい形に収束する。

```jsonc
// bin/pins.json（想定スキーマ）
{
  "deno":          { "version": "v2.1.4",      "assets": { "<platform>": { "url": "...", "sha256": "..." } } },
  "ffmpeg-win":    { "version": "n7.1",         "url": "...", "sha256": "..." },
  "ffmpeg-mac":    { "version": "7.1",          "url": "...", "sha256": "..." },
  "ffmpeg-linux":  { "version": "7.1-static",   "url": "...", "sha256": "..." },
  "danmaku2ass":   { "ref": "ced8817..." }      // 既存どおり SHA 固定（git の内容アドレス性で担保）
}
```

ピン留めの理念は更新を止めることではなく、**更新を「暗黙（毎ビルド勝手に変わる）」から「明示（レビュー可能な PR 差分）」へ移す**ことにある。

---

## 4. 更新運用フロー

ピン留めの代償として ffmpeg / deno のセキュリティパッチへの追従が鈍るのを防ぐため、更新を 1 つの
レビュー可能なイベントとして回す。

| フェーズ | 内容 | 担い手 |
|---|---|---|
| 平常時 | 台帳どおりに取得・検証してビルド。台帳が固定なので取得物は不変。ffmpeg / ffprobe は配布元ではなく**このリポジトリの Release のミラー**から取得する（#419。[build.md](../build.md)「同梱バイナリのミラー」） | CI（`release.yml`） |
| 定期 | 週次の定期ジョブが上流最新を取得し、**上流チェックサム／署名で検証**してから、ffmpeg はミラーに置いて台帳を書き換え、更新 PR を自動起票（版が変わったときだけ。#419） | 定期 Workflow |
| レビュー | 人は「旧→新バージョン」「ハッシュ変化」「上流チェックサム照合結果」を確認して承認 | 人 |
| 緊急時 | 重大 CVE 検知時は定期ジョブを待たず、手動で台帳を更新し、手元で `refresh_pins.py --mirror-only`（BtbN は `--force-btbn`）を実行して**ミラーまで済ませてから** PR を切る（#419） | 人 |

GitHub package ではないため Dependabot は直接使えない。現実解は **「週次 cron の Actions で更新検知→検証→PR 自動起票」**
（Dependabot 相当を自前実装）であり、`release.yml` の取得ロジックを再利用する。

更新の検知対象には GitHub Security Advisories や各上流のリリースノートも含め、最低でも週次で確認する。

---

## 5. 更新時の信頼の確立

更新運用の肝は **「新ハッシュを取得物からそのまま計算して採用してはいけない」** 点にある
（攻撃済みの物のハッシュを記録するだけになる）。更新の瞬間こそ上流の真正性を確認する。優先順位は以下。

1. **署名検証**（あれば最優先）— Deno はリリースにチェックサム／署名がある。可能なら cosign / minisign で検証。
2. **上流公開のチェックサムと照合** — BtbN は各 zip の隣に `.sha256`、Deno は `*.sha256sum` を同梱。
3. **チェックサムが無い場合**（evermeet.cx / johnvansickle.com）— TOFU（Trust On First Use）を運用で補完する。
   別ネットワーク／別時刻での再取得一致確認、`ffmpeg -version` のビルド情報突き合わせなど複数経路で確認する。
   - **追記（2026-07-20・#272）**: johnvansickle.com は Linux ffmpeg の取得元としては廃止した（BtbN の不変 `autobuild-*` タグへ移行）。本項の TOFU 運用が現在も該当するのは evermeet.cx / osxexperts.net（macOS）のみ（2026-12-16 に arm64 を martin-riedl.de へ移したので、以後は evermeet.cx のみ。#430）。
   - macOS arm64 の ffmpeg は後日 osxexperts.net（evermeet と同一作者の Apple Silicon 静的ビルド）を追加した（[#42](https://github.com/f8924919/yt-gui/issues/42)）。同サイトは**展開後バイナリ**の sha256 をページ上で公開するため、台帳には zip ではなく展開後バイナリのハッシュを登録し（`ffmpeg-mac.arm64.verify = "binary"`）、展開後に照合する。API・署名サイドカーが無いため週次自動追従の対象外とし、更新はページの公開値を人手で確認する。
   - **追記（2026-11-28・#412）**: osxexperts は新版の公開時に旧版の zip を消すため、ミラー（#419）の前は、ピンが古いままだとリリースビルドが 404 で壊れた（v0.8.1 で発生）。再ピンは引き続き人手だが、**古さは週次で検知してワークフローを失敗させる**。検査はページ上の表示とピンの一致を見るだけで、zip の中身の真正性は人がページの公開 sha256 で確認する。この検査は #430 で入手元を切り替えたときに外した（自動追従に置き換えた。下の 2026-12-16 の追記）。
   - **追記（2026-12-02・#419）**: ffmpeg はピン更新のときに一度だけ配布元から取得して真正性を確かめ、このリポジトリの Release（prerelease）にミラーする。ビルドはミラーだけから取得して sha256 を照合し、配布元へはアクセスしない（evermeet.cx が GitHub のランナーに 24 時間の 429 を返したため）。真正性の確立（本節の優先順位）は、ミラーに置く前のピン更新の時点で行う点は変わらない。詳細の正本は [build.md](../build.md)「同梱バイナリのミラー」。
   - **追記（2026-12-16・#430）: macOS arm64 の入手元を ffmpeg.martin-riedl.de へ切り替えた。**

     **osxexperts.net をやめた理由**: 2026-11-29 に zip が 404 / 503 を返し始め（[ryanbarnal/dupesort#14](https://github.com/ryanbarnal/dupesort/pull/14)）、12/5 ごろにゾーンの A / AAAA が消えて名前解決できなくなった。ドメインの登録は有効（期限 2027-04-16）で、告知は見つからない。

     **新しい入手元**: martin-riedl.de のリリースビルド（スナップショットは使わない）。信頼の根拠は次のとおり（2026-12-16 に取得して確かめた値）。

     - **版ごとの URL**: `https://ffmpeg.martin-riedl.de/download/macos/arm64/<ID>_<版>/{ffmpeg,ffprobe}.zip`。`<ID>` はビルドの作成時刻の Unix 秒。履歴のページ（`/info/history/macos/arm64/release`）の 2022 年の 5.0 まで今も取得でき、新版の公開で旧版が消えることはない。同じ版を ID を変えて作り直すことがある（7.1 は 2 回、5.1.2 は 3 回）。
     - **最新のビルドの知り方**: `GET /redirect/latest/macos/arm64/release/<tool>.zip` の応答。`307` で、`Location: /download/macos/arm64/1795207104_9.1/ffmpeg.zip` のように相対パスを返す。HEAD は 4 回中 1 回 `404` を返したので使わない。
     - **公開の sha256**: zip ごとの `<zip>.sha256`。9.1 の中身は次のとおりで、取得した zip から計算した値と一致した。
       - `ffmpeg.zip.sha256`: `1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1  ffmpeg.zip`
       - `ffprobe.zip.sha256`: `6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd  ffprobe.zip`
       同じサイトに置かれているので、これだけでは TOFU と同じ強さ。台帳はこの zip の値で照合する（`verify: zip`。osxexperts の `verify: binary` はやめた）。
     - **コード署名**: zip の中身は実行ファイル 1 つ（`ffmpeg` / `ffprobe`）で、arm64 専用の Mach-O（cputype `0x100000c`）。署名の CodeDirectory の Team ID は `KU3N25YGLU`。CMS の証明書の鎖は `Developer ID Application: Martin Riedl (KU3N25YGLU)` → `Developer ID Certification Authority (G2)` → `Apple Root CA`。これは Windows で署名の欄を読み出しただけで、暗号的な検証ではない。暗号的な検証は、`pins.json` を変える PR と macOS arm64 のリリースのビルドで（x86_64 と週次の実行では確かめない）、取得の直後に、Apple の鎖・Developer ID・Team ID を縛る要件式（`anchor apple generic and … certificate leaf[subject.OU] = "KU3N25YGLU"`）での `codesign --verify --strict -R` で行う（[build.md](../build.md)「macOS arm64 の自動追従と署名の確認」）。`--verify` だけ、または `TeamIdentifier=` の文字列の照合だけでは Apple の鎖を確かめないので、要件式で縛る。そうすれば、同じサイトの sha256 が差し替えられても、Martin Riedl の Developer ID の鍵が無ければ通る署名は作れないので、TOFU より強い。公証（notarization）は確かめない（配布元のページによると、公証されているのはインストーラ（pkg）だけ）。
       - **macOS での実物**（2026-12-16。`release.yml` のドライラン run 49719152467 の macos-latest arm64）: 上の要件式での `codesign --verify --strict -R` が ffmpeg・ffprobe とも成功した。`codesign -dv --verbose=4` の標準エラーの行は `Authority=Developer ID Application: Martin Riedl (KU3N25YGLU)`・`Authority=Developer ID Certification Authority`・`Authority=Apple Root CA`・`TeamIdentifier=KU3N25YGLU`・`Timestamp=Nov 20, 2026 at 8:34:08 PM`・`Runtime Version=12.3.0`（全行は `tests/data/martin_riedl_arm64_9.1/codesign_dv_*.txt`）。
     - **最低の macOS**: `LC_BUILD_VERSION` の minos は 12.0。アプリの対応（macOS 12 以上。[spec/overview.md](../spec/overview.md)）と合う。osxexperts 版は 13.0 で、対応と食い違っていた。動的リンクは `/usr/lib` と `/System/Library/Frameworks` だけ。
       - **macOS での実物**（2026-12-16。`release.yml` のドライラン run 49720321336 の macos-latest arm64）: `otool -l` の `LC_BUILD_VERSION` は `minos 12.0`・`sdk 12.3`（ffmpeg・ffprobe とも `Load command 12`。塊は `tests/data/martin_riedl_arm64_9.1/otool_l_build_version_*.txt`）。`lipo -archs` は `arm64` だけ。
     - **構成**: `versions.txt` の configure の行は `--enable-gpl --enable-version3 --enable-openssl … --enable-libass … --enable-libx264 --enable-libx265 --enable-libmp3lame …`。アプリが使う libx264・aac・libmp3lame・flac・libass の `ass=` がそろう。GPLv3 として配る。
     - **対応ソースの案内**: FFmpeg のその版のタグと、配布元が公開するビルドスクリプト（`https://git.martin-riedl.de/ffmpeg/build-script`）を示す。配布元は版ごとのビルドスクリプトの commit を示していないので、ビルドスクリプトはリポジトリまでしか指せない。

     **追従**: 版ごとの URL が残り sha256 も機械で読めるので、週次で自動に追う（ビルド単位。作り直しも取り込む）。真正性の確立（本節の優先順位）は、ピン更新の時点の公開 sha256 と、`pins.json` を変える PR・macOS arm64 のリリースのビルドでの署名の確認の二段で行う（署名の確認は週次の実行では行わず、x86_64 には当てない）。詳細の正本は [build.md](../build.md)「macOS arm64 の自動追従と署名の確認」。

つまり **「更新時だけは人＋上流チェックサムで真正性を担保し、以後は台帳のピンで固定」** という二段構えとする。

---

## 6. 実装分解

本メモを正本に、以下の単位で後続 Issue を切る。

| # | Issue | 内容 | 対象 |
|---|---|---|---|
| (b) | [#32](https://github.com/f8924919/yt-gui/issues/32) | 台帳 `bin/pins.json` 導入 + `download_binaries.py` に sha256 検証ヘルパー追加（不一致は `raise` で中断）。各バイナリをバージョン固定 | `scripts/download_binaries.py`, `bin/pins.json`, [docs/build.md](../build.md) |
| (c) | [#33](https://github.com/f8924919/yt-gui/issues/33) | 週次 cron の Workflow で上流更新を検知・検証し、台帳更新 PR を自動起票（(b) を前提）。**実装済み** | `scripts/refresh_pins.py`, `.github/workflows/update-binaries.yml` |
| 補強 | — | GitHub Actions の artifact attestation / SLSA provenance（`actions/attest-build-provenance`）でビルド由来を署名 | `release.yml` |

danmaku2ass は SHA 固定済みで現状良好。厳密化するならビルド後バイナリのハッシュも台帳化する。

実装着手時（(b)）には、本メモの「更新運用フロー」「信頼の確立」を [docs/build.md](../build.md) のバイナリ取得
セクションへ正式版として転記し、本メモは設計経緯の記録として残す。
