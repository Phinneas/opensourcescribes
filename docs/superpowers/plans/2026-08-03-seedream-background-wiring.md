# Seedream Background Wiring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the existing (but never-called) `SeedreamGenerator` into the FFmpeg render path so every segment gets fresh AI-generated background art each pipeline run, ending byte-identical outputs.

**Architecture:** Pre-generation pass stores `project['bg_image']` (mirroring the existing `audio_path`/`screenshot_path` pattern). The three render helpers in `components/video/video_automated.py` accept an optional background path and fall back to the current flat `(8,12,20)` look when absent. Spec: `docs/superpowers/specs/2026-08-03-seedream-background-wiring-design.md`.

**Tech Stack:** Python 3, Pillow (PIL), FFmpeg subprocess, `requests` (WaveSpeedAI Seedream API). No test framework in repo — verification via `scratch/test_seedream_bg.py` run with `python3`.

## Global Constraints

- Follow the spec exactly: fresh art every run (`force_refresh=True`), per-project failure isolation, flat-look fallback, ~55% scrim on title card, ~40% darkening on scroll background.
- Do NOT add a `seed` field to the WaveSpeed payload — support is unverified; freshness comes from the prompt variation token only.
- Never let art generation abort the pipeline: all Seedream failures are caught, logged, and degrade to the flat look.
- This repo has no pytest. Tests are assert-based functions in `scratch/test_seedream_bg.py`, run with `python3 scratch/test_seedream_bg.py`.
- **Git commits require explicit user approval in this session.** Commit steps below are batched — confirm with the user before running any `git commit`.
- Project root on disk: `/Users/chesterbeard/CascadeProjects/opensourcescribes`. `OUTPUT_FOLDER` is defined in `components/video/video_automated.py` (module-level constant).

---

### Task 1: SeedreamGenerator — enabled flag, prompt variation, atomic download

**Files:**
- Modify: `services/seedream_generator.py` (`__init__` lines 29-45, `_build_prompt` lines 79-111, `_download_image` lines 170-183, `generate` lines 185-241)
- Test: `scratch/test_seedream_bg.py` (created here, grown in later tasks)

**Interfaces:**
- Consumes: nothing from other tasks.
- Produces:
  - `SeedreamGenerator.enabled: bool` — False when `wavespeed.api_key` missing (no more `ValueError`).
  - `SeedreamGenerator._build_prompt(project: Dict, variation: str = "") -> str`
  - `SeedreamGenerator.VARIATIONS: list[str]`

- [ ] **Step 1: Write the failing tests**

Create `scratch/test_seedream_bg.py`:

```python
#!/usr/bin/env python3
"""Verification for Seedream background wiring. Run: python3 scratch/test_seedream_bg.py"""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.seedream_generator import SeedreamGenerator

PASS = []

def check(name, cond):
    assert cond, f"FAIL: {name}"
    PASS.append(name)
    print(f"  ✓ {name}")

def test_disabled_without_key():
    gen = SeedreamGenerator(config={"wavespeed": {}})
    check("generator disabled without api key (no exception)", gen.enabled is False)

def test_prompt_variation():
    gen = SeedreamGenerator(config={"wavespeed": {"api_key": "dummy"}})
    project = {"name": "demo", "description": "d", "language": "Python", "topics": []}
    p1 = gen._build_prompt(project, "wide orbital camera drift, teal-dominant palette")
    p2 = gen._build_prompt(project, "minimal sparse node constellation, electric blue haze")
    check("prompt includes variation token", "wide orbital camera drift" in p1)
    check("different variation -> different prompt", p1 != p2)

if __name__ == "__main__":
    test_disabled_without_key()
    test_prompt_variation()
    print(f"\n{len(PASS)} checks passed")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 scratch/test_seedream_bg.py`
Expected: FAIL — `ValueError: wavespeed.api_key not found in config.json` raised by the first test (current `__init__` raises on missing key), and `_build_prompt()` takes no `variation` argument.

- [ ] **Step 3: Implement the changes in `services/seedream_generator.py`**

Add `import random` to the imports at the top of the file.

Replace the `__init__` body (lines 36-45) so a missing key degrades instead of raising:

```python
        ws = self.config.get('wavespeed', {})
        self.api_key = ws.get('api_key')
        self.enabled = bool(self.api_key)
        if not self.enabled:
            print("  Seedream: no wavespeed.api_key — background generation disabled")

        api_base = ws.get('api_base', 'https://api.wavespeed.ai/api/v3')
        self.model = ws.get('seedream_model', 'bytedance/seedream-v5.0-lite')
        self.API_ENDPOINT = f"{api_base}/{self.model}"
        self.output_dir = Path(ws.get('output_dir', 'assets/wavespeed'))
        self.output_dir.mkdir(parents=True, exist_ok=True)
```

Add a class attribute right below `MAX_POLL_ATTEMPTS = 20` (line 27):

```python
    # Per-call prompt variation tokens — ensures fresh, distinct art each run
    VARIATIONS = [
        "wide orbital camera drift, teal-dominant palette",
        "top-down isometric grid perspective, violet accents",
        "extreme depth of field, cyan rim lighting",
        "slow diagonal light sweep, magenta highlights",
        "dense particle field foreground, indigo backdrop",
        "minimal sparse node constellation, electric blue haze",
    ]
```

Change the `_build_prompt` signature (line 79) to accept a variation and append it. Replace the signature line and the prompt return block:

```python
    def _build_prompt(self, project: Dict, variation: str = "") -> str:
```

and at the end of the method, change `return prompt` to:

```python
        if variation:
            prompt = f"{prompt} {variation}."

        return prompt
```

In `generate()` (line 185), add a disabled guard at the top of the method and use a random variation when building the prompt. Replace the first lines of the method body:

```python
        if not self.enabled:
            raise RuntimeError("SeedreamGenerator is disabled (no wavespeed.api_key)")

        cache_path = self._get_cache_path(project)
```

and replace `prompt = self._build_prompt(project)` with:

```python
            # Build prompt with a per-call variation so every run yields fresh art
            prompt = self._build_prompt(project, random.choice(self.VARIATIONS))
```

Make `_download_image` atomic — replace the method body (lines 177-183) with:

```python
        response = requests.get(image_url, stream=True)
        response.raise_for_status()

        tmp_path = output_path.with_suffix('.tmp')
        with open(tmp_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        os.replace(tmp_path, output_path)
```

