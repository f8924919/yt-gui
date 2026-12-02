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
| danmaku2ass | `bin/danmaku2ass[.exe]` | ニコニコ動画コメント JSON → ASS 字幕変換（オリジナル形式パネルから subprocess 呼び出し） |

`yt-gui.spec` の `binaries` 設定でこれらをバイナリに同梱する。

## 同梱バイナリのライセンス（GPL/MIT 対応）

ffmpeg / ffprobe・danmaku2ass は GPL、deno は MIT ライセンスである。再配布義務（ライセンス全文・著作権表示の保持、GPL の対応ソース提供）を満たすため、リリース成果物にライセンス類を同梱する。

| 同梱物 | バンドル内パス | 生成元 |
|---|---|---|
| 本体 GPLv3 全文 | `licenses/LICENSE` | リポジトリの `LICENSE` |
| 各バイナリのライセンス本文 | `licenses/<component>/...` | `download_binaries.py` が配布アーカイブから抽出（BtbN zip / tar.xz・danmaku2ass clone） |
| サードパーティ告知 | `licenses/THIRD-PARTY-NOTICES.md` | `download_binaries.py` の `write_third_party_notices()` が生成 |

`THIRD-PARTY-NOTICES.md` は各コンポーネントの名称・ライセンス・著作権者・対応ソース入手先を列挙し、GPL が要求する**対応ソース提供の書面によるオファー**を兼ねる。アーカイブにライセンス本文を同梱しない配布元（macOS ffmpeg＝evermeet / osxexperts、deno）については、対応ソース入手先を同告知に明記してこれを担保する（GPL 本文自体はバンドル同梱の `licenses/LICENSE` で参照可能）。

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

取得は一時的な破損・配布元の制限への耐性として**リトライ付き**（`_download_retrying`。#265、#413）。失敗は 2 種類に分けて待つ。**HTTP 429 / 503** は配布元の回数制限・過負荷なので、既定の長い待ちと、応答の `Retry-After`（秒数、または HTTP 日付）の長いほうだけ待つ（既定の待ちを下限にし、短い指定で取得がすぐ尽きないようにする。無い・解釈できない・過去・0 以下なら既定の待ちだけ）。1 回の待ちには上限があり、超える分は上限で切って待つ。ただし `Retry-After` が `_THROTTLE_GIVE_UP_SEC`（600 秒）を超えるときは、待っても回復しない制限とみなして取り直さずにその場で失敗させ、その旨と値を診断に出す（evermeet.cx が `Retry-After: 86400` を返したことがある。#419。ピン更新で配布元から取得するときも同じリトライを通る）。429 / 503 のときだけ取得の回数を増やす（待ちの列・上限は `_THROTTLE_WAITS_SEC` / `_THROTTLE_MAX_WAIT_SEC` が正本で、回数 `_THROTTLE_ATTEMPTS` は待ちの列の長さ + 1 から導く）。2 種類の失敗は別々に数え、それぞれの上限で止まる（1 ファイルあたりの最悪の取得回数・待ちの合計は、この 2 つの上限から決まる）。**それ以外の失敗**（他の HTTP エラー、404 / 410、接続失敗・timeout、sha256 **不一致**）は短い指数バックオフ（`_download_verified` の `retries` の既定で計 3 回）のままで、`Retry-After` は読まない。**sha256 未設定（台帳の設定エラー）は即時中断しリトライしない**。配布元の制限が待ちの上限を超えて続く場合は回復せず、ビルドは失敗する（その場合は手動で再実行する。v0.8.2 のリリースでは evermeet.cx の 429 で macOS x86_64 のビルドが落ち、5 分置いた手動の再実行で回復した）。毎試行の失敗時には切り分け用の診断情報（取得バイト数・応答 Content-Length・ファイル先頭 16 バイト hex・429 / 503 とそれ以外の失敗の回数・HTTP の状態・`Retry-After` の生の値・次に待つ秒数）を出力し、取り尽くしたときは最後の状態と待った秒の合計を出してから最後の例外を送出する。ダウンロード実装は `refresh_pins.py` と同イディオム（`urlopen` チャンク書き込み・timeout・UA ヘッダー）に揃える — 同一ランナー環境で `refresh_pins.py` は成功し `urlretrieve`（既定 UA・timeout なし）の本スクリプトのみ失敗した観測に基づく。背景: GitHub ランナー ↔ 上流 CDN 間で取得内容が毎回異なる破損を観測（v0.6.1 / v0.6.2 リリース時・ffmpeg-linux）。#265 の診断で実体は johnvansickle.com が GitHub ランナーの IP レンジへ HTML チャレンジページを HTTP 200 で返すブロックと確定し、ffmpeg-linux は取得元自体を BtbN（GitHub リリースアセット。ブロックなし）へ切り替えて解決した（#272）。リトライは他コンポーネントの一時破損対策として引き続き有効。`ffmpeg-mac.arm64`（`verify: binary` 経路）も同じ `_download_retrying` で取得し、取得の直後に zip の中身（CRC・対象のファイルがあること）を検査して、転送中に壊れた zip は取得ごと取り直す。展開後の sha256 不一致は、差し替え・改ざんの疑いなので取り直さずに中断する（公開値が展開後バイナリの値のため、照合は展開の後）。回数制限を HTTP 200 の HTML などで返す配布元（#265 の johnvansickle.com）は、429 ではなく sha256 不一致・zip の破損として短いリトライに入るので、長い待ちは効かない。

