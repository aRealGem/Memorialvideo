"""Tests for scripts/validate_prereqs.py"""

import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from validate_prereqs import (
    check_cleaned_audio,
    check_photo,
    check_script_text,
    check_api_keys,
    get_image_dimensions,
    CheckResult,
    ELEVENLABS_MAX_FILE_SIZE,
    MIN_PHOTO_DIMENSION,
)


class TestCheckCleanedAudio:
    def test_pass_with_valid_manifest(self, sample_manifest):
        output_dir = sample_manifest.parent
        results = check_cleaned_audio(output_dir)
        failures = [r for r in results if not r.passed]
        assert not failures, f"Unexpected failures: {[(r.name, r.message) for r in failures]}"

    def test_fail_no_manifest(self, tmp_path):
        results = check_cleaned_audio(tmp_path / "nonexistent")
        assert any(not r.passed for r in results)
        assert any("manifest" in r.message.lower() or "not found" in r.message.lower()
                    for r in results if not r.passed)

    def test_fail_empty_manifest(self, tmp_persona):
        output_dir = tmp_persona["output_dir"]
        manifest = {"persona": "test", "total_files": 0, "files": []}
        with open(output_dir / "manifest.json", "w") as f:
            json.dump(manifest, f)
        results = check_cleaned_audio(output_dir)
        assert any(not r.passed for r in results)

    def test_warn_short_duration(self, tmp_persona):
        """Total under 60s should warn (not fail, since 30s is absolute minimum)."""
        output_dir = tmp_persona["output_dir"]
        from tests.conftest import _make_synthetic_wav
        _make_synthetic_wav(output_dir / "short.wav", duration=35)

        manifest = {
            "persona": "test", "total_files": 1,
            "total_duration_seconds": 35.0,
            "files": [{
                "source": "test.mov",
                "output": str(output_dir / "short.wav"),
                "filename": "short.wav",
                "duration_seconds": 35.0,
                "sample_rate": 44100,
                "channels": 1,
                "file_size_bytes": (output_dir / "short.wav").stat().st_size,
                "processing_steps": ["extract", "arnndn"],
            }],
        }
        with open(output_dir / "manifest.json", "w") as f:
            json.dump(manifest, f)

        results = check_cleaned_audio(output_dir)
        duration_checks = [r for r in results if "duration" in r.name.lower()]
        assert any(r.warning for r in duration_checks)

    def test_fail_missing_audio_file(self, tmp_persona):
        output_dir = tmp_persona["output_dir"]
        manifest = {
            "persona": "test", "total_files": 1,
            "total_duration_seconds": 60.0,
            "files": [{
                "source": "test.mov",
                "output": str(output_dir / "ghost.wav"),
                "filename": "ghost.wav",
                "duration_seconds": 60.0,
                "sample_rate": 44100,
                "channels": 1,
                "file_size_bytes": 100,
                "processing_steps": ["extract"],
            }],
        }
        with open(output_dir / "manifest.json", "w") as f:
            json.dump(manifest, f)

        results = check_cleaned_audio(output_dir)
        assert any(not r.passed and "missing" in r.message.lower() for r in results)


class TestCheckPhoto:
    def test_pass_good_photo(self, tmp_persona):
        results = check_photo(tmp_persona["source_dir"], "good_photo.png")
        failures = [r for r in results if not r.passed]
        assert not failures

    def test_fail_small_photo(self, tmp_persona):
        results = check_photo(tmp_persona["source_dir"], "small_photo.png")
        assert any(not r.passed and "minimum" in r.message.lower() for r in results)

    def test_fail_missing_photo(self, tmp_persona):
        results = check_photo(tmp_persona["source_dir"], "nonexistent.png")
        assert any(not r.passed for r in results)

    def test_pass_no_selection_checks_all(self, tmp_persona):
        results = check_photo(tmp_persona["source_dir"], None)
        quality_checks = [r for r in results if "quality" in r.name.lower()]
        assert len(quality_checks) == 2  # good_photo + small_photo

    def test_fail_no_photos_dir(self, tmp_path):
        empty = tmp_path / "no_photos"
        empty.mkdir()
        results = check_photo(empty, None)
        assert any(not r.passed for r in results)


class TestCheckScriptText:
    def test_pass_with_phrase(self):
        results = check_script_text("Happy Birthday, Lynnie")
        assert all(r.passed for r in results)

    def test_fail_no_phrase(self):
        results = check_script_text(None)
        assert any(not r.passed for r in results)

    def test_fail_empty_phrase(self):
        results = check_script_text("")
        assert any(not r.passed for r in results)

    def test_word_count_in_message(self):
        results = check_script_text("Hey Lynnie Happy Birthday")
        defined = [r for r in results if "defined" in r.name.lower()]
        assert defined and "4 words" in defined[0].message


class TestCheckApiKeys:
    @patch.dict("os.environ", {
        "ELEVENLABS_API_KEY": "your_key_here",
        "HEYGEN_API_KEY": "your_key_here",
    })
    def test_fail_placeholder_keys(self):
        results = check_api_keys()
        assert any(not r.passed and "not set" in r.message.lower() for r in results)

    @patch.dict("os.environ", {
        "ELEVENLABS_API_KEY": "",
        "HEYGEN_API_KEY": "",
    })
    def test_fail_empty_keys(self):
        results = check_api_keys()
        assert any(not r.passed for r in results)

    @patch("validate_prereqs._requests.get")
    @patch.dict("os.environ", {
        "ELEVENLABS_API_KEY": "test_el_key_1234",
        "HEYGEN_API_KEY": "test_hg_key_5678",
    })
    def test_pass_valid_keys(self, mock_get):
        el_resp = MagicMock()
        el_resp.status_code = 200
        el_resp.json.return_value = {
            "tier": "creator",
            "character_count": 500,
            "character_limit": 100000,
        }

        hg_resp = MagicMock()
        hg_resp.status_code = 200
        hg_resp.json.return_value = {
            "data": {"remaining_quota": 6000}
        }

        mock_get.side_effect = [el_resp, hg_resp]
        results = check_api_keys()
        assert all(r.passed for r in results)

    @patch("validate_prereqs._requests.get")
    @patch.dict("os.environ", {
        "ELEVENLABS_API_KEY": "bad_key",
        "HEYGEN_API_KEY": "bad_key",
    })
    def test_fail_unauthorized(self, mock_get):
        resp = MagicMock()
        resp.status_code = 401
        mock_get.return_value = resp

        results = check_api_keys()
        reachable_checks = [r for r in results if "reachable" in r.name.lower()]
        assert all(not r.passed for r in reachable_checks)


class TestGetImageDimensions:
    def test_valid_image(self, tmp_persona):
        dims = get_image_dimensions(tmp_persona["photos_dir"] / "good_photo.png")
        assert dims == (1536, 2048)

    def test_small_image(self, tmp_persona):
        dims = get_image_dimensions(tmp_persona["photos_dir"] / "small_photo.png")
        assert dims == (200, 200)


class TestCheckResult:
    def test_pass(self):
        r = CheckResult("test")
        r.pass_("OK")
        assert r.passed
        assert not r.warning

    def test_fail(self):
        r = CheckResult("test")
        r.fail("bad")
        assert not r.passed

    def test_warn(self):
        r = CheckResult("test")
        r.warn("hmm")
        assert r.passed
        assert r.warning