(`os` is already imported at line 10.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 scratch/test_seedream_bg.py`
Expected: `2 checks passed`

- [ ] **Step 5: Commit (with user approval)**

```bash
git add services/seedream_generator.py scratch/test_seedream_bg.py
git commit -m "feat(seedream): degrade without api key, per-run prompt variation, atomic download"
```

---

### Task 2: Title card uses background art

**Files:**
- Modify: `components/video/video_automated.py` (`_render_title_card_image` lines 308-420; add module-level `_cover_crop` helper near the top-level functions)
- Test: `scratch/test_seedream_bg.py` (append)

**Interfaces:**
- Consumes: nothing from Task 1 (uses a local stub image, no API).
- Produces:
  - `_cover_crop(img: Image.Image, W: int, H: int) -> Image.Image` — module-level helper in `video_automated.py`, reused by Task 3.
  - `_render_title_card_image(self, project: dict, bg_path: Optional[str] = None) -> Path`

- [ ] **Step 1: Write the failing test**

Append to `scratch/test_seedream_bg.py`:

```python
import os
from PIL import Image

STUB = Path(__file__).parent / "stub_bg.png"

def make_stub():
    if not STUB.exists():
        Image.new('RGB', (1920, 1080), (200, 30, 30)).save(STUB)

def test_title_card_uses_bg():
    from components.video.video_automated import VideoSuiteAutomated
    make_stub()
    suite = VideoSuiteAutomated()
    project = {
        "id": "test_bg_card", "name": "test/bg", "description": "demo project",
        "stars": 1200, "forks": 45, "language": "Python", "topics": ["ai"],
    }
    flat = suite._render_title_card_image(project)
    art = suite._render_title_card_image(project, str(STUB))
    check("title card files exist", flat.exists() and art.exists())
    h1 = hashlib.md5(flat.read_bytes()).hexdigest()
    h2 = hashlib.md5(art.read_bytes()).hexdigest()
    check("title card with bg differs from flat", h1 != h2)
```

and add `test_title_card_uses_bg()` to the `__main__` block.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scratch/test_seedream_bg.py`
Expected: FAIL — `TypeError: _render_title_card_image() takes 2 positional arguments but 3 were given`.

- [ ] **Step 3: Implement**

In `components/video/video_automated.py`, add a module-level helper (place it just above `class VideoSuiteAutomated`, after the imports/constants):

```python
def _cover_crop(img, W: int, H: int):
    """Resize to cover WxH and center-crop. Used for Seedream background art."""
    from PIL import Image as _Image  # Pillow already a hard dep of this module
    scale = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * scale) + 1, int(img.height * scale) + 1),
                     _Image.LANCZOS)
    left = (img.width - W) // 2
    top = (img.height - H) // 2
    return img.crop((left, top, left + W, top + H))
```

Change the signature at line 308:

```python
    def _render_title_card_image(self, project: dict, bg_path: str = None) -> Path:
```

Replace the canvas creation (lines 321-333) — the flat fill and grid become conditional on having no art:

```python
        use_art = bool(bg_path) and os.path.exists(str(bg_path))
        if use_art:
            art = _cover_crop(Image.open(str(bg_path)).convert('RGB'), W, H)
            # 55% black scrim so drawn text stays readable
            img = Image.blend(art, Image.new('RGB', (W, H), (0, 0, 0)), 0.55)
        else:
            img = Image.new('RGB', (W, H), BG)
        draw = ImageDraw.Draw(img)

        # Subtle grid (flat background only — noisy over art)
        if not use_art:
            grid = (*TEAL, 15)
            overlay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(overlay)
            for x in range(0, W, 60):
                od.line([(x, 0), (x, H)], fill=grid, width=1)
            for y in range(0, H, 60):
                od.line([(0, y), (W, y)], fill=grid, width=1)
            img.paste(Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB'))
            draw = ImageDraw.Draw(img)
```

Everything below (top bar, corner accents, fonts, text, pills, save) stays unchanged.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 scratch/test_seedream_bg.py`
Expected: `4 checks passed`

- [ ] **Step 5: Commit (with user approval)**

```bash
git add components/video/video_automated.py scratch/test_seedream_bg.py
git commit -m "feat(video): title card renders over Seedream art with readability scrim"
```

---

### Task 3: Scroll animation uses background art

**Files:**
- Modify: `components/video/video_automated.py` (`_render_github_scroll_ffmpeg` lines 422-506)
- Test: `scratch/test_seedream_bg.py` (append)

**Interfaces:**
- Consumes: `_cover_crop(img, W, H)` from Task 2.
- Produces: `_render_github_scroll_ffmpeg(self, screenshot_path: str, output_path: Path, duration: float = 38.0, bg_path: str = None)`

- [ ] **Step 1: Write the failing test**

Append to `scratch/test_seedream_bg.py`:

```python
def test_scroll_uses_bg():
    from components.video.video_automated import VideoSuiteAutomated, OUTPUT_FOLDER
    make_stub()
    suite = VideoSuiteAutomated()
    out_flat = Path(OUTPUT_FOLDER) / "test_scroll_flat.mp4"
    out_bg = Path(OUTPUT_FOLDER) / "test_scroll_bg.mp4"
    # duration=1.0 renders only the zoom-in phase (30 frames) — background visible
    suite._render_github_scroll_ffmpeg(str(STUB), out_flat, duration=1.0)
    suite._render_github_scroll_ffmpeg(str(STUB), out_bg, duration=1.0, bg_path=str(STUB))
    check("scroll mp4s exist and non-trivial",
          out_flat.exists() and out_flat.stat().st_size > 1000
          and out_bg.exists() and out_bg.stat().st_size > 1000)
    h1 = hashlib.md5(out_flat.read_bytes()).hexdigest()
    h2 = hashlib.md5(out_bg.read_bytes()).hexdigest()
    check("scroll with bg differs from flat", h1 != h2)
```

and add `test_scroll_uses_bg()` to the `__main__` block.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scratch/test_seedream_bg.py`
Expected: FAIL — `TypeError: _render_github_scroll_ffmpeg() got an unexpected keyword argument 'bg_path'`.

- [ ] **Step 3: Implement**

Change the signature at line 422-423:

```python
    def _render_github_scroll_ffmpeg(self, screenshot_path: str,
                                      output_path: Path, duration: float = 38.0,
                                      bg_path: str = None):
```

After the existing `src = src.resize((W, scaled_h), Image.LANCZOS)` / `max_scroll = ...` lines (around line 448-449), add the pre-rendered background frame:

```python
        # Optional Seedream art as base frame (darkened 40%), visible during zoom phases
        bg_frame = None
        if bg_path and os.path.exists(str(bg_path)):
            art = _cover_crop(Image.open(str(bg_path)).convert('RGB'), W, H)
            bg_frame = Image.blend(art, Image.new('RGB', (W, H), (0, 0, 0)), 0.4)
```

Replace the per-frame canvas creation (line 481):

```python
                frame = bg_frame.copy() if bg_frame is not None else Image.new('RGB', (W, H), BG)
```

(`os` is already imported in this module.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 scratch/test_seedream_bg.py`
Expected: `6 checks passed`

- [ ] **Step 5: Commit (with user approval)**

```bash
git add components/video/video_automated.py scratch/test_seedream_bg.py
git commit -m "feat(video): scroll animation composites screenshot over Seedream art"
```

---

### Task 4: Segment wiring, pre-generation pass, cache bust

**Files:**
- Modify: `components/video/video_automated.py` (`__init__` lines 79-84, `_render_segment_ffmpeg` lines 586-604 and 606-648, `assemble_longform_video` line 1333; add `_generate_backgrounds` method)
- Test: `scratch/test_seedream_bg.py` (append)

**Interfaces:**
- Consumes: `SeedreamGenerator.enabled`, `generate(project, force_refresh=True)` (Task 1); `bg_path` params (Tasks 2-3).
- Produces:
  - `VideoSuiteAutomated._fresh_backgrounds: bool`
  - `VideoSuiteAutomated._generate_backgrounds() -> None` — sets `project['bg_image']` (str path or None) on each project
  - `_render_segment_ffmpeg(self, project: dict, i: int, audio_path: str, force: bool = False) -> Path`

- [ ] **Step 1: Write the failing test**

Append to `scratch/test_seedream_bg.py`:

```python
import subprocess as _sp

def test_segment_cache_bypass():
    from components.video.video_automated import VideoSuiteAutomated, OUTPUT_FOLDER
    make_stub()
    # 2s of silence so the segment renders fast (8s minimum duration)
    silence = Path(OUTPUT_FOLDER) / "test_silence.mp3"
    if not silence.exists():
        _sp.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                 "-t", "2", str(silence)],
                check=True, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)

    suite = VideoSuiteAutomated()
    project = {
        "id": "test_cache", "name": "test/cache", "description": "d",
        "stars": 1, "forks": 0, "language": "Python", "topics": [],
        "screenshot_path": str(STUB), "bg_image": None,
    }
    fake = Path(OUTPUT_FOLDER) / "seg_099.mp4"
    fake.write_bytes(b"\0" * 200_000)

    # Cache hit: returns the fake without rendering
    got = suite._render_segment_ffmpeg(project, 99, str(silence))
    check("segment cache hit when not forced",
          got == fake and fake.read_bytes()[:4] == b"\0\0\0\0")

    # force=True: bypasses cache, actually renders (overwrites fake with real mp4)
    got = suite._render_segment_ffmpeg(project, 99, str(silence), force=True)
    check("force=True bypasses segment cache and renders",
          got == fake and fake.read_bytes()[:4] != b"\0\0\0\0")
