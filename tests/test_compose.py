"""Tests for scripts/compose.py"""

import json
from pathlib import Path

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from compose import (
    _escape_ffmpeg_text,
    find_source_video,
    get_video_info,
    create_title_card,
    add_fade,
    concat_videos,
    add_background_music,
)


class TestEscapeFfmpegText:
    def test_escapes_single_quote(self):
        assert "\\'s" in _escape_ffmpeg_text("David's")

    def test_escapes_colon(self):
        assert "\\:" in _escape_ffmpeg_text("Title: Subtitle")

    def test_escapes_backslash(self):
        assert "\\\\" in _escape_ffmpeg_text("path\\file")

    def test_escapes_brackets(self):
        result = _escape_ffmpeg_text("[info]")
        assert "\\[" in result
        assert "\\]" in result

    def test_escapes_semicolon(self):
        assert "\\;" in _escape_ffmpeg_text("a;b")

    def test_escapes_comma(self):
        assert "\\," in _escape_ffmpeg_text("one, two")

    def test_plain_text_unchanged(self):
        assert _escape_ffmpeg_text("Hello World") == "Hello World"

    def test_multiple_special_chars(self):
        result = _escape_ffmpeg_text("It's a [test]: yes, no; maybe")
        assert "\\'" in result
        assert "\\[" in result
        assert "\\:" in result
        assert "\\," in result
        assert "\\;" in result


class TestFindSourceVideo:
    def test_finds_mp4(self, tmp_path):
        (tmp_path / "video.mp4").write_bytes(b"fake")
        result = find_source_video(tmp_path)
        assert result is not None
        assert result.name == "video.mp4"

    def test_finds_mov(self, tmp_path):
        (tmp_path / "clip.mov").write_bytes(b"fake")
        result = find_source_video(tmp_path)
        assert result is not None
        assert result.name == "clip.mov"

    def test_finds_webm(self, tmp_path):
        (tmp_path / "clip.webm").write_bytes(b"fake")
        result = find_source_video(tmp_path)
        assert result is not None

    def test_prefers_mp4_over_mov(self, tmp_path):
        (tmp_path / "a.mp4").write_bytes(b"fake")
        (tmp_path / "b.mov").write_bytes(b"fake")
        result = find_source_video(tmp_path)
        assert result.suffix == ".mp4"

    def test_empty_dir_returns_none(self, tmp_path):
        assert find_source_video(tmp_path) is None

    def test_ignores_non_video_files(self, tmp_path):
        (tmp_path / "notes.txt").write_bytes(b"text")
        (tmp_path / "photo.png").write_bytes(b"image")
        assert find_source_video(tmp_path) is None


class TestGetVideoInfo:
    def test_returns_duration(self, synthetic_video):
        info = get_video_info(synthetic_video)
        assert "duration" in info
        assert info["duration"] > 0

    def test_returns_dimensions(self, synthetic_video):
        info = get_video_info(synthetic_video)
        assert info.get("width", 0) > 0
        assert info.get("height", 0) > 0

    def test_returns_video_codec(self, synthetic_video):
        info = get_video_info(synthetic_video)
        assert "video_codec" in info


class TestCreateTitleCard:
    def test_creates_output_file(self, tmp_path):
        out = tmp_path / "title.mp4"
        result = create_title_card(out, "In loving memory")
        assert result.exists()
        assert result.stat().st_size > 0

    def test_correct_duration(self, tmp_path):
        out = tmp_path / "title.mp4"
        create_title_card(out, "Hello", duration=3.0)
        info = get_video_info(out)
        assert abs(info["duration"] - 3.0) < 0.5

    def test_creates_parent_dirs(self, tmp_path):
        out = tmp_path / "nested" / "deep" / "title.mp4"
        create_title_card(out, "Test")
        assert out.exists()

    def test_custom_dimensions(self, tmp_path):
        out = tmp_path / "title.mp4"
        create_title_card(out, "Test", width=1080, height=1920)
        info = get_video_info(out)
        assert info.get("width") == 1080
        assert info.get("height") == 1920


class TestAddFade:
    def test_output_exists(self, synthetic_video, tmp_path):
        out = tmp_path / "faded.mp4"
        result = add_fade(synthetic_video, out)
        assert result.exists()
        assert result.stat().st_size > 0

    def test_preserves_duration(self, synthetic_video, tmp_path):
        out = tmp_path / "faded.mp4"
        add_fade(synthetic_video, out, fade_duration=0.5)
        orig = get_video_info(synthetic_video)
        faded = get_video_info(out)
        assert abs(orig["duration"] - faded["duration"]) < 0.5


class TestConcatVideos:
    def test_combines_two_clips(self, tmp_path):
        from tests.conftest import _make_synthetic_video
        v1 = tmp_path / "v1.mp4"
        v2 = tmp_path / "v2.mp4"
        _make_synthetic_video(v1, duration=2)
        _make_synthetic_video(v2, duration=2)

        out = tmp_path / "concat.mp4"
        result = concat_videos([v1, v2], out)
        assert result.exists()

        info = get_video_info(out)
        assert info["duration"] >= 3.5

    def test_single_clip(self, synthetic_video, tmp_path):
        out = tmp_path / "single.mp4"
        concat_videos([synthetic_video], out)
        assert out.exists()


class TestAddBackgroundMusic:
    def test_output_has_audio(self, synthetic_video, tmp_path):
        from tests.conftest import _make_synthetic_wav
        music = tmp_path / "music.wav"
        _make_synthetic_wav(music, duration=3, frequency=440)

        out = tmp_path / "with_music.mp4"
        result = add_background_music(synthetic_video, music, out)
        assert result.exists()

        info = get_video_info(out)
        assert "audio_codec" in info

    def test_preserves_video_duration(self, synthetic_video, tmp_path):
        from tests.conftest import _make_synthetic_wav
        music = tmp_path / "music.wav"
        _make_synthetic_wav(music, duration=10, frequency=440)

        out = tmp_path / "with_music.mp4"
        add_background_music(synthetic_video, music, out)

        orig = get_video_info(synthetic_video)
        result = get_video_info(out)
        assert abs(orig["duration"] - result["duration"]) < 1.0
