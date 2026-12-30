# ビルドとバンドルバイナリ

PyInstaller でスタンドアロンバイナリをビルドする際の構成と、同梱する外部バイナリの取り扱いを記載。

## ビルドコマンド

```bash
uv run pyinstaller yt-gui.spec
```

ビルド成果物は `dist/yt-gui/` に出力される（macOS は `dist/yt-gui.app/`、Linux は加えて `dist/yt-gui-{version}-{arch}.AppImage`）。

## 同梱するバイナリ

| バイナリ | パス | 用途 |
|---|---|---|
| deno | `bin/deno[.exe]` | yt-dlp の JavaScript ランタイム（`js_runtimes` オプションで指定） |
| ffmpeg | `bin/ffmpeg/ffmpeg[.exe]` | 動画結合・音声変換（`ffmpeg_location` で指定） |
| ffprobe | `bin/ffmpeg/ffprobe[.exe]` | 動画メタデータ取得（`ffmpeg_location` から自動検索される） |
| danmaku2ass | `bin/danmaku2ass[.exe]` | ビリビリの弾幕 XML → ASS 字幕変換。ニコニコのコメント JSON は、アプリ内の変換（[nico_ass.md](arch/nico_ass.md)）が失敗したときだけ使う（`downloader.py` から subprocess 呼び出し） |

`yt-gui.spec` の `binaries` 設定でこれらをバイナリに同梱する。

## 同梱バイナリのライセンス（GPL/MIT 対応）

ffmpeg / ffprobe・danmaku2ass は GPL、deno は MIT ライセンスである。再配布義務（ライセンス全文・著作権表示の保持、GPL の対応ソース提供）を満たすため、リリース成果物にライセンス類を同梱する。

| 同梱物 | バンドル内パス | 生成元 |
|---|---|---|
| 本体 GPLv3 全文 | `licenses/LICENSE` | リポジトリの `LICENSE` |
| 各バイナリのライセンス本文 | `licenses/<component>/...` | `download_binaries.py` が配布アーカイブから抽出（BtbN zip / tar.xz・danmaku2ass clone） |
| サードパーティ告知 | `licenses/THIRD-PARTY-NOTICES.md` | `download_binaries.py` の `write_third_party_notices()` が生成 |

`THIRD-PARTY-NOTICES.md` は各コンポーネントの名称・ライセンス・著作権者・対応ソース入手先を列挙し、GPL が要求する**対応ソース提供の書面によるオファー**を兼ねる。アーカイブにライセンス本文を同梱しない配布元（macOS ffmpeg＝evermeet / martin-riedl.de、deno）については、対応ソース入手先を同告知に明記してこれを担保する（GPL 本文自体はバンドル同梱の `licenses/LICENSE` で参照可能）。

バイナリではないが、`yt_gui/nico_ass.py` は niconicomments（MIT）の式・定数・色表を移植しているので、`COMPONENTS` に載せて同告知に著作権表示と許諾表示の全文を出す（配布物ではソースのコメントが残らないため）。

`yt_gui/nico_ass.py` が文字の幅を測るので、Pillow（FreeType 拡張を含む）が配布物に入る。Python の依存は告知に載せない方針のまま。

`yt-gui.spec` は `bin/licenses/` 配下を再帰的に `licenses/` へ同梱する。これらは `bin/` 配下のためリポジトリにはコミットせず、ビルド時に毎回生成する。

## バイナリの自動取得

`scripts/download_binaries.py` で deno / ffmpeg / ffprobe / danmaku2ass を自動取得し `bin/` 配下に配置する。あわせて上記のライセンス本文を `bin/licenses/` に抽出し、`THIRD-PARTY-NOTICES.md` を生成する（ライセンス本文の抽出は失敗してもビルドは継続する）。`yt-gui.spec` のビルド時に自動呼び出しされる。

danmaku2ass は GitHub から `git clone` でソースを取得し、`sys.executable -m PyInstaller --onefile` で単独実行ファイルにビルドする。再現性のため master 追従ではなくコミットハッシュ（`DANMAKU2ASS_REF`）で固定する。ライセンスが GPL-3.0 なので ffmpeg と同様に同意プロンプトを通る（CI では `--yes` で省略）。

クロスビルド非対応のため、ターゲット OS と同じ OS 上でビルドする必要がある（GitHub Actions の OS マトリックスに準拠）。

```bash
# 既存ファイルがあればスキップ
python scripts/download_binaries.py

# 既存ファイルを強制的に再ダウンロード
python scripts/download_binaries.py --update
```

## ピン留めと sha256 検証

サプライチェーン対策として、deno / ffmpeg / ffprobe はバージョンを固定し、取得物を sha256 で検証する。設計の背景・経緯は [docs/research/binary-supply-chain.md](research/binary-supply-chain.md) を参照。

### 台帳 `bin/pins.json`

各バイナリの **バージョン・取得 URL・sha256** をまとめた台帳。`bin/` は `.gitignore` 対象だが、`pins.json` のみ追跡する（`.gitignore` で `bin/*` 除外 + `!bin/pins.json`）。`download_binaries.py` はこの台帳だけを見て取得し、ダウンロード後に sha256 を照合する。**不一致または sha256 未設定のときは取得物を削除して例外送出しビルドを中断する**（`_verify_sha256`、サイレント続行はしない）。

取得は一時的な破損・配布元の制限への耐性として**リトライ付き**（`_download_retrying`。#265、#413）。失敗は 2 種類に分けて待つ。**HTTP 429 / 503** は配布元の回数制限・過負荷なので、既定の長い待ちと、応答の `Retry-After`（秒数、または HTTP 日付）の長いほうだけ待つ（既定の待ちを下限にし、短い指定で取得がすぐ尽きないようにする。無い・解釈できない・過去・0 以下なら既定の待ちだけ）。1 回の待ちには上限があり、超える分は上限で切って待つ。ただし `Retry-After` が `_THROTTLE_GIVE_UP_SEC`（600 秒）を超えるときは、待っても回復しない制限とみなして取り直さずにその場で失敗させ、その旨と値を診断に出す（evermeet.cx が `Retry-After: 86400` を返したことがある。#419。ピン更新で配布元から取得するときも同じリトライを通る）。429 / 503 のときだけ取得の回数を増やす（待ちの列・上限は `_THROTTLE_WAITS_SEC` / `_THROTTLE_MAX_WAIT_SEC` が正本で、回数 `_THROTTLE_ATTEMPTS` は待ちの列の長さ + 1 から導く）。2 種類の失敗は別々に数え、それぞれの上限で止まる（1 ファイルあたりの最悪の取得回数・待ちの合計は、この 2 つの上限から決まる）。**それ以外の失敗**（他の HTTP エラー、404 / 410、接続失敗・timeout、sha256 **不一致**）は短い指数バックオフ（`_download_verified` の `retries` の既定で計 3 回）のままで、`Retry-After` は読まない。**sha256 未設定（台帳の設定エラー）は即時中断しリトライしない**。配布元の制限が待ちの上限を超えて続く場合は回復せず、ビルドは失敗する（その場合は手動で再実行する。v0.8.2 のリリースでは evermeet.cx の 429 で macOS x86_64 のビルドが落ち、5 分置いた手動の再実行で回復した）。毎試行の失敗時には切り分け用の診断情報（取得バイト数・応答 Content-Length・ファイル先頭 16 バイト hex・429 / 503 とそれ以外の失敗の回数・HTTP の状態・`Retry-After` の生の値・次に待つ秒数）を出力し、取り尽くしたときは最後の状態と待った秒の合計を出してから最後の例外を送出する。ダウンロード実装は `refresh_pins.py` と同イディオム（`urlopen` チャンク書き込み・timeout・UA ヘッダー）に揃える — 同一ランナー環境で `refresh_pins.py` は成功し `urlretrieve`（既定 UA・timeout なし）の本スクリプトのみ失敗した観測に基づく。背景: GitHub ランナー ↔ 上流 CDN 間で取得内容が毎回異なる破損を観測（v0.6.1 / v0.6.2 リリース時・ffmpeg-linux）。#265 の診断で実体は johnvansickle.com が GitHub ランナーの IP レンジへ HTML チャレンジページを HTTP 200 で返すブロックと確定し、ffmpeg-linux は取得元自体を BtbN（GitHub リリースアセット。ブロックなし）へ切り替えて解決した（#272）。リトライは他コンポーネントの一時破損対策として引き続き有効。`verify: binary` のピン（展開後バイナリの sha256 で照合する経路。以前の `ffmpeg-mac.arm64`＝osxexperts.net が使っていた。#430 で arm64 は `verify: zip` に移り、今この経路を使うピンは無いが、経路は残す）も同じ `_download_retrying` で取得し、取得の直後に zip の中身（CRC・対象のファイルがあること）を検査して、転送中に壊れた zip は取得ごと取り直す。展開後の sha256 不一致は、差し替え・改ざんの疑いなので取り直さずに中断する（公開値が展開後バイナリの値のため、照合は展開の後）。回数制限を HTTP 200 の HTML などで返す配布元（#265 の johnvansickle.com）は、429 ではなく sha256 不一致・zip の破損として短いリトライに入るので、長い待ちは効かない。

