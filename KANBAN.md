# MemorialVideo — Project Tracker

## Done

| Task | Notes |
|------|-------|
| Research and compare API services | Evaluated 3 options: Full Cloud (A), Hybrid (B), Full Open-Source (C) |
| Select Option A: ElevenLabs IVC + HeyGen Avatar IV | Best quality, fits timeline and budget ($20-45) |
| Define repo structure and pipeline architecture | 4-stage pipeline: prepare -> clone -> generate -> compose |
| Create repo, directory structure, and documentation | README.md, KANBAN.md, .env.example, requirements.txt |

## WIP

| Task | Owner | Notes |
|------|-------|-------|
| Sign up for ElevenLabs + HeyGen, obtain API keys | Jackie | ElevenLabs Creator plan ($11-22/mo), HeyGen pay-as-you-go ($5 min) |
| Curate David's source material | Jackie | Need 3-5 video clips with clear speech + 2-3 front-facing photos |
| Confirm exact phrase | Jackie | "Happy Birthday, Lynnie" — confirm David called her Lynnie |

## Backlog

| Task | Dependencies | Notes |
|------|-------------|-------|
| Build `prepare_audio.py` | Source material curated | ffmpeg audio extraction + arnndn noise reduction |
| Build `clone_voice.py` | API keys + cleaned audio | ElevenLabs IVC: create clone, generate multiple takes |
| Build `generate_video.py` | API keys + voice sample + photo | HeyGen Avatar IV: photo + audio -> 1080p video |
| Build `compose.py` | Generated video | Optional: intro/outro, titles, background music |
| End-to-end pipeline test | All scripts built | Run full pipeline with David's material |
| Iterate on quality | E2E test complete | Try different photos, audio takes, voice settings |
| Final delivery | Best result selected | Mom's 80th birthday target: ~March 29, 2026 |
| Generalize persona system | After delivery | Support additional family members beyond David |
