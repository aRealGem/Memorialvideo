# MemorialVideo — Project Tracker

## Done

| Task | Notes |
|------|-------|
| Research and compare API services | Evaluated 3 options: Full Cloud (A), Hybrid (B), Full Open-Source (C) |
| Select Option A: ElevenLabs IVC + HeyGen Avatar IV | Best quality, fits timeline and budget ($20-45) |
| Define repo structure and pipeline architecture | 4-stage pipeline: prepare -> clone -> generate -> compose |
| Create repo, directory structure, and documentation | README.md, KANBAN.md, .env.example, requirements.txt |
| Sign up for ElevenLabs + HeyGen, obtain API keys | ElevenLabs Creator plan, HeyGen pay-as-you-go |
| Curate David's source material | 5 video clips with speech + 5 photos |
| Build `prepare_audio.py` + tests | ffmpeg audio extraction + arnndn noise reduction |
| Build `validate_prereqs.py` + tests | Pre-spend gate: validates audio, photos, API keys, script text |
| Build `clone_voice.py` | ElevenLabs IVC: voice clone + multi-take generation |
| Build `generate_video.py` | HeyGen Avatar IV: photo + audio -> 1080p talking-head video |
| Build `compose.py` | Post-processing: title cards, fades, background music, concat |
| Generate `david_memorial.mp4` | Mom cried. Cousins were impressed. Mission accomplished. |
| Add tests for clone_voice, generate_video, compose | Full test coverage for the 4-stage pipeline |
| Avatar experiment: investigate animated chat avatar | Closed — see `docs/AVATAR_EXPERIMENT.md` for learnings |

## Backlog

| Task | Dependencies | Notes |
|------|-------------|-------|
| Generalize persona system | — | Support additional family members beyond David |
| Chat avatar (future) | HeyGen Streaming Avatar API | See `docs/AVATAR_EXPERIMENT.md` — pre-generated loops don't work well; interactive/streaming API is the right approach |
