# Animated Chat Avatar — Experiment Log

**Date**: April 2026
**Status**: Closed / Incomplete — documented for future reference

## Goal

Create an animated memorial avatar of David for use in a chat interface with Mom. The avatar would exhibit three behavioral states:

- **Idle**: Natural breathing, blinking, subtle weight shifts, side glances — seamlessly looping
- **Eager**: Subtle smile and focused attention when Mom starts typing
- **Content**: Warm, satisfied expression after the bot responds, before transitioning back to idle

Multiple outfits (photos) would rotate by day to keep the experience fresh.

## What Worked (Baseline)

The `david_memorial.mp4` birthday greeting video — generated with **HeyGen Avatar IV** driven by **ElevenLabs voice clone audio** — was extremely realistic. Mom cried. Younger cousins were impressed by its accuracy. This establishes the quality bar.

Key settings that produced the successful memorial video:
- `use_avatar_iv_model: True`
- `talking_style: "expressive"`
- `expression: "happy"`
- Real speech audio (ElevenLabs IVC clone)
- Photo: `IMG_8212.PNG` (front-facing, good lighting)
- Trained avatar: `talking_photo_id: b3b2e29fcd8d4e9eb468633a3783c1d9`

## Approaches Tried

### Approach 1: LivePortrait (Open Source, Local)

**Tool**: [LivePortrait](https://github.com/KwaiVGI/LivePortrait) — portrait animation via facial keypoint retargeting

**Method**: Generated animation keyframes controlling facial parameters (eye ratio, lip ratio, smile, head pitch/yaw/roll, eyeball direction, eyebrow) with smoothstep interpolation between keyframes.

**Result**: Uncanny valley. The deformation model warps the entire head/neck region, creating a visible "growing/stretching" artifact rather than natural movement. Even after extensive parameter tuning (reducing smile intensity, increasing head motion range, adjusting blink parameters), the results were consistently unnatural.

**Verdict**: Not suitable for memorial use where realism is critical.

### Approach 2: HeyGen Silence Mode

**Method**: `voice.type: "silence"` with `duration` parameter. Tried both `talking_style: "stable"` and `"expressive"`, various `expression` values.

**Result**: Avatar yawns — opens mouth randomly in a repetitive pattern. Without speech audio to anchor lip-sync, Avatar IV generates default mouth movement. All state variants (idle/eager/content) looked identical since only `expression` and `talking_style` varied.

Additionally, the `prompt` field (intended for motion guidance) was interpreted as a **scene description**, causing HeyGen to hallucinate random people walking into frame.

**Verdict**: Silence mode is not designed for static/idle avatar generation.

### Approach 3: Silent Audio File

**Method**: Generated a silent MP3 (all zeros, 5 seconds) and uploaded it as `voice.type: "audio"` to trick the lip-sync model into detecting "no speech."

**Result**: Same yawning as silence mode. The lip-sync model generates the same default mouth movement regardless of whether silence comes from the silence mode or a silent audio file.

**Verdict**: Silent audio does not solve the mouth movement problem.

### Approach 4: Short Utterance Audio

**Method**: Generated very short clips of David's cloned voice saying "Hmm." / "Oh?" / "Yeah." via ElevenLabs, padded with 2 seconds of silence, and used as audio input.

**Result**: Avatar IV amplified the short utterances dramatically — the "Hmm" produced what looked like a sneeze or retch. The model overcompensates for brief audio with exaggerated facial movement.

**Verdict**: Short utterances produce worse results than silence.

### Approach 5: Long Speech with Pause Extraction (Most Promising)

**Method**: Generated longer HeyGen videos where David speaks full sentences (via ElevenLabs clone), with the intent to extract the natural idle moments between phrases via ffmpeg trimming.

**Result**: The generated videos showed natural, realistic idle behavior in the pauses between sentences — exactly the quality we wanted. However, this approach was not completed due to running out of HeyGen API credits before we could validate the full extraction workflow.

**Verdict**: Most promising path. Avatar IV produces excellent idle movement *around speech*. The workflow would be: generate speech video → detect silence segments → trim to pause-only clips → strip audio → loop.

## Key Insight

**HeyGen Avatar IV is optimized for talking-head videos.** It produces natural idle movement as a byproduct of speech animation, but when asked to generate video with no speech, it falls back to unnatural default mouth movements.

For a real-time chat avatar, HeyGen's **Interactive Avatar / Streaming Avatar API** would likely be the correct product. It maintains a native idle state designed for exactly this use case — the avatar sits naturally while waiting for user input, then animates during speech. This is a fundamentally different product from the video generation API.

## Costs Incurred

| Item | Cost |
|------|------|
| HeyGen avatar training (IMG_8212 — already existed) | $0 |
| HeyGen avatar training (IMG_9708) | ~$5 |
| HeyGen avatar training (David Cropped) | ~$5 |
| HeyGen video generation (silence mode, multiple rounds) | ~$15 |
| HeyGen video generation (audio mode tests) | ~$5 |
| HeyGen Premium Credit Pack (did not apply to API) | $15 |
| ElevenLabs TTS for test utterances | <$1 |
| **Total** | **~$45** |

Note: The "Premium Credit Pack" ($15) purchased from HeyGen's billing page did **not** apply to API usage. API credits are a separate pool. This was an expensive lesson.

## Preserved Assets

### Trained Avatar IDs

Stored in `media/output/david/avatar_loops/_heygen_avatar_state.json`:

| Photo | talking_photo_id | Group ID |
|-------|-----------------|----------|
| IMG_8212.PNG | b3b2e29fcd8d4e9eb468633a3783c1d9 | (original, pre-dates this experiment) |
| IMG_9708.png | 3233d84dd6754c88bad23983aa5f3d55 | 3233d84dd6754c88bad23983aa5f3d55 |
| David Cropped.png | aa210f3b49f74de480f55f2dd6e5c05a | aa210f3b49f74de480f55f2dd6e5c05a |

These cost ~$5 each to train and can be reused for future video generation without retraining.

## Recommendations for Future Attempt

1. **Use HeyGen Interactive/Streaming Avatar API** for real-time chat integration instead of pre-generated loops.
2. If pre-generated loops are still desired, **Approach 5** (speech + pause extraction) is the most viable path with the video generation API.
3. Budget at least $20 in HeyGen **API credits** (not Premium Credits) for iteration.
4. The ElevenLabs voice clone (voice_id: `Oxal2Nl6DvboVjxz5qVT`) is reusable at no additional cost.
