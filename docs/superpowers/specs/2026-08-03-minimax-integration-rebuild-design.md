# MiniMax Integration Rebuild — Design

Date: 2026-08-03
Status: Approved (design phase)

## Problem

`services/minimax_integration.py` was deleted (replaced by Seedream per
`services/seedream_generator.py:6`), but three call sites still reference it:

1. `core/pipeline.py:169` — `from services.minimax_integration import
   get_minimax_generator` inside `minimax_enhancement_task` (the live Prefect
   path). The `ImportError` is caught (line 171-173), so the enhancement
   silently returns `None` for every project and the pipeline falls back to
   static graphics — the direct cause of "plain" video output.
2. `utils/check_task_status.py:7` — top-level `from minimax_integration
   import get_minimax_generator`; crashes on run.
3. `components/video/video_automated.py:210-301` —
   `generate_minimax_enhancement` (async, dead) references
   `self.use_minimax` / `self.minimax_generator`, never assigned in
   `__init__` (lines 79-84).

Additionally `core/pipeline.py:170` imports
`services.github_page_capture.GitHubPageCapture`, which also does not exist.

## Goal

MiniMax cinematic image-to-video enhancement clips actually generate again in
the live Prefect pipeline, per project, with graceful fallback to static
graphics on any failure.

## Decision (from brainstorming)

Recreate the integration and wire it into the live Prefect path. Do NOT also
rebuild the dead async method in `video_automated.py`. Do NOT recreate
`services/github_page_capture.py` — use the existing
`services/github_screenshot.capture_github_page()` instead.

## API contract (verified against MiniMax docs)

Async three-step flow on `https://api.minimax.io`:

1. `POST /v1/video_generation?GroupId={group_id}` — body:
   `{"model": "MiniMax-Hailuo-2.3", "prompt": "...",
     "first_frame_image": "<public URL or base64 data URL>",
     "duration": 6, "resolution": "1080P", "prompt_optimizer": true}`
   → returns `task_id`. (1080P locks duration to 6s, matching the codebase's
   existing 6-seconds-per-clip assumption.)
2. `GET /v1/query/video_generation?GroupId={group_id}&task_id={task_id}` —
   poll until `status` is `Success` (with `file_id`) or `Fail`.
3. `GET /v1/files/retrieve?GroupId={group_id}&file_id={file_id}` →
   `download_url` → stream download.

Auth: `Authorization: Bearer {api_key}` header. Local screenshots are sent as
base64 data URLs. Prompts support camera-movement directives (e.g.
`[Push in]`), which the existing `MOTION_LIBRARY` prompts can use.

## Architecture

### 1. New `services/minimax_integration.py`

`MinimaxVideoGenerator` + module-level `get_minimax_generator()` singleton —
the exact interface the call sites expect:

- `enabled` property: true when `minimax.api_key` and `minimax.group_id` are
  present in `config.json` (loaded exactly as `core/pipeline.py:34-35` loads
  it — `config.json` at project root, not `config_enhanced.json`).
- `generate_image_to_video(image_path, prompt, output_path) -> Optional[str]`:
  submit → poll (10s interval, ~5 min max) → retrieve → stream to temp file →
  atomic rename to `output_path`. Returns path on success, `None` on any
  failure. Never raises.
- `generate_ui_demonstration(prompt, output_path) -> Optional[str]`: same
  flow without `first_frame_image` (text-to-video fallback).
- `_poll_task_completion(task_id, max_wait)` and
  `_download_video(url, output_path)`: kept as named methods for
  `utils/check_task_status.py` compatibility.

### 2. Screenshot source (`core/pipeline.py`)

Replace the `services.github_page_capture` import with
`services.github_screenshot.capture_github_page()`: capture the repo page
once, then crop N distinct vertical regions as first-frames for the N clips
(N = ceil(audio_duration / 6)). No new dependencies.

### 3. Wiring

- `minimax_enhancement_task` (`core/pipeline.py:153`) works unchanged once
  the module exists; its existing ImportError fallback stays as a safety net.
- `utils/check_task_status.py:7`: fix import to
  `from services.minimax_integration import get_minimax_generator`.
- `video_automated.py` dead async method: untouched (out of scope).

### 4. Config

- Existing keys reused: `minimax.api_key`, `minimax.group_id`,
  `video_settings.use_minimax`.
- New optional keys with defaults: `video_settings.minimax_video_model`
  (default `"MiniMax-Hailuo-2.3"`), `video_settings.minimax_resolution`
  (default `"1080P"`).

## Data flow

```
core/pipeline.py orchestration
  -> minimax_enhancement_task(project)        # per project, concurrency-limited
       capture_github_page(github_url)        # once
       crop N vertical regions                # N = ceil(audio_dur / 6)
       for each region + MOTION_LIBRARY prompt:
           generate_image_to_video(region, prompt, seg_path)
           (existing per-clip reuse cache: {id}_enh_seg_{i}.mp4)
       ffmpeg concat clips -> {id}_minimax_enhanced.mp4
  -> projects without enhanced_video          # unchanged fallback
       -> static graphics (generate_graphic_task)
```

## Error handling

- Any API/HTTP/timeout failure inside the generator → return `None`; caller
  skips the clip or falls back. Pipeline never aborts on MiniMax failure.
- Per-clip failure: skip clip, stitch whatever succeeded; zero clips →
  `generate_ui_demonstration` fallback already present in the task.
- Missing credentials: `enabled=False` → task logs and returns `None`
  (existing behavior at `core/pipeline.py:176-178`).
- Atomic download (temp + rename) prevents truncated MP4s.
- Existing per-clip reuse cache preserved so re-runs don't re-burn credits.

## Testing

No test framework in this repo; script-based verification:

1. `scratch/test_minimax_integration.py`:
   - Import resolution: `from services.minimax_integration import
     get_minimax_generator` succeeds.
   - Mocked `requests` submit→poll→retrieve flow: correct endpoints, auth
     header, GroupId param, base64 data URL payload, download written.
   - `enabled=False` path when config lacks keys.
2. One live single-clip generation with real credentials; manually inspect
   the 6s MP4 before any full pipeline run.

## Out of scope

- Rotating/moving the exposed MiniMax API key in `config_enhanced.json:52`
  (flagged to user separately).
- The dead async `generate_minimax_enhancement` in `video_automated.py`.
- The Seedream background wiring (separate spec:
  `2026-08-03-seedream-background-wiring-design.md`, paused).
