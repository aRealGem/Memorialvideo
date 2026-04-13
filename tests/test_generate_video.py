"""Tests for scripts/generate_video.py"""

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from generate_video import (
    heygen_headers,
    resolve_content_type,
    upload_asset,
    create_avatar_group,
    train_avatar_group,
    list_group_avatars,
    wait_for_training,
    generate_video,
    poll_video_status,
    download_video,
    HEYGEN_API_BASE,
    HEYGEN_UPLOAD_BASE,
)


class TestResolveContentType:
    def test_png(self):
        assert resolve_content_type(Path("photo.png")) == "image/png"

    def test_jpg(self):
        assert resolve_content_type(Path("photo.jpg")) == "image/jpeg"

    def test_jpeg(self):
        assert resolve_content_type(Path("photo.jpeg")) == "image/jpeg"

    def test_mp3(self):
        assert resolve_content_type(Path("audio.mp3")) == "audio/mpeg"

    def test_wav(self):
        assert resolve_content_type(Path("audio.wav")) == "audio/wav"

    def test_mp4(self):
        assert resolve_content_type(Path("video.mp4")) == "video/mp4"

    def test_unknown_extension(self):
        assert resolve_content_type(Path("file.xyz")) == "application/octet-stream"

    def test_case_insensitive(self):
        assert resolve_content_type(Path("photo.PNG")) == "image/png"
        assert resolve_content_type(Path("audio.MP3")) == "audio/mpeg"


class TestHeygenHeaders:
    def test_includes_api_key(self):
        h = heygen_headers("test_key_123")
        assert h["x-api-key"] == "test_key_123"
        assert h["Accept"] == "application/json"

    def test_no_content_type(self):
        h = heygen_headers("key")
        assert "Content-Type" not in h


class TestUploadAsset:
    @patch("generate_video.requests.post")
    def test_success(self, mock_post, tmp_path):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"image_key": "img_abc", "url": "https://example.com/img"}}
        mock_resp.raise_for_status = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        f = tmp_path / "test.png"
        f.write_bytes(b"fake image data")

        result = upload_asset("key123", f, "image/png")
        assert result["image_key"] == "img_abc"
        mock_post.assert_called_once()

    @patch("generate_video.requests.post")
    def test_error_in_response(self, mock_post, tmp_path):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"error": "Upload rejected"}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        f = tmp_path / "test.png"
        f.write_bytes(b"data")

        with pytest.raises(RuntimeError, match="Upload failed"):
            upload_asset("key", f, "image/png")


class TestCreateAvatarGroup:
    @patch("generate_video.requests.post")
    def test_returns_group_id(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"id": "group_xyz"}}
        mock_resp.raise_for_status = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        gid = create_avatar_group("key", "david_memorial", "img_abc")
        assert gid == "group_xyz"

    @patch("generate_video.requests.post")
    def test_error_raises(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"error": "Bad request"}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        with pytest.raises(RuntimeError, match="Create avatar group failed"):
            create_avatar_group("key", "test", "img")


class TestTrainAvatarGroup:
    @patch("generate_video.requests.post")
    def test_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"status": "training"}}
        mock_resp.raise_for_status = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        result = train_avatar_group("key", "group_xyz")
        assert result == {"status": "training"}


class TestListGroupAvatars:
    @patch("generate_video.requests.get")
    def test_returns_avatar_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": {"avatar_list": [
                {"talking_photo_id": "tp_123", "status": "trained"},
            ]}
        }
        mock_resp.raise_for_status = MagicMock()
        mock_resp.ok = True
        mock_get.return_value = mock_resp

        avatars = list_group_avatars("key", "group_xyz")
        assert len(avatars) == 1
        assert avatars[0]["talking_photo_id"] == "tp_123"


class TestWaitForTraining:
    @patch("generate_video.time.sleep")
    @patch("generate_video.list_group_avatars")
    def test_returns_on_trained(self, mock_list, mock_sleep):
        mock_list.side_effect = [
            [{"status": "pending"}],
            [{"status": "trained", "talking_photo_id": "tp_ready"}],
        ]

        tid = wait_for_training("key", "group_xyz", max_attempts=5)
        assert tid == "tp_ready"
        assert mock_list.call_count == 2

    @patch("generate_video.time.sleep")
    @patch("generate_video.list_group_avatars")
    def test_timeout_raises(self, mock_list, mock_sleep):
        mock_list.return_value = [{"status": "pending"}]

        with pytest.raises(TimeoutError):
            wait_for_training("key", "group_xyz", max_attempts=2)

    @patch("generate_video.time.sleep")
    @patch("generate_video.list_group_avatars")
    def test_recognizes_multiple_ready_statuses(self, mock_list, mock_sleep):
        for status in ("ready", "active", "completed"):
            mock_list.return_value = [{"status": status, "avatar_id": "av_1"}]
            tid = wait_for_training("key", "g", max_attempts=1)
            assert tid == "av_1"


class TestGenerateVideo:
    @patch("generate_video.requests.post")
    def test_returns_video_id(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"video_id": "vid_abc"}}
        mock_resp.raise_for_status = MagicMock()
        mock_resp.ok = True
        mock_post.return_value = mock_resp

        vid = generate_video("key", "tp_123", "https://audio.url")
        assert vid == "vid_abc"

    @patch("generate_video.requests.post")
    def test_error_raises(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"error": "Generation failed"}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        with pytest.raises(RuntimeError, match="Video generation failed"):
            generate_video("key", "tp_123", "https://audio.url")


class TestPollVideoStatus:
    @patch("generate_video.time.sleep")
    @patch("generate_video.requests.get")
    def test_returns_on_completed(self, mock_get, mock_sleep):
        resp_processing = MagicMock()
        resp_processing.json.return_value = {"data": {"status": "processing"}}
        resp_processing.raise_for_status = MagicMock()

        resp_done = MagicMock()
        resp_done.json.return_value = {
            "data": {"status": "completed", "video_url": "https://cdn/video.mp4"}
        }
        resp_done.raise_for_status = MagicMock()

        mock_get.side_effect = [resp_processing, resp_done]

        result = poll_video_status("key", "vid_abc", max_attempts=5)
        assert result["video_url"] == "https://cdn/video.mp4"

    @patch("generate_video.time.sleep")
    @patch("generate_video.requests.get")
    def test_failed_raises(self, mock_get, mock_sleep):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "data": {"status": "failed", "error": "Render error"}
        }
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        with pytest.raises(RuntimeError, match="Video generation failed"):
            poll_video_status("key", "vid_abc", max_attempts=1)

    @patch("generate_video.time.sleep")
    @patch("generate_video.requests.get")
    def test_timeout_raises(self, mock_get, mock_sleep):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"data": {"status": "processing"}}
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        with pytest.raises(TimeoutError):
            poll_video_status("key", "vid_abc", max_attempts=2)


class TestDownloadVideo:
    @patch("generate_video.requests.get")
    def test_saves_file(self, mock_get, tmp_path):
        mock_resp = MagicMock()
        mock_resp.iter_content.return_value = [b"video", b"data"]
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        out = tmp_path / "output" / "video.mp4"
        result = download_video("https://cdn/video.mp4", out)

        assert result == out
        assert out.exists()
        assert out.read_bytes() == b"videodata"

    @patch("generate_video.requests.get")
    def test_creates_parent_dirs(self, mock_get, tmp_path):
        mock_resp = MagicMock()
        mock_resp.iter_content.return_value = [b"data"]
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        out = tmp_path / "deep" / "nested" / "dir" / "video.mp4"
        download_video("https://cdn/v.mp4", out)
        assert out.exists()
