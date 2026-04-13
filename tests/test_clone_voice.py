"""Tests for scripts/clone_voice.py"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from clone_voice import (
    load_cleaned_audio,
    create_voice_clone,
    generate_take,
    MAX_FILE_SIZE,
    DEFAULT_MODEL,
    OUTPUT_FORMAT,
    REPO_ROOT,
)


class TestLoadCleanedAudio:
    def test_returns_file_paths(self, sample_manifest):
        output_dir = sample_manifest.parent
        files = load_cleaned_audio(output_dir)
        assert len(files) == 2
        assert all(isinstance(f, Path) for f in files)
        assert all(f.exists() for f in files)

    def test_skips_entries_with_errors(self, tmp_persona):
        output_dir = tmp_persona["output_dir"]
        from tests.conftest import _make_synthetic_wav
        _make_synthetic_wav(output_dir / "good.wav", duration=10)

        manifest = {
            "persona": "testperson",
            "total_files": 1,
            "files": [
                {
                    "source": "test.mov",
                    "output": str(output_dir / "good.wav"),
                    "filename": "good.wav",
                    "duration_seconds": 10.0,
                },
                {
                    "source": "bad.mov",
                    "error": "Processing failed",
                },
            ],
        }
        with open(output_dir / "manifest.json", "w") as f:
            json.dump(manifest, f)

        files = load_cleaned_audio(output_dir)
        assert len(files) == 1
        assert files[0].name == "good.wav"

    def test_raises_on_missing_manifest(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_cleaned_audio(tmp_path / "nonexistent")

    def test_handles_missing_audio_files(self, tmp_persona):
        output_dir = tmp_persona["output_dir"]
        manifest = {
            "persona": "testperson",
            "total_files": 1,
            "files": [
                {
                    "source": "test.mov",
                    "output": str(output_dir / "ghost.wav"),
                    "filename": "ghost.wav",
                    "duration_seconds": 30.0,
                },
            ],
        }
        with open(output_dir / "manifest.json", "w") as f:
            json.dump(manifest, f)

        files = load_cleaned_audio(output_dir)
        assert len(files) == 0

    def test_returns_absolute_paths(self, sample_manifest):
        output_dir = sample_manifest.parent
        files = load_cleaned_audio(output_dir)
        assert all(f.is_absolute() for f in files)


class TestCreateVoiceClone:
    def test_calls_client_with_correct_args(self):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.voice_id = "voice_abc123"
        mock_client.voices.ivc.create.return_value = mock_response

        audio_files = [Path("/tmp/fake1.wav"), Path("/tmp/fake2.wav")]

        with patch("builtins.open", MagicMock()):
            result = create_voice_clone(
                mock_client, "david_memorial", audio_files,
                description="Test clone",
            )

        assert result["voice_id"] == "voice_abc123"
        mock_client.voices.ivc.create.assert_called_once()
        call_kwargs = mock_client.voices.ivc.create.call_args
        assert call_kwargs.kwargs["name"] == "david_memorial"
        assert call_kwargs.kwargs["description"] == "Test clone"
        assert call_kwargs.kwargs["remove_background_noise"] is False

    def test_opens_and_closes_file_handles(self, tmp_path):
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.voice_id = "voice_xyz"
        mock_client.voices.ivc.create.return_value = mock_response

        f1 = tmp_path / "a.wav"
        f2 = tmp_path / "b.wav"
        f1.write_bytes(b"fake audio 1")
        f2.write_bytes(b"fake audio 2")

        result = create_voice_clone(mock_client, "test", [f1, f2])
        assert result["voice_id"] == "voice_xyz"

    def test_closes_handles_on_exception(self, tmp_path):
        mock_client = MagicMock()
        mock_client.voices.ivc.create.side_effect = RuntimeError("API down")

        f1 = tmp_path / "a.wav"
        f1.write_bytes(b"fake audio")

        with pytest.raises(RuntimeError, match="API down"):
            create_voice_clone(mock_client, "test", [f1])


class TestGenerateTake:
    def test_reassembles_chunked_response(self):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = [
            b"chunk1", b"chunk2", b"chunk3",
        ]

        result = generate_take(
            mock_client, "voice_123", "Hello world",
            stability=0.5, similarity_boost=0.75,
        )

        assert result == b"chunk1chunk2chunk3"

    def test_passes_correct_voice_settings(self):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = [b"audio"]

        generate_take(
            mock_client, "voice_456", "Test phrase",
            stability=0.3, similarity_boost=1.0,
            model_id="custom_model",
        )

        call_kwargs = mock_client.text_to_speech.convert.call_args.kwargs
        assert call_kwargs["voice_id"] == "voice_456"
        assert call_kwargs["text"] == "Test phrase"
        assert call_kwargs["model_id"] == "custom_model"
        assert call_kwargs["output_format"] == OUTPUT_FORMAT

        settings = call_kwargs["voice_settings"]
        assert settings.stability == 0.3
        assert settings.similarity_boost == 1.0
        assert settings.style == 0.0
        assert settings.use_speaker_boost is True

    def test_uses_default_model(self):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = [b"audio"]

        generate_take(
            mock_client, "v", "text",
            stability=0.5, similarity_boost=0.5,
        )

        call_kwargs = mock_client.text_to_speech.convert.call_args.kwargs
        assert call_kwargs["model_id"] == DEFAULT_MODEL

    def test_empty_response_returns_empty_bytes(self):
        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = []

        result = generate_take(
            mock_client, "v", "text",
            stability=0.5, similarity_boost=0.5,
        )
        assert result == b""
