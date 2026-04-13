"""
Stage 3: Generate Video

Creates a HeyGen Photo Avatar from a photograph, submits cloned audio
to the Avatar IV API, and downloads the resulting 1080p talking-head video.

Workflow:
    1. Upload photo -> image_key
    2. Create photo avatar group -> group_id
    3. Train the group (~$4, takes a few minutes)
    4. List avatars -> talking_photo_id
    5. Upload audio -> audio_url
    6. Generate video with Avatar IV
    7. Poll for completion, download 1080p result

Usage:
    python scripts/generate_video.py --persona david --photo IMG_8212.PNG --audio take_s0.5_sim0.75.mp3
    python scripts/generate_video.py --persona david --photo IMG_8212.PNG --audio take_s0.5_sim0.75.mp3 --dry-run
    python scripts/generate_video.py --persona david --talking-photo-id EXISTING_ID --audio take_s0.5_sim0.75.mp3
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent

HEYGEN_API_BASE = "https://api.heygen.com"
HEYGEN_UPLOAD_BASE = "https://upload.heygen.com"
VIDEO_DIMENSION = {"width": 1920, "height": 1080}
POLL_INTERVAL_SECS = 10
MAX_POLL_ATTEMPTS = 120  # 20 minutes max


def heygen_headers(api_key: str) -> dict:
    return {
        "x-api-key": api_key,
        "Accept": "application/json",
    }


def upload_asset(api_key: str, file_path: Path, content_type: str) -> dict:
    """Upload a file to HeyGen and return the response data."""
    with open(file_path, "rb") as f:
        data = f.read()

    resp = requests.post(
        f"{HEYGEN_UPLOAD_BASE}/v1/asset",
        headers={
            **heygen_headers(api_key),
            "Content-Type": content_type,
        },
        data=data,
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("error"):
        raise RuntimeError(f"Upload failed: {result['error']}")
    return result.get("data", result)


def create_avatar_group(api_key: str, name: str, image_key: str) -> str:
    """Create a photo avatar group and return the group_id."""
    resp = requests.post(
        f"{HEYGEN_API_BASE}/v2/photo_avatar/avatar_group/create",
        headers={
            **heygen_headers(api_key),
            "Content-Type": "application/json",
        },
        json={"name": name, "image_key": image_key},
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("error"):
        raise RuntimeError(f"Create avatar group failed: {result['error']}")
    data = result.get("data", {})
    return data.get("id") or data.get("group_id")


def train_avatar_group(api_key: str, group_id: str) -> dict:
    """Initiate training for the photo avatar group."""
    resp = requests.post(
        f"{HEYGEN_API_BASE}/v2/photo_avatar/train",
        headers={
            **heygen_headers(api_key),
            "Content-Type": "application/json",
        },
        json={"group_id": group_id},
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("error"):
        raise RuntimeError(f"Train failed: {result['error']}")
    return result.get("data", {})


def list_group_avatars(api_key: str, group_id: str) -> list[dict]:
    """List all avatars in an avatar group."""
    resp = requests.get(
        f"{HEYGEN_API_BASE}/v2/avatar_group/{group_id}/avatars",
        headers=heygen_headers(api_key),
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("error"):
        raise RuntimeError(f"List avatars failed: {result['error']}")
    data = result.get("data", {})
    return data.get("avatar_list", data.get("avatars", []))


def wait_for_training(api_key: str, group_id: str, max_attempts: int = 60) -> str:
    """Poll avatar group until training completes. Returns talking_photo_id."""
    for attempt in range(1, max_attempts + 1):
        avatars = list_group_avatars(api_key, group_id)
        for av in avatars:
            status = av.get("status", "").lower()
            if status in ("trained", "ready", "active", "completed"):
                avatar_id = av.get("talking_photo_id") or av.get("avatar_id") or av.get("id")
                if avatar_id:
                    return avatar_id

        if attempt < max_attempts:
            print(f"    Training in progress... (attempt {attempt}/{max_attempts})",
                  flush=True)
            time.sleep(POLL_INTERVAL_SECS)

    raise TimeoutError(f"Avatar training did not complete after {max_attempts} polls")


def generate_video(api_key: str, talking_photo_id: str, audio_url: str,
                   audio_asset_id: str = None) -> str:
    """Submit video generation request. Returns video_id."""
    voice_config = {"type": "audio"}
    if audio_asset_id:
        voice_config["audio_asset_id"] = audio_asset_id
    else:
        voice_config["audio_url"] = audio_url

    payload = {
        "video_inputs": [{
            "character": {
                "type": "talking_photo",
                "talking_photo_id": talking_photo_id,
                "use_avatar_iv_model": True,
                "talking_style": "expressive",
                "expression": "happy",
            },
            "voice": voice_config,
        }],
        "dimension": VIDEO_DIMENSION,
        "title": "Memorial Birthday Greeting",
    }

    resp = requests.post(
        f"{HEYGEN_API_BASE}/v2/video/generate",
        headers={
            **heygen_headers(api_key),
            "Content-Type": "application/json",
        },
        json=payload,
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("error"):
        raise RuntimeError(f"Video generation failed: {result['error']}")
    return result["data"]["video_id"]


def poll_video_status(api_key: str, video_id: str,
                      max_attempts: int = MAX_POLL_ATTEMPTS) -> dict:
    """Poll until video is ready. Returns status data with video_url."""
    for attempt in range(1, max_attempts + 1):
        resp = requests.get(
            f"{HEYGEN_API_BASE}/v1/video_status.get",
            headers=heygen_headers(api_key),
            params={"video_id": video_id},
        )
        resp.raise_for_status()
        result = resp.json()
        data = result.get("data", {})
        status = data.get("status", "unknown").lower()

        if status == "completed":
            return data
        elif status == "failed":
            error = data.get("error", "Unknown error")
            raise RuntimeError(f"Video generation failed: {error}")

        if attempt < max_attempts:
            print(f"    Status: {status} (attempt {attempt}/{max_attempts})", flush=True)
            time.sleep(POLL_INTERVAL_SECS)

    raise TimeoutError(f"Video generation timed out after {max_attempts} polls")


def download_video(url: str, output_path: Path) -> Path:
    """Download video from URL to local file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    resp = requests.get(url, stream=True)
    resp.raise_for_status()
    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
    return output_path


