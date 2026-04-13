"""
Stage 4: Compose

Optional post-processing of generated videos. Adds intro/outro title cards,
background music, or format conversion via ffmpeg.

Usage:
    python scripts/compose.py --persona david
    python scripts/compose.py --persona david --music path/to/song.mp3
    python scripts/compose.py --persona david --intro-text "In loving memory of David"
    python scripts/compose.py --persona david --no-titles
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

TITLE_DURATION = 4.0
FADE_DURATION = 1.0
FONT_SIZE = 48
FONT_COLOR = "white"
BG_COLOR = "black"
OUTPUT_RESOLUTION = "1920x1080"
OUTPUT_FPS = 30


def find_source_video(videos_dir: Path) -> Path | None:
    """Find the generated video to compose."""
    for ext in [".mp4", ".mov", ".webm"]:
        candidates = sorted(videos_dir.glob(f"*{ext}"))
        if candidates:
            return candidates[0]
    return None


def get_video_info(path: Path) -> dict:
    """Get video dimensions, duration, and codec info."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet",
            "-show_entries", "format=duration",
            "-show_entries", "stream=width,height,codec_name,codec_type",
            "-of", "json",
            str(path),
        ],
        capture_output=True, text=True,
    )
    data = json.loads(result.stdout)
    info = {"duration": float(data.get("format", {}).get("duration", 0))}
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            info["width"] = stream.get("width", 0)
            info["height"] = stream.get("height", 0)
            info["video_codec"] = stream.get("codec_name", "")
        elif stream.get("codec_type") == "audio":
            info["audio_codec"] = stream.get("codec_name", "")
    return info


