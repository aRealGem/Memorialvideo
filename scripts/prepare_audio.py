"""
Stage 1: Prepare Audio

Extracts audio from source videos and applies noise reduction
to produce clean WAV clips suitable for voice cloning.

Usage:
    python scripts/prepare_audio.py --persona david
    python scripts/prepare_audio.py --persona david --use-demucs
    python scripts/prepare_audio.py --persona david --source-dir /custom/path
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = REPO_ROOT / "models" / "cb.rnnn"


def get_media_duration(path: Path) -> float:
    """Return duration in seconds via ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def get_audio_info(path: Path) -> dict:
    """Return sample_rate, channels, and codec for the first audio stream."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-select_streams", "a:0",
            "-show_entries", "stream=sample_rate,channels,codec_name",
            "-of", "json",
            str(path),
        ],
        capture_output=True, text=True,
    )
    data = json.loads(result.stdout)
    if not data.get("streams"):
        return {}
    s = data["streams"][0]
    return {
        "sample_rate": int(s.get("sample_rate", 0)),
        "channels": int(s.get("channels", 0)),
        "codec": s.get("codec_name", "unknown"),
    }


def find_source_videos(source_dir: Path) -> list[Path]:
    """Collect video files from videos/ and voice/ subdirectories."""
    extensions = {".mov", ".mp4", ".avi", ".mkv", ".m4v", ".webm"}
    files = []
    for subdir in ["videos", "voice"]:
        d = source_dir / subdir
        if d.is_dir():
            for f in sorted(d.iterdir()):
                if f.suffix.lower() in extensions and not f.name.startswith("."):
                    files.append(f)
    return files


def extract_audio(video_path: Path, output_path: Path, sample_rate: int = 44100) -> Path:
    """Extract audio from a video file as mono WAV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", str(sample_rate),
        "-acodec", "pcm_s16le",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def apply_arnndn(input_path: Path, output_path: Path, model_path: Path = DEFAULT_MODEL) -> Path:
    """Apply arnndn neural noise reduction."""
    if not model_path.exists():
        raise FileNotFoundError(f"arnndn model not found: {model_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-af", f"arnndn=m={model_path}",
        "-acodec", "pcm_s16le",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def apply_demucs(input_path: Path, output_dir: Path) -> Path:
    """Run Demucs v4 vocal isolation, returning path to the vocals track."""
    output_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "demucs",
        "--two-stems", "vocals",
        "-o", str(output_dir),
        str(input_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Demucs failed: {result.stderr}")

    stem = input_path.stem
    vocals_path = output_dir / "htdemucs" / stem / "vocals.wav"
    if not vocals_path.exists():
        candidates = list((output_dir / "htdemucs").rglob("vocals.wav"))
        if candidates:
            vocals_path = candidates[0]
        else:
            raise FileNotFoundError(
                f"Demucs vocals track not found. Expected: {vocals_path}"
            )
    return vocals_path


def _safe_relative(path: Path, base: Path) -> str:
    """Return path relative to base, or absolute string if not a subpath."""
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def process_file(
    video_path: Path,
    output_dir: Path,
    use_demucs: bool = False,
    model_path: Path = DEFAULT_MODEL,
    sample_rate: int = 44100,
    base_dir: Path = REPO_ROOT,
) -> dict:
    """Full processing pipeline for one source video. Returns manifest entry."""
    stem = video_path.stem
    intermediate_dir = output_dir / "_intermediate"
    intermediate_dir.mkdir(parents=True, exist_ok=True)

    raw_wav = intermediate_dir / f"{stem}_raw.wav"
    extract_audio(video_path, raw_wav, sample_rate=sample_rate)

    steps = ["extract"]

    if use_demucs:
        demucs_out = intermediate_dir / "demucs"
        vocals_path = apply_demucs(raw_wav, demucs_out)
        denoised = output_dir / f"{stem}.wav"
        apply_arnndn(vocals_path, denoised, model_path)
        steps.extend(["demucs_vocal_isolation", "arnndn"])
    else:
        denoised = output_dir / f"{stem}.wav"
        apply_arnndn(raw_wav, denoised, model_path)
        steps.append("arnndn")

    final_duration = get_media_duration(denoised)
    final_info = get_audio_info(denoised)
    file_size = denoised.stat().st_size

    return {
        "source": _safe_relative(video_path, base_dir),
        "output": _safe_relative(denoised, base_dir),
        "filename": denoised.name,
        "duration_seconds": round(final_duration, 2),
        "sample_rate": final_info.get("sample_rate", sample_rate),
        "channels": final_info.get("channels", 1),
        "file_size_bytes": file_size,
        "processing_steps": steps,
    }


def main():
    parser = argparse.ArgumentParser(description="Stage 1: Prepare audio for voice cloning")
    parser.add_argument("--persona", default="david", help="Persona name (default: david)")
    parser.add_argument("--source-dir", type=Path, default=None,
                        help="Override source directory")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Override output directory")
    parser.add_argument("--use-demucs", action="store_true",
                        help="Run Demucs vocal isolation before noise reduction")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL,
                        help="Path to arnndn model file")
    parser.add_argument("--sample-rate", type=int, default=44100,
                        help="Output sample rate in Hz (default: 44100)")
    args = parser.parse_args()

    source_dir = args.source_dir or (REPO_ROOT / "media" / "source" / args.persona)
    output_dir = args.output_dir or (REPO_ROOT / "media" / "output" / args.persona / "cleaned_audio")

    if not source_dir.is_dir():
        print(f"ERROR: Source directory not found: {source_dir}", file=sys.stderr)
        sys.exit(1)

    videos = find_source_videos(source_dir)
    if not videos:
        print(f"ERROR: No video files found in {source_dir}/videos/ or {source_dir}/voice/",
              file=sys.stderr)
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Found {len(videos)} source video(s)")
    print(f"Output directory: {output_dir}")
    if args.use_demucs:
        print("Demucs vocal isolation: ENABLED")
    print(f"arnndn model: {args.model}")
    print()

    manifest_entries = []
    for i, video in enumerate(videos, 1):
        print(f"[{i}/{len(videos)}] Processing: {video.name}")
        try:
            entry = process_file(
                video, output_dir,
                use_demucs=args.use_demucs,
                model_path=args.model,
                sample_rate=args.sample_rate,
            )
            manifest_entries.append(entry)
            print(f"  -> {entry['filename']} ({entry['duration_seconds']:.1f}s, "
                  f"{entry['file_size_bytes'] / 1024:.0f} KB)")
        except Exception as e:
            print(f"  ERROR: {e}", file=sys.stderr)
            manifest_entries.append({
                "source": str(video.relative_to(REPO_ROOT)),
                "error": str(e),
            })

    manifest = {
        "persona": args.persona,
        "total_files": len([e for e in manifest_entries if "error" not in e]),
        "total_duration_seconds": round(
            sum(e.get("duration_seconds", 0) for e in manifest_entries), 2
        ),
        "use_demucs": args.use_demucs,
        "model": str(args.model),
        "files": manifest_entries,
    }

    manifest_path = output_dir / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"\nManifest written to {manifest_path}")

    total_ok = manifest["total_files"]
    total_dur = manifest["total_duration_seconds"]
    total_err = len(manifest_entries) - total_ok
    print(f"\nSummary: {total_ok} files processed ({total_dur:.1f}s total)")
    if total_err:
        print(f"  {total_err} file(s) had errors")

    elevenlabs_min, elevenlabs_max = 60, 300
    if total_dur < elevenlabs_min:
        print(f"\n  WARNING: Total duration ({total_dur:.0f}s) is under ElevenLabs "
              f"recommended minimum ({elevenlabs_min}s). Quality may suffer.")
    elif total_dur > elevenlabs_max:
        print(f"\n  NOTE: Total duration ({total_dur:.0f}s) exceeds {elevenlabs_max}s. "
              f"Consider selecting the best clips.")
    else:
        print(f"\n  Duration is in the ElevenLabs sweet spot ({elevenlabs_min}-{elevenlabs_max}s).")


if __name__ == "__main__":
    main()
