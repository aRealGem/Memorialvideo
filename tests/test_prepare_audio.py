"""Tests for scripts/prepare_audio.py"""

import json
import subprocess
from pathlib import Path

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from prepare_audio import (
    extract_audio,
    apply_arnndn,
    find_source_videos,
    get_media_duration,
    get_audio_info,
    process_file,
    DEFAULT_MODEL,
)


class TestFindSourceVideos:
    def test_finds_videos_and_voice(self, tmp_persona):
        videos = find_source_videos(tmp_persona["source_dir"])
        names = [v.name for v in videos]
        assert "clip1.mov" in names
        assert "voice_sample.mov" in names

    def test_ignores_hidden_files(self, tmp_persona):
        hidden = tmp_persona["videos_dir"] / ".hidden.mov"
        hidden.touch()
        videos = find_source_videos(tmp_persona["source_dir"])
        assert all(not v.name.startswith(".") for v in videos)

    def test_empty_dir_returns_empty(self, tmp_path):
        empty = tmp_path / "empty"
        empty.mkdir()
        (empty / "videos").mkdir()
        assert find_source_videos(empty) == []

    def test_ignores_non_video_extensions(self, tmp_persona):
        (tmp_persona["videos_dir"] / "notes.txt").touch()
        (tmp_persona["videos_dir"] / "photo.jpg").touch()
        videos = find_source_videos(tmp_persona["source_dir"])
        assert not any(v.suffix in (".txt", ".jpg") for v in videos)


class TestExtractAudio:
    def test_produces_wav(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        out = tmp_persona["output_dir"] / "test_extract.wav"
        result = extract_audio(video, out)
        assert result.exists()
        assert result.suffix == ".wav"

    def test_output_is_mono(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        out = tmp_persona["output_dir"] / "test_mono.wav"
        extract_audio(video, out)
        info = get_audio_info(out)
        assert info["channels"] == 1

    def test_output_sample_rate(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        out = tmp_persona["output_dir"] / "test_sr.wav"
        extract_audio(video, out, sample_rate=22050)
        info = get_audio_info(out)
        assert info["sample_rate"] == 22050

    def test_creates_parent_dirs(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        out = tmp_persona["output_dir"] / "nested" / "deep" / "test.wav"
        result = extract_audio(video, out)
        assert result.exists()

    def test_duration_matches_source(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        out = tmp_persona["output_dir"] / "test_dur.wav"
        extract_audio(video, out)
        dur = get_media_duration(out)
        assert abs(dur - 3.0) < 0.5


class TestApplyArnndn:
    def test_produces_output(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        raw = tmp_persona["output_dir"] / "raw.wav"
        extract_audio(video, raw)
        denoised = tmp_persona["output_dir"] / "denoised.wav"
        result = apply_arnndn(raw, denoised)
        assert result.exists()
        assert result.stat().st_size > 0

    def test_preserves_duration(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        raw = tmp_persona["output_dir"] / "raw.wav"
        extract_audio(video, raw)
        denoised = tmp_persona["output_dir"] / "denoised.wav"
        apply_arnndn(raw, denoised)
        raw_dur = get_media_duration(raw)
        den_dur = get_media_duration(denoised)
        assert abs(raw_dur - den_dur) < 0.1

    def test_missing_model_raises(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        raw = tmp_persona["output_dir"] / "raw.wav"
        extract_audio(video, raw)
        with pytest.raises(FileNotFoundError):
            apply_arnndn(raw, tmp_persona["output_dir"] / "out.wav",
                         model_path=Path("/nonexistent/model.rnnn"))

    def test_output_is_valid_wav(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        raw = tmp_persona["output_dir"] / "raw.wav"
        extract_audio(video, raw)
        denoised = tmp_persona["output_dir"] / "denoised.wav"
        apply_arnndn(raw, denoised)
        info = get_audio_info(denoised)
        assert info["codec"] == "pcm_s16le"


class TestProcessFile:
    def test_full_pipeline(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        entry = process_file(video, tmp_persona["output_dir"])
        assert "error" not in entry
        assert entry["filename"] == "clip1.wav"
        assert entry["duration_seconds"] > 0
        assert entry["channels"] == 1
        assert "extract" in entry["processing_steps"]
        assert "arnndn" in entry["processing_steps"]

    def test_output_file_exists(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        entry = process_file(video, tmp_persona["output_dir"])
        from prepare_audio import REPO_ROOT
        # The output path in the entry is relative to REPO_ROOT which won't match tmp_path,
        # so check the actual output dir instead
        assert (tmp_persona["output_dir"] / "clip1.wav").exists()

    def test_manifest_entry_fields(self, tmp_persona):
        video = tmp_persona["voice_dir"] / "voice_sample.mov"
        entry = process_file(video, tmp_persona["output_dir"])
        required_fields = [
            "source", "output", "filename", "duration_seconds",
            "sample_rate", "channels", "file_size_bytes", "processing_steps",
        ]
        for field in required_fields:
            assert field in entry, f"Missing field: {field}"


class TestGetMediaDuration:
    def test_returns_float(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        dur = get_media_duration(video)
        assert isinstance(dur, float)
        assert dur > 0


class TestGetAudioInfo:
    def test_returns_dict_with_fields(self, tmp_persona):
        video = tmp_persona["videos_dir"] / "clip1.mov"
        out = tmp_persona["output_dir"] / "info_test.wav"
        extract_audio(video, out)
        info = get_audio_info(out)
        assert "sample_rate" in info
        assert "channels" in info
        assert "codec" in info

    def test_non_audio_returns_empty(self, tmp_persona):
        photo = tmp_persona["photos_dir"] / "good_photo.png"
        info = get_audio_info(photo)
        assert info == {}