def resolve_content_type(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".mp4": "video/mp4",
    }.get(suffix, "application/octet-stream")


def main():
    parser = argparse.ArgumentParser(description="Stage 3: Generate talking-head video")
    parser.add_argument("--persona", default="david")
    parser.add_argument("--photo", required=False,
                        help="Photo filename in media/source/<persona>/photos/")
    parser.add_argument("--audio", required=True,
                        help="Audio filename in media/output/<persona>/voice_samples/")
    parser.add_argument("--talking-photo-id", default=None,
                        help="Skip avatar creation — use existing talking photo ID")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate inputs, print plan, no API calls")
    args = parser.parse_args()

    load_dotenv(REPO_ROOT / ".env")
    api_key = os.getenv("HEYGEN_API_KEY", "").strip()

    source_dir = REPO_ROOT / "media" / "source" / args.persona
    output_dir = REPO_ROOT / "media" / "output" / args.persona / "videos"

    audio_path = REPO_ROOT / "media" / "output" / args.persona / "voice_samples" / args.audio
    if not audio_path.exists():
        print(f"ERROR: Audio file not found: {audio_path}", file=sys.stderr)
        sys.exit(1)

    photo_path = None
    if args.photo and not args.talking_photo_id:
        photo_path = source_dir / "photos" / args.photo
        if not photo_path.exists():
            print(f"ERROR: Photo not found: {photo_path}", file=sys.stderr)
            sys.exit(1)
    elif not args.talking_photo_id:
        print("ERROR: Either --photo or --talking-photo-id is required", file=sys.stderr)
        sys.exit(1)

    print(f"Persona: {args.persona}")
    print(f"Audio: {audio_path.name} ({audio_path.stat().st_size / 1024:.0f} KB)")
    if photo_path:
        print(f"Photo: {photo_path.name}")
    if args.talking_photo_id:
        print(f"Talking Photo ID: {args.talking_photo_id}")
    print(f"Output: {output_dir}/")
    print(f"Resolution: {VIDEO_DIMENSION['width']}x{VIDEO_DIMENSION['height']}")
    print()

    if args.dry_run:
        print("=== DRY RUN ===")
        if not args.talking_photo_id:
            print(f"Would upload photo: {photo_path.name}")
            print("Would create photo avatar group")
            print("Would train avatar group (~$5 = $1 photo + $4 training)")
        print(f"Would upload audio: {audio_path.name}")
        print("Would generate video with Avatar IV (expressive, happy)")
        print("Would poll for completion and download 1080p result")
        estimated_duration_secs = 10
        print(f"Estimated video cost: ~${estimated_duration_secs * 0.10:.2f} "
              f"(~{estimated_duration_secs}s at $0.10/sec)")
        if not api_key or api_key == "your_key_here":
            print("\nWARNING: HEYGEN_API_KEY not set in .env")
        else:
            print(f"\nAPI key: ...{api_key[-4:]}")
        print("\nNo API calls made. Remove --dry-run to execute.")
        sys.exit(0)

    if not api_key or api_key == "your_key_here":
        print("ERROR: HEYGEN_API_KEY not set in .env", file=sys.stderr)
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)
    meta = {"persona": args.persona, "audio": args.audio}

    talking_photo_id = args.talking_photo_id
    if not talking_photo_id:
        print("Step 1: Uploading photo...")
        photo_ct = resolve_content_type(photo_path)
        photo_result = upload_asset(api_key, photo_path, photo_ct)
        image_key = photo_result.get("image_key") or photo_result.get("key") or photo_result.get("url")
        print(f"  Image key: {image_key}")
        meta["image_key"] = image_key

        print("Step 2: Creating photo avatar group...")
        group_id = create_avatar_group(api_key, f"{args.persona}_memorial", image_key)
        print(f"  Group ID: {group_id}")
        meta["group_id"] = group_id

        print("Step 3: Training avatar group (this takes a few minutes)...")
        train_result = train_avatar_group(api_key, group_id)
        print(f"  Training initiated: {train_result}")

        print("Step 4: Waiting for training to complete...")
        talking_photo_id = wait_for_training(api_key, group_id)
        print(f"  Talking Photo ID: {talking_photo_id}")

    meta["talking_photo_id"] = talking_photo_id

    print("Step 5: Uploading audio...")
    audio_ct = resolve_content_type(audio_path)
    audio_result = upload_asset(api_key, audio_path, audio_ct)
    audio_url = audio_result.get("url")
    audio_asset_id = audio_result.get("id")
    print(f"  Audio URL: {audio_url}")
    meta["audio_url"] = audio_url

    print("Step 6: Generating video with Avatar IV...")
    video_id = generate_video(
        api_key, talking_photo_id,
        audio_url=audio_url,
        audio_asset_id=audio_asset_id,
    )
    print(f"  Video ID: {video_id}")
    meta["video_id"] = video_id

    print("Step 7: Waiting for video generation...")
    status_data = poll_video_status(api_key, video_id)
    video_url = status_data.get("video_url")
    print(f"  Video URL: {video_url}")
    meta["video_url"] = video_url

    print("Step 8: Downloading video...")
    output_path = output_dir / f"{args.persona}_memorial.mp4"
    download_video(video_url, output_path)
    size_mb = output_path.stat().st_size / 1024 / 1024
    print(f"  Saved to: {output_path} ({size_mb:.1f} MB)")
    meta["output_path"] = str(output_path.relative_to(REPO_ROOT))

    meta_path = output_dir / "generation_meta.json"
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)

    print(f"\nDone! Video saved to {output_path}")
    print(f"Metadata: {meta_path}")


if __name__ == "__main__":
    main()