| コンポーネント | 台帳キー | 固定対象 | 備考 |
|---|---|---|---|
| deno | `deno` | バージョン付きリリースタグ + プラットフォーム別アセット | 上流 `<asset>.zip.sha256sum`（authoritative）と照合 |
| ffmpeg (Win) | `ffmpeg-win` | BtbN の **n リリースビルド**（日付固定の不変 `autobuild-*` タグのアセット。master ローリング・`latest` タグは不可）を**このリポジトリの Release にミラー**したアセット | zip を取得して sha256 算出。`upstream_url` に BtbN の URL |
| ffmpeg (mac x86_64) | `ffmpeg-mac.x86_64` | evermeet の versioned zip（ffmpeg / ffprobe 個別）のミラー | `verify: zip`（zip の sha256 を照合）。GPG `.sig` 検証が望ましい |
| ffmpeg (mac arm64) | `ffmpeg-mac.arm64` | osxexperts.net の Apple Silicon 静的ビルド（evermeet と同一作者）のミラー | `verify: binary`（公開値が**展開後バイナリ**の sha256 のため展開後に照合） |
| ffmpeg (Linux) | `ffmpeg-linux` | BtbN の **n リリースビルド**（`linux64-gpl` / `linuxarm64-gpl` tar.xz、arch 別。ffmpeg-win と同一の不変 `autobuild-*` タグ）のミラー | tar.xz を取得して sha256 算出 |
| danmaku2ass | `danmaku2ass` | git コミット SHA（`ref`） | 内容アドレス性で担保するため **sha256 検証対象外** |

`danmaku2ass` の `repo` / `ref` は台帳を単一ソースとし、`download_binaries.py` の定数はここから読む。

### 更新運用

ピン留めの目的は更新の停止ではなく、**更新を「毎ビルド可変取得」から「レビュー可能な PR 差分」へ移す**ことにある。更新は `bin/pins.json` の差分を含む PR として行い、レビュアはバージョンと sha256 の変化を確認して承認する。

