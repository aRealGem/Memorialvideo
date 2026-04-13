"""
Pre-spend gate: Validate all prerequisites before calling paid APIs.

Checks cleaned audio, photos, API keys, and script text. Prints a
go/no-go summary. Nothing in this script costs money.

Usage:
    python scripts/validate_prereqs.py --persona david
    python scripts/validate_prereqs.py --persona david --photo IMG_8212.PNG
    python scripts/validate_prereqs.py --persona david --phrase "Happy Birthday, Lynnie"
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import requests as _requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent

ELEVENLABS_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB per sample
ELEVENLABS_MIN_TOTAL_SECS = 30
ELEVENLABS_REC_MIN_SECS = 60
ELEVENLABS_REC_MAX_SECS = 300
MIN_PHOTO_DIMENSION = 512

PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"
WARN = "\033[93mWARN\033[0m"


class CheckResult:
    def __init__(self, name: str):
        self.name = name
        self.passed = False
        self.message = ""
        self.warning = False

    def pass_(self, msg: str = "OK"):
        self.passed = True
        self.message = msg
        return self

    def warn(self, msg: str):
        self.passed = True
        self.warning = True
        self.message = msg
        return self

    def fail(self, msg: str):
        self.passed = False
        self.message = msg
        return self

    def status_str(self) -> str:
        if not self.passed:
            return FAIL
        return WARN if self.warning else PASS


def get_image_dimensions(path: Path) -> tuple[int, int] | None:
    """Get width x height using sips (macOS) or ffprobe."""
    try:
        result = subprocess.run(
            ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
            capture_output=True, text=True,
        )
        width = height = 0
        for line in result.stdout.splitlines():
            if "pixelWidth" in line:
                width = int(line.split(":")[-1].strip())
            elif "pixelHeight" in line:
                height = int(line.split(":")[-1].strip())
        if width and height:
            return (width, height)
    except Exception:
        pass
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "quiet",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "json", str(path),
            ],
            capture_output=True, text=True,
        )
        data = json.loads(result.stdout)
        s = data["streams"][0]
        return (int(s["width"]), int(s["height"]))
    except Exception:
        return None


def check_cleaned_audio(output_dir: Path) -> list[CheckResult]:
    """Validate cleaned audio files and manifest."""
    results = []

    manifest_path = output_dir / "manifest.json"
    c = CheckResult("Audio manifest exists")
    if not manifest_path.exists():
        results.append(c.fail(f"Not found: {manifest_path}"))
        return results
    results.append(c.pass_(str(manifest_path)))

    with open(manifest_path) as f:
        manifest = json.load(f)

    files = [e for e in manifest.get("files", []) if "error" not in e]

    c = CheckResult("Audio files present")
    if not files:
        results.append(c.fail("No successfully processed audio files in manifest"))
        return results
    results.append(c.pass_(f"{len(files)} file(s)"))

    total_duration = 0.0
    for entry in files:
        fname = entry.get("filename", "unknown")
        fpath = REPO_ROOT / entry.get("output", "")

        c = CheckResult(f"Audio file: {fname}")
        if not fpath.exists():
            results.append(c.fail(f"File missing: {fpath}"))
            continue

        size = fpath.stat().st_size
        dur = entry.get("duration_seconds", 0)
        if size > ELEVENLABS_MAX_FILE_SIZE:
            results.append(c.warn(
                f"Oversized ({size / 1024 / 1024:.1f} MB > 10 MB limit) — "
                f"will be skipped during clone upload. {dur:.1f}s excluded."
            ))
            continue

        total_duration += dur
        results.append(c.pass_(f"{dur:.1f}s, {size / 1024:.0f} KB"))

    c = CheckResult("Total audio duration")
    if total_duration < ELEVENLABS_MIN_TOTAL_SECS:
        results.append(c.fail(
            f"{total_duration:.0f}s -- below absolute minimum ({ELEVENLABS_MIN_TOTAL_SECS}s)"
        ))
    elif total_duration < ELEVENLABS_REC_MIN_SECS:
        results.append(c.warn(
            f"{total_duration:.0f}s -- below recommended ({ELEVENLABS_REC_MIN_SECS}s). "
            "Clone may work but quality could be limited."
        ))
    elif total_duration > ELEVENLABS_REC_MAX_SECS:
        results.append(c.warn(
            f"{total_duration:.0f}s -- above recommended max ({ELEVENLABS_REC_MAX_SECS}s). "
            "Consider selecting the best clips."
        ))
    else:
        results.append(c.pass_(
            f"{total_duration:.0f}s (sweet spot: {ELEVENLABS_REC_MIN_SECS}-{ELEVENLABS_REC_MAX_SECS}s)"
        ))

    return results


def check_photo(source_dir: Path, photo_name: str | None) -> list[CheckResult]:
    """Validate the selected photo for HeyGen."""
    results = []
    photos_dir = source_dir / "photos"

    c = CheckResult("Photos directory exists")
    if not photos_dir.is_dir():
        results.append(c.fail(f"Not found: {photos_dir}"))
        return results
    results.append(c.pass_())

    photo_extensions = {".png", ".jpg", ".jpeg", ".webp"}
    available = [
        f for f in sorted(photos_dir.iterdir())
        if f.suffix.lower() in photo_extensions and not f.name.startswith(".")
    ]

    c = CheckResult("Photos available")
    if not available:
        results.append(c.fail("No image files found in photos/"))
        return results
    results.append(c.pass_(", ".join(f.name for f in available)))

    if photo_name:
        selected = photos_dir / photo_name
        c = CheckResult(f"Selected photo: {photo_name}")
        if not selected.exists():
            results.append(c.fail(f"Not found: {selected}"))
            return results
        results.append(c.pass_())
        targets = [selected]
    else:
        targets = available

    for photo in targets:
        c = CheckResult(f"Photo quality: {photo.name}")
        dims = get_image_dimensions(photo)
        if dims is None:
            results.append(c.fail("Could not read image dimensions"))
            continue
        w, h = dims
        min_dim = min(w, h)
        if min_dim < MIN_PHOTO_DIMENSION:
            results.append(c.fail(
                f"{w}x{h} -- minimum dimension ({min_dim}px) below HeyGen "
                f"minimum ({MIN_PHOTO_DIMENSION}px)"
            ))
        else:
            results.append(c.pass_(f"{w}x{h}"))

    return results


def check_api_keys() -> list[CheckResult]:
    """Validate API keys are set and reachable (free endpoints only)."""
    results = []

    load_dotenv(REPO_ROOT / ".env")

    el_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    c = CheckResult("ElevenLabs API key set")
    if not el_key or el_key == "your_key_here":
        results.append(c.fail("ELEVENLABS_API_KEY not set in .env"))
    else:
        results.append(c.pass_(f"...{el_key[-4:]}"))

        c = CheckResult("ElevenLabs API reachable")
        try:
            resp = _requests.get(
                "https://api.elevenlabs.io/v1/user/subscription",
                headers={"xi-api-key": el_key},
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                tier = data.get("tier", "unknown")
                char_count = data.get("character_count", 0)
                char_limit = data.get("character_limit", 0)
                results.append(c.pass_(
                    f"tier={tier}, characters={char_count}/{char_limit}"
                ))
            elif resp.status_code == 401:
                results.append(c.fail("Invalid API key (401 Unauthorized)"))
            else:
                results.append(c.fail(f"Unexpected status {resp.status_code}"))
        except _requests.RequestException as e:
            results.append(c.fail(f"Connection error: {e}"))

    hg_key = os.getenv("HEYGEN_API_KEY", "").strip()
    c = CheckResult("HeyGen API key set")
    if not hg_key or hg_key == "your_key_here":
        results.append(c.fail("HEYGEN_API_KEY not set in .env"))
    else:
        results.append(c.pass_(f"...{hg_key[-4:]}"))

        c = CheckResult("HeyGen API reachable")
        try:
            resp = _requests.get(
                "https://api.heygen.com/v2/user/remaining_quota",
                headers={"x-api-key": hg_key},
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                quota = data.get("remaining_quota", 0)
                credits = quota / 60 if quota else 0
                results.append(c.pass_(
                    f"remaining_quota={quota} (~{credits:.0f} credits)"
                ))
            elif resp.status_code == 401:
                results.append(c.fail("Invalid API key (401 Unauthorized)"))
            else:
                results.append(c.fail(f"Unexpected status {resp.status_code}"))
        except _requests.RequestException as e:
            results.append(c.fail(f"Connection error: {e}"))

    return results


def check_script_text(phrase: str | None) -> list[CheckResult]:
    """Validate the target phrase."""
    results = []
    c = CheckResult("Script text defined")
    if not phrase:
        results.append(c.fail("No --phrase provided. Set the text David should say."))
    else:
        word_count = len(phrase.split())
        results.append(c.pass_(f"{word_count} words"))
        c2 = CheckResult("Script text preview")
        results.append(c2.pass_(f'"{phrase}"'))
    return results


def main():
    parser = argparse.ArgumentParser(description="Validate prerequisites before paid API calls")
    parser.add_argument("--persona", default="david")
    parser.add_argument("--photo", default=None,
                        help="Specific photo filename to validate (e.g. IMG_8212.PNG)")
    parser.add_argument("--phrase", default=None,
                        help="Script text David should say")
    parser.add_argument("--skip-api", action="store_true",
                        help="Skip API key validation (offline mode)")
    args = parser.parse_args()

    source_dir = REPO_ROOT / "media" / "source" / args.persona
    output_dir = REPO_ROOT / "media" / "output" / args.persona / "cleaned_audio"

    print("=" * 60)
    print("  PRE-SPEND VALIDATION")
    print(f"  Persona: {args.persona}")
    print("=" * 60)

    all_results: list[CheckResult] = []

    print("\n--- Cleaned Audio ---")
    audio_results = check_cleaned_audio(output_dir)
    all_results.extend(audio_results)
    for r in audio_results:
        print(f"  [{r.status_str()}] {r.name}: {r.message}")

    print("\n--- Photo ---")
    photo_results = check_photo(source_dir, args.photo)
    all_results.extend(photo_results)
    for r in photo_results:
        print(f"  [{r.status_str()}] {r.name}: {r.message}")

    if not args.skip_api:
        print("\n--- API Keys ---")
        api_results = check_api_keys()
        all_results.extend(api_results)
        for r in api_results:
            print(f"  [{r.status_str()}] {r.name}: {r.message}")
    else:
        print("\n--- API Keys (skipped) ---")

    print("\n--- Script Text ---")
    text_results = check_script_text(args.phrase)
    all_results.extend(text_results)
    for r in text_results:
        print(f"  [{r.status_str()}] {r.name}: {r.message}")

    print("\n" + "=" * 60)
    failures = [r for r in all_results if not r.passed]
    warnings = [r for r in all_results if r.warning]
    passes = [r for r in all_results if r.passed and not r.warning]

    if failures:
        print(f"  {FAIL} NOT READY — {len(failures)} check(s) failed:")
        for r in failures:
            print(f"       - {r.name}: {r.message}")
        if warnings:
            print(f"  {WARN} {len(warnings)} warning(s)")
        print("=" * 60)
        sys.exit(1)
    elif warnings:
        print(f"  {WARN} READY WITH WARNINGS — {len(warnings)} warning(s):")
        for r in warnings:
            print(f"       - {r.name}: {r.message}")
        print(f"  {PASS} {len(passes)} check(s) passed")
        print("=" * 60)
        sys.exit(0)
    else:
        print(f"  {PASS} ALL CLEAR — {len(passes)} check(s) passed")
        print("=" * 60)
        sys.exit(0)


if __name__ == "__main__":
    main()