```

and add `test_segment_cache_bypass()` to the `__main__` block.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 scratch/test_seedream_bg.py`
Expected: FAIL — `TypeError: _render_segment_ffmpeg() got an unexpected keyword argument 'force'`.

- [ ] **Step 3: Implement**

In `__init__` (lines 79-84), make Seedream construction non-fatal and add the fresh flag:

```python
    def __init__(self):
        self.projects = []
        self.shorts_selection = []
        self.deep_dive_selection = []
        try:
            self.seedream_generator = SeedreamGenerator()
        except Exception as e:
            print(f"  Seedream init failed: {e} — backgrounds disabled")
            self.seedream_generator = None
        self._fresh_backgrounds = False
        self.video_settings = CONFIG.get('video_settings', {})
```

Add the pre-generation method (place it directly above `assemble_longform_video`):

```python
    def _generate_backgrounds(self):
        """Generate one fresh Seedream background per project for this run.

        Sets project['bg_image'] to a path string, or None on failure
        (segment then renders with the flat background). Never raises.
        """
        if not self.seedream_generator or not self.seedream_generator.enabled:
            print("  Seedream disabled — using flat backgrounds")
            return
        self._fresh_backgrounds = True
        for project in self.projects:
            try:
                path = self.seedream_generator.generate(project, force_refresh=True)
                project['bg_image'] = str(path)
                print(f"  🎨 Background ready: {project.get('name', '?')}")
            except Exception as e:
                print(f"  ⚠️  Seedream failed for {project.get('name', '?')}: {e} — flat background")
                project['bg_image'] = None
```