| コンポーネント | 台帳キー | 固定対象 | 備考 |
|---|---|---|---|
| deno | `deno` | バージョン付きリリースタグ + プラットフォーム別アセット | 上流 `<asset>.zip.sha256sum`（authoritative）と照合 |
| ffmpeg (Win) | `ffmpeg-win` | BtbN の **n リリースビルド**（日付固定の不変 `autobuild-*` タグのアセット。master ローリング・`latest` タグは不可）を**このリポジトリの Release にミラー**したアセット | zip を取得して sha256 算出。`upstream_url` に BtbN の URL |
| ffmpeg (mac x86_64) | `ffmpeg-mac.x86_64` | evermeet の versioned zip（ffmpeg / ffprobe 個別）のミラー | `verify: zip`（zip の sha256 を照合）。GPG `.sig` 検証が望ましい |
| ffmpeg (mac arm64) | `ffmpeg-mac.arm64` | ffmpeg.martin-riedl.de の Apple Silicon 静的ビルド（リリースビルド。版ごとの URL `<ID>_<版>`）のミラー | `verify: zip`（配布元の `<zip>.sha256` と照合）。Developer ID の署名の Team ID（`team_id`）を台帳に置き、PR の check-mac-ffmpeg と macOS arm64 のリリースのビルドで確かめる（x86_64・週次の実行では確かめない）（後述「[macOS arm64 の自動追従と署名の確認](#macos-arm64-の自動追従と署名の確認)」。#430） |
| ffmpeg (Linux) | `ffmpeg-linux` | BtbN の **n リリースビルド**（`linux64-gpl` / `linuxarm64-gpl` tar.xz、arch 別。ffmpeg-win と同一の不変 `autobuild-*` タグ）のミラー | tar.xz を取得して sha256 算出 |
| danmaku2ass | `danmaku2ass` | git コミット SHA（`ref`） | 内容アドレス性で担保するため **sha256 検証対象外** |

`danmaku2ass` の `repo` / `ref` は台帳を単一ソースとし、`download_binaries.py` の定数はここから読む。

### 更新運用

ピン留めの目的は更新の停止ではなく、**更新を「毎ビルド可変取得」から「レビュー可能な PR 差分」へ移す**ことにある。更新は `bin/pins.json` の差分を含む PR として行い、レビュアはバージョンと sha256 の変化を確認して承認する。

- **更新時の信頼の確立**: 新しい sha256 は取得物から計算してそのまま採用しない。上流の署名・公開チェックサム（Deno `.sha256sum`）と照合する。BtbN（win / linux）は不変 `autobuild-*` タグのアセットを取得して sha256 を算出する（タグの不変性が参照の固定を担保）。チェックサム非公開の項目（evermeet）は GPG `.sig` 検証や別経路での再取得一致で TOFU を補完する。macOS arm64（ffmpeg.martin-riedl.de）は配布元が zip ごとに公開する `<zip>.sha256` と照合して登録し（`verify: zip`）、加えて `pins.json` を変える PR と macOS arm64 のリリースのビルドで、Apple の Developer ID の署名と Team ID を確かめる。版ごとの URL が残り sha256 も機械で読めるので、週次で自動に追う（後述「[macOS arm64 の自動追従と署名の確認](#macos-arm64-の自動追従と署名の確認)」。#430。以前の osxexperts.net は 2026-12 に止まった）。
- **自動追従（週次）**: `.github/workflows/update-binaries.yml` が毎週 `scripts/refresh_pins.py` を実行し、上流最新を解決・検証して `bin/pins.json` を更新する PR を自動起票する（差分が無ければ PR は作らない）。検証根拠（旧→新・上流チェックサム照合結果）は PR 本文に出力されるため、レビュアは差分の確認だけで承認できる。
- **手動での差し替え手順**: ①`scripts/refresh_pins.py` を実行（または手動で上流バージョン URL を確認）→ ②上流チェックサム／署名で真正性を確認 → ③`bin/pins.json` の `version` / `upstream_url`（配布元の URL）/ `sha256` を更新し、`url` も配布元の URL にしておく → ③の続き: 手元で `uv run python scripts/refresh_pins.py --mirror-only` を実行してミラーし、`url` をミラーに書き換える（前述「同梱バイナリのミラー」の「人手の更新」）→ ④ミラー済みの状態で PR を出してレビュー。重大 CVE 時は週次を待たず手動で実施する。
- **ffmpeg-win / ffmpeg-linux の不変ピン（ドリフト対策）**: BtbN の `latest` はローリングタグで、同一バージョン（例 `n8.1`）でも上流が再ビルドするたびに同名アセットの中身＝ sha256 が変わる。これを `pins.json` に固定するとリリース CI が sha256 不一致で失敗するため、**日付固定の不変 `autobuild-YYYY-MM-DD-HH-MM` タグ配下のアセット URL にピンする**。`refresh_pins.py` は `releases/latest` ではなく最新の `autobuild-*` リリースを解決し（`_select_latest_autobuild`）、その中の最新ブランチの gpl アセット（win: `ffmpeg-nX.Y.Z-<N>-g<hash>-win64-gpl-X.Y.zip`、linux: 同形式の `linux64-gpl` / `linuxarm64-gpl` tar.xz）を選んで不変 URL を書き込む（`_select_btbn_versioned_asset`）。**win と linux はリリース一覧の取得・タグ解決を `refresh_pins()` で 1 回だけ行い、解決済みリリースを両 refresher へ引数で渡すことで、同一実行内で必ず同一タグ・同一バージョンへ揃える**。linux の amd64 / arm64 もバージョントークンの一致を検証し、不一致・アセット欠落時は例外で中断する（fail-closed。その週の週次 refresh は PR 不作成で止まる）。新バージョン追従時もこの仕組みで自動的に新しい不変タグへ再ピンされる。johnvansickle.com（旧・Linux 取得元）は GitHub ランナーからの取得ブロックと上流更新停止のため #272 で廃止した。

- **再ピンは BtbN のタグの版が変わったときだけ（#419 で変更）**: 以前は、BtbN が古い `autobuild-*` タグを約 2 週間で消す（観測した保持ポリシーは 2026-08-04 時点で「直近およそ 2 週間の日次ビルド＋それ以前は月 1 本」）ため、版が変わらなくても毎週必ず最新の `autobuild-*` タグへ再ピンしていた（#290・#292）。#419 で ffmpeg を**このリポジトリの Release にミラー**するようにしたので（下の「[同梱バイナリのミラー](#同梱バイナリのミラー)」）、ピンはミラーのアセットを指し、BtbN がタグを消してもビルドは壊れない。そこで、**BtbN のタグの版**（`n9.1-7-gb19b76de55` の `n9.1`。`_btbn_tag_version`）が変わったときだけ取得して再ピンする。ブランチ上の commit が進んだだけでは再ピンしない（ユーザー確認）。
### 同梱バイナリのミラー

ffmpeg / ffprobe（`ffmpeg-win`・`ffmpeg-linux`・`ffmpeg-mac.x86_64`・`ffmpeg-mac.arm64`）は、ピン更新のときに一度だけ配布元から取得し、**このリポジトリの Release にミラー**する（#419）。ビルド（`download_binaries.py`）はミラーのアセットだけを取得して sha256 を照合し、配布元へはアクセスしない。配布元の回数制限（evermeet.cx は GitHub のランナーに `429` と `Retry-After: 86400` を返したことがある。2026-12-01）と、BtbN の古いタグの削除の影響を受けないようにするため。deno は対象外（GitHub Releases のタグは消えず、制限にも当たっていない）。

- **置き場**: Release を **prerelease** で作る（`releases/latest` に出ないので、アプリの更新通知と Latest の表示に影響しない）。タグは `bin-ffmpeg-<コンポーネント>-<版>-<sha256 の先頭 8 桁>`（例 `bin-ffmpeg-win-n9.1-7-gb19b76de55-9eed0a1d`。複数のアセットを持つコンポーネントは、各アセットの sha256 を名前順につないだものの sha256 の先頭 8 桁）。BtbN は同じ版の名前のまま中身の違うビルドを出すので、版だけでは中身を区別できない。`linux` は amd64・arm64、`mac-*` は ffmpeg・ffprobe を 1 つの Release に置く。アセットの名前は配布元のファイル名のまま。Release の本文に、GPL であること・配布元・その版の正確な対応ソース（FFmpeg のその版の commit / タグ、BtbN ならその autobuild タグが指す commit のビルドスクリプト（BtbN はタグを約 2 週間で消すので、タグではなく commit で示す。2026-12-02 ユーザー確認）、mac は配布元が示すソースの案内）・各アセットの sha256 を書く。アプリの `v{version}` のタグとは接頭辞で分かれ、`release.yml` の version-gate（`refs/tags/v$version` の完全一致）とリリースノートの差分の起点にも影響しない（2026-12-02 に試しの prerelease を作って確かめた。#419 のタスクメモ）。GitHub の不変リリース（immutable releases）を有効にすると、公開後にアセットを足せず消したタグも再利用できなくなるので、この仕組みとは両立しない
- **台帳**: `pins.json` の `url` はミラーのアセット、`upstream_url` は配布元の URL（`url` と同じ階層に置く。win は直下、linux は `assets.<arch>`、mac は `<arch>.<tool>`）。`sha256` は今までどおり（zip / tar.xz の値。`verify: binary` のピンだけは展開後バイナリの値で、今そのピンは無い）。`upstream_url` は参考情報で、BtbN の URL は約 2 週間で取得できなくなる
- **ピン更新**（`refresh_pins.py`）: refresher は**版だけで判断**し、配布元で版が変わったとき（BtbN はタグの版。win と linux は 1 回だけ判断して揃える。evermeet は info API の版。arm64 は martin-riedl.de のビルド単位で、後述）だけ、配布元から取得して確かめ、ミラーにアセットを置いてから `pins.json` を書き換える。アセットが既にあれば置き直さず、GitHub の API が返すアセットの `digest` が台帳の sha256 と合うことだけ確かめる（合わなければ失敗）。配布元からの取得も `download_binaries._download_retrying` を通る
- **ミラーされていないピン**: BtbN は、ミラーされていなければ最新の autobuild から win と linux をまとめて取り直してミラーする（今のピンの URL は約 2 週間で消えるため）。macOS（evermeet・martin-riedl.de）は、`url` がミラーでなければ `upstream_url`（無ければ `url`）から取得し、台帳の sha256 と照合してから（`verify: binary` のピンは展開後のバイナリ）ミラーし、`url` を書き換える。ランナーが配布元に制限されているときは、手元のマシンから `uv run python scripts/refresh_pins.py --mirror-only` で同じことができる（`gh` の認証を使う。`pins.json` を書き換えるので、その差分を PR にする）
- **ミラーの点検**: 週次の実行で、`pins.json` が指すミラーのアセットがあること・`state` が uploaded であること・`digest` が台帳の sha256 と合うこと（`verify: binary` のピンは台帳が展開後の値なので、あることだけ。分けるのはコンポーネント名ではなくピンの `verify` の値で、未知の値は例外にする。#430）を確かめ、異常なら arm64 の追従の警告と同じく警告してジョブを失敗させる
- **復旧の手順**: ミラーが消えた・壊れたと知らせを受けたら、手元で `--mirror-only` を実行する（ミラーが無い・壊れているピンもミラーし直す）。どのコンポーネントも、`upstream_url` から取り直して台帳の sha256 で照合してから（`verify: binary` のピンは展開後のバイナリ）置き直す。アセットはあるが `digest` が合わない・`state` が uploaded でないときは（`verify: binary` のピンは台帳が展開後の値なので `digest` では検出せず、`state` とアセットの有無だけで判断する）、`--mirror-only` のときだけ**そのアセット 1 つを消して置き直す**（Release とタグは残す。`--clobber` は使わない。2026-12-02 ユーザー確認）。週次の実行では直さずに失敗する（無いアセットを置き足すことだけはする）。BtbN の Release ごと消えていて作り直すときは、本文に書く commit を autobuild タグから引き、引けなければ作らずに止まる（一時的な失敗なら実行し直す）。BtbN で `upstream_url` が既に消えていれば、`--force-btbn` で最新の autobuild から取り直す（版が変わりうるので、その差分を PR でレビューする）。BtbN の取り直しでは、取得の前に win・linux（amd64・arm64）の版が揃っていることを確かめ、揃わなければ何も置かずに止まる
- **人手の更新**（重大な CVE で同じ版の BtbN を取り直すとき・arm64 の自動追従が配布元の障害で止まっているとき）: `pins.json` を編集したら（arm64 は `version`・`upstream_url`・`sha256`。sha256 は配布元の `<zip>.sha256` で確かめる）、手元で `--mirror-only`（BtbN は `--force-btbn`）を実行してミラーまで済ませてから PR を出す。`url` が配布元のままの PR は、実物の `pins.json` を読むテストで落ちる
- **古いアセット**: コンポーネントごとに、公開日時（`published_at`）の新しい順に**直近 3 版**のミラーを残し、それより古いミラーの Release とタグを消す（`_MIRROR_KEEP`）。書き換え後の `pins.json` と、`gh api` で読む main の `pins.json` が指すタグは、数にかかわらず消さない。消すのは main での週次の実行だけ（`--mirror-only` と他のブランチでは消さない）。タグ名がコンポーネントと版の形に完全に一致し、prerelease で下書きでないものだけを対象にする。一覧の取得に失敗したら止め、削除の失敗は警告にとどめる。アプリの `v*` の時点のピンは守らないので、数版より前のアプリのコミットはビルドし直せない
- **失敗の扱い**: ミラーの作成・照合に失敗したら、その週のピン更新は失敗で止める（`pins.json` は書かない。arm64 の追従の中のミラーの失敗は例外で、arm64 だけ見送る。後述）。ミラーした版は消えないので、止まってもビルドは壊れない。evermeet の info API の制限などでも、deno と BtbN の更新まで止まる（arm64 の追従の失敗が他の更新を止めないのとは扱いが違う。後述）
- **ミラーが取れないとき**: ビルドは配布元へ取りに行かずに失敗する（取りに行くと、配布元の制限の問題が戻るため）。上の復旧の手順で直す
- **トークン**: ワークフローでは `github.token`（`contents: write`）を Refresh pins に `GH_TOKEN` で渡し、アセットを置き、古いものを消し、BtbN の API の呼び出しにも使う

## バージョン管理（単一ソース）

アプリのバージョンは **`pyproject.toml` の `[project] version` を唯一のソース** とする。更新時はこの 1 箇所だけを書き換える。

| 参照先 | 取得方法 |
|---|---|
| ウィンドウタイトル（実行時） | `yt_gui.get_version()` → `importlib.metadata.version("yt-gui")` |
| macOS `.app` の `CFBundleShortVersionString` | `yt-gui.spec` が `tomllib` で `pyproject.toml` を読み取り注入 |
| Windows `.exe` のバージョンリソース | `yt-gui.spec` が `VSVersionInfo` を組み立て `EXE(version=...)` に渡す（`FileVersion` / `ProductVersion`） |
| Linux AppImage のファイル名 | `scripts/build_appimage.py` が `get_version()` を用い `yt-gui-{version}-{arch}.AppImage` とし、`VERSION` 環境変数も設定 |

`importlib.metadata` で実行時にバージョンを解決するため、以下が前提となる。

- `pyproject.toml` に `[build-system]`（hatchling）を定義し、`uv sync` で yt-gui 自身をパッケージとしてインストールしてメタデータ（`*.dist-info`）を生成する。
- PyInstaller バンドルでもメタデータを解決できるよう、`yt-gui.spec` の `datas` に `copy_metadata('yt-gui')` を追加して `*.dist-info` を同梱する。

> メタデータが見つからない場合 `get_version()` は `"unknown"` を返す（クラッシュさせない）。Windows のバージョンリソースは `pyproject.toml` の値を直接読むため `"unknown"` にはならないが、AppImage のファイル名は `get_version()` 経由のため `uv sync` 未実施時は `unknown` を含みうる。

## CI / リリース自動化（GitHub Actions）

`.github/workflows/release.yml` が、`main` への push を契機にタグ作成からリリース公開までを自動化する。詳細な設計は [docs/task/archive/release-workflow.md](task/archive/release-workflow.md) を参照。

### トリガーと冪等性

`pyproject.toml` の `[project] version` を読み取り、`v{version}` タグが**未存在のときだけ**リリース処理を実行する（コミット差分ではなくタグ有無で判定するため冪等）。バージョンを上げて `main` にマージするだけで一連の処理が走り、バージョン無関係の push やワークフロー再実行では何もしない。

`workflow_dispatch`（手動実行）は**ビルド検証専用のドライラン**として動作する: タグ・リリースの作成は行わず（`tag` / `release` ジョブは **push イベントかつ `should_release` のときのみ**実行）、選択したブランチの HEAD を checkout して `build` マトリクスだけを実行する。concurrency グループはイベント種別で分離し、ドライランが本番リリースをブロックしない。同梱バイナリの差し替え等、リリース前にビルド成立と成果物を確認したいときに使う（#272 で導入）。

### ジョブ構成

| ジョブ | 役割 |
|---|---|
| `version-gate` | version を読み、`v{version}` タグの有無で `should_release` を決定 |
| `tag` | `should_release` のとき `v{version}` タグを作成・push |
| `build` | OS マトリックスでビルドし成果物を artifact 化 |
| `release` | artifact を集約し `gh release create v{version}` に添付 |

`GITHUB_TOKEN` で作成したタグは別ワークフローを再トリガーしない仕様のため、`tag` → `build` → `release` を `needs` で同一実行内に連結している（PAT 不要）。

依存取得の高速化のため、`setup-uv` は `test.yml` / `release.yml` とも `enable-cache: true` で uv キャッシュを使う（キャッシュキーは OS と `uv.lock` から自動生成されるため、4 OS マトリクスでも追加設定は不要。#213）。

`build` がアップロードする `dist-*` artifact は、同一実行内の `release` ジョブが `download-artifact` で集約するためだけの中間成果物である。配布物は GitHub Release のアセットとして恒久的に残り（Actions ストレージ枠とは別カウント）、実行完了後に artifact 自体は不要になる。private リポジトリは Actions ストレージの無料枠が小さく、リリースごとに数百 MB の artifact が蓄積すると容量警告に達するため、`upload-artifact` に `retention-days: 1` を設定して翌日に自動失効させている。

### OS マトリックスと成果物

クロスビルド非対応のため各 OS ランナーでビルドする。

| ランナー | アーキ | 成果物 |
|---|---|---|
| `windows-latest` | x64 | `yt-gui-{version}-windows-x64.zip`（`dist/yt-gui/` を圧縮） |
| `macos-latest` | arm64 | `yt-gui-{version}-macos-arm64.zip`（`dist/yt-gui.app` を `ditto` で圧縮） |
| `macos-15-intel` | x86_64 | `yt-gui-{version}-macos-x86_64.zip`（`dist/yt-gui.app` を `ditto` で圧縮） |
| `ubuntu-22.04` | x64 | `yt-gui-{version}-x86_64.AppImage`（spec が生成） |

OS 非依存の成果物として、ブラウザ拡張の zip を Linux ランナーで併せて生成する。

| 成果物 | 内容 |
|---|---|
| `yt-gui-extension-{version}.zip` | `extension/` 一式（`manifest.json` / `background.js` / `popup.*` / `format_choice.js` / `options.*` / `_locales/` / `icons/`）。zip 化の直前に `scripts/sync_extension_version.py` で `manifest.json` の version を `pyproject.toml` に同期する |

- macOS は arm64 / x86_64 の 2 アーキを別ランナーでビルドする。`PyInstaller` は `target_arch=None`（ランナーのネイティブ arch）でビルドし、deno・ffmpeg・ffprobe はダウンロード時に `platform.machine()` で arch を解決するため、ランナーごとに対応 arch のバイナリが同梱される。zip 名は matrix の `macos_arch` で出し分ける。
  - Intel ランナーは `macos-13` 退役後の標準 Intel イメージ `macos-15-intel` を使用する。
  - ffmpeg/ffprobe は arm64 = ffmpeg.martin-riedl.de（Apple Silicon ネイティブ。#430 までは osxexperts.net）、x86_64 = evermeet.cx を配布元とし、ビルドはこのリポジトリの Release のミラーから取得する（`bin/pins.json` の `ffmpeg-mac.<arch>`。前述「同梱バイナリのミラー」）。両 arch ともネイティブで動作し、arm64 成果物の Rosetta 依存は解消済み。
  - macOS arm64 のビルドでは、取得の直後・PyInstaller の前に `scripts/check_mac_ffmpeg.py` で ffmpeg / ffprobe の署名（Apple の鎖と Team ID を縛る要件式での `codesign --verify --strict`）・arch と最低の macOS・アプリが使う変換のスモークを行い、どれかが失敗したらビルドを止める（後述「[macOS arm64 の自動追従と署名の確認](#macos-arm64-の自動追従と署名の確認)」。PyInstaller が署名を付け直すので、この位置でしか配布元の署名を確かめられない）。x86_64 では行わない。
- `ubuntu-22.04` を採用するのは glibc 互換性のため（新しい glibc でビルドした AppImage は古い環境で起動しない）。
- ビルド前に `scripts/download_binaries.py --yes` を実行して GPL 同意プロンプトを自動承認する（spec 内の再呼び出しは既存ファイルありでスキップ）。
- Linux ランナーでは `binutils`（objdump）・`file`（appimagetool）を apt で導入する。
- Linux ビルドでは取得直後の ffmpeg / ffprobe に対し**スモークステップ**を実行する: BtbN linux ビルドはコーデック等を静的に組み込み **glibc コアのみ動的リンク**するため、`ldd` の動的依存が glibc コアの whitelist（libc / libm / libdl / librt / libpthread / libmvec / libgcc_s / ld-linux / linux-vdso）に収まることを確認し（範囲外の `.so` 依存は fail、完全静的なら即 pass）、`-version` 実行と lavfi 入力での実変換 1 本で動作を検証する。アプリ本体（PyInstaller ビルド）も同等の glibc 依存を持つため、glibc コア依存は AppImage の動作要件を追加しない（BtbN の要求 glibc 2.28+ は本体要件より緩い）。AppImage には同一バイトが同梱されるため、これで配布物内の ffmpeg の動作を担保する（#272）。

### 成果物の来歴署名（SLSA provenance / artifact attestation）

`release` ジョブが GitHub Release を作成する直前に `actions/attest-build-provenance` で配布成果物（zip / AppImage）へ来歴署名を付与する。「この成果物が確かに本リポジトリの `release.yml` が当該 commit から生成した物である」ことを暗号的に検証可能にし、配布物の差し替え・偽造を検知できるようにする（同梱バイナリ＝入力のピン留めと合わせ、供給網の入力・出力の両端を固める）。

- Sigstore のキーレス署名（OIDC + Fulcio + Rekor 透明性ログ）を用いるため秘密鍵管理は不要。`release` ジョブに `id-token: write` / `attestations: write` を付与する。
- 公開する物と同一バイトを subject にするため、Release 作成の直前に `assets/**/*.{zip,AppImage}` を対象に署名する。
- **`actions/attest-build-provenance` は個人所有の private リポジトリでは利用できない**ため、`if: ${{ !github.event.repository.private }}` でガードし private のときはスキップする（スキップ時も Release 作成は続行する）。public 化すれば自動で署名が有効になる。

配布物の検証（任意・第三者が実行可能）:

```bash
gh attestation verify <ダウンロードしたファイル> --repo f8924919/yt-gui
```

### 留意点

- **コード署名なし**: Windows は SmartScreen 警告、macOS は Gatekeeper でブロックされる（未署名アプリのため）。署名・公証は別途対応が必要（バックログ: [#39](https://github.com/f8924919/yt-gui/issues/39)）。
- **provenance はコード署名ではない**: 上記の来歴署名は `gh attestation verify` による帯域外検証であり、OS の SmartScreen / Gatekeeper 警告は**解消しない**。起動時警告の解消には Authenticode / Apple Developer ID 署名・公証が別途必要（[#39](https://github.com/f8924919/yt-gui/issues/39)）。
- **検証はオプトイン**: 主な受益者は監査者・再配布者・自動化・インシデント対応。`release.yml` 自体（write 権限）が侵害された場合は防げないが、Rekor に証跡が残る。

### リリース後の実資産スモーク

**外部サービスの本番 API・実リリース資産に依存する機能**（更新チェック・attestation 検証のような GitHub Releases / API 連携等）を含むリリースでは、公開直後に**実リリース資産・本番 API に対する E2E スモーク**を行い、pass を確認してからリリース完了（アナウンス・タスク完了）とする。

- 例: 更新チェック系の変更なら、旧バージョンを偽装した実バイナリで新リリースを検知・処理できることを確認する。
- 背景（#262）: attestations API の破壊的変更は開発時の PoC 成功後に GitHub 側で発生し、リリース資産と本番 API の組み合わせでしか検出できなかった。外部契約の変更は**防止できない**ため、この種の機能は「リリースのたびに実資産で検出する」運用で補う（経緯は [docs/research/app-update.md](research/app-update.md) の Phase B 撤去節）。

## 同梱バイナリのピン自動更新（GitHub Actions）

`.github/workflows/update-binaries.yml` が週次（毎週月曜 06:00 UTC）と手動実行で `scripts/refresh_pins.py` を走らせ、上流最新を解決・検証して `bin/pins.json` を更新する PR を自動起票する。「ピン留めと sha256 検証」の更新運用を担う。

| 項目 | 内容 |
|---|---|
| トリガー | `schedule`（週次）+ `workflow_dispatch`（手動） |
| 検証 | deno は上流 `.sha256sum` と照合。BtbN（win / linux）は最新の不変 `autobuild-*` タグのアセットを、タグの版が変わったときだけ取得し sha256 算出（`latest` ローリングは使わない。win / linux は同一タグ・同一バージョンに揃える）、evermeet（mac x86_64）は info API のサイズ・GPG `.sig` 有無を確認（TOFU）、martin-riedl.de（mac arm64）は最新のリリースビルドを `<zip>.sha256` と照合（署名は週次では確かめず、PR の check-mac-ffmpeg と macOS arm64 のリリースのビルドで確かめる） |
| ミラー | ffmpeg を取得したら、このリポジトリの Release（prerelease）にアセットを置いてから `pins.json` をそのアセットに書き換える。ミラーされていないピンもミラーし、コンポーネントごとに直近 3 版より古いミラーを消す（前述「同梱バイナリのミラー」） |
| 冪等性 | `bin/pins.json` に差分があるときだけ PR を作成（`peter-evans/create-pull-request`）。検証失敗時は例外で停止し PR を作らない |
| 対象外 | danmaku2ass（git の SHA 固定のため） |
| macOS arm64 の追従 | martin-riedl.de の最新のリリースビルドを、ビルド単位で自動に取り込む（`<zip>.sha256` と照合してミラー）。取得・照合できないときは arm64 だけ見送り、他のピンの更新と PR は止めずに、最後にジョブを失敗させる（後述） |
| 権限 | `contents: write`（ミラーの Release の作成・削除にも使う。Refresh pins に `GH_TOKEN` で渡す） / `pull-requests: write` |
| PR 作成トークン | secret `PIN_UPDATE_TOKEN`（fine-grained PAT）。未設定時は `GITHUB_TOKEN` にフォールバックし、警告を出す（後述） |

> **前提設定 1**: GITHUB_TOKEN で PR を作成する経路が残るため、リポジトリの Settings > Actions > General > **「Allow GitHub Actions to create and approve pull requests」を有効化**しておくこと。

### macOS arm64 の自動追従と署名の確認

macOS arm64 の ffmpeg / ffprobe（`ffmpeg-mac.arm64`）は ffmpeg.martin-riedl.de のリリースビルドを使い、週次の実行で自動に追う。署名は、`pins.json` を変える PR と macOS arm64 のリリースのビルドで確かめる（#430）。

以前の入手元 osxexperts.net は、2026-11 末に zip が 404 / 503 を返し始め、12/5 ごろに名前解決できなくなった。入手元を選んだ根拠（sha256 の出どころ・Team ID・最低の macOS・構成）は [research/binary-supply-chain.md](research/binary-supply-chain.md) §5 に書いた。

#### 最新のビルドの知り方

- ツールごとに `GET https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/release/<tool>.zip` を送り、リダイレクトは追わずに `Location` を読む。
  - リダイレクトを追うと、行き先の版ごとの URL が分からない。
  - urllib では、`redirect_request` が `None` を返すハンドラを `build_opener` に渡した opener を、この取得だけに使う。`install_opener` は使わない（zip の取得までリダイレクトを追わなくなる）。
  - HEAD は 404 を返すことがあったので使わない。
- 応答は `307` で、`Location` が `^(https://ffmpeg\.martin-riedl\.de)?/download/macos/arm64/(\d+)_(<版>)/(ffmpeg|ffprobe)\.zip$` に完全に一致することを求める。
  - 実物は相対パスで返る。
  - ツール名は問い合わせたものと同じでなければならない。
  - 版は `_MAC_VERSION_RE` に合わなければならない。
  - `<ID>` は数字（ビルドの作成時刻の Unix 秒）で、整数として比べる。
- ffmpeg と ffprobe の `<ID>_<版>` がそろわなければ、公開と重なった可能性があるので 1 回だけ読み直す。それでもそろわなければ取り込まない。
- 一時的な失敗（5xx・429・接続失敗・タイムアウト）のときだけ、待って取得し直す（`_PAGE_RETRY_WAITS`。`307` は失敗として扱わない）。

#### 取り込む条件

- ピンの ffmpeg・ffprobe の `upstream_url` は、版ごとの URL の形で、同じ `<ID>` でなければならない。違えば比べられないので、取り込まずに警告にする。
- 最新のビルドの URL がピンの `upstream_url` と同じなら何もしない（何も取得しない）。
- 違っていて、`<ID>` がピンの `<ID>` より大きく、版がピンより下がっていなければ、次の手順で取り込む。版が同じで ID だけ違う作り直しも取り込む（ビルド単位で追う。ユーザー確認）。
  1. ツールごとに、`Location` から作った版ごとの URL の隣の `<zip>.sha256` を取得する。`/redirect/latest/...` の隣では、公開と重なると食い違うので使わない。
     - リダイレクトと同じく、一時的な失敗だけ取り直す。
     - 中身は `<64 桁の hex>  <tool>.zip` の 1 行で、ファイル名がツールと合わなければ失敗にする。
  2. zip を `download_binaries._download_verified` で取得し、`<zip>.sha256` と照合する。転送中の破損は取り直しで救い、取り尽くしたら失敗にする。
  3. ミラーに置く（`_ensure_mirrored`、コンポーネント `mac-arm64`）。
  4. arm64 のエントリを**新しい dict として**作り直す。書き換えるのは `version`・各ツールの `url`・`upstream_url`・`sha256` で、`verify`・`team_id`・`source` はそのまま。
- `<ID>` がピンより小さい（巻き戻し）とき、または版がピンより下がるときは、取り込まずに警告にする。配布元の誤りか差し替えの疑いがあるため。
- `--mirror-only` では追わない。x86_64 と同じく、ミラーされていないピンのミラーだけを行う。

#### 失敗の扱いと知らせ方

**arm64 だけ見送るとき**: arm64 の追従の中の失敗は、どれも arm64 だけ見送って、`arm64 のピンを更新できなかった: <理由>` の警告にする。
- 対象は、取得・照合の失敗、形の違い、ffmpeg と ffprobe がそろわないこと、巻き戻し、ミラーの作成・照合の失敗、想定外の例外のすべて。
- ミラーの失敗は、#419 の「ミラーの失敗はその週を止める」の例外になる。arm64 の失敗は他のピンを止めないため。ミラーの失敗の警告には `_MIRROR_HINT` を付ける。
- 警告文には、絞った値（URL・ID・版・sha256・HTTP の状態・例外の型名）と固定の文言だけを入れる。
- 他のピン（deno / win / linux / x86_64）の更新と PR の作成は止めない（ユーザー確認）。
- 取り込みに成功したときも、ログに何を取り込んだかを出す。

**`run()` での順序**: arm64 の追従は、`run()` の中で他のピンの再ピン（`refresh_pins()`）より先に行う。
- 取り込んだら、arm64 だけ新しいエントリに差し替えた **pins の写し**を `refresh_pins()` に渡す。もとの pins の dict はその場で書き換えない。書き換えると、`main()` の `new_pins != pins` が偽になって、`pins.json` が書かれなくなる。
- arm64 の変更は `run()` で変更の一覧に足す。
- 警告は `--alerts-out` のファイルへ、`refresh_pins()` より先に書き出す。他の配布元の失敗で `refresh_pins()` が例外になった週も、arm64 の警告は残る。
- その週は、#419 の決まりどおり `pins.json` を書かない。arm64 のミラーを先に置いていれば、次の週にはアセットがあるので、置き直さずに使う。

**ワークフローでの知らせ方**:
- 警告は PR 本文の先頭にも載せる。
- ワークフローの最後の「Fail if pins need attention」ステップ（`if: !cancelled()`）が、ファイルが空でなければ警告を 1 行ずつ `::error::` で出して、ジョブを失敗させる。このステップは PR の作成の後にある。ミラーの点検の警告も同じステップを通る。
- Refresh pins が成功したのにファイルが無いときは、仕組みの不備として失敗させる。
- 配布元が戻らない限り、毎週失敗する。そのときは配布元の状況を確かめ、必要なら上の「人手の更新」で直すか、入手元を見直す。

#### 署名の確認とスモーク

`scripts/check_mac_ffmpeg.py` が行う。macOS arm64 のランナーで、次の 2 か所から走らせる。

- **PR**: `.github/workflows/check-mac-ffmpeg.yml` を、`bin/pins.json`・`scripts/check_mac_ffmpeg.py`・`scripts/download_binaries.py`・このワークフロー自身を変える PR と、`workflow_dispatch` で走らせる（`macos-latest`）。
  - `download_binaries.download_ffmpeg()`（ビルドと同じ取得と sha256 の照合）でミラーから ffmpeg / ffprobe を取得してから、確かめる。
  - 自動のピン更新の PR も `PIN_UPDATE_TOKEN` で作るので、この確認が走る。署名の合わないビルドを、マージの前に止める（ユーザー確認）。
  - PR では `--negative-control` も付ける。ffmpeg のコピーを ad-hoc で署名し直し、同じ署名の検査で**弾かれる**ことを確かめる。要件式が実物の `codesign` で効いていることの対照で、コピーが通ったら失敗にする（テストは偽物の `codesign` で動くので、ここでしか確かめられない）。
- **リリースのビルド**: `release.yml` の macOS arm64 のビルドで、`download_binaries.py` の直後・PyInstaller の前に走らせる。
  - PyInstaller は同梱するバイナリに ad-hoc の署名を付け直す（`yt-gui.spec` の `codesign_identity=None`）。配布元の署名を確かめられるのは、この位置だけ。

確かめること:

- **ランナー**: `platform.machine()` が `arm64` でなければ失敗にする。matrix の誤りで x86_64 のバイナリを確かめるのを防ぐ。
- **署名**: ffmpeg / ffprobe それぞれに、次の要件式で `codesign --verify --strict -R=<要件>` を実行し、成功することを求める。
  - 要件式: `anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] exists and certificate leaf[field.1.2.840.113635.100.6.1.13] exists and certificate leaf[subject.OU] = "<team_id>"`
  - これは Apple の証明書の鎖、Developer ID の中間証明書、Developer ID Application の証明書、Team ID を同時に縛る。
  - `--verify` だけ、または `-dv` の `TeamIdentifier=` の文字列だけでは、Apple の鎖を確かめない。
  - Team ID の正本は `pins.json` の `ffmpeg-mac.arm64.team_id`（`KU3N25YGLU`）で、スクリプトはそこから読む。
  - `codesign -dv --verbose=4` の出力（**標準エラー**に出る）はログに出し、`TeamIdentifier=` が台帳と一致することも確かめる。
- **バイナリの性質**: 自動追従で、気づかずに対応 OS を外れるのを防ぐ。osxexperts 版は minos 13.0 だった。
  - `lipo -archs` が `arm64` だけであること。
  - `LC_BUILD_VERSION` の minos（`otool -l` で読む）が、アプリの対応する最低の macOS（12.0。[spec/overview.md](spec/overview.md)）以下であること。`otool -l` の `LC_BUILD_VERSION` の塊はログに出す。
- **スモーク**: 入力は lavfi で作る。
  - `ffmpeg -version` の出力が `ffmpeg version` を含む。
  - MP4（`-c:v libx264 -c:a aac`）: 出力を ffprobe で読み、映像が `h264`、音声が `aac`。
  - MP3（`libmp3lame`）: 出力が `mp3`。
  - FLAC: 出力が `flac`。
  - `ass=`: アプリと同じく `Hiragino Sans` の日本語の文字列を大きく描く .ass をその場で書く。同じ入力の 1 フレームを、字幕ありとなしで `framemd5` に出し、両者が違うことを求める。
    - libass はフォントや fontconfig の設定が見つからなくても、警告を出すだけで終了コード 0 になることがある。終了コードと出力の有無だけでは、描かれていないことを見逃す。
    - 標準エラーに `Fontconfig error` または `fontselect: failed` が出たら失敗にする。どの書体が選ばれたか（`fontselect:` の行）はログに出す。
- **失敗したとき**: どれか 1 つでも失敗したら、原因を標準エラーに出し、非 0 で終わる。
- **ログ**: 各検査の実行と、Team ID・minos の実際の値をログに出す。

#### 限定

- **署名を確かめる場所**: 署名の確認は、macOS arm64 のランナーで走る 2 か所でだけ行う。`pins.json` 等を変える PR と、リリースのビルド（とドライラン）である。
  - 週次のピン更新は ubuntu のランナーで動き、`codesign` が無いので、そこでは確かめない。
  - x86_64（evermeet）と他の OS には適用しない。
- **公証**: 公証（notarization）は確かめない。配布元のページによると、公証されているのはインストーラ（pkg）だけで、zip の中のバイナリは対象外。
- **ランナーからの到達**: 週次の実行がランナーから martin-riedl.de に到達することは、最新のビルドのリダイレクトでしか毎週は確かめない。ピンと同じなら、`.sha256` と zip は取得しないため。配布元は Cloudflare 経由で、#265 のようにランナーへブロックを返すおそれがある。
  - `.sha256` と zip の取得は、新しいビルドが出た週に初めてランナーから通る。そこで失敗したら警告になるので、手元から「人手の更新」で取り込む。
- **GPL の対応ソース**: 案内は、FFmpeg のその版のタグと、配布元のビルドスクリプトのリポジトリ（`https://git.martin-riedl.de/ffmpeg/build-script`）を示す。配布元は版ごとのビルドスクリプトの commit を示していないので、リポジトリまでしか指せない。


### PR 作成トークン（secret `PIN_UPDATE_TOKEN`）

既定の `GITHUB_TOKEN` による push / PR 作成は**他のワークフローを起動しない**（GitHub Actions の再帰実行防止の仕様）。このため既定トークンのままでは、自動起票された PR に対して `test.yml`（`on: pull_request`）と `codeql.yml` が発火せず、`main` のブランチ保護が要求する必須チェック（`test` / `test-windows`）が永久に満たされずマージできない（#284）。

これを避けるため、`peter-evans/create-pull-request` には既定トークンではなく **fine-grained PAT** を渡す。

> **前提設定 2**: 以下の手順で PAT を発行し、リポジトリ secret に登録しておくこと。

| 項目 | 値 |
|---|---|
| 発行場所 | Settings > Developer settings > Personal access tokens > **Fine-grained tokens** |
| Repository access | **Only select repositories** → `f8924919/yt-gui` のみ |
| Repository permissions | **Contents: Read and write** / **Pull requests: Read and write** の 2 つのみ（他は No access） |
| 登録先 | リポジトリ secret **`PIN_UPDATE_TOKEN`**（`gh secret set PIN_UPDATE_TOKEN`） |

**未設定時の挙動**: secret が空のときはワークフローを失敗させず `GITHUB_TOKEN` にフォールバックする。上流バイナリの更新検知・sha256 検証まで止めてしまうと、サプライチェーン検証の恩恵ごと失われるため。ただしフォールバックしたことが分からないと #284 の症状（CI 未発火）へ静かに戻るので、次の 2 つで可視化する。

- ジョブログとサマリに `::warning::` を出力する
- **作成される PR 本文の冒頭に注記を差し込む**（「PAT 未設定のため必須 CI が発火しない」）

**失効時の挙動と対応**: fine-grained PAT には有効期限がある。**失効しても secret は空にならないので、上記のフォールバックは起きない** — 未設定の判定は `secrets.PIN_UPDATE_TOKEN != ''`、PR 作成のトークンは `secrets.PIN_UPDATE_TOKEN || github.token` で、どちらも値が空かどうかしか見ない。失効したトークンがそのまま PR 作成ステップに渡り、GitHub に拒否されて**ジョブが失敗する**（警告も PR 本文の注記も出ず、PR は作られない）。ピンの解決と sha256 検証は PR 作成より前のステップで終わっているので、検証そのものは止まらない。**ワークフローの失敗通知を見たら、PAT を再発行して `PIN_UPDATE_TOKEN` を更新する**（GitHub の Fine-grained tokens 画面の Regenerate token は設定を引き継ぎ、古いトークンはその場で無効になる）。失効の前に GitHub から期限切れの予告が届くので、そこで差し替えれば失敗の回を避けられる。期限管理が負担になった場合は GitHub App トークン（`actions/create-github-app-token`）への移行を検討する。

## ワークフロー権限とリポジトリのセキュリティ設定

public リポジトリでは GITHUB_TOKEN の既定権限が外部 PR にも及ぶため、各ワークフローに**最小権限**を明示する。

| ワークフロー | `permissions` | 理由 |
|---|---|---|
| `test.yml` | `contents: read` | checkout・依存取得・テストのみで書き込み不要 |
| `release.yml`（ジョブ単位） | `contents: write` / `release` のみ `id-token: write` `attestations: write` | タグ・リリース作成と来歴署名（provenance）に必要 |
| `update-binaries.yml` | `contents: write` `pull-requests: write` | `bin/pins.json` 更新 PR の作成に必要（PAT 未設定時のフォールバック経路で `GITHUB_TOKEN` が使うため残す） |
| `codeql.yml` | `contents: read` `security-events: write` | 解析結果（SARIF）の Security タブへのアップロードに必要 |

### 静的解析（CodeQL / SAST）

`.github/workflows/codeql.yml` が CodeQL による静的解析を実行する（#229）。

- **対象言語**: `python`（`yt_gui/` / `tests/` / `scripts/`）と `actions`（`.github/workflows/**` のワークフロー定義自体）。
- **トリガ**: `pull_request`・`main` への `push`・週次 `schedule`（`update-binaries.yml` の月曜 06:00 UTC と分散させた火曜 03:00 UTC）。
- **クエリセット**: default（精度重視）。誤検知ノイズが許容できる範囲で必要になれば `security-extended` への強化を再検討する。
- **必須チェックにはしない**: `main` の branch protection は `test` / `test-windows` のみ（[testing/index.md](testing/index.md)）。CodeQL は情報提供として運用し、alert は Security > Code scanning で確認する。
- **誤検知の運用**: 誤検知・許容と判断した alert は GitHub 上で dismiss reason を付けて記録する（コード側に抑制コメントは書かない）。

### 依存の自動更新（Dependabot）

`.github/dependabot.yml` が週次で 2 つのエコシステムを追従し、更新 PR を起票する。

| エコシステム | 対象 | 目的 |
|---|---|---|
| `github-actions` | ワークフローが参照する action のバージョン | action のサプライチェーン追従（タグピンの更新） |
| `uv` | `pyproject.toml` / `uv.lock` | Python 依存（yt-dlp 等）の更新・脆弱性対応 |

> 同梱バイナリ（ffmpeg / deno 等）のピンは Dependabot の対象外で、前述の `update-binaries.yml` が別途追従する。

### public 化後に有効化するリポジトリ設定

public 化（`gh repo edit f8924919/yt-gui --visibility public`）後、public で無料解放される以下を有効化する。

- **Secret scanning + Push protection**: 認証情報の誤コミット検知・ブロック。
- **Dependabot alerts / security updates**: 脆弱性アラートと自動修正 PR（上記 version updates と併用）。
- **Private Vulnerability Reporting**: [SECURITY.md](../SECURITY.md) の報告導線。Settings > Code security で有効化。
- **`main` のブランチ保護**: PR 必須・ステータスチェック（`Test`）必須。GitHub Flow（[git-workflow.md](git-workflow.md)）と整合。
- **Auto-delete merged branches**: マージ済みブランチの自動削除。

## yt-gui.spec の構成

- PySide6 向けに設定済み。`pyinstaller-hooks-contrib` が PySide6 プラグイン・データを自動検出するため追加設定は最小限。
- macOS 向けビルドでは `BUNDLE` ブロックで `.app` バンドルを自動生成する。
- Linux 向けビルドでは `scripts/build_appimage.py` を後処理として自動呼び出しし、`.AppImage` を生成する。
- アイコンは `assets/icon.png` から PNG → ICO（Windows）/ ICNS（macOS）への自動変換に対応。ブラウザ拡張用アイコン（`extension/icons/`、16/32/48/128 px）も同じ `assets/icon.png` から `scripts/build_extension_icons.py` で生成する（生成物はコミット）。
- ビルド時に `pyproject.toml` からバージョンを読み取り（`tomllib`）、`CFBundleShortVersionString` に注入する。`copy_metadata('yt-gui')` でパッケージメタデータも同梱する（バージョン管理セクション参照）。

### macOS のメニューバー名（アプリケーションメニュー）

macOS のメニューバー左端のアプリケーションメニュー名は、`.app` バンドルの `Info.plist` の `CFBundleName` から決まる。`BUNDLE(name='yt-gui.app', …)` により PyInstaller が `CFBundleName="yt-gui"` を設定するため、**配布する `.app` を起動した場合はメニュー名が `yt-gui` になる**。

一方、開発時に `uv run python -m yt_gui` のように**ソースから直接起動した場合はバンドルを介さない**ため、macOS は起動プロセス名（インタプリタ名）をメニュー名として表示し、`python3` 等になる。これは開発時のみの表示で配布物には影響しない。`QApplication.setApplicationName("yt-gui")`（`yt_gui/__main__.py`）は Qt 内部のアプリ名であって macOS のメニューバー表示には反映されない（macOS 固有の仕様）。ソース起動時にも `yt-gui` と表示するにはランタイムで `Info.plist` を書き換える必要があり（`pyobjc` 依存等）、コスト対効果が見合わないため対応しない。

## Linux AppImage の生成

Linux 上で `uv run pyinstaller yt-gui.spec` を実行すると、`COLLECT` 完了後に `scripts/build_appimage.py` が自動実行され `dist/yt-gui-{version}-{arch}.AppImage` を生成する。

| 要素 | 内容 |
|---|---|
| AppDir 配置 | `dist/yt-gui.AppDir/`（`AppRun` / `yt-gui.desktop` / `yt-gui.png` / `usr/`） |
| 同梱内容 | `usr/` 配下に PyInstaller `COLLECT` 出力を一式コピー（実行ファイルと `_internal/` の相対関係を維持） |
| `appimagetool` | `bin/appimagetool-{arch}.AppImage` に自動取得（既存があれば再利用） |
| 起動方法 | AppRun が `usr/yt-gui` を `exec` する |
| 実行モード | `--appimage-extract-and-run` で起動するため FUSE 未導入環境（CI / コンテナ）でも動作 |

手動で再生成したい場合は `uv run python scripts/build_appimage.py --force` を実行する。

## Cookies ファイル

Cookies ファイルはビルド成果物には**含めない**。GUI の設定画面でユーザーが任意に指定する運用。

実行時に Cookies フィールドのパスが指すファイルが存在しない場合は警告ダイアログを表示し、Cookies なしでダウンロードを続行する。
