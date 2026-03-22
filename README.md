# MemorialVideo

Generate high-fidelity memorial videos of deceased loved ones using voice cloning and AI talking-head video generation. The first deliverable is David (Mom's brother) wishing her a happy 80th birthday.

## Mission

This project creates short, realistic videos of deceased family members saying things they never got to record — birthday wishes, holiday greetings, words of comfort. It combines voice cloning from existing audio recordings with talking-head video generation from photographs to produce results that feel genuine and emotionally meaningful.

The immediate goal: produce a video of David saying "Happy Birthday, Lynnie" for Mom's 80th birthday (~March 29, 2026).

## Architecture

Four-stage pipeline, each stage is a standalone Python script:

```
PREPARE  ──>  CLONE  ──>  GENERATE  ──>  COMPOSE
```

### Stage 1: Prepare Audio (`scripts/prepare_audio.py`)
- Extracts audio tracks from source videos using ffmpeg
- Applies neural noise reduction (ffmpeg `arnndn` filter)
- Optional vocal isolation via Demucs v4 for noisy sources
- Outputs clean WAV clips to `media/output/<persona>/cleaned_audio/`

### Stage 2: Clone Voice (`scripts/clone_voice.py`)
- Uploads cleaned audio samples to ElevenLabs Instant Voice Clone (IVC) API
- Creates a voice clone and stores the voice_id
- Generates the target phrase with multiple stability/similarity settings
- Saves all takes to `media/output/<persona>/voice_samples/`

### Stage 3: Generate Video (`scripts/generate_video.py`)
- Creates a HeyGen Photo Avatar from a selected photograph
- Submits the best voice sample + photo avatar to HeyGen Avatar IV API
- Polls for completion and downloads the 1080p result
- Saves to `media/output/<persona>/videos/`

### Stage 4: Compose (`scripts/compose.py`)
- Optional post-processing via ffmpeg
- Add intro/outro title cards, background music, format conversion
- Outputs final deliverable to `media/output/<persona>/final/`

## API Services

### ElevenLabs (Voice Cloning + Speech Generation)
- **Tier used**: Instant Voice Clone (IVC)
- **Why not Professional (PVC)**: PVC requires live voice verification where the person reads lines into a microphone — impossible for a deceased person
- **Plan needed**: Creator ($11-22/mo), includes 100K credits (~1.6 hrs of generated audio)
- **Docs**: https://elevenlabs.io/docs/product-guides/voices/voice-cloning
- **Consent**: IVC requires attestation of consent. For deceased family members, next-of-kin consent applies. ElevenLabs has explicitly supported memorial use cases (e.g., Eric Dane voice restoration, Feb 2026).

### HeyGen (Talking-Head Video Generation)
- **Tier used**: Avatar IV via Photo Avatar API
- **Plan needed**: Pay-as-you-go ($5 minimum deposit)
- **Cost**: ~$0.10/sec of video ($6/min). A 10-second clip costs ~$1.
- **Photo Avatar setup**: $1 per photo + $4 training
- **Docs**: https://docs.heygen.com/docs/create-videos-with-avatars

## Source Material Requirements

### Audio (for voice cloning)
- 3-5 video clips where the person is speaking clearly
- Total clear speech: 1-5 minutes (quality over quantity)
- Acceptable: phone videos, FaceTime recordings, home movies, voice memos
- Best: clips where they're the only speaker, minimal background noise
- Avoid: heavy background music, crosstalk, whispering

### Photos (for video generation)
- 2-3 high-quality photographs
- Ideal: front-facing, good lighting, clear face, neutral or slight smile, eyes toward camera
- Minimum resolution: 512x512 (higher is better)
- HeyGen Avatar IV handles angled photos, but front-facing gives best lip sync
- Avoid: heavy sunglasses, extreme angles, group photos where face is small

## Persona System

Each person is a "persona" with their own source material and output directories:

```
media/source/<persona>/videos/    -- Source video clips
media/source/<persona>/photos/    -- Source photographs
media/output/<persona>/           -- All generated artifacts
```

All scripts accept a `--persona` flag (default: `david`). To add a new person, create their source directories and populate with material.

## Directory Structure

```
MemorialVideo/
├── README.md              # This file (agent context + documentation)
├── KANBAN.md              # Project tracker
├── .env.example           # API key template
├── .gitignore
├── requirements.txt
├── scripts/
│   ├── prepare_audio.py
│   ├── clone_voice.py
│   ├── generate_video.py
│   └── compose.py
└── media/
    ├── source/
    │   └── david/
    │       ├── videos/    # Curated video clips with clear speech
    │       └── photos/    # Curated front-facing photographs
    └── output/
        └── david/
            ├── cleaned_audio/
            ├── voice_samples/
            ├── videos/
            └── final/
```

## Setup

```bash
# 1. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy and fill in API keys
cp .env.example .env
# Edit .env with your ElevenLabs and HeyGen API keys

# 4. Add source material
# Place David's videos in media/source/david/videos/
# Place David's photos in media/source/david/photos/

# 5. Run the pipeline
python scripts/prepare_audio.py --persona david
python scripts/clone_voice.py --persona david --phrase "Happy Birthday, Lynnie"
python scripts/generate_video.py --persona david --photo media/source/david/photos/best.jpg
python scripts/compose.py --persona david
```

## Cost Estimate

- ElevenLabs Creator plan: $11-22/mo (cancel after use)
- HeyGen pay-as-you-go: $5 minimum + ~$1-6 per generated clip
- Multiple iterations budgeted at $10-20
- **Estimated total: $20-45**

## Known Constraints

- ElevenLabs PVC (highest fidelity voice cloning) requires live voice verification — not possible for deceased individuals. IVC is the ceiling for voice quality.
- For a short phrase like "Happy Birthday, Lynnie," IVC quality is strong, especially with clean source audio.
- HeyGen Avatar IV maxes out at 1080p on pay-as-you-go (4K requires Enterprise).
- Generated videos are limited to 30 minutes on pay-as-you-go (not a concern for a birthday greeting).