Change `_render_segment_ffmpeg` signature (line 586) and the cache check (lines 598-604):

```python
    def _render_segment_ffmpeg(self, project: dict, i: int, audio_path: str,
                               force: bool = False) -> Path:
```

```python
        # Check cache for existing segment (skipped when backgrounds were
        # regenerated this run or when the caller forces a re-render)
        cache_key = f"{pid}_seg_{int(audio_dur)}s"
        cached_path = Path(OUTPUT_FOLDER) / f"seg_{i:03d}.mp4"

        if (not force and not self._fresh_backgrounds
                and cached_path.exists() and cached_path.stat().st_size > 100000):
            print(f"  ♻️  Using cached segment: {cached_path.name}")
            return cached_path
```

Pass the background into the renderers. Replace `title_card = self._render_title_card_image(project)` (line 607):

```python
        bg_path = project.get('bg_image')
        title_card = self._render_title_card_image(project, bg_path)
```

Replace the screenshot/fallback branch (lines 628-648) so art is used in the scroll, and the art itself is the scroll content when no screenshot exists:

```python
        if screenshot and os.path.exists(screenshot):
            file_size = os.path.getsize(screenshot)
            print(f"      Size: {file_size} bytes ({file_size//1024}KB)")
            print(f"  📜 Scroll animation ({scroll_dur}s) using screenshot...")
            self._render_github_scroll_ffmpeg(screenshot, scroll_mp4,
                                              duration=scroll_dur, bg_path=bg_path)
        elif bg_path and os.path.exists(str(bg_path)):
            # No screenshot — pan/zoom across the Seedream art itself
            print(f"  🎨 No screenshot — animating Seedream background ({scroll_dur}s)...")
            self._render_github_scroll_ffmpeg(str(bg_path), scroll_mp4, duration=scroll_dur)
        else:
            print(f"  ⚠️  No screenshot available — creating fallback...")
            fallback_path = self._create_fallback_screenshot(project)
            if fallback_path and os.path.exists(fallback_path):
                print(f"  📜 Scroll animation ({scroll_dur}s) using fallback...")
                self._render_github_scroll_ffmpeg(fallback_path, scroll_mp4, duration=scroll_dur)
            else:
                print(f"  ⚠️  No fallback available — extending title card")
                subprocess.run([
                    'ffmpeg', '-y', '-loop', '1', '-framerate', str(FPS),
                    '-i', str(title_card),
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
                    '-t', str(scroll_dur), '-r', str(FPS),
                    '-vf', 'scale=1920:1080,format=yuv420p',
                    str(scroll_mp4),
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
```

Hook the pre-generation pass into `assemble_longform_video` (line 1333): immediately after the method's opening lines (before any segment rendering), add:

```python
        # Fresh Seedream backgrounds for this run (sets project['bg_image'])
        self._generate_backgrounds()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 scratch/test_seedream_bg.py`
Expected: `8 checks passed`