- **更新時の信頼の確立**: 新しい sha256 は取得物から計算してそのまま採用しない。上流の署名・公開チェックサム（Deno `.sha256sum`）と照合する。BtbN（win / linux）は不変 `autobuild-*` タグのアセットを取得して sha256 を算出する（タグの不変性が参照の固定を担保）。チェックサム非公開の項目（evermeet）は GPG `.sig` 検証や別経路での再取得一致で TOFU を補完する。macOS arm64（osxexperts.net）はページが**展開後バイナリ**の sha256 を公開するため、展開後バイナリと公開値の一致を確認して登録する（`verify: binary`）。osxexperts は API・署名サイドカーが無いため週次自動追従の対象外とし、更新時はページの公開値を人手で確認する。ただし**ピンが古くなったことは週次で検知して知らせる**（検知はページ上の表示とピンの比較で、真正性は人が確認する。osxexperts は新版の公開時に旧版の zip を消す。ミラー（#419）の後はビルドが壊れることはないが、新しい版が出たことに気づくために検知を続ける。後述「[macOS arm64 のピンの古さの検知](#macos-arm64-のピンの古さの検知)」）。
- **自動追従（週次）**: `.github/workflows/update-binaries.yml` が毎週 `scripts/refresh_pins.py` を実行し、上流最新を解決・検証して `bin/pins.json` を更新する PR を自動起票する（差分が無ければ PR は作らない）。検証根拠（旧→新・上流チェックサム照合結果）は PR 本文に出力されるため、レビュアは差分の確認だけで承認できる。
- **手動での差し替え手順**: ①`scripts/refresh_pins.py` を実行（または手動で上流バージョン URL を確認）→ ②上流チェックサム／署名で真正性を確認 → ③`bin/pins.json` の `version` / `upstream_url`（配布元の URL）/ `sha256` を更新し、`url` も配布元の URL にしておく → ③の続き: 手元で `uv run python scripts/refresh_pins.py --mirror-only` を実行してミラーし、`url` をミラーに書き換える（前述「同梱バイナリのミラー」の「人手の更新」）→ ④ミラー済みの状態で PR を出してレビュー。重大 CVE 時は週次を待たず手動で実施する。
- **ffmpeg-win / ffmpeg-linux の不変ピン（ドリフト対策）**: BtbN の `latest` はローリングタグで、同一バージョン（例 `n8.1`）でも上流が再ビルドするたびに同名アセットの中身＝ sha256 が変わる。これを `pins.json` に固定するとリリース CI が sha256 不一致で失敗するため、**日付固定の不変 `autobuild-YYYY-MM-DD-HH-MM` タグ配下のアセット URL にピンする**。`refresh_pins.py` は `releases/latest` ではなく最新の `autobuild-*` リリースを解決し（`_select_latest_autobuild`）、その中の最新ブランチの gpl アセット（win: `ffmpeg-nX.Y.Z-<N>-g<hash>-win64-gpl-X.Y.zip`、linux: 同形式の `linux64-gpl` / `linuxarm64-gpl` tar.xz）を選んで不変 URL を書き込む（`_select_btbn_versioned_asset`）。**win と linux はリリース一覧の取得・タグ解決を `refresh_pins()` で 1 回だけ行い、解決済みリリースを両 refresher へ引数で渡すことで、同一実行内で必ず同一タグ・同一バージョンへ揃える**。linux の amd64 / arm64 もバージョントークンの一致を検証し、不一致・アセット欠落時は例外で中断する（fail-closed。その週の週次 refresh は PR 不作成で止まる）。新バージョン追従時もこの仕組みで自動的に新しい不変タグへ再ピンされる。johnvansickle.com（旧・Linux 取得元）は GitHub ランナーからの取得ブロックと上流更新停止のため #272 で廃止した。

- **再ピンは BtbN のタグの版が変わったときだけ（#419 で変更）**: 以前は、BtbN が古い `autobuild-*` タグを約 2 週間で消す（観測した保持ポリシーは 2026-08-04 時点で「直近およそ 2 週間の日次ビルド＋それ以前は月 1 本」）ため、版が変わらなくても毎週必ず最新の `autobuild-*` タグへ再ピンしていた（#290・#292）。#419 で ffmpeg を**このリポジトリの Release にミラー**するようにしたので（下の「[同梱バイナリのミラー](#同梱バイナリのミラー)」）、ピンはミラーのアセットを指し、BtbN がタグを消してもビルドは壊れない。そこで、**BtbN のタグの版**（`n9.1-7-gb19b76de55` の `n9.1`。`_btbn_tag_version`）が変わったときだけ取得して再ピンする。ブランチ上の commit が進んだだけでは再ピンしない（ユーザー確認）。
### 同梱バイナリのミラー

ffmpeg / ffprobe（`ffmpeg-win`・`ffmpeg-linux`・`ffmpeg-mac.x86_64`・`ffmpeg-mac.arm64`）は、ピン更新のときに一度だけ配布元から取得し、**このリポジトリの Release にミラー**する（#419）。ビルド（`download_binaries.py`）はミラーのアセットだけを取得して sha256 を照合し、配布元へはアクセスしない。配布元の回数制限（evermeet.cx は GitHub のランナーに `429` と `Retry-After: 86400` を返したことがある。2026-12-01）と、BtbN の古いタグの削除の影響を受けないようにするため。deno は対象外（GitHub Releases のタグは消えず、制限にも当たっていない）。

