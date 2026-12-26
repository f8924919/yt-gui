"""yt_gui.downloader の `_build_ydl_opts` のテスト。

対応仕様:
- docs/spec/features/download-behavior.md
- docs/spec/features/download-formats.md

`_build_ydl_opts` は `JobSpec` から yt-dlp の `ydl_opts` dict を組み立てる
副作用のないヘルパ。format / postprocessors / 字幕オプションの分岐を
表で網羅する。
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import ClassVar

import pytest

from yt_gui import nico_ass
from yt_gui.downloader import Downloader
from yt_gui.i18n import t
from yt_gui.job_spec import JobSpec


def _job(
    *,
    format_id: str = "fmt_best_mp4",
    format_spec: str = "bestvideo+bestaudio/best",
    audio_codec: str = "mp3",
    mp3_bitrate: str | None = None,
    video_container: str = "mp4",
    audio_only: bool = False,
    remux_only: bool = False,
    recode_video: bool = False,
    embed_thumbnail: bool = False,
    embed_metadata: bool = True,
    embed_chapters: bool = True,
    subtitle_opts: dict | None = None,
    orig_settings: dict | None = None,
    is_multi_audio: bool = False,
    section_start: str | None = None,
    section_end: str | None = None,
    section_chapter_regex: str | None = None,
    section_force_keyframes: bool = False,
    ignore_archive: bool = False,
) -> JobSpec:
    return JobSpec(
        format_id=format_id,
        format_spec=format_spec,
        subtitle_opts=subtitle_opts,
        embed_thumbnail=embed_thumbnail,
        embed_metadata=embed_metadata,
        embed_chapters=embed_chapters,
        audio_codec=audio_codec,
        mp3_bitrate=mp3_bitrate,
        video_container=video_container,
        audio_only=audio_only,
        remux_only=remux_only,
        recode_video=recode_video,
        orig_settings=orig_settings,
        is_multi_audio=is_multi_audio,
        section_start=section_start,
        section_end=section_end,
        section_chapter_regex=section_chapter_regex,
        section_force_keyframes=section_force_keyframes,
        ignore_archive=ignore_archive,
    )


@pytest.fixture
def downloader(tmp_path):
    return Downloader(output_dir=str(tmp_path))


@pytest.fixture(autouse=True)
def _clear_path_reservations():
    """パス予約集合はクラス属性（プロセス内共有）のため毎テスト空に戻す。"""
    Downloader._reserved_paths.clear()
    yield
    Downloader._reserved_paths.clear()


def _pp_keys(opts: dict) -> list[str]:
    return [pp["key"] for pp in opts.get("postprocessors", [])]


def test_video_mp4_uses_merge_format_and_metadata(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(format_spec="137+140", video_container="mp4"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["format"] == "137+140"
    assert opts["merge_output_format"] == "mp4"
    assert _pp_keys(opts) == ["FFmpegMetadata"]
    assert opts["postprocessors"][0]["add_metadata"] is True
    assert opts["postprocessors"][0]["add_chapters"] is True
    assert "writethumbnail" not in opts


def test_remux_only_skips_merge_output_format(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(remux_only=True, embed_thumbnail=True),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    # remux_only は merge_output_format も thumbnail 埋め込みも適用しない
    assert "merge_output_format" not in opts
    assert "writethumbnail" not in opts
    assert "EmbedThumbnail" not in _pp_keys(opts)


def test_recode_video_forces_h264_aac_mp4(downloader, tmp_path) -> None:
    """recode_video=True: FFmpegVideoConvertor を先頭に積み、H.264/AAC を明示し、
    中間コンテナを mkv に固定して必ず mp4 へ再エンコードする。"""
    opts = downloader._build_ydl_opts(
        _job(format_spec="137+140", recode_video=True, video_container="mp4"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    # 中間コンテナを mkv に固定（convertor が ext 一致でスキップしないように）
    assert opts["merge_output_format"] == "mkv"
    # VideoConvertor は postprocessors の先頭
    assert opts["postprocessors"][0]["key"] == "FFmpegVideoConvertor"
    assert opts["postprocessors"][0]["preferedformat"] == "mp4"
    # H.264 / AAC を明示強制（出力ストリームへ適用される videoconvertor キー）
    assert opts["postprocessor_args"]["videoconvertor"] == [
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
    ]


def test_recode_video_pp_order_before_metadata(downloader, tmp_path) -> None:
    """VideoConvertor はメタデータ埋め込みより前に走る。"""
    opts = downloader._build_ydl_opts(
        _job(format_spec="137+140", recode_video=True, video_container="mp4"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert _pp_keys(opts) == ["FFmpegVideoConvertor", "FFmpegMetadata"]


def test_recode_video_allows_thumbnail_embed(downloader, tmp_path) -> None:
    """出力が mp4 なのでサムネ埋め込み可。順序は convertor→metadata→thumbnail。"""
    opts = downloader._build_ydl_opts(
        _job(
            format_spec="137+140",
            recode_video=True,
            video_container="mp4",
            embed_thumbnail=True,
        ),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["writethumbnail"] is True
    assert _pp_keys(opts) == [
        "FFmpegVideoConvertor",
        "FFmpegMetadata",
        "EmbedThumbnail",
    ]


def test_video_embed_thumbnail_supported_container(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(embed_thumbnail=True, video_container="mp4"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["writethumbnail"] is True
    assert "EmbedThumbnail" in _pp_keys(opts)


def test_video_embed_thumbnail_unsupported_container_skipped(
    downloader, tmp_path
) -> None:
    opts = downloader._build_ydl_opts(
        _job(embed_thumbnail=True, video_container="webm"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "writethumbnail" not in opts
    assert "EmbedThumbnail" not in _pp_keys(opts)


def test_audio_mp3_extracts_with_bitrate(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(
            format_id="fmt_mp3",
            audio_only=True,
            audio_codec="mp3",
            mp3_bitrate="320",
            embed_thumbnail=True,
        ),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    pps = opts["postprocessors"]
    assert pps[0]["key"] == "FFmpegExtractAudio"
    assert pps[0]["preferredcodec"] == "mp3"
    assert pps[0]["preferredquality"] == "320"
    assert "FFmpegMetadata" in _pp_keys(opts)
    assert "EmbedThumbnail" in _pp_keys(opts)
    assert opts["writethumbnail"] is True
    assert "merge_output_format" not in opts


def test_audio_flac_no_bitrate(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(audio_only=True, audio_codec="flac", embed_thumbnail=True),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    pps = opts["postprocessors"]
    assert pps[0]["key"] == "FFmpegExtractAudio"
    assert pps[0]["preferredcodec"] == "flac"
    assert "preferredquality" not in pps[0]
    # FLAC は mp3 専用の thumbnail 埋め込み経路に入らない
    assert "EmbedThumbnail" not in _pp_keys(opts)
    assert "writethumbnail" not in opts


def test_multi_audio_sets_allow_flag(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(is_multi_audio=True),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["allow_multiple_audio_streams"] is True


def test_subtitle_embed_adds_convert_and_embed_pps(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(
            subtitle_opts={
                "writesubtitles": True,
                "writeautomaticsub": False,
                "subtitleslangs": ["en"],
                "subtitlesformat": "best",
                "embed": True,
            }
        ),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["writesubtitles"] is True
    assert opts["writeautomaticsub"] is False
    assert opts["subtitleslangs"] == ["en"]
    assert opts["subtitlesformat"] == "best"

    pp_keys = _pp_keys(opts)
    convert_pp = next(
        pp for pp in opts["postprocessors"] if pp["key"] == "FFmpegSubtitlesConvertor"
    )
    # "best" は埋め込み不可なので "srt" にフォールバック
    assert convert_pp["format"] == "srt"
    # convert は embed の前に置く
    assert pp_keys.index("FFmpegSubtitlesConvertor") < pp_keys.index(
        "FFmpegEmbedSubtitle"
    )


def test_recode_video_with_subtitle_embed_order(downloader, tmp_path) -> None:
    """再エンコード × 字幕埋め込み: VideoConvertor が先頭で、字幕の
    convert → embed はその後段に並ぶ（spec original-format-panel.md の
    「再エンコード時も字幕埋め込み可」を担保）。"""
    opts = downloader._build_ydl_opts(
        _job(
            format_spec="137+140",
            recode_video=True,
            video_container="mp4",
            subtitle_opts={
                "writesubtitles": True,
                "subtitleslangs": ["en"],
                "subtitlesformat": "srt",
                "embed": True,
            },
        ),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    pp_keys = _pp_keys(opts)
    assert pp_keys[0] == "FFmpegVideoConvertor"
    assert pp_keys.index("FFmpegVideoConvertor") < pp_keys.index(
        "FFmpegSubtitlesConvertor"
    )
    assert pp_keys.index("FFmpegSubtitlesConvertor") < pp_keys.index(
        "FFmpegEmbedSubtitle"
    )


def test_subtitle_embed_preserves_explicit_format(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(
            subtitle_opts={
                "subtitleslangs": ["ja"],
                "subtitlesformat": "vtt",
                "embed": True,
            }
        ),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    convert_pp = next(
        pp for pp in opts["postprocessors"] if pp["key"] == "FFmpegSubtitlesConvertor"
    )
    assert convert_pp["format"] == "vtt"


def test_subtitle_no_embed_skips_convert_and_embed(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(subtitle_opts={"subtitleslangs": ["en"], "embed": False}),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    pp_keys = _pp_keys(opts)
    assert "FFmpegSubtitlesConvertor" not in pp_keys
    assert "FFmpegEmbedSubtitle" not in pp_keys


def test_playlist_outtmpl_uses_playlist_template(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=True,
        cookies_path=None,
        cookies_browser=None,
    )

    # デフォルトのプレイリストテンプレートはサブフォルダ構造を含む
    assert "%(playlist_title)s" in opts["outtmpl"]


def test_no_metadata_no_chapters_skips_ffmpeg_metadata_pp(downloader, tmp_path) -> None:
    opts = downloader._build_ydl_opts(
        _job(embed_metadata=False, embed_chapters=False),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "FFmpegMetadata" not in _pp_keys(opts)


def test_concurrent_fragments_default_omits_opt(downloader, tmp_path) -> None:
    # 既定 (N=1) は yt-dlp 既定と同じなので opt を渡さない
    opts = downloader._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "concurrent_fragment_downloads" not in opts


def test_concurrent_fragments_passed_when_gt_one(tmp_path) -> None:
    dl = Downloader(output_dir=str(tmp_path), concurrent_fragments=4)
    opts = dl._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["concurrent_fragment_downloads"] == 4


def test_rate_limit_default_omits_opt(downloader, tmp_path) -> None:
    # 既定 (0 = 無制限) は yt-dlp 既定と同じなので opt を渡さない
    opts = downloader._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "ratelimit" not in opts


def test_rate_limit_passed_when_positive(tmp_path) -> None:
    dl = Downloader(output_dir=str(tmp_path), rate_limit=1024 * 1024)
    opts = dl._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["ratelimit"] == 1024 * 1024


def test_download_archive_default_omits_opt(downloader, tmp_path) -> None:
    # 既定 (パス未設定 = 無効) は opt を渡さない
    opts = downloader._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "download_archive" not in opts


def test_download_archive_passed_when_set(tmp_path) -> None:
    archive = str(tmp_path / "archive.txt")
    dl = Downloader(output_dir=str(tmp_path), download_archive_path=archive)
    opts = dl._build_ydl_opts(
        _job(),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert opts["download_archive"] == archive


def test_download_archive_omitted_when_ignore_archive(tmp_path) -> None:
    # アイテム単位の ignore_archive=True なら、アーカイブ有効でも opt を渡さない
    archive = str(tmp_path / "archive.txt")
    dl = Downloader(output_dir=str(tmp_path), download_archive_path=archive)
    opts = dl._build_ydl_opts(
        _job(ignore_archive=True),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "download_archive" not in opts


class _FakeYDL:
    """`_resolve_unique_path` 用の最小スタブ。`extract_info` の戻り値を注入する。"""

    _next_info = None  # クラス属性で各テストが差し替える
    _stem: Path  # prepare_filename が返す stem（_patch_fake_ydl が設定）
    # 呼び出し記録（_patch_fake_ydl がテストごとにリセット）
    calls: ClassVar[list[str]] = []

    def __init__(self, opts):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download, extra_info=None):
        return type(self)._next_info

    def in_download_archive(self, info):
        # #93: アーカイブ済みでは extract_info が None を返すため本来呼ばれない。
        # 呼ばれたら AttributeError 再発を検知できるよう記録する。
        _FakeYDL.calls.append("in_download_archive")
        return False

    def prepare_filename(self, info):
        return str(self._stem)


def _patch_fake_ydl(monkeypatch, tmp_path, *, info):
    import yt_gui.downloader as dl_mod

    _FakeYDL._next_info = info
    _FakeYDL._stem = tmp_path / "動画.mp4"
    _FakeYDL.calls = []
    monkeypatch.setattr(dl_mod, "YoutubeDL", _FakeYDL)


class _FakeReservation:
    """`_resolve_unique_path` をスタブする際の予約トークン代用。"""

    def release(self) -> None:
        pass


def test_resolve_unique_path_skipped_when_archived_info_none(
    tmp_path, monkeypatch
) -> None:
    # #93 回帰: アーカイブ済み動画は extract_info(download=False) が None を返す。
    # in_download_archive(None) を呼ばず DownloadSkipped を送出すること。
    from yt_gui.downloader import DownloadSkipped

    archive = str(tmp_path / "archive.txt")
    dl = Downloader(output_dir=str(tmp_path), download_archive_path=archive)
    _patch_fake_ydl(monkeypatch, tmp_path, info=None)

    with pytest.raises(DownloadSkipped):
        dl._resolve_unique_path(
            {}, "https://example.com/v", _job(ignore_archive=False), extra_info=None
        )
    # in_download_archive(None) を呼んでいない（AttributeError を出さない）
    assert _FakeYDL.calls == []


def test_resolve_unique_path_no_skip_when_ignore_archive(tmp_path, monkeypatch) -> None:
    # ignore_archive=True のときは download_archive opt を渡さないため extract_info は
    # 通常どおり info を返す。スキップせず通常のパス解決を行う。
    archive = str(tmp_path / "archive.txt")
    dl = Downloader(output_dir=str(tmp_path), download_archive_path=archive)
    _patch_fake_ydl(
        monkeypatch, tmp_path, info={"id": "vid", "extractor_key": "Youtube"}
    )

    _stem, ext, _, _ = dl._resolve_unique_path(
        {}, "https://example.com/v", _job(ignore_archive=True), extra_info=None
    )
    assert ext == ".mp4"


def test_resolve_unique_path_clear_error_when_info_none_not_archive(
    tmp_path, monkeypatch
) -> None:
    # アーカイブ無効で info=None になるのは想定外。AttributeError ではなく
    # 原因の分かる DownloadError を送出すること。
    from yt_dlp.utils import DownloadError

    dl = Downloader(output_dir=str(tmp_path))  # アーカイブ無効
    _patch_fake_ydl(monkeypatch, tmp_path, info=None)

    with pytest.raises(DownloadError):
        dl._resolve_unique_path({}, "https://example.com/v", _job(), extra_info=None)


def test_filter_unarchived_entries_disabled_returns_all(tmp_path) -> None:
    dl = Downloader(output_dir=str(tmp_path))  # アーカイブ無効
    entries = [
        {"url": "u1", "title": "t1", "id": "id1", "ie_key": "Youtube"},
        {"url": "u2", "title": "t2", "id": "id2", "ie_key": "Youtube"},
    ]
    assert dl.filter_unarchived_entries(entries) == entries


def test_filter_unarchived_entries_excludes_recorded(tmp_path) -> None:
    archive = tmp_path / "archive.txt"
    # yt-dlp の記録形式は "{extractor_lower} {id}"
    archive.write_text("youtube id1\n", encoding="utf-8")
    dl = Downloader(output_dir=str(tmp_path), download_archive_path=str(archive))
    entries = [
        {"url": "u1", "title": "t1", "id": "id1", "ie_key": "Youtube"},
        {"url": "u2", "title": "t2", "id": "id2", "ie_key": "Youtube"},
    ]
    result = dl.filter_unarchived_entries(entries)
    assert [e["id"] for e in result] == ["id2"]


def test_filter_unarchived_entries_keeps_entries_without_id(tmp_path) -> None:
    archive = tmp_path / "archive.txt"
    archive.write_text("youtube id1\n", encoding="utf-8")
    dl = Downloader(output_dir=str(tmp_path), download_archive_path=str(archive))
    # id / ie_key 欠落エントリは判定できないため残す（ベストエフォート）
    entries = [{"url": "u1", "title": "t1", "id": None, "ie_key": None}]
    assert dl.filter_unarchived_entries(entries) == entries


def _build(dl: Downloader, job: JobSpec, tmp_path) -> dict:
    return dl._build_ydl_opts(
        job,
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )


def _pp(opts: dict, key: str) -> dict:
    found: dict = next(pp for pp in opts["postprocessors"] if pp["key"] == key)
    return found


def test_sponsorblock_disabled_adds_no_pp(downloader, tmp_path) -> None:
    # 既定 (mode="") では SponsorBlock 関連 PP を一切積まない
    opts = _build(downloader, _job(), tmp_path)
    assert "SponsorBlock" not in _pp_keys(opts)
    assert "ModifyChapters" not in _pp_keys(opts)


def test_sponsorblock_empty_categories_adds_no_pp(tmp_path) -> None:
    dl = Downloader(
        output_dir=str(tmp_path), sponsorblock_mode="mark", sponsorblock_categories=[]
    )
    opts = _build(dl, _job(), tmp_path)
    assert "SponsorBlock" not in _pp_keys(opts)
    assert "ModifyChapters" not in _pp_keys(opts)


def test_sponsorblock_unknown_categories_filtered_out(tmp_path) -> None:
    dl = Downloader(
        output_dir=str(tmp_path),
        sponsorblock_mode="mark",
        sponsorblock_categories=["sponsor", "bogus"],
    )
    opts = _build(dl, _job(), tmp_path)
    assert _pp(opts, "SponsorBlock")["categories"] == {"sponsor"}


def test_sponsorblock_mark_adds_pps_without_removal(tmp_path) -> None:
    dl = Downloader(
        output_dir=str(tmp_path),
        sponsorblock_mode="mark",
        sponsorblock_categories=["sponsor", "selfpromo"],
    )
    opts = _build(dl, _job(), tmp_path)

    sb = _pp(opts, "SponsorBlock")
    assert sb["categories"] == {"sponsor", "selfpromo"}
    assert sb["when"] == "after_filter"

    modify = _pp(opts, "ModifyChapters")
    assert modify["remove_sponsor_segments"] == set()
    # mark を可視化するためチャプター埋め込みが有効化される
    assert _pp(opts, "FFmpegMetadata")["add_chapters"] is True


def test_sponsorblock_remove_sets_remove_segments(tmp_path) -> None:
    dl = Downloader(
        output_dir=str(tmp_path),
        sponsorblock_mode="remove",
        sponsorblock_categories=["sponsor"],
    )
    opts = _build(dl, _job(), tmp_path)

    assert _pp(opts, "SponsorBlock")["categories"] == {"sponsor"}
    assert _pp(opts, "ModifyChapters")["remove_sponsor_segments"] == {"sponsor"}


def test_sponsorblock_modifychapters_runs_before_metadata(tmp_path) -> None:
    # ModifyChapters は FFmpegMetadata より前に並ぶ必要がある
    dl = Downloader(
        output_dir=str(tmp_path),
        sponsorblock_mode="mark",
        sponsorblock_categories=["sponsor"],
    )
    opts = _build(dl, _job(), tmp_path)
    keys = _pp_keys(opts)
    assert keys.index("ModifyChapters") < keys.index("FFmpegMetadata")


def test_sponsorblock_audio_modifychapters_after_extract(tmp_path) -> None:
    # 音声抽出時は FFmpegExtractAudio の後に ModifyChapters が来る
    dl = Downloader(
        output_dir=str(tmp_path),
        sponsorblock_mode="remove",
        sponsorblock_categories=["sponsor"],
    )
    opts = _build(
        dl,
        _job(format_id="fmt_mp3", audio_only=True, audio_codec="mp3"),
        tmp_path,
    )
    keys = _pp_keys(opts)
    assert keys.index("FFmpegExtractAudio") < keys.index("ModifyChapters")


def test_sponsorblock_mark_adds_metadata_pp_when_absent(tmp_path) -> None:
    # メタデータ / チャプター埋め込みが無効でも mark 用に FFmpegMetadata を補う
    dl = Downloader(
        output_dir=str(tmp_path),
        sponsorblock_mode="mark",
        sponsorblock_categories=["sponsor"],
    )
    opts = _build(dl, _job(embed_metadata=False, embed_chapters=False), tmp_path)
    meta = _pp(opts, "FFmpegMetadata")
    assert meta["add_chapters"] is True
    assert meta["add_metadata"] is False
    keys = _pp_keys(opts)
    assert keys.index("ModifyChapters") < keys.index("FFmpegMetadata")


# ── ダウンロードの中断（DownloadCancelled） ──────────────────────────────


def test_progress_hook_raises_download_cancelled_when_requested(downloader) -> None:
    from yt_dlp.utils import DownloadCancelled

    downloader.status_callback = lambda *a, **k: None
    downloader.request_cancel()
    with pytest.raises(DownloadCancelled):
        downloader._progress_hook({"status": "downloading", "downloaded_bytes": 1})


def test_progress_hook_normal_when_not_requested(downloader) -> None:
    calls = []
    downloader.status_callback = lambda *a, **k: calls.append(a)
    # 中断要求なし → 例外を投げず通常の進捗通知
    downloader._progress_hook(
        {"status": "downloading", "downloaded_bytes": 5, "total_bytes": 10}
    )
    assert calls  # status_callback が呼ばれている


def test_cleanup_partial_files_removes_only_temp_files(downloader, tmp_path) -> None:
    stem = str(tmp_path / "動画")
    temp = [
        tmp_path / "動画.mp4.part",
        tmp_path / "動画.f137.mp4",
        tmp_path / "動画.f140.m4a.part",
        tmp_path / "動画.ytdl",
        tmp_path / "動画.mp4.part-Frag0",
    ]
    keep = [
        tmp_path / "動画.mp4",  # 完成済み最終ファイル
        tmp_path / "動画.info.json",  # サイドカー
        tmp_path / "別の動画.mp4.part",  # 別アイテム
    ]
    for p in temp + keep:
        p.write_text("x")

    downloader._cleanup_partial_files(stem)

    for p in temp:
        assert not p.exists(), f"{p.name} は削除されるべき"
    for p in keep:
        assert p.exists(), f"{p.name} は残すべき"


def test_cleanup_partial_files_removes_subtitle_sidecars(downloader, tmp_path) -> None:
    stem = str(tmp_path / "動画")
    subs = [
        tmp_path / "動画.en.srt",
        tmp_path / "動画.ja.vtt",
        tmp_path / "動画.en.ass",
        tmp_path / "動画.en.json3",
        tmp_path / "動画.live_chat.json",  # YouTube ライブチャット
        tmp_path / "動画.comments.json",  # ニコニコ動画コメント
        tmp_path / "動画.danmaku.xml",  # ビリビリ弾幕
    ]
    keep = [
        tmp_path / "動画.mp4",  # 完成済み最終ファイル
        tmp_path / "動画.info.json",  # メタデータ（字幕ではない）
        tmp_path / "動画.jpg",  # サムネイル
    ]
    for p in subs + keep:
        p.write_text("x")

    downloader._cleanup_partial_files(stem)

    for p in subs:
        assert not p.exists(), f"{p.name} は削除されるべき"
    for p in keep:
        assert p.exists(), f"{p.name} は残すべき"


def test_download_video_cleans_up_and_reraises_on_cancel(downloader, tmp_path) -> None:
    from yt_dlp.utils import DownloadCancelled

    downloader.status_callback = lambda *a, **k: None
    stem = str(tmp_path / "動画")
    part = tmp_path / "動画.mp4.part"
    part.write_text("x")

    downloader._resolve_unique_path = lambda *a, **k: (
        stem,
        ".mp4",
        None,
        _FakeReservation(),
    )

    def _raise(*a, **k):
        raise DownloadCancelled()

    downloader._run_download = _raise

    job = _job()
    with pytest.raises(DownloadCancelled):
        downloader.download_video("https://example.com/v", job)
    assert not part.exists()


def test_download_video_clears_previous_cancel_request(downloader, tmp_path) -> None:
    downloader.status_callback = lambda *a, **k: None
    downloader.request_cancel()  # 前回の中断要求が残っている状態を模す

    seen = {}
    downloader._resolve_unique_path = lambda *a, **k: (
        str(tmp_path / "v"),
        ".mp4",
        None,
        _FakeReservation(),
    )

    def _run(*a, **k):
        seen["cancel_set"] = downloader._cancel_requested.is_set()

    downloader._run_download = _run
    downloader.download_video("https://example.com/v", _job())
    assert seen["cancel_set"] is False  # ジョブ開始時にクリアされている


# ── 区間ダウンロード（フル取得 → ローカル切り出し） ─────────────────────────


def test_section_omits_native_download_ranges(downloader, tmp_path) -> None:
    """方針 A ではフル取得後にローカルで切り出すため、yt-dlp の
    download_ranges / force_keyframes_at_cuts は一切渡さない。"""
    opts = downloader._build_ydl_opts(
        _job(section_start="00:01:30", section_end="00:04:00"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "download_ranges" not in opts
    assert "force_keyframes_at_cuts" not in opts


def test_build_cut_cmd_copy_mode_uses_input_seek_and_copy() -> None:
    cmd = Downloader._build_cut_cmd(
        "ffmpeg", "in.mp4", "out.mp4", "00:01:00", "00:01:05", force_keyframes=False
    )
    # 入力側シーク（-i より前に -ss/-to）+ stream copy
    assert cmd == [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-ss",
        "00:01:00",
        "-to",
        "00:01:05",
        "-i",
        "in.mp4",
        "-c",
        "copy",
        "out.mp4",
    ]


def test_build_cut_cmd_force_keyframes_uses_output_seek_and_reencode() -> None:
    cmd = Downloader._build_cut_cmd(
        "ffmpeg", "in.mp4", "out.mp4", "10", "20", force_keyframes=True
    )
    # 出力側シーク（-i の後に -ss/-to）・-c copy なし（再エンコード）
    assert cmd == [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        "in.mp4",
        "-ss",
        "10",
        "-to",
        "20",
        "out.mp4",
    ]
    assert "copy" not in cmd


def test_cut_section_replaces_original_on_success(downloader, tmp_path, monkeypatch):
    downloader.status_callback = lambda *a, **k: None
    # CI にはバンドル ffmpeg が無いため、実在するダミーを指す
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    infile = tmp_path / "動画.mp4"
    infile.write_text("ORIGINAL")

    captured = {}

    def _fake_run(cmd, **kwargs):
        # ffmpeg の代わりに out ファイルを生成
        captured["cmd"] = cmd
        with open(cmd[-1], "w") as f:
            f.write("CUT")

        class _R:
            returncode = 0

        return _R()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)

    downloader._cut_section(
        stem, ".mp4", _job(section_start="00:00:01", section_end="00:00:02")
    )

    assert infile.read_text() == "CUT"  # 原本が切り出し結果で置換された
    assert not (tmp_path / "動画.section.mp4").exists()  # 一時ファイルは残らない


def test_cut_section_keeps_full_on_failure(downloader, tmp_path, monkeypatch):
    downloader.status_callback = lambda *a, **k: None
    logs: list[str] = []
    downloader.log_callback = logs.append
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    infile = tmp_path / "動画.mp4"
    infile.write_text("ORIGINAL")

    import subprocess as _sp

    def _fail_run(cmd, **kwargs):
        raise _sp.CalledProcessError(1, cmd, stderr="boom")

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fail_run)

    downloader._cut_section(stem, ".mp4", _job(section_start="1", section_end="2"))

    assert infile.read_text() == "ORIGINAL"  # 失敗時はフル動画を保持
    assert any("boom" in m for m in logs)


def test_download_video_invokes_cut_section_when_section_set(downloader, tmp_path):
    downloader.status_callback = lambda *a, **k: None
    downloader._resolve_unique_path = lambda *a, **k: (
        str(tmp_path / "v"),
        ".mp4",
        None,
        _FakeReservation(),
    )
    downloader._run_download = lambda *a, **k: None

    calls = []
    downloader._cut_section = lambda stem, ext, job: calls.append((stem, ext, job))

    job = _job(section_start="00:00:01", section_end="00:00:02")
    downloader.download_video("https://example.com/v", job)
    assert len(calls) == 1

    calls.clear()
    downloader.download_video("https://example.com/v", _job())  # 区間なし
    assert calls == []


# ── 区間ダウンロード（チャプター名モード・#83） ──────────────────────────────


_CHAPTERS = [
    {"title": "OP", "start_time": 0.0, "end_time": 90.0},
    {"title": "Chapter 1", "start_time": 90.0, "end_time": 300.0},
    {"title": "OP 2", "start_time": 300.0, "end_time": 390.0},
    {"title": "ED", "start_time": 390.0, "end_time": 450.0},
]


def test_chapter_section_omits_native_download_ranges(downloader, tmp_path) -> None:
    """チャプターモードでも yt-dlp のネイティブ区間 opts は渡さない。"""
    opts = downloader._build_ydl_opts(
        _job(section_chapter_regex="^OP"),
        out_dir=str(tmp_path),
        is_playlist=False,
        cookies_path=None,
        cookies_browser=None,
    )

    assert "download_ranges" not in opts
    assert "force_keyframes_at_cuts" not in opts


def test_resolve_chapter_sections_matches_by_re_search() -> None:
    # yt-dlp download_range_func と同じ re.search（部分一致）・出現順
    result = Downloader._resolve_chapter_sections(_CHAPTERS, "^OP")
    assert result == [("OP", 0.0, 90.0), ("OP 2", 300.0, 390.0)]

    result = Downloader._resolve_chapter_sections(_CHAPTERS, "apter")
    assert result == [("Chapter 1", 90.0, 300.0)]


@pytest.mark.parametrize(
    ("chapters", "regex"),
    [
        (_CHAPTERS, "^ZZZ"),  # マッチ 0 件
        (_CHAPTERS, "[invalid"),  # 不正な正規表現（防御: re.error は 0 件扱い）
        (None, "^OP"),  # chapters 情報なし
        ([], "^OP"),  # chapters 空
    ],
    ids=["no-match", "bad-regex", "none", "empty"],
)
def test_resolve_chapter_sections_returns_empty(chapters, regex) -> None:
    assert Downloader._resolve_chapter_sections(chapters, regex) == []


def test_resolve_chapter_sections_skips_malformed_chapters() -> None:
    chapters = [
        {"title": "OP", "start_time": None, "end_time": 90.0},  # start 欠落
        {"title": "OP mid", "start_time": 10.0},  # end 欠落
        {"title": "OP rev", "start_time": 50.0, "end_time": 50.0},  # start >= end
        {"title": "OP ok", "start_time": 0.0, "end_time": 90.0},
    ]
    assert Downloader._resolve_chapter_sections(chapters, "^OP") == [
        ("OP ok", 0.0, 90.0)
    ]


def test_build_cut_cmd_drop_chapters_appends_map_chapters() -> None:
    cmd = Downloader._build_cut_cmd(
        "ffmpeg",
        "in.mp4",
        "out.mp4",
        "0.0",
        "90.0",
        force_keyframes=False,
        drop_chapters=True,
    )
    # 元動画の全チャプター目次をクリップへ複製しない（-map_chapters -1）
    i = cmd.index("-map_chapters")
    assert cmd[i + 1] == "-1"
    assert cmd[-1] == "out.mp4"

    # 既定（時間範囲モード）は従来どおり付与しない
    cmd = Downloader._build_cut_cmd(
        "ffmpeg", "in.mp4", "out.mp4", "10", "20", force_keyframes=False
    )
    assert "-map_chapters" not in cmd


def _fake_cut_run(captured: list):
    """subprocess.run の代わりに outfile を生成する fake。"""

    def _run(cmd, **kwargs):
        captured.append(cmd)
        with open(cmd[-1], "w") as f:
            f.write("CUT")

        class _R:
            returncode = 0

        return _R()

    return _run


def test_cut_chapter_sections_splits_and_deletes_original(
    downloader, tmp_path, monkeypatch
):
    downloader.status_callback = lambda *a, **k: None
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    infile = tmp_path / "動画.mp4"
    infile.write_text("ORIGINAL")

    cmds: list = []
    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_cut_run(cmds))

    downloader._cut_chapter_sections(
        stem, ".mp4", _job(section_chapter_regex="^OP"), _CHAPTERS
    )

    # マッチした各チャプターが個別ファイルに分割される
    assert (tmp_path / "動画 - OP.mp4").read_text() == "CUT"
    assert (tmp_path / "動画 - OP 2.mp4").read_text() == "CUT"
    # 1 件以上成功したので原本は削除される
    assert not infile.exists()
    # 各切り出しコマンドにはチャプター目次除去が付く
    assert all("-map_chapters" in cmd for cmd in cmds)


def test_cut_chapter_sections_keeps_original_when_no_match(
    downloader, tmp_path, monkeypatch
):
    downloader.status_callback = lambda *a, **k: None
    logs: list[str] = []
    downloader.log_callback = logs.append
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    infile = tmp_path / "動画.mp4"
    infile.write_text("ORIGINAL")

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_cut_run([]))

    # マッチ 0 件・chapters なしのいずれもフル動画を残して警告ログ
    downloader._cut_chapter_sections(
        stem, ".mp4", _job(section_chapter_regex="^ZZZ"), _CHAPTERS
    )
    downloader._cut_chapter_sections(
        stem, ".mp4", _job(section_chapter_regex="^OP"), None
    )

    assert infile.read_text() == "ORIGINAL"
    assert len(logs) >= 2


def test_cut_chapter_sections_keeps_original_when_all_cuts_fail(
    downloader, tmp_path, monkeypatch
):
    downloader.status_callback = lambda *a, **k: None
    logs: list[str] = []
    downloader.log_callback = logs.append
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    infile = tmp_path / "動画.mp4"
    infile.write_text("ORIGINAL")

    def _fail_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, stderr="boom")

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fail_run)

    downloader._cut_chapter_sections(
        stem, ".mp4", _job(section_chapter_regex="^OP"), _CHAPTERS
    )

    assert infile.read_text() == "ORIGINAL"  # 全件失敗時は原本を保持
    assert any("boom" in m for m in logs)


def test_cut_chapter_sections_dedupes_same_chapter_title(
    downloader, tmp_path, monkeypatch
):
    downloader.status_callback = lambda *a, **k: None
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    (tmp_path / "動画.mp4").write_text("ORIGINAL")

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_cut_run([]))

    chapters = [
        {"title": "OP", "start_time": 0.0, "end_time": 10.0},
        {"title": "OP", "start_time": 20.0, "end_time": 30.0},
    ]
    downloader._cut_chapter_sections(
        stem, ".mp4", _job(section_chapter_regex="^OP"), chapters
    )

    assert (tmp_path / "動画 - OP.mp4").exists()
    assert (tmp_path / "動画 - OP (1).mp4").exists()


def test_cut_chapter_sections_falls_back_when_title_sanitizes_empty(
    downloader, tmp_path, monkeypatch
):
    downloader.status_callback = lambda *a, **k: None
    ffmpeg = tmp_path / "ffmpeg"
    ffmpeg.write_text("")
    downloader._ffmpeg_path = str(ffmpeg)
    stem = str(tmp_path / "動画")
    (tmp_path / "動画.mp4").write_text("ORIGINAL")

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_cut_run([]))

    chapters = [{"title": "", "start_time": 0.0, "end_time": 10.0}]
    downloader._cut_chapter_sections(
        stem, ".mp4", _job(section_chapter_regex=""), chapters
    )

    # 空タイトルは "chapter N"（1 始まり）へフォールバック
    assert (tmp_path / "動画 - chapter 1.mp4").exists()


def test_download_video_invokes_cut_chapters_when_regex_set(downloader, tmp_path):
    downloader.status_callback = lambda *a, **k: None
    downloader._resolve_unique_path = lambda *a, **k: (
        str(tmp_path / "v"),
        ".mp4",
        _CHAPTERS,
        _FakeReservation(),
    )
    downloader._run_download = lambda *a, **k: None

    calls = []
    downloader._cut_chapter_sections = lambda stem, ext, job, chapters: calls.append(
        (stem, ext, job, chapters)
    )

    downloader.download_video(
        "https://example.com/v", _job(section_chapter_regex="^OP")
    )
    assert len(calls) == 1
    assert calls[0][3] == _CHAPTERS  # ドライラン info の chapters が渡る


def test_download_video_skips_nico_processing_in_chapter_mode(downloader, tmp_path):
    """チャプターモードは原本を削除するため、ニコニコ後処理は明示スキップする。"""
    downloader.status_callback = lambda *a, **k: None
    logs: list[str] = []
    downloader.log_callback = logs.append
    downloader._resolve_unique_path = lambda *a, **k: (
        str(tmp_path / "v"),
        ".mp4",
        [],
        _FakeReservation(),
    )
    downloader._run_download = lambda *a, **k: None
    downloader._cut_chapter_sections = lambda *a, **k: None

    converted = []
    downloader._convert_nico_comments_to_ass = lambda *a, **k: converted.append(a)

    job = _job(
        section_chapter_regex="^OP",
        subtitle_opts={"subtitleslangs": ["comments"]},
        orig_settings={"nico_comments": {"convert_to_ass": True}},
    )
    downloader.download_video("https://example.com/v", job)

    assert converted == []  # 後処理は実行しない
    assert logs  # 警告ログを 1 行出して黙殺しない


# ── fetch_formats / fetch_title_or_entries（YoutubeDL スタブ） ───────────────


class _StubYDL:
    """`extract_info` が固定 info を返す YoutubeDL スタブ。"""

    info: ClassVar[dict | None] = {}

    def __init__(self, opts):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=False, extra_info=None):
        return type(self).info


def _patch_stub_ydl(monkeypatch, info):
    import yt_gui.downloader as dl_mod

    _StubYDL.info = info
    monkeypatch.setattr(dl_mod, "YoutubeDL", _StubYDL)


def test_fetch_formats_classifies_video_audio_and_muxed(
    downloader, monkeypatch
) -> None:
    info = {
        "title": "T",
        "formats": [
            # 映像のみ（音声なし）
            {
                "format_id": "137",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "none",
                "height": 1080,
                "width": 1920,
                "tbr": 4000,
            },
            # 音声のみ
            {
                "format_id": "140",
                "ext": "m4a",
                "vcodec": "none",
                "acodec": "mp4a",
                "abr": 128,
                "language": "en",
            },
            # muxed（映像 + 音声）
            {
                "format_id": "18",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "mp4a",
                "height": 360,
                "width": 640,
            },
            # codec 情報なし → muxed 救済
            {"format_id": "raw", "ext": "flv"},
        ],
    }
    _patch_stub_ydl(monkeypatch, info)

    result = downloader.fetch_formats("u")

    video_ids = {fid for (_lbl, fid, _ha) in result["video"]}
    audio_ids = {fid for (_lbl, fid) in result["audio"]}
    has_audio = {fid: ha for (_lbl, fid, ha) in result["video"]}

    assert video_ids == {"137", "18", "raw"}
    assert audio_ids == {"140"}
    assert has_audio["137"] is False  # 音声なし映像
    assert has_audio["18"] is True  # muxed
    assert has_audio["raw"] is True  # codec 不明 → muxed 救済
    assert result["title"] == "T"
    # video_resolutions は width/height のある映像のみ
    assert result["video_resolutions"]["137"] == (1920, 1080)
    assert result["video_resolutions"]["18"] == (640, 360)
    assert "raw" not in result["video_resolutions"]


def test_fetch_formats_subtitle_classification(downloader, monkeypatch) -> None:
    info = {
        "title": "T",
        "formats": [],
        "language": "en",
        "subtitles": {
            "en": [{"ext": "vtt"}],
            "live_chat": [{"ext": "json"}],
            "comments": [{"ext": "json"}],
            "danmaku": [{"ext": "xml"}],  # ビリビリ弾幕（xml 専用・埋め込み不可）
        },
        "automatic_captions": {
            "en": [{"ext": "vtt"}],  # 主言語 → 残す（auto=True）
            "fr": [{"ext": "vtt"}],  # 非主言語かつ手動に無い → 除外
            "live_chat": [{"ext": "json"}],  # サイドカー専用 → auto からは除外
        },
    }
    _patch_stub_ydl(monkeypatch, info)

    result = downloader.fetch_formats("u")
    langs = [(lang, auto) for (_lbl, lang, auto) in result["subtitles"]]
    labels = {lang: lbl for (lbl, lang, _a) in result["subtitles"]}

    assert ("en", False) in langs  # 手動字幕
    assert ("live_chat", False) in langs  # サイドカー専用（手動扱い）
    assert ("comments", False) in langs  # サイドカー専用（手動扱い）
    assert ("danmaku", False) in langs  # ビリビリ弾幕（手動扱い）
    assert "[xml]" in labels["danmaku"]  # 弾幕は xml サイドカーとして提示
    assert ("en", True) in langs  # 自動字幕（主言語）
    assert all(lang != "fr" for (lang, _a) in langs)  # 非主言語は除外
    # live_chat は自動字幕としては重複追加されない（手動扱いの 1 件のみ）
    assert sum(1 for (lang, _a) in langs if lang == "live_chat") == 1


def test_fetch_title_or_entries_single(downloader, monkeypatch) -> None:
    info = {"title": "Video", "webpage_url": "https://x/v", "thumbnail": "t.jpg"}
    _patch_stub_ydl(monkeypatch, info)

    assert downloader.fetch_title_or_entries("u") == {
        "type": "single",
        "url": "https://x/v",
        "title": "Video",
        "thumbnail_url": "t.jpg",
    }


def test_fetch_title_or_entries_playlist_skips_empty_and_falls_back(
    downloader, monkeypatch
) -> None:
    info = {
        "title": "PL",
        "entries": [
            {
                "webpage_url": "https://x/1",
                "title": "A",
                "thumbnail": None,
                "id": "1",
                "ie_key": "Youtube",
            },
            None,  # 空エントリはスキップ
            {
                "url": "https://x/2",
                "title": None,
                "id": None,
            },  # title は url にフォールバック
            {"title": "no-url"},  # url 無しはスキップ
        ],
    }
    _patch_stub_ydl(monkeypatch, info)

    result = downloader.fetch_title_or_entries("u")
    assert result["type"] == "playlist"
    assert result["title"] == "PL"
    assert [e["url"] for e in result["entries"]] == ["https://x/1", "https://x/2"]
    assert result["entries"][1]["title"] == "https://x/2"  # タイトル欠落 → url


def test_fetch_title_or_entries_empty_info_returns_url(downloader, monkeypatch) -> None:
    _patch_stub_ydl(monkeypatch, None)

    assert downloader.fetch_title_or_entries("theurl") == {
        "type": "single",
        "url": "theurl",
        "title": "theurl",
        "thumbnail_url": None,
    }


# ── missing_dependencies / cookies / base opts / logger ────────────────────


def test_missing_dependencies_all_present(downloader, monkeypatch) -> None:
    monkeypatch.setattr("yt_gui.downloader.os.path.isfile", lambda p: True)
    assert downloader.missing_dependencies() == []


def test_missing_dependencies_reports_absent(downloader, monkeypatch) -> None:
    monkeypatch.setattr("yt_gui.downloader.os.path.isfile", lambda p: False)
    assert downloader.missing_dependencies() == ["ffmpeg", "ffprobe", "deno"]


def test_cookies_opts_browser_takes_precedence() -> None:
    assert Downloader._cookies_opts("c.txt", "firefox") == {
        "cookiesfrombrowser": ("firefox",)
    }


def test_cookies_opts_file_only() -> None:
    assert Downloader._cookies_opts("c.txt", None) == {"cookiefile": "c.txt"}


def test_cookies_opts_none() -> None:
    assert Downloader._cookies_opts(None, None) == {}


def test_base_ydl_opts_includes_proxy_logger_and_cookies(tmp_path) -> None:
    logs: list[str] = []
    dl = Downloader(
        output_dir=str(tmp_path),
        proxy_url="http://p:8080",
        log_callback=logs.append,
    )
    opts = dl._base_ydl_opts(cookies_path="c.txt")
    assert opts["proxy"] == "http://p:8080"
    assert "logger" in opts
    assert opts["cookiefile"] == "c.txt"
    assert "ejs:github" in opts["remote_components"]


def test_base_ydl_opts_omits_proxy_and_logger_by_default(tmp_path) -> None:
    dl = Downloader(output_dir=str(tmp_path))  # proxy/log_callback なし
    opts = dl._base_ydl_opts()
    assert "proxy" not in opts
    assert "logger" not in opts


def test_ytdlp_logger_filters_debug_and_progress() -> None:
    from yt_gui.downloader import _YtdlpLogger

    msgs: list[str] = []
    lg = _YtdlpLogger(msgs.append)
    lg.debug("[debug] internal")  # スキップ
    lg.debug("[download]  45.2% of 10MiB")  # 進捗 → スキップ
    lg.debug("plain debug-routed info")  # 通す
    lg.info("info message")  # 通す
    lg.info("")  # 空 → 無視
    lg.warning("careful")
    lg.error("boom")

    assert "plain debug-routed info" in msgs
    assert "info message" in msgs
    assert "⚠️ careful" in msgs
    assert "❌ boom" in msgs
    assert not any("[debug]" in m or "45.2%" in m for m in msgs)


# ── _progress_hook の各分岐 ────────────────────────────────────────────────


def test_progress_hook_finished_reports_100(downloader) -> None:
    seen: list[tuple[str, float]] = []
    downloader.status_callback = lambda msg, pct: seen.append((msg, pct))
    downloader._progress_hook({"status": "finished", "filename": "/p/動画.mp4"})
    assert seen and seen[-1][1] == 100


def test_progress_hook_downloading_with_total_reports_percent(downloader) -> None:
    seen: list[tuple[str, float]] = []
    downloader.status_callback = lambda msg, pct: seen.append((msg, pct))
    downloader._progress_hook(
        {"status": "downloading", "total_bytes": 200, "downloaded_bytes": 50}
    )
    assert seen and seen[-1][1] == pytest.approx(25.0)


def test_progress_hook_downloading_without_total_reports_zero(downloader) -> None:
    seen: list[tuple[str, float]] = []
    downloader.status_callback = lambda msg, pct: seen.append((msg, pct))
    downloader._progress_hook({"status": "downloading", "downloaded_bytes": 50})
    assert seen and seen[-1][1] == 0


def test_progress_hook_error_and_other_status(downloader) -> None:
    seen: list[tuple[str, float]] = []
    downloader.status_callback = lambda msg, pct: seen.append((msg, pct))
    downloader._progress_hook({"status": "error"})
    downloader._progress_hook({"status": "extracting"})
    assert len(seen) == 2


# ── ニコ動コメント / 区間カットのガード分岐（ファイル/バイナリ不在 → ログのみ） ──


def test_convert_nico_comments_skips_when_json_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    logs: list[str] = []
    downloader.log_callback = logs.append
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._convert_nico_comments_to_ass(str(tmp_path / "stem"), "comments", {})
    assert called["run"] is False
    assert len(logs) == 1  # 警告ログのみ


def test_convert_danmaku_skips_when_xml_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    """ビリビリ弾幕は入力 `.danmaku.xml` 不在ならスキップ（非致命ログのみ）。"""
    logs: list[str] = []
    downloader.log_callback = logs.append
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._convert_nico_comments_to_ass(str(tmp_path / "stem"), "danmaku", {})
    assert called["run"] is False
    assert len(logs) == 1


def test_convert_danmaku_uses_bilibili_format_and_xml_input(
    downloader, tmp_path, monkeypatch
) -> None:
    """ビリビリ弾幕は `{stem}.danmaku.xml` を入力に `-f Bilibili` で変換し
    `{stem}.danmaku.ass` を出力する。"""
    (tmp_path / "動画.danmaku.xml").write_text("<i></i>")
    fake_bin = tmp_path / "danmaku2ass"
    fake_bin.write_text("")
    downloader._danmaku2ass_path = str(fake_bin)
    downloader.log_callback = lambda m: None

    captured: dict = {}

    def _fake_run(cmd, **kwargs):
        captured["cmd"] = cmd

        class _R:
            pass

        return _R()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)

    downloader._convert_nico_comments_to_ass(str(tmp_path / "動画"), "danmaku", {})

    cmd = captured["cmd"]
    f_idx = cmd.index("-f")
    assert cmd[f_idx + 1] == "Bilibili"
    o_idx = cmd.index("-o")
    assert cmd[o_idx + 1].endswith("動画.danmaku.ass")
    assert cmd[-1].endswith("動画.danmaku.xml")  # 入力は xml サイドカー


# ── ニコニコは自作の変換（#387 C1 / C18） ──────────────────────────────────

_NICO_ROW = {
    "body": "あ",
    "commands": ["ue"],
    "vposMs": 1000,
    "isPremium": False,
    "postedAt": "2020-01-01T00:00:00+09:00",
}


def _nico_setup(downloader, tmp_path, monkeypatch, json_text: str, *, d2a: bool):
    """`動画.comments.json` を置き、danmaku2ass の呼び出しを記録する準備をする。"""
    (tmp_path / "動画.comments.json").write_text(json_text, encoding="utf-8")
    if d2a:
        fake_bin = tmp_path / "danmaku2ass"
        fake_bin.write_text("")
        downloader._danmaku2ass_path = str(fake_bin)
    else:
        downloader._danmaku2ass_path = str(tmp_path / "missing-danmaku2ass")
    logs: list[str] = []
    downloader.log_callback = logs.append
    calls: list[list[str]] = []

    def _fake_run(cmd, **k):
        calls.append(cmd)
        return type("R", (), {})()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)
    return logs, calls


def _run_nico(downloader, tmp_path, opts=None) -> None:
    downloader._convert_nico_comments_to_ass(
        str(tmp_path / "動画"), "comments", opts or {}
    )


def test_convert_comments_uses_new_converter_without_danmaku2ass(
    downloader, tmp_path, monkeypatch
) -> None:
    logs, calls = _nico_setup(
        downloader, tmp_path, monkeypatch, json.dumps([_NICO_ROW]), d2a=False
    )
    _run_nico(downloader, tmp_path)
    assert calls == []
    raw = (tmp_path / "動画.comments.ass").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf[Script Info]")
    assert "Dialogue:" in raw.decode("utf-8-sig")
    assert not (tmp_path / "動画.comments.ass.part").exists()
    assert logs == [t("status_nico_ass_created").format(filename="動画.comments.ass")]


def test_convert_comments_writes_part_then_replaces(
    downloader, tmp_path, monkeypatch
) -> None:
    _nico_setup(downloader, tmp_path, monkeypatch, "[]", d2a=False)
    replaced: list[tuple[str, str, bool]] = []
    real_replace = os.replace

    def _spy(src, dst):
        replaced.append((src, dst, os.path.exists(dst)))
        real_replace(src, dst)

    monkeypatch.setattr("yt_gui.downloader.os.replace", _spy)
    _run_nico(downloader, tmp_path)
    ass = str(tmp_path / "動画.comments.ass")
    assert replaced == [(ass + ".part", ass, False)]


def test_convert_comments_zero_comments_writes_header_only(
    downloader, tmp_path, monkeypatch
) -> None:
    _nico_setup(downloader, tmp_path, monkeypatch, "[]", d2a=False)
    _run_nico(downloader, tmp_path)
    text = (tmp_path / "動画.comments.ass").read_text(encoding="utf-8-sig")
    assert text.startswith("[Script Info]")
    assert "Dialogue:" not in text


def test_convert_comments_warns_skipped_count(
    downloader, tmp_path, monkeypatch
) -> None:
    rows = [_NICO_ROW, {**_NICO_ROW, "vposMs": "x"}, {**_NICO_ROW, "body": 1}]
    logs, _ = _nico_setup(
        downloader, tmp_path, monkeypatch, json.dumps(rows), d2a=False
    )
    _run_nico(downloader, tmp_path)
    assert t("warn_nico_ass_skipped").format(count=2) in logs


def test_convert_comments_passes_options(downloader, tmp_path, monkeypatch) -> None:
    _nico_setup(downloader, tmp_path, monkeypatch, "[]", d2a=False)
    captured: dict = {}

    def _fake_convert(text, **kwargs):
        captured.update(kwargs, text=text)
        return nico_ass.ConvertResult(ass="[Script Info]\n", skipped=0)

    monkeypatch.setattr("yt_gui.downloader.nico_ass.convert", _fake_convert)
    monkeypatch.setattr("yt_gui.downloader.sys.platform", "darwin")
    opts = {
        "resolution_w": 1280,
        "resolution_h": 720,
        "font_scale_percent": 150,
        "opacity": 0.5,
        "duration_sec": 3.0,
    }
    _run_nico(downloader, tmp_path, opts)
    assert captured["text"] == "[]"
    assert (captured["width"], captured["height"]) == (1280, 720)
    assert (captured["font_scale_percent"], captured["opacity"]) == (150, 0.5)
    assert captured["platform"] == "macos"
    assert captured["advance"] is nico_ass.pseudo_bold_advancer("macos")
    assert "duration_sec" not in captured


def test_convert_comments_passes_pseudo_bold_advancer_of_platform(
    downloader, tmp_path, monkeypatch
) -> None:
    # Windows で増分を渡しているかは、no_advance と見分けられる番兵で確かめる（#391）
    _nico_setup(downloader, tmp_path, monkeypatch, "[]", d2a=False)
    captured: dict = {}
    sentinel = object()

    def _fake_convert(text, **kwargs):
        captured.update(kwargs)
        return nico_ass.ConvertResult(ass="[Script Info]\n", skipped=0)

    def _fake_advancer(platform):
        captured["advancer_platform"] = platform
        return sentinel

    monkeypatch.setattr("yt_gui.downloader.nico_ass.convert", _fake_convert)
    monkeypatch.setattr(
        "yt_gui.downloader.nico_ass.pseudo_bold_advancer", _fake_advancer
    )
    monkeypatch.setattr("yt_gui.downloader.sys.platform", "win32")
    _run_nico(downloader, tmp_path)
    assert captured["advance"] is sentinel
    assert captured["advancer_platform"] == "windows"


@pytest.mark.parametrize(
    ("sys_platform", "expected"),
    [("win32", "windows"), ("darwin", "macos"), ("linux", "other")],
    ids=["windows", "macos", "linux"],
)
def test_nico_ass_platform(monkeypatch, sys_platform, expected) -> None:
    from yt_gui.downloader import _nico_ass_platform

    monkeypatch.setattr("yt_gui.downloader.sys.platform", sys_platform)
    assert _nico_ass_platform() == expected


def test_convert_comments_unreadable_json_falls_back_to_danmaku2ass(
    downloader, tmp_path, monkeypatch
) -> None:
    logs, calls = _nico_setup(downloader, tmp_path, monkeypatch, "{", d2a=True)
    _run_nico(downloader, tmp_path, {"duration_sec": 3.5})
    assert len(calls) == 1
    cmd = calls[0]
    assert cmd[cmd.index("-f") + 1] == "NiconicoYtdlpJson2"
    # 切り替えたときは、ニコニコでも「表示時間」の設定値を使う（spec）
    assert cmd[cmd.index("-dm") + 1] == "3.5"
    assert cmd[-1].endswith("動画.comments.json")
    assert any(
        log.startswith(t("warn_nico_ass_fallback").split("{")[0]) for log in logs
    )


def test_convert_comments_converter_exception_falls_back(
    downloader, tmp_path, monkeypatch
) -> None:
    logs, calls = _nico_setup(downloader, tmp_path, monkeypatch, "[]", d2a=True)

    def _boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr("yt_gui.downloader.nico_ass.convert", _boom)
    _run_nico(downloader, tmp_path)
    assert len(calls) == 1
    assert t("warn_nico_ass_fallback").format(error="boom") in logs


def test_convert_comments_write_failure_only_warns(
    downloader, tmp_path, monkeypatch
) -> None:
    logs, calls = _nico_setup(
        downloader, tmp_path, monkeypatch, json.dumps([_NICO_ROW]), d2a=True
    )

    def _fail_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr("yt_gui.downloader.os.replace", _fail_replace)
    _run_nico(downloader, tmp_path)
    assert calls == []
    assert t("warn_nico_ass_write_failed").format(error="disk full") in logs
    assert not (tmp_path / "動画.comments.ass").exists()
    assert not (tmp_path / "動画.comments.ass.part").exists()


def test_nico_ass_part_file_is_cleanup_target() -> None:
    assert Downloader._is_cleanup_target("/d/動画.comments.ass.part") is True


# ── コメント/弾幕のフォントサイズ（#372） ────────────────────────────────────


def _ass_cmd(downloader, tmp_path, monkeypatch, lang: str, opts: dict) -> list[str]:
    """ASS 変換を実行し、danmaku2ass に渡すコマンドを返す。

    入力は空のファイルにする。ニコニコ（`comments`）は空の JSON が読めないので
    自作の変換から danmaku2ass に切り替わり（#387）、その経路の文字サイズを見る。
    """
    ext = "json" if lang == "comments" else "xml"
    (tmp_path / f"v.{lang}.{ext}").write_text("")
    fake_bin = tmp_path / "danmaku2ass"
    fake_bin.write_text("")
    downloader._danmaku2ass_path = str(fake_bin)
    downloader.log_callback = lambda m: None

    captured: dict[str, list[str]] = {}

    def _fake_run(cmd, **k):
        captured["cmd"] = cmd
        return type("R", (), {})()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)
    downloader._convert_nico_comments_to_ass(str(tmp_path / "v"), lang, opts)
    return captured["cmd"]


def _font_size(cmd: list[str]) -> float:
    return float(cmd[cmd.index("-fs") + 1])


@pytest.mark.parametrize(
    "lang,expected",
    [("comments", 97.2), ("danmaku", 48.6)],
)
def test_comment_font_size_uses_ratio_per_lang(
    downloader, tmp_path, monkeypatch, lang, expected
) -> None:
    opts = {"resolution_w": 1920, "resolution_h": 1080, "font_scale_percent": 100}
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, lang, opts)
    assert _font_size(cmd) == pytest.approx(expected)


@pytest.mark.parametrize(
    "lang,ratio",
    [("comments", 0.09), ("danmaku", 0.045)],
)
@pytest.mark.parametrize(
    "width,height",
    [(640, 360), (1280, 720), (1920, 1080), (3840, 2160)],
)
def test_comment_font_size_keeps_ratio_across_resolutions(
    downloader, tmp_path, monkeypatch, lang, ratio, width, height
) -> None:
    opts = {"resolution_w": width, "resolution_h": height}
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, lang, opts)
    assert cmd[cmd.index("-s") + 1] == f"{width}x{height}"
    assert _font_size(cmd) / height == pytest.approx(ratio)


@pytest.mark.parametrize(
    "scale,expected",
    [(25, 24.3), (50, 48.6), (100, 97.2), (300, 291.6)],
)
def test_comment_font_size_is_proportional_to_scale(
    downloader, tmp_path, monkeypatch, scale, expected
) -> None:
    opts = {"resolution_w": 1920, "resolution_h": 1080, "font_scale_percent": scale}
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, "comments", opts)
    assert _font_size(cmd) == pytest.approx(expected)


@pytest.mark.parametrize(
    "width,height,expected",
    [
        (1080, 1920, 54.675),  # 縦動画は 幅 × 9 / 16 が基準
        (1920, 1080, 97.2),
        (640, 480, 43.2),  # 4:3 は高さが基準
        (1080, 1080, 97.2),  # 正方形は横動画と同じ扱い
    ],
)
def test_comment_font_size_base_height_by_orientation(
    downloader, tmp_path, monkeypatch, width, height, expected
) -> None:
    opts = {"resolution_w": width, "resolution_h": height}
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, "comments", opts)
    assert _font_size(cmd) == pytest.approx(expected)


def test_comment_font_size_defaults_when_opts_empty(
    downloader, tmp_path, monkeypatch
) -> None:
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, "comments", {})
    assert cmd[cmd.index("-s") + 1] == "1920x1080"
    assert _font_size(cmd) == pytest.approx(97.2)


def test_comment_font_size_ignores_legacy_font_size(
    downloader, tmp_path, monkeypatch
) -> None:
    opts = {"resolution_w": 1920, "resolution_h": 1080, "font_size": 32}
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, "comments", opts)
    assert _font_size(cmd) == pytest.approx(97.2)


def test_comment_font_size_arg_has_no_float_noise(
    downloader, tmp_path, monkeypatch
) -> None:
    """`-fs` の文字列に浮動小数の誤差（47.51999999999999 等）を出さない。"""
    opts = {"resolution_w": 640, "resolution_h": 480, "font_scale_percent": 110}
    cmd = _ass_cmd(downloader, tmp_path, monkeypatch, "comments", opts)
    assert cmd[cmd.index("-fs") + 1] == "47.52"


def _download_comment_cmd(
    downloader, tmp_path, monkeypatch, info, nico_opts: dict
) -> list[str]:
    """弾幕付き（ビリビリ）の download_video を流し、danmaku2ass のコマンドを返す。

    ニコニコは自作の変換（#387）で danmaku2ass を呼ばないので、解像度の決め方
    （種別に依らない）は danmaku2ass を使うビリビリで確かめる。
    """
    downloader.status_callback = lambda *a, **k: None
    downloader._resolve_unique_path = lambda *a, **k: (
        str(tmp_path / "v"),
        ".mp4",
        None,
        _FakeReservation(),
    )
    downloader._run_download = lambda *a, **k: info
    (tmp_path / "v.danmaku.xml").write_text("<i></i>")
    fake_bin = tmp_path / "danmaku2ass"
    fake_bin.write_text("")
    downloader._danmaku2ass_path = str(fake_bin)
    captured: dict[str, list[str]] = {}

    def _fake_run(cmd, **k):
        captured["cmd"] = cmd
        return type("R", (), {})()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)
    job = _job(
        subtitle_opts={"subtitleslangs": ["danmaku"]},
        orig_settings={"nico_comments": {"convert_to_ass": True, **nico_opts}},
    )
    downloader.download_video("https://example.com/v", job)
    return captured["cmd"]


_MANUAL_720P = {"auto_resolution": True, "resolution_w": 1280, "resolution_h": 720}


def test_comment_ass_uses_downloaded_resolution_when_auto(
    downloader, tmp_path, monkeypatch
) -> None:
    """映像「自動」でも、実ダウンロードの解像度を `-s` と `-fs` に使う。"""
    cmd = _download_comment_cmd(
        downloader,
        tmp_path,
        monkeypatch,
        {"width": 1080, "height": 1920},
        _MANUAL_720P,
    )
    assert cmd[cmd.index("-s") + 1] == "1080x1920"
    assert _font_size(cmd) == pytest.approx(27.3375)


@pytest.mark.parametrize(
    "info",
    [None, {}, {"width": 1080}, {"height": 1920}, {"width": None, "height": None}],
)
def test_comment_ass_falls_back_when_resolution_unknown(
    downloader, tmp_path, monkeypatch, info
) -> None:
    cmd = _download_comment_cmd(downloader, tmp_path, monkeypatch, info, _MANUAL_720P)
    assert cmd[cmd.index("-s") + 1] == "1280x720"
    assert _font_size(cmd) == pytest.approx(32.4)


def test_comment_ass_keeps_manual_resolution_when_auto_off(
    downloader, tmp_path, monkeypatch
) -> None:
    cmd = _download_comment_cmd(
        downloader,
        tmp_path,
        monkeypatch,
        {"width": 1080, "height": 1920},
        {**_MANUAL_720P, "auto_resolution": False},
    )
    assert cmd[cmd.index("-s") + 1] == "1280x720"
    assert _font_size(cmd) == pytest.approx(32.4)


def test_run_download_returns_extract_info_result(downloader, monkeypatch) -> None:
    info = {"width": 1920, "height": 1080}

    class _FakeYDL:
        def __init__(self, opts):
            self._pps: dict[str, list] = {"post_process": []}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def add_post_processor(self, pp, when=None):
            self._pps["post_process"].append(pp)

        def extract_info(self, url, download=False, extra_info=None):
            assert download is True
            return info

    monkeypatch.setattr("yt_gui.downloader.YoutubeDL", _FakeYDL)
    assert (
        downloader._run_download({}, "https://example.com/v", _job(), extra_info=None)
        is info
    )


def test_cut_section_skips_when_infile_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    logs: list[str] = []
    downloader.log_callback = logs.append
    downloader.status_callback = lambda *a: None
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._cut_section(
        str(tmp_path / "nope"), ".mp4", _job(section_start="0", section_end="1")
    )
    assert called["run"] is False
    assert len(logs) == 1


def test_embed_nico_comments_skips_when_video_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    logs: list[str] = []
    downloader.log_callback = logs.append
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._embed_nico_comments_into_mkv(
        str(tmp_path / "nope"), ".mp4", "comments", {}
    )
    assert called["run"] is False
    assert len(logs) == 1


def test_embed_danmaku_uses_danmaku_ass_input(
    downloader, tmp_path, monkeypatch
) -> None:
    """ビリビリ弾幕の MKV 統合は `{stem}.danmaku.ass` を字幕入力に使う。"""
    (tmp_path / "動画.mp4").write_text("v")
    (tmp_path / "動画.danmaku.ass").write_text("a")
    fake_ffmpeg = tmp_path / "ffmpeg"
    fake_ffmpeg.write_text("")
    downloader._ffmpeg_path = str(fake_ffmpeg)
    downloader.log_callback = lambda m: None

    captured: dict = {}

    def _fake_run(cmd, **k):
        captured["cmd"] = cmd
        return type("R", (), {})()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)

    downloader._embed_nico_comments_into_mkv(
        str(tmp_path / "動画"), ".mp4", "danmaku", {}
    )

    cmd = captured["cmd"]
    assert any(str(a).endswith("動画.danmaku.ass") for a in cmd)
    assert cmd[-1].endswith("動画.with-comments.mkv")


# ── ハードサブ焼きこみ (#120 Phase 2) ──────────────────────────────────────


def test_escape_ass_filter_value_wraps_and_escapes() -> None:
    # 通常のベース名は単一引用符で囲むだけ
    assert Downloader._escape_ass_filter_value("v.comments.ass") == "'v.comments.ass'"
    # 単一引用符は \' にエスケープ
    assert Downloader._escape_ass_filter_value("a'b.ass") == "'a\\'b.ass'"
    # バックスラッシュは \\ にエスケープ
    assert Downloader._escape_ass_filter_value("a\\b.ass") == "'a\\\\b.ass'"


def test_build_hardsub_cmd_uses_ass_filter_and_h264_aac() -> None:
    cmd = Downloader._build_hardsub_cmd(
        "/bin/ffmpeg",
        "/out/動画.mp4",
        "'動画.comments.ass'",
        "/out/動画.hardsub.mp4",
    )
    assert cmd == [
        "/bin/ffmpeg",
        "-y",
        "-i",
        "/out/動画.mp4",
        "-vf",
        "ass='動画.comments.ass'",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        "/out/動画.hardsub.mp4",
    ]


def test_burn_nico_comments_skips_when_video_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    logs: list[str] = []
    downloader.log_callback = logs.append
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._burn_nico_comments_into_video(
        str(tmp_path / "nope"), ".mp4", "comments", {}
    )
    assert called["run"] is False
    assert len(logs) == 1


def test_burn_nico_comments_skips_when_ass_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    (tmp_path / "v.mp4").write_text("x")  # 動画はあるが ASS が無い
    logs: list[str] = []
    downloader.log_callback = logs.append
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._burn_nico_comments_into_video(
        str(tmp_path / "v"), ".mp4", "comments", {}
    )
    assert called["run"] is False
    assert len(logs) == 1


def test_burn_nico_comments_invokes_ffmpeg_with_cwd_and_basename(
    downloader, tmp_path, monkeypatch
) -> None:
    (tmp_path / "動画.mp4").write_text("v")
    (tmp_path / "動画.comments.ass").write_text("a")
    fake_ffmpeg = tmp_path / "ffmpeg"
    fake_ffmpeg.write_text("")
    downloader._ffmpeg_path = str(fake_ffmpeg)
    downloader.log_callback = lambda m: None

    captured: dict = {}

    def _fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["cwd"] = kwargs.get("cwd")

        class _R:
            pass

        return _R()

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)

    downloader._burn_nico_comments_into_video(
        str(tmp_path / "動画"), ".mp4", "comments", {}
    )

    # filtergraph のパス問題回避: cwd を動画ディレクトリにしてベース名のみ渡す
    assert captured["cwd"] == str(tmp_path)
    vf_idx = captured["cmd"].index("-vf")
    assert captured["cmd"][vf_idx + 1] == "ass='動画.comments.ass'"
    assert captured["cmd"][-1].endswith("動画.hardsub.mp4")


def test_burn_nico_comments_skips_when_no_ffmpeg(
    downloader, tmp_path, monkeypatch
) -> None:
    """ffmpeg バイナリ不在では subprocess を呼ばず非致命ログのみ。"""
    (tmp_path / "v.mp4").write_text("x")
    (tmp_path / "v.comments.ass").write_text("a")
    downloader._ffmpeg_path = str(tmp_path / "no-ffmpeg")  # 存在しない
    logs: list[str] = []
    downloader.log_callback = logs.append
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._burn_nico_comments_into_video(
        str(tmp_path / "v"), ".mp4", "comments", {}
    )
    assert called["run"] is False
    assert len(logs) == 1


def test_burn_nico_comments_ffmpeg_failure_is_non_fatal(
    downloader, tmp_path, monkeypatch
) -> None:
    """ffmpeg が非 0 終了しても例外を投げず、警告ログのみ（非致命）。"""
    (tmp_path / "v.mp4").write_text("x")
    (tmp_path / "v.comments.ass").write_text("a")
    fake_ffmpeg = tmp_path / "ffmpeg"
    fake_ffmpeg.write_text("")
    downloader._ffmpeg_path = str(fake_ffmpeg)
    logs: list[str] = []
    downloader.log_callback = logs.append

    def _raise(*a, **k):
        raise subprocess.CalledProcessError(1, "ffmpeg", stderr="boom")

    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _raise)

    # 例外が伝播しないこと
    downloader._burn_nico_comments_into_video(
        str(tmp_path / "v"), ".mp4", "comments", {}
    )
    assert any("boom" in m for m in logs)


# ── 追加: 純ロジックの未カバー分 ────────────────────────────────────────────


def test_strip_sidecar_only_subs_pp_removes_sidecar_langs() -> None:
    from yt_gui.downloader import _StripSidecarOnlySubsBeforeEmbedPP

    pp = _StripSidecarOnlySubsBeforeEmbedPP()
    info: dict = {
        "requested_subtitles": {
            "en": {},
            "live_chat": {},
            "comments": {},
            "danmaku": {},  # ビリビリ弾幕も埋め込み対象から除外
        }
    }
    _ret, out = pp.run(info)
    assert set(out["requested_subtitles"]) == {"en"}


def test_strip_sidecar_only_subs_pp_noop_without_sidecar_langs() -> None:
    from yt_gui.downloader import _StripSidecarOnlySubsBeforeEmbedPP

    pp = _StripSidecarOnlySubsBeforeEmbedPP()
    info: dict = {"requested_subtitles": {"en": {}, "ja": {}}}
    _ret, out = pp.run(info)
    assert set(out["requested_subtitles"]) == {"en", "ja"}


def test_resolve_unique_path_audio_extraction_uses_codec_ext(
    downloader, tmp_path, monkeypatch
) -> None:
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    _stem, ext, _, _ = downloader._resolve_unique_path(
        {},
        "https://example.com/v",
        _job(format_id="fmt_mp3", audio_only=True, audio_codec="mp3"),
        extra_info=None,
    )
    assert ext == ".mp3"


def test_resolve_unique_path_appends_suffix_on_collision(
    downloader, tmp_path, monkeypatch
) -> None:
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    (tmp_path / "動画.mp4").write_text("x")  # 既存ファイルで衝突を起こす
    opts: dict = {}
    stem, ext, _, _ = downloader._resolve_unique_path(
        opts, "https://example.com/v", _job(remux_only=True), extra_info=None
    )
    assert ext == ".mp4"
    assert stem.endswith("動画 (1)")
    assert opts["outtmpl"].endswith("動画 (1).%(ext)s")


# ── 並列ダウンロード時のパス予約（#249） ─────────────────────────────────────
# 対応仕様: docs/spec/features/download-behavior.md「並列ダウンロード時の
# 衝突回避（パス予約）」。検証はタイミング依存にせず、予約状態の直接注入と
# threading.Barrier で競合区間を決定的に再現する。


def test_resolve_unique_path_reserves_base_path_and_releases(
    downloader, tmp_path, monkeypatch
) -> None:
    # 衝突が無くても基底パスを予約登録し、release() で解除される。
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    _stem, _, _, reservation = downloader._resolve_unique_path(
        {}, "https://example.com/v", _job(remux_only=True), extra_info=None
    )
    assert str(tmp_path / "動画.mp4") in Downloader._reserved_paths
    reservation.release()
    assert Downloader._reserved_paths == set()


def test_resolve_unique_path_second_worker_sees_reservation(
    tmp_path, monkeypatch
) -> None:
    # TOCTOU 回帰: ファイルがまだ 1 つも無くても、先行ワーカーの予約により
    # 後続ワーカーは (1) へ分離される。同一 URL の重複登録も別 URL の同名
    # タイトルも、resolve から見える条件は「同じパスに解決される」で同一。
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    dl_a = Downloader(output_dir=str(tmp_path))
    dl_b = Downloader(output_dir=str(tmp_path))  # 並列ワーカーは別インスタンス

    stem_a, _, _, _ = dl_a._resolve_unique_path(
        {}, "https://example.com/v", _job(remux_only=True), extra_info=None
    )
    opts_b: dict = {}
    stem_b, _, _, _ = dl_b._resolve_unique_path(
        opts_b, "https://example.com/v2", _job(remux_only=True), extra_info=None
    )
    assert stem_a.endswith("動画")
    assert stem_b.endswith("動画 (1)")
    assert opts_b["outtmpl"].endswith("動画 (1).%(ext)s")


def test_resolve_unique_path_reservation_covers_playlist_subfolder(
    tmp_path, monkeypatch
) -> None:
    # プレイリスト内の同名タイトルエントリ（サブフォルダ内衝突）も分離される。
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    _FakeYDL._stem = tmp_path / "PL" / "動画.mp4"
    dl_a = Downloader(output_dir=str(tmp_path))
    dl_b = Downloader(output_dir=str(tmp_path))

    stem_a, _, _, _ = dl_a._resolve_unique_path(
        {}, "https://example.com/v1", _job(remux_only=True), extra_info=None
    )
    stem_b, _, _, _ = dl_b._resolve_unique_path(
        {}, "https://example.com/v2", _job(remux_only=True), extra_info=None
    )
    assert stem_a == str(tmp_path / "PL" / "動画")
    assert stem_b == str(tmp_path / "PL" / "動画 (1)")


def test_resolve_unique_path_reserves_intermediate_path(tmp_path, monkeypatch) -> None:
    # 最終拡張子が違っても（MP3 vs FLAC）中間ファイル（.webm）が衝突するため
    # 後続は (1) へ分離される。
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    _FakeYDL._stem = tmp_path / "動画.webm"
    dl_a = Downloader(output_dir=str(tmp_path))
    dl_b = Downloader(output_dir=str(tmp_path))

    stem_a, _, _, _ = dl_a._resolve_unique_path(
        {},
        "https://example.com/v",
        _job(format_id="fmt_mp3", audio_only=True, audio_codec="mp3"),
        extra_info=None,
    )
    stem_b, _, _, _ = dl_b._resolve_unique_path(
        {},
        "https://example.com/v",
        _job(format_id="fmt_flac", audio_only=True, audio_codec="flac"),
        extra_info=None,
    )
    assert stem_a.endswith("動画")
    assert stem_b.endswith("動画 (1)")


def test_resolve_unique_path_single_n_satisfies_final_and_intermediate(
    tmp_path, monkeypatch
) -> None:
    # n は最終・中間の両パスで空きを満たす単一値を選ぶ。
    # 既存: 動画.mp3（最終が衝突）・動画 (1).webm（中間が衝突）→ (2) を採用。
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    _FakeYDL._stem = tmp_path / "動画.webm"
    (tmp_path / "動画.mp3").write_text("x")
    (tmp_path / "動画 (1).webm").write_text("x")
    dl = Downloader(output_dir=str(tmp_path))

    stem, _, _, _ = dl._resolve_unique_path(
        {},
        "https://example.com/v",
        _job(format_id="fmt_mp3", audio_only=True, audio_codec="mp3"),
        extra_info=None,
    )
    assert stem.endswith("動画 (2)")


def test_resolve_unique_path_concurrent_resolution_is_atomic(
    tmp_path, monkeypatch
) -> None:
    # 2 スレッドが extract_info（ロック外）を終えてから同時にパス確定へ進む
    # よう Barrier で揃える。ロックにより一方が基底、他方が (1) を得る。
    import threading

    import yt_gui.downloader as dl_mod

    barrier = threading.Barrier(2)

    class _BarrierYDL(_FakeYDL):
        def extract_info(self, url, download, extra_info=None):
            barrier.wait(timeout=5)
            return type(self)._next_info

    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    monkeypatch.setattr(dl_mod, "YoutubeDL", _BarrierYDL)

    results: list[str] = []
    errors: list[Exception] = []

    def _worker() -> None:
        try:
            dl = Downloader(output_dir=str(tmp_path))
            stem, _, _, _ = dl._resolve_unique_path(
                {}, "https://example.com/v", _job(remux_only=True), extra_info=None
            )
            results.append(stem)
        except Exception as e:  # スレッド内の失敗をテスト失敗として観測する
            errors.append(e)

    threads = [threading.Thread(target=_worker) for _ in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=10)

    assert errors == []
    assert sorted(results) == [
        str(tmp_path / "動画"),
        str(tmp_path / "動画 (1)"),
    ]


def test_download_video_releases_reservation_on_success(
    downloader, tmp_path, monkeypatch
) -> None:
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    downloader.status_callback = lambda *a, **k: None
    downloader._run_download = lambda *a, **k: None

    downloader.download_video("https://example.com/v", _job(remux_only=True))
    assert Downloader._reserved_paths == set()


def test_download_video_releases_reservation_on_postprocess_failure(
    downloader, tmp_path, monkeypatch
) -> None:
    # 「失敗」はダウンロード本体だけでなく後処理（区間切り出し等）の失敗も含む。
    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    downloader.status_callback = lambda *a, **k: None
    downloader._run_download = lambda *a, **k: None

    def _boom(*a, **k):
        raise RuntimeError("boom")

    downloader._cut_section = _boom

    with pytest.raises(RuntimeError):
        downloader.download_video(
            "https://example.com/v",
            _job(remux_only=True, section_start="00:00:01", section_end="00:00:02"),
        )
    assert Downloader._reserved_paths == set()


def test_download_video_cancel_cleans_partials_before_release(
    downloader, tmp_path, monkeypatch
) -> None:
    # キャンセル時は「部分ファイル掃除 → 予約解除」の順であること。順序が
    # 逆だと、解除直後に同名基底を予約した別ワーカーの .part を掃除が巻き込む。
    from yt_dlp.utils import DownloadCancelled

    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    downloader.status_callback = lambda *a, **k: None

    held_at_cleanup: dict[str, bool] = {}
    orig_cleanup = downloader._cleanup_partial_files

    def _spy_cleanup(stem: str) -> None:
        held_at_cleanup["held"] = bool(Downloader._reserved_paths)
        orig_cleanup(stem)

    downloader._cleanup_partial_files = _spy_cleanup

    def _raise(*a, **k):
        raise DownloadCancelled()

    downloader._run_download = _raise

    with pytest.raises(DownloadCancelled):
        downloader.download_video("https://example.com/v", _job(remux_only=True))

    assert held_at_cleanup["held"] is True  # 掃除の時点では予約が生きている
    assert Downloader._reserved_paths == set()  # 解除は掃除の後に行われた


def test_resolve_unique_path_base_reusable_after_cancel_release(
    downloader, tmp_path, monkeypatch
) -> None:
    # キャンセルで予約が解除された後の新規予約は、ファイルが残っていなければ
    # サフィックス無しの基底パスを得る（不要な (n) が付かない）。
    from yt_dlp.utils import DownloadCancelled

    _patch_fake_ydl(monkeypatch, tmp_path, info={"id": "v"})
    downloader.status_callback = lambda *a, **k: None

    def _raise(*a, **k):
        raise DownloadCancelled()

    downloader._run_download = _raise
    with pytest.raises(DownloadCancelled):
        downloader.download_video("https://example.com/v", _job(remux_only=True))

    dl_b = Downloader(output_dir=str(tmp_path))
    stem, _, _, _ = dl_b._resolve_unique_path(
        {}, "https://example.com/v", _job(remux_only=True), extra_info=None
    )
    assert stem.endswith("動画")
    assert not stem.endswith("(1)")


def test_cleanup_partial_files_keeps_sibling_suffixed_item_files(
    downloader, tmp_path
) -> None:
    # #249: 基底 stem の掃除が並列中の「(n) 付き兄弟アイテム」の一時ファイルを
    # 巻き込まないこと（stem 直後がドットのファイルだけを対象にする）。
    stem = str(tmp_path / "動画")
    targets = [
        tmp_path / "動画.mp4.part",
        tmp_path / "動画.ytdl",
    ]
    siblings = [
        tmp_path / "動画 (1).mp4.part",
        tmp_path / "動画 (1).ytdl",
        tmp_path / "動画 (1).en.srt",
    ]
    for p in targets + siblings:
        p.write_text("x")

    downloader._cleanup_partial_files(stem)

    for p in targets:
        assert not p.exists(), f"{p.name} は削除されるべき"
    for p in siblings:
        assert p.exists(), f"{p.name} は並列中の別アイテムの一時ファイルなので残すべき"


def test_cut_section_skips_when_ffmpeg_missing(
    downloader, tmp_path, monkeypatch
) -> None:
    (tmp_path / "動画.mp4").write_text("x")  # infile は存在
    downloader._ffmpeg_path = str(tmp_path / "no-ffmpeg")  # ffmpeg は不在
    logs: list[str] = []
    downloader.log_callback = logs.append
    downloader.status_callback = lambda *a: None
    called = {"run": False}
    monkeypatch.setattr(
        "yt_gui.downloader.subprocess.run",
        lambda *a, **k: called.__setitem__("run", True),
    )
    downloader._cut_section(
        str(tmp_path / "動画"), ".mp4", _job(section_start="0", section_end="1")
    )
    assert called["run"] is False
    assert len(logs) == 1


# ── Cookies オプション（#140 で発覚した cookiefile キー回帰） ──────────────────


def test_cookies_opts_uses_cookiefile_key_for_path(downloader):
    """cookies.txt パスは yt-dlp の正しいキー `cookiefile` で渡すこと。"""
    assert downloader._cookies_opts(cookies_path="/tmp/c.txt") == {
        "cookiefile": "/tmp/c.txt"
    }


def test_cookie_file_is_actually_loaded_by_ytdlp(downloader, tmp_path):
    """_base_ydl_opts 経由で渡した cookies.txt を yt-dlp が実際に読み込むこと。

    オプションキーが誤っている（例: `cookies`）と yt-dlp は黙って無視し
    cookiejar が空になる。これを回帰として固定する。
    """
    from yt_dlp import YoutubeDL

    cf = tmp_path / "c.txt"
    cf.write_text(
        "# Netscape HTTP Cookie File\n"
        ".nicovideo.jp\tTRUE\t/\tTRUE\t4102444800\tuser_session\tval123\n",
        encoding="utf-8",
    )
    opts = downloader._base_ydl_opts(cookies_path=str(cf))
    ydl = YoutubeDL({**opts, "quiet": True})
    names = [c.name for c in ydl.cookiejar]
    assert "user_session" in names


# --- 外部プログラムの起動（#395） ---

_CREATE_NO_WINDOW = 0x08000000
_SPAWN_FUNCS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output"},
    "os": {"system", "popen"},
}


@pytest.mark.parametrize(
    ("platform", "expected"),
    [("win32", {"creationflags": _CREATE_NO_WINDOW}), ("darwin", {}), ("linux", {})],
)
def test_run_external_hides_console_only_on_windows(monkeypatch, platform, expected):
    """win32 でだけ CREATE_NO_WINDOW を単独で足し、他の引数はそのまま渡す。"""
    from yt_gui import downloader

    seen: list[tuple[list[str], dict]] = []

    def _fake_run(cmd, **kwargs):
        seen.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("yt_gui.downloader.sys.platform", platform)
    monkeypatch.setattr("yt_gui.downloader.subprocess.run", _fake_run)
    downloader._run_external(["ffmpeg", "-y"], check=True, cwd="x")
    assert seen == [(["ffmpeg", "-y"], {"check": True, "cwd": "x", **expected})]


def _spawn_calls(tree):
    """(呼び出し名, 囲む関数名) を返す。`from subprocess import run` 等も拾う。"""
    import ast

    found: list[tuple[str, str | None]] = []
    stack: list[str] = []

    class V(ast.NodeVisitor):
        def _func(self, node):
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        visit_FunctionDef = _func
        visit_AsyncFunctionDef = _func

        def visit_ImportFrom(self, node):
            names = _SPAWN_FUNCS.get(node.module or "", set())
            for a in node.names:
                if a.name in names or a.name == "*":
                    found.append((f"from {node.module} import {a.name}", None))
            self.generic_visit(node)

        def visit_Attribute(self, node):
            if isinstance(node.value, ast.Name) and node.attr in _SPAWN_FUNCS.get(
                node.value.id, set()
            ):
                found.append(
                    (f"{node.value.id}.{node.attr}", stack[-1] if stack else None)
                )
            self.generic_visit(node)

    V().visit(tree)
    return found


def test_external_programs_are_started_only_via_run_external():
    """yt_gui/ で外部プログラムを起動するのは `_run_external` の中だけ。"""
    import ast

    root = Path(__file__).resolve().parent.parent / "yt_gui"
    files = sorted(root.rglob("*.py"))
    assert len(files) > 5
    hits = []
    for f in files:
        for name, func in _spawn_calls(ast.parse(f.read_text(encoding="utf-8"))):
            hits.append((f.relative_to(root).as_posix(), name, func))
    assert hits == [("downloader.py", "subprocess.run", "_run_external")]


@pytest.mark.skipif(
    __import__("sys").platform != "win32", reason="Windows のコンソール割り当て"
)
def test_run_external_child_has_no_console_window_from_gui_parent(tmp_path):
    """コンソールを持たない親（pythonw）から起動した子がコンソールのウィンドウを持たない。

    配布用のビルド（console=False）と同じ条件を pythonw で作る。対照（フラグ無しの
    subprocess.run）が 0 なら、この環境ではウィンドウが割り当てられないので skip する。
    """
    import sys

    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    if not pythonw.exists():
        pytest.skip(f"pythonw.exe が無い: {pythonw}")
    out = tmp_path / "out.json"
    parent = tmp_path / "parent.py"
    parent.write_text(
        "import json, subprocess, sys\n"
        f"sys.path.insert(0, {str(Path(__file__).resolve().parent.parent)!r})\n"
        "from yt_gui.downloader import _run_external\n"
        "code = 'import ctypes; print(ctypes.windll.kernel32.GetConsoleWindow())'\n"
        f"cmd = [{str(exe)!r}, '-c', code]\n"
        "kw = dict(capture_output=True, text=True, check=True)\n"
        "res = {'control': subprocess.run(cmd, **kw).stdout.strip(),\n"
        "       'run_external': _run_external(cmd, **kw).stdout.strip()}\n"
        f"open({str(out)!r}, 'w').write(json.dumps(res))\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [str(pythonw), str(parent)], capture_output=True, text=True, timeout=120
    )
    assert proc.returncode == 0, proc.stderr
    res = json.loads(out.read_text())
    if res["control"] == "0":
        pytest.skip(f"対照でもウィンドウが割り当てられない: {res}")
    assert res["run_external"] == "0", res
