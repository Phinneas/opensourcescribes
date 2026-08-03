# Seedream Background Wiring — Design

Date: 2026-08-03
Status: Approved (design phase)

## Problem

`SeedreamGenerator` (`services/seedream_generator.py`) is instantiated in
`VideoSuiteAutomated.__init__` (`components/video/video_automated.py:83`) but
**never called**. All video output therefore uses flat `(8,12,20)` backgrounds,
and three stacked caches make every run byte-identical:

1. Segment MP4 cache — `video_automated.py:598-604` returns existing
   `seg_{i:03d}.mp4` (>100KB) without re-rendering.
2. Seedream image cache — deterministic md5(name+description+language) key,
   `seedream_generator.py:47-77,196-201`; API payload has no seed/variation
   (`seedream_generator.py:128-132`).
3. Reused inputs — `scripts/re_render_video_only.py` reuses
   `posts_data_longform.json` and existing audio; FFmpeg is deterministic.

## Goal

AI-generated Seedream art visibly appears in every segment (title card,
scroll background, no-screenshot fallback), and each pipeline run produces
fresh art so outputs are no longer identical run-to-run.

## Decisions (from brainstorming)

- Placement: everywhere — title card, scroll background, and fallback.
- Freshness: fresh art every run (accept WaveSpeed API cost per run).
- Approach: pre-generation pass storing `project['bg_image']`, mirroring the
  existing `audio_path` / `screenshot_path` pattern. Renderers consume it
  optionally and fall back to the flat look.
- On Seedream failure: fall back to current flat rendering; never abort the
  pipeline for art.
- Text readability: dark scrim over art under all drawn text.

## Architecture

### 1. `SeedreamGenerator` changes (`services/seedream_generator.py`)

- `_build_prompt()` appends a per-call variation token (randomly chosen
  composition/mood phrase, e.g. "wide orbital camera drift, teal-dominant
  palette") so each run yields distinct art. If the seedream-v5 endpoint
  accepts a `seed` parameter (verified against WaveSpeed docs during
  implementation), a random seed is also added to the payload.
- `__init__` no longer raises when `wavespeed.api_key` is missing; instead it
  sets `self.enabled = False`. `generate()` raises only if called while
  disabled; callers check `enabled` first.
- `_download_image()` writes to a temp file and atomically renames into
  place, preventing truncated PNGs from killed runs.

### 2. Pre-generation pass (`components/video/video_automated.py`)

- New method `VideoSuiteAutomated._generate_backgrounds()`: for each project,
  if `self.seedream_generator.enabled`, call
  `generate(project, force_refresh=True)` and set
  `project['bg_image'] = str(path)`. On any exception: log warning, set
  `project['bg_image'] = None`, continue.
- Called at the top of `assemble_longform_video()` (line 1333) before segment
  rendering. Sets `self._fresh_backgrounds = True` when at least one image
  was regenerated.
- `assemble_shorts()` and `scripts/re_render_video_only.py` benefit
  automatically because they share `_render_segment_ffmpeg`.

### 3. Renderer changes (`components/video/video_automated.py`)

- `_render_title_card_image(project, bg_path=None)` (line 308): when
  `bg_path` given, open the art, cover-crop to 1920x1080, apply a ~55% black
  scrim, and draw all existing text/pills/stats on top. Skip the flat fill
  and the grid overlay (noisy over art). Without `bg_path`: unchanged.
- `_render_github_scroll_ffmpeg(screenshot_path, output_path, duration,
  bg_path=None)` (line 422): when `bg_path` given, the base frame is the art
  (cover-cropped to 1920x1080, darkened ~40%) instead of
  `Image.new('RGB', (W,H), BG)`. Visible during the 2s zoom-in/out phases.
  Without `bg_path`: unchanged.
- `_render_segment_ffmpeg(project, i, audio_path, force=False)` (line 586):
  passes `project.get('bg_image')` into both helpers. When no screenshot
  exists, scrolls/pans across the Seedream image itself instead of the
  current generated fallback.
- Segment cache (lines 598-604): skipped when `force=True` or when
  `self._fresh_backgrounds` is True, so fresh art always reaches the output.
  Otherwise unchanged.

### 4. `scripts/re_render_video_only.py`

- Regenerates backgrounds (fresh art) before rendering and passes a force
  flag so `_render_segment_ffmpeg` bypasses the segment cache — fixing the
  current no-op re-render bug.

## Data flow

```
posts_data_longform.json
  -> _generate_backgrounds()        # one Seedream image per project, fresh per run
       project['bg_image'] = path | None
  -> _render_segment_ffmpeg(project, i, audio_path)
       segment cache check (skipped if fresh backgrounds)
       -> _render_title_card_image(project, bg_path)
       -> _render_github_scroll_ffmpeg(screenshot | bg_image, ..., bg_path)
  -> assemble_longform_video() concatenation (unchanged)
```

## Error handling

- Per-project isolation: Seedream failure -> warn, `bg_image=None`, segment
  renders with the current flat look. Pipeline never aborts on art failure.
- Missing API key: `enabled=False`, `_generate_backgrounds()` skips silently;
  pipeline behaves exactly as today.
- Atomic image writes prevent corrupt cached PNGs.

## Testing

No test framework in this repo; verification is script-based (matching
`scripts/test_audio_setup.py` practice).

1. `scratch/test_seedream_bg.py`:
   - Render one segment twice with a local stub background image (no API
     call); assert output MP4 hashes differ from the pre-change render.
   - Render once with `bg_image=None`; assert the flat fallback path still
     works.
   - Call `_build_prompt()` twice; assert variation tokens differ.
2. One live end-to-end run on a single project with the real WaveSpeed API;
   manually inspect the title card and zoom frames before any full run.

## Out of scope

- Removing the dead MiniMax code paths (`core/pipeline.py:169`,
  `utils/check_task_status.py:7`, `generate_minimax_enhancement`).
- The Gemini image cache (`services/gemini_image_generator.py:101-103`).
- Wiring image generation through the SOLID DI layer.