- **置き場**: Release を **prerelease** で作る（`releases/latest` に出ないので、アプリの更新通知と Latest の表示に影響しない）。タグは `bin-ffmpeg-<コンポーネント>-<版>-<sha256 の先頭 8 桁>`（例 `bin-ffmpeg-win-n9.1-7-gb19b76de55-9eed0a1d`。複数のアセットを持つコンポーネントは、各アセットの sha256 を名前順につないだものの sha256 の先頭 8 桁）。BtbN は同じ版の名前のまま中身の違うビルドを出すので、版だけでは中身を区別できない。`linux` は amd64・arm64、`mac-*` は ffmpeg・ffprobe を 1 つの Release に置く。アセットの名前は配布元のファイル名のまま。Release の本文に、GPL であること・配布元・その版の正確な対応ソース（FFmpeg のその版の commit / タグ、BtbN ならその autobuild タグが指す commit のビルドスクリプト（BtbN はタグを約 2 週間で消すので、タグではなく commit で示す。2026-12-02 ユーザー確認）、mac は配布元が示すソースの案内）・各アセットの sha256 を書く。アプリの `v{version}` のタグとは接頭辞で分かれ、`release.yml` の version-gate（`refs/tags/v$version` の完全一致）とリリースノートの差分の起点にも影響しない（2026-12-02 に試しの prerelease を作って確かめた。#419 のタスクメモ）。GitHub の不変リリース（immutable releases）を有効にすると、公開後にアセットを足せず消したタグも再利用できなくなるので、この仕組みとは両立しない
- **台帳**: `pins.json` の `url` はミラーのアセット、`upstream_url` は配布元の URL（`url` と同じ階層に置く。win は直下、linux は `assets.<arch>`、mac は `<arch>.<tool>`）。`sha256` は今までどおり（zip / tar.xz の値、arm64 は展開後バイナリの値）。`upstream_url` は参考情報で、BtbN の URL は約 2 週間で取得できなくなる
- **ピン更新**（`refresh_pins.py`）: refresher は**版だけで判断**し、配布元で版が変わったとき（BtbN はタグの版。win と linux は 1 回だけ判断して揃える。evermeet は info API の版）だけ、配布元から取得して確かめ、ミラーにアセットを置いてから `pins.json` を書き換える。アセットが既にあれば置き直さず、GitHub の API が返すアセットの `digest` が台帳の sha256 と合うことだけ確かめる（合わなければ失敗）。配布元からの取得も `download_binaries._download_retrying` を通る
- **ミラーされていないピン**: BtbN は、ミラーされていなければ最新の autobuild から win と linux をまとめて取り直してミラーする（今のピンの URL は約 2 週間で消えるため）。macOS（evermeet・osxexperts）は、`url` がミラーでなければ `upstream_url`（無ければ `url`）から取得し、台帳の sha256 と照合してから（arm64 は展開後のバイナリ）ミラーし、`url` を書き換える。ランナーが配布元に制限されているときは、手元のマシンから `uv run python scripts/refresh_pins.py --mirror-only` で同じことができる（`gh` の認証を使う。`pins.json` を書き換えるので、その差分を PR にする）
- **ミラーの点検**: 週次の実行で、`pins.json` が指すミラーのアセットがあること・`state` が uploaded であること・`digest` が台帳の sha256 と合うこと（arm64 は展開後の値なので、あることだけ）を確かめ、異常なら arm64 の古さの検査と同じく警告してジョブを失敗させる
- **復旧の手順**: ミラーが消えた・壊れたと知らせを受けたら、手元で `--mirror-only` を実行する（ミラーが無い・壊れているピンもミラーし直す）。どのコンポーネントも、`upstream_url` から取り直して台帳の sha256 で照合してから（arm64 は展開後のバイナリ）置き直す。アセットはあるが `digest` が合わない・`state` が uploaded でないときは（arm64 は台帳が展開後の値なので `digest` では検出せず、`state` とアセットの有無だけで判断する）、`--mirror-only` のときだけ**そのアセット 1 つを消して置き直す**（Release とタグは残す。`--clobber` は使わない。2026-12-02 ユーザー確認）。週次の実行では直さずに失敗する（無いアセットを置き足すことだけはする）。BtbN の Release ごと消えていて作り直すときは、本文に書く commit を autobuild タグから引き、引けなければ作らずに止まる（一時的な失敗なら実行し直す）。BtbN で `upstream_url` が既に消えていれば、`--force-btbn` で最新の autobuild から取り直す（版が変わりうるので、その差分を PR でレビューする）。BtbN の取り直しでは、取得の前に win・linux（amd64・arm64）の版が揃っていることを確かめ、揃わなければ何も置かずに止まる
- **人手の更新**（arm64・重大な CVE で同じ版の BtbN を取り直すとき）: `pins.json` を編集したら（arm64 は `version`・`upstream_url`・`sha256`）、手元で `--mirror-only`（BtbN は `--force-btbn`）を実行してミラーまで済ませてから PR を出す。`url` が配布元のままの PR は、実物の `pins.json` を読むテストで落ちる
- **古いアセット**: コンポーネントごとに、公開日時（`published_at`）の新しい順に**直近 3 版**のミラーを残し、それより古いミラーの Release とタグを消す（`_MIRROR_KEEP`）。書き換え後の `pins.json` と、`gh api` で読む main の `pins.json` が指すタグは、数にかかわらず消さない。消すのは main での週次の実行だけ（`--mirror-only` と他のブランチでは消さない）。タグ名がコンポーネントと版の形に完全に一致し、prerelease で下書きでないものだけを対象にする。一覧の取得に失敗したら止め、削除の失敗は警告にとどめる。アプリの `v*` の時点のピンは守らないので、数版より前のアプリのコミットはビルドし直せない
- **失敗の扱い**: ミラーの作成・照合に失敗したら、その週のピン更新は失敗で止める（`pins.json` は書かない）。ミラーした版は消えないので、止まってもビルドは壊れない。evermeet の info API の制限などでも、deno と BtbN の更新まで止まる（arm64 の古さの検査が他の更新を止めないのとは扱いが違う）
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
  - ffmpeg/ffprobe は arm64 = osxexperts.net（Apple Silicon ネイティブ）、x86_64 = evermeet.cx を配布元とし、ビルドはこのリポジトリの Release のミラーから取得する（`bin/pins.json` の `ffmpeg-mac.<arch>`。前述「同梱バイナリのミラー」）。両 arch ともネイティブで動作し、arm64 成果物の Rosetta 依存は解消済み。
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
| 検証 | deno は上流 `.sha256sum` と照合。BtbN（win / linux）は最新の不変 `autobuild-*` タグのアセットを、タグの版が変わったときだけ取得し sha256 算出（`latest` ローリングは使わない。win / linux は同一タグ・同一バージョンに揃える）、evermeet（mac x86_64）は info API のサイズ・GPG `.sig` 有無を確認（TOFU） |
| ミラー | ffmpeg を取得したら、このリポジトリの Release（prerelease）にアセットを置いてから `pins.json` をそのアセットに書き換える。ミラーされていないピンもミラーし、コンポーネントごとに直近 3 版より古いミラーを消す（前述「同梱バイナリのミラー」） |
| 冪等性 | `bin/pins.json` に差分があるときだけ PR を作成（`peter-evans/create-pull-request`）。検証失敗時は例外で停止し PR を作らない |
| 対象外 | danmaku2ass（git の SHA 固定のため）、macOS arm64 ffmpeg の再ピン（osxexperts.net・API/署名無しのため手動更新。古さの検知だけは行う。検知はページ上の表示とピンの比較で、真正性は人が確認する。次の行と後述） |
| arm64 の古さの検知 | ページ上の Apple Silicon 版とピンを比べ、古い・検査できないときは PR は通常どおり作ったうえでジョブを失敗させる。見るのはページ上の表示とピンの一致だけで、zip の中身の真正性は人がページの公開 sha256 で確認する（後述） |
| 権限 | `contents: write`（ミラーの Release の作成・削除にも使う。Refresh pins に `GH_TOKEN` で渡す） / `pull-requests: write` |
| PR 作成トークン | secret `PIN_UPDATE_TOKEN`（fine-grained PAT）。未設定時は `GITHUB_TOKEN` にフォールバックし、警告を出す（後述） |