def create_title_card(output_path: Path, text: str, duration: float = TITLE_DURATION,
                      width: int = 1920, height: int = 1080) -> Path:
    """Generate a title card video with centered text over black background."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    drawtext = (
        f"drawtext=text='{_escape_ffmpeg_text(text)}':"
        f"fontsize={FONT_SIZE}:fontcolor={FONT_COLOR}:"
        f"x=(w-text_w)/2:y=(h-text_h)/2:"
        f"font=Arial"
    )

    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i",
        f"color=c={BG_COLOR}:s={width}x{height}:d={duration}:r={OUTPUT_FPS}",
        "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
        "-vf", drawtext,
        "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def _escape_ffmpeg_text(text: str) -> str:
    """Escape special characters for ffmpeg drawtext filter."""
    for char in ["'", ":", "\\", "[", "]", ";", ","]:
        text = text.replace(char, f"\\{char}")
    return text


def add_fade(input_path: Path, output_path: Path, fade_duration: float = FADE_DURATION) -> Path:
    """Add fade-in at start and fade-out at end of video."""
    info = get_video_info(input_path)
    duration = info["duration"]
    fade_out_start = max(0, duration - fade_duration)

    vf = (
        f"fade=t=in:st=0:d={fade_duration},"
        f"fade=t=out:st={fade_out_start}:d={fade_duration}"
    )
    af = (
        f"afade=t=in:st=0:d={fade_duration},"
        f"afade=t=out:st={fade_out_start}:d={fade_duration}"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf, "-af", af,
        "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def concat_videos(parts: list[Path], output_path: Path) -> Path:
    """Concatenate video files using ffmpeg concat demuxer."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    list_file = output_path.parent / "_concat_list.txt"

    with open(list_file, "w") as f:
        for part in parts:
            f.write(f"file '{part}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    list_file.unlink()
    return output_path


def add_background_music(video_path: Path, music_path: Path,
                         output_path: Path, music_volume: float = 0.15) -> Path:
    """Mix background music under the video's audio track."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    info = get_video_info(video_path)
    duration = info["duration"]

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-i", str(music_path),
        "-filter_complex",
        f"[1:a]atrim=0:{duration},asetpts=PTS-STARTPTS,"
        f"volume={music_volume}[music];"
        f"[0:a][music]amix=inputs=2:duration=first[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Stage 4: Compose final video")
    parser.add_argument("--persona", default="david")
    parser.add_argument("--input", type=Path, default=None,
                        help="Override input video path")
    parser.add_argument("--intro-text", default=None,
                        help="Text for intro title card (e.g. 'In loving memory of David')")
    parser.add_argument("--outro-text", default=None,
                        help="Text for outro title card")
    parser.add_argument("--music", type=Path, default=None,
                        help="Path to background music file")
    parser.add_argument("--music-volume", type=float, default=0.15,
                        help="Background music volume (0.0-1.0, default: 0.15)")
    parser.add_argument("--no-titles", action="store_true",
                        help="Skip title cards even if text is provided")
    parser.add_argument("--no-fade", action="store_true",
                        help="Skip fade in/out effects")
    args = parser.parse_args()

    videos_dir = REPO_ROOT / "media" / "output" / args.persona / "videos"
    final_dir = REPO_ROOT / "media" / "output" / args.persona / "final"
    intermediate_dir = final_dir / "_intermediate"

    if args.input:
        source_video = args.input
    else:
        source_video = find_source_video(videos_dir)

    if not source_video or not source_video.exists():
        print(f"ERROR: No source video found in {videos_dir}/", file=sys.stderr)
        print("Run generate_video.py first, or specify --input", file=sys.stderr)
        sys.exit(1)

    final_dir.mkdir(parents=True, exist_ok=True)
    intermediate_dir.mkdir(parents=True, exist_ok=True)

    info = get_video_info(source_video)
    print(f"Source: {source_video.name}")
    print(f"  Duration: {info['duration']:.1f}s")
    print(f"  Resolution: {info.get('width', '?')}x{info.get('height', '?')}")
    print()

    parts = []
    step = 0

    if args.intro_text and not args.no_titles:
        step += 1
        print(f"[{step}] Creating intro title card: \"{args.intro_text}\"")
        intro_path = intermediate_dir / "intro.mp4"
        create_title_card(
            intro_path, args.intro_text,
            width=info.get("width", 1920),
            height=info.get("height", 1080),
        )
        parts.append(intro_path)

    main_video = source_video
    if not args.no_fade:
        step += 1
        print(f"[{step}] Adding fade effects to main video")
        faded_path = intermediate_dir / "main_faded.mp4"
        add_fade(source_video, faded_path)
        main_video = faded_path

    parts.append(main_video)

    if args.outro_text and not args.no_titles:
        step += 1
        print(f"[{step}] Creating outro title card: \"{args.outro_text}\"")
        outro_path = intermediate_dir / "outro.mp4"
        create_title_card(
            outro_path, args.outro_text,
            width=info.get("width", 1920),
            height=info.get("height", 1080),
        )
        parts.append(outro_path)

    if len(parts) > 1:
        step += 1
        print(f"[{step}] Concatenating {len(parts)} parts")
        assembled = intermediate_dir / "assembled.mp4"
        concat_videos(parts, assembled)
    else:
        assembled = parts[0]

    if args.music and args.music.exists():
        step += 1
        print(f"[{step}] Mixing background music: {args.music.name} "
              f"(volume: {args.music_volume})")
        with_music = intermediate_dir / "with_music.mp4"
        add_background_music(assembled, args.music, with_music,
                             music_volume=args.music_volume)
        assembled = with_music

    final_output = final_dir / f"{args.persona}_final.mp4"
    if assembled != final_output:
        step += 1
        print(f"[{step}] Writing final output")
        cmd = [
            "ffmpeg", "-y", "-i", str(assembled),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(final_output),
        ]
        subprocess.run(cmd, capture_output=True, check=True)

    final_info = get_video_info(final_output)
    size_mb = final_output.stat().st_size / 1024 / 1024

    print(f"\nFinal video: {final_output}")
    print(f"  Duration: {final_info['duration']:.1f}s")
    print(f"  Size: {size_mb:.1f} MB")
    print(f"  Resolution: {final_info.get('width', '?')}x{final_info.get('height', '?')}")


if __name__ == "__main__":
    main()
