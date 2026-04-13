"""
Stage 2: Clone Voice

Uploads cleaned audio to ElevenLabs Instant Voice Clone (IVC) API,
creates a voice clone, and generates the target phrase with multiple
stability/similarity settings.

Usage:
    python scripts/clone_voice.py --persona david --phrase "Happy Birthday, Lynnie"
    python scripts/clone_voice.py --persona david --phrase "..." --dry-run
    python scripts/clone_voice.py --persona david --phrase "..." --voice-id EXISTING_ID
"""

import argparse
import itertools
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from elevenlabs import ElevenLabs, VoiceSettings

REPO_ROOT = Path(__file__).resolve().parent.parent

STABILITY_VALUES = [0.3, 0.5, 0.7]
SIMILARITY_VALUES = [0.5, 0.75, 1.0]
DEFAULT_MODEL = "eleven_multilingual_v2"
OUTPUT_FORMAT = "mp3_44100_128"
MAX_FILE_SIZE = 10 * 1024 * 1024  # ElevenLabs 10 MB per-file limit


def load_cleaned_audio(output_dir: Path) -> list[Path]:
    """Load cleaned audio file paths from the manifest."""
    manifest_path = output_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    with open(manifest_path) as f:
        manifest = json.load(f)

    files = []
    for entry in manifest.get("files", []):
        if "error" in entry:
            continue
        path = REPO_ROOT / entry["output"]
        if path.exists():
            files.append(path)
    return files


def create_voice_clone(client: ElevenLabs, name: str, audio_files: list[Path],
                       description: str = "") -> dict:
    """Create an IVC voice clone and return the response."""
    file_handles = []
    try:
        for f in audio_files:
            file_handles.append(open(f, "rb"))

        response = client.voices.ivc.create(
            name=name,
            files=file_handles,
            description=description,
            remove_background_noise=False,
        )
        return {
            "voice_id": response.voice_id,
        }
    finally:
        for fh in file_handles:
            fh.close()


def generate_take(client: ElevenLabs, voice_id: str, text: str,
                  stability: float, similarity_boost: float,
                  model_id: str = DEFAULT_MODEL) -> bytes:
    """Generate a single TTS take with specific voice settings."""
    response = client.text_to_speech.convert(
        voice_id=voice_id,
        text=text,
        model_id=model_id,
        output_format=OUTPUT_FORMAT,
        voice_settings=VoiceSettings(
            stability=stability,
            similarity_boost=similarity_boost,
            style=0.0,
            use_speaker_boost=True,
        ),
    )
    audio_bytes = b""
    for chunk in response:
        audio_bytes += chunk
    return audio_bytes