- [ ] **Step 5: Commit (with user approval)**

```bash
git add components/video/video_automated.py scratch/test_seedream_bg.py
git commit -m "feat(video): pre-generate Seedream backgrounds per run, bust segment cache"
```

---

### Task 5: re_render_video_only.py actually re-renders

**Files:**
- Modify: `scripts/re_render_video_only.py`

**Interfaces:**
- Consumes: `_generate_backgrounds()`, `_render_segment_ffmpeg(..., force=True)` from Task 4.
- Produces: nothing new for other tasks.

- [ ] **Step 1: Make the edits**

In `scripts/re_render_video_only.py`, after `suite.projects = projects` (line 29) add background regeneration, and change the render call (line 43) to force:

```python
    # Create video suite instance
    suite = VideoSuiteAutomated()
    suite.projects = projects

    # Fresh Seedream backgrounds so this re-render is visibly different
    suite._generate_backgrounds()
```

```python
        print(f"\n📹 Rendering segment {i+1}/{len(projects)}: {project['name']}")
        suite._render_segment_ffmpeg(project, i, audio_path, force=True)
```

- [ ] **Step 2: Verify**

Run: `python3 -c "import ast; ast.parse(open('scripts/re_render_video_only.py').read())"`
Expected: no output (valid syntax). Then run the full verification suite:

Run: `python3 scratch/test_seedream_bg.py`
Expected: `8 checks passed`

- [ ] **Step 3: Commit (with user approval)**

```bash
git add scripts/re_render_video_only.py
git commit -m "fix(scripts): re_render_video_only regenerates backgrounds and forces re-render"
```

---

### Task 6: Live end-to-end verification (real API)

**Files:** none modified — manual verification only.

- [ ] **Step 1: Confirm credentials**

Run: `python3 -c "import json; print(bool(json.load(open('config.json')).get('wavespeed', {}).get('api_key')))"`
Expected: `True`. If `False`, stop and tell the user `wavespeed.api_key` must be added to `config.json`.

- [ ] **Step 2: Generate one real background**

Run:
```bash
python3 -c "
from services.seedream_generator import SeedreamGenerator
g = SeedreamGenerator()
p = g.generate({'name': 'vercel/next.js', 'description': 'The React Framework', 'language': 'TypeScript', 'topics': ['react', 'nextjs']}, force_refresh=True)
print('Generated:', p)
"
```
Expected: path printed, file exists, non-trivial size. Open the PNG and eyeball it (abstract dark tech art, no text/people).

- [ ] **Step 3: Render one real segment and inspect**

Run:
```bash
python3 -c "
import json
from components.video.video_automated import VideoSuiteAutomated
projects = json.load(open('posts_data_longform.json'))[:1]
suite = VideoSuiteAutomated()
suite.projects = projects
suite._generate_backgrounds()
p = projects[0]
suite._render_segment_ffmpeg(p, 0, p.get('audio_path', ''), force=True)
print('Segment rendered')
"
```
Expected: segment renders without errors; `project['bg_image']` was set. Play `seg_000.mp4` and confirm: title card shows art behind text, zoom frames show art around the screenshot.

- [ ] **Step 4: Final commit (with user approval)**

```bash
git add -A
git commit -m "chore: verify seedream background wiring end-to-end"
```

---

## Self-Review Notes

- Spec coverage: enabled-flag degradation (Task 1), prompt variation (Task 1), atomic download (Task 1), pre-generation pass (Task 4), title card art + scrim (Task 2), scroll art (Task 3), art-as-fallback scroll (Task 4), segment cache bust (Task 4), `re_render_video_only.py` force + regeneration (Task 5), live verification (Task 6). All spec sections covered.
- Type consistency: `bg_path` is `str | None` everywhere; `_render_title_card_image(project, bg_path=None)` and `_render_github_scroll_ffmpeg(..., bg_path=None)` signatures match across Tasks 2-4; `_cover_crop(img, W, H)` defined Task 2, used Task 3; `_generate_backgrounds()` / `_fresh_backgrounds` / `force` defined Task 4, used Task 5.
- WaveSpeed `seed` param deliberately omitted (unverified); freshness via prompt variation token only.