> **前提設定 1**: GITHUB_TOKEN で PR を作成する経路が残るため、リポジトリの Settings > Actions > General > **「Allow GitHub Actions to create and approve pull requests」を有効化**しておくこと。

### macOS arm64 のピンの古さの検知

macOS arm64 の ffmpeg / ffprobe（`ffmpeg-mac.arm64`、取得元 osxexperts.net）は再ピンしないが、`refresh_pins.py` が毎回**古さの検査**をする（#412）。osxexperts は新版を公開すると旧版の zip を消すので、ミラー（#419）の前は、ピンが古いまま気づかないと次のリリースビルドが 404 で壊れた（v0.8.1 で実際に発生し、#411 で手で直した）。ミラーの後はビルドは壊れないが、新しい版が出たことを知るために検査を続ける。

- **読み方**: osxexperts.net のトップページから、ツールごとに Apple Silicon 版の**リンクのファイル名**（`<tool><数字>arm.zip`）と**ボタン文言**（`Download <tool> <版> (Apple Silicon)`）の両方を読み、両者が一致したときだけその版と URL を採用する（`_parse_osxexperts_arm64`）。版は文言を正とし、リンクの数字は照合にだけ使う。osxexperts は末尾の `.0` を省いて名付けることがある（9.0 は `ffmpeg9arm.zip`、9.1 は `ffmpeg91arm.zip`）ので、版から `.` を除いたもの・末尾の `.0` を省いてから `.` を除いたもの、のどちらでも一致とする。ページとピンの版の比較も末尾の `.0` の有無を区別しない。Intel 版と `ffplay` のリンク・文言は拾わない。
- **古いと判定する条件**: ページの版がピンの `version` と違う、ページの URL がピンの `upstream_url`（ミラー後の `url` はこのリポジトリのアセットなので、配布元の URL は `upstream_url` で比べる。#419）と違う、ピンの `upstream_url` が 404 / 410 になる・別の URL へリダイレクトされる・zip でない応答を返す（HEAD、使えなければ先頭 1 バイトの Range GET で確かめ、本体は落とさない）、またはピンの sha256 がページの HTML に載っていない（同じファイル名のまま配布物が差し替わった可能性）。**x86_64（evermeet）との版の差は判定に使わない** — evermeet が先に新版を出し、osxexperts が追いつくまでの間は、差があってもピンは有効でビルドも壊れないため。差は PR 本文の状況欄に情報として出すだけにする。
- **検査できないとき**: ページの取得に失敗した、リンク・文言が見つからない・食い違う（ページの構造の変化、またはランナーへのブロック）、ピンの URL の確認がタイムアウト・5xx・接続失敗になった、検査の中で想定外の例外が出た、ときは「古い」とは別の「検査できなかった」警告にする。黙って通さない。ページの取得は、一時的な失敗（5xx・429・接続失敗・タイムアウト）のときだけ 10 秒・30 秒と待って計 3 回まで取得し直す（`_PAGE_RETRY_WAITS`）。手元でページ取得が HTTP 503 になったことがあり（状態コードで確かめたのは 1 回）、直後の取得はキャッシュから 200 だったので、キャッシュが切れたときの一時的な失敗とみられる。週次の実行はランナーからの初回アクセスで、この条件に当たりやすいと考えた。404 などは取得し直さない。取得し尽くしても失敗したときは、その週は失敗として知らせる（警告文に HTTP の状態コードを入れ、`workflow_dispatch` による再実行を促す）。
- **知らせ方**: 警告があっても**他のピン（deno / win / linux / x86_64）の再ピンと PR 作成は止めない**（もともと BtbN の古いタグ削除で win / linux のピンまで失効するのを避けるためだった。ミラー後は失効しないが、他のピンの更新を arm64 の問題で止めない方針は変えない）。arm64 の検査は他のピンの再ピンより**先に**行い、警告を `--alerts-out` のファイルへ先に書き出す（他の配布元の障害で再ピンが例外になった週も、arm64 の警告が残る）。警告は PR 本文の先頭にも載せる。ワークフローは PR 作成の後の「Fail if arm64 pin needs attention」ステップ（`if: !cancelled()`）で、このファイルが空でなければ警告を 1 行ずつ `::error::` で出して**ジョブを失敗させる**。他のピンに変更が無く PR が作られない週も、PR 作成が失敗した週も、このステップは走る。Refresh pins が成功したのにファイルが無いときは、仕組みの不備として失敗させる。警告文には絞った値（版・URL・sha256・HTTP ステータス・例外の型名）と固定の文言だけを入れ、ページの HTML は流さない。
- **直すまで毎週失敗する**: 意図どおりの挙動。失敗の通知を見たら、osxexperts.net のページで Apple Silicon 版の URL と公開 sha256（展開後バイナリの値）を確認して、`bin/pins.json` の `ffmpeg-mac.arm64` を手で更新する PR を出す（手順は上の「手動での差し替え手順」）。同じ PR で、テストのフィクスチャ `tests/data/osxexperts_arm64_<版>.html` を実物のページから切り出し直す（`tests/test_refresh_pins.py` の `test_real_pins_json_arm64_matches_fixture_page` が、実物のピンとフィクスチャの一致を見ている）。
- **限定**: この検査は**ページ上の表示とピンの一致を見るだけ**で、zip の中身の真正性は確かめない。真正性は、更新のときに人がページの公開 sha256 で確認し、ビルド時に `download_binaries.py` が展開後の sha256 を照合することで担保する。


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
