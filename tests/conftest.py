"""Shared test fixtures — synthetic audio/video files via ffmpeg."""

import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def tmp_persona(tmp_path):
    """Create a temporary persona directory tree with synthetic media."""
    persona_dir = tmp_path / "source" / "testperson"
    videos_dir = persona_dir / "videos"
    voice_dir = persona_dir / "voice"
    photos_dir = persona_dir / "photos"
    output_dir = tmp_path / "output" / "testperson" / "cleaned_audio"

    for d in [videos_dir, voice_dir, photos_dir, output_dir]:
        d.mkdir(parents=True)

    _make_synthetic_video(videos_dir / "clip1.mov", duration=3, with_speech_tone=True)
    _make_synthetic_video(voice_dir / "voice_sample.mov", duration=5, with_speech_tone=True)

    _make_synthetic_image(photos_dir / "good_photo.png", width=1536, height=2048)
    _make_synthetic_image(photos_dir / "small_photo.png", width=200, height=200)

    return {
        "source_dir": persona_dir,
        "output_dir": output_dir,
        "videos_dir": videos_dir,
        "voice_dir": voice_dir,
        "photos_dir": photos_dir,
        "tmp_path": tmp_path,
    }


@pytest.fixture
def sample_manifest(tmp_persona):
    """Create a valid manifest.json in the output directory."""
    output_dir = tmp_persona["output_dir"]

    _make_synthetic_wav(output_dir / "clip1.wav", duration=30)
    _make_synthetic_wav(output_dir / "voice_sample.wav", duration=40)

    manifest = {
        "persona": "testperson",
        "total_files": 2,
        "total_duration_seconds": 70.0,
        "use_demucs": False,
        "model": "models/cb.rnnn",
        "files": [
            {
                "source": "media/source/testperson/videos/clip1.mov",
                "output": str(output_dir / "clip1.wav"),
                "filename": "clip1.wav",
                "duration_seconds": 30.0,
                "sample_rate": 44100,
                "channels": 1,
                "file_size_bytes": (output_dir / "clip1.wav").stat().st_size,
                "processing_steps": ["extract", "arnndn"],
            },
            {
                "source": "media/source/testperson/voice/voice_sample.mov",
                "output": str(output_dir / "voice_sample.wav"),
                "filename": "voice_sample.wav",
                "duration_seconds": 40.0,
                "sample_rate": 44100,
                "channels": 1,
                "file_size_bytes": (output_dir / "voice_sample.wav").stat().st_size,
                "processing_steps": ["extract", "arnndn"],
            },
        ],
    }
    manifest_path = output_dir / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    return manifest_path


def _make_synthetic_video(path: Path, duration: float = 2, with_speech_tone: bool = False):
    """Generate a small synthetic video with optional tone in speech frequency range."""
    audio_src = (
        f"sine=frequency=300:duration={duration}"
        if with_speech_tone
        else f"anullsrc=r=44100:cl=mono,atrim=0:{duration}"
    )
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=black:s=320x240:d={duration}:r=10",
        "-f", "lavfi", "-i", audio_src,
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "32k",
        "-shortest",
        str(path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def _make_synthetic_wav(path: Path, duration: float = 2, frequency: float = 300):
    """Generate a synthetic WAV file."""
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={duration}",
        "-ac", "1", "-ar", "44100", "-acodec", "pcm_s16le",
        str(path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)


@pytest.fixture
def synthetic_video(tmp_path):
    """Create a standalone synthetic MP4 video with audio for compose tests."""
    path = tmp_path / "synthetic.mp4"
    _make_synthetic_video(path, duration=3, with_speech_tone=True)
    return path


def _make_synthetic_image(path: Path, width: int = 512, height: int = 512):
    """Generate a synthetic PNG image."""
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=gray:s={width}x{height}:d=1:r=1",
        "-frames:v", "1",
        str(path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