def main():
    parser = argparse.ArgumentParser(description="Stage 2: Clone voice and generate speech")
    parser.add_argument("--persona", default="david")
    parser.add_argument("--phrase", required=True, help="Text for the voice to say")
    parser.add_argument("--voice-id", default=None,
                        help="Skip cloning — use an existing voice ID")
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help=f"ElevenLabs model ID (default: {DEFAULT_MODEL})")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate inputs and print what would happen, no API calls")
    parser.add_argument("--stability", type=float, nargs="+", default=STABILITY_VALUES,
                        help=f"Stability values to try (default: {STABILITY_VALUES})")
    parser.add_argument("--similarity", type=float, nargs="+", default=SIMILARITY_VALUES,
                        help=f"Similarity boost values to try (default: {SIMILARITY_VALUES})")
    parser.add_argument("--files", nargs="+", default=None,
                        help="Specific audio filenames to use (from cleaned_audio/). "
                             "If not set, uses all files from manifest.")
    args = parser.parse_args()

    load_dotenv(REPO_ROOT / ".env")
    api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()

    audio_dir = REPO_ROOT / "media" / "output" / args.persona / "cleaned_audio"
    samples_dir = REPO_ROOT / "media" / "output" / args.persona / "voice_samples"
    clone_meta_path = REPO_ROOT / "media" / "output" / args.persona / "voice_clone.json"

    if args.files:
        all_audio_files = []
        for name in args.files:
            p = audio_dir / name
            if not p.exists():
                print(f"ERROR: File not found: {p}", file=sys.stderr)
                sys.exit(1)
            all_audio_files.append(p)
    else:
        all_audio_files = load_cleaned_audio(audio_dir)

    if not all_audio_files:
        print("ERROR: No cleaned audio files found", file=sys.stderr)
        sys.exit(1)

    audio_files = []
    for f in all_audio_files:
        size = f.stat().st_size
        if size > MAX_FILE_SIZE:
            print(f"  SKIP: {f.name} ({size / 1024 / 1024:.1f} MB > "
                  f"{MAX_FILE_SIZE / 1024 / 1024:.0f} MB limit)")
        else:
            audio_files.append(f)

    if not audio_files:
        print("ERROR: All audio files exceed the 10 MB size limit", file=sys.stderr)
        sys.exit(1)

    settings_matrix = list(itertools.product(args.stability, args.similarity))

    print(f"Persona: {args.persona}")
    print(f"Phrase: \"{args.phrase}\"")
    print(f"Audio files for cloning: {len(audio_files)}")
    for f in audio_files:
        print(f"  - {f.name}")
    print(f"Model: {args.model}")
    print(f"Settings matrix: {len(settings_matrix)} combinations")
    for s, sim in settings_matrix:
        print(f"  - stability={s}, similarity_boost={sim}")
    print(f"Output format: {OUTPUT_FORMAT}")
    print()

    if args.dry_run:
        print("=== DRY RUN ===")
        print(f"Would create voice clone from {len(audio_files)} file(s)")
        print(f"Would generate {len(settings_matrix)} take(s) of:")
        print(f'  "{args.phrase}"')
        print(f"Would save to: {samples_dir}/")
        if not api_key or api_key == "your_key_here":
            print("\nWARNING: ELEVENLABS_API_KEY not set in .env")
        else:
            print(f"\nAPI key: ...{api_key[-4:]}")
        print("\nNo API calls made. Remove --dry-run to execute.")
        sys.exit(0)

    if not api_key or api_key == "your_key_here":
        print("ERROR: ELEVENLABS_API_KEY not set in .env", file=sys.stderr)
        sys.exit(1)

    client = ElevenLabs(api_key=api_key)
    samples_dir.mkdir(parents=True, exist_ok=True)

    voice_id = args.voice_id
    if voice_id:
        print(f"Using existing voice ID: {voice_id}")
    else:
        print("Creating voice clone...")
        clone_result = create_voice_clone(
            client,
            name=f"{args.persona}_memorial",
            audio_files=audio_files,
            description=f"Memorial voice clone for {args.persona}",
        )
        voice_id = clone_result["voice_id"]
        print(f"Voice clone created: {voice_id}")

        with open(clone_meta_path, "w") as f:
            json.dump({
                "voice_id": voice_id,
                "persona": args.persona,
                "audio_files": [str(p.relative_to(REPO_ROOT)) for p in audio_files],
                "model": args.model,
            }, f, indent=2)
        print(f"Clone metadata saved to {clone_meta_path}")

    print(f"\nGenerating {len(settings_matrix)} take(s)...")
    results = []
    for i, (stability, similarity) in enumerate(settings_matrix, 1):
        tag = f"s{stability}_sim{similarity}"
        filename = f"take_{tag}.mp3"
        filepath = samples_dir / filename

        print(f"  [{i}/{len(settings_matrix)}] stability={stability}, "
              f"similarity_boost={similarity}...", end=" ", flush=True)
        try:
            audio_data = generate_take(
                client, voice_id, args.phrase,
                stability=stability,
                similarity_boost=similarity,
                model_id=args.model,
            )
            with open(filepath, "wb") as f:
                f.write(audio_data)
            size_kb = len(audio_data) / 1024
            print(f"OK ({size_kb:.0f} KB)")
            results.append({
                "filename": filename,
                "stability": stability,
                "similarity_boost": similarity,
                "size_bytes": len(audio_data),
            })
        except Exception as e:
            print(f"FAILED: {e}")
            results.append({
                "filename": filename,
                "stability": stability,
                "similarity_boost": similarity,
                "error": str(e),
            })

    takes_meta = {
        "voice_id": voice_id,
        "persona": args.persona,
        "phrase": args.phrase,
        "model": args.model,
        "takes": results,
    }
    takes_meta_path = samples_dir / "takes.json"
    with open(takes_meta_path, "w") as f:
        json.dump(takes_meta, f, indent=2)

    ok_count = len([r for r in results if "error" not in r])
    err_count = len(results) - ok_count
    print(f"\nDone: {ok_count} take(s) saved to {samples_dir}/")
    if err_count:
        print(f"  {err_count} take(s) failed")
    print(f"Takes metadata: {takes_meta_path}")
    print(f"\nListen to the takes and pick the best one for video generation.")


if __name__ == "__main__":
    main()
