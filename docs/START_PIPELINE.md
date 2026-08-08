# Pipeline Command - Quick Start

## Running the Full Pipeline

### Simple Command
```bash
python run_full_pipeline.py
```

This will:
1. Discover repos via Exa → `github_urls.txt`
2. Generate narration scripts → `posts_data.json`
3. Render videos + content via `video_automated.py` → `deliveries/MM-DD/`

## What the Pipeline Does

**Step 1: Discovery** (`discovery/exa_discovery.py`)
- Searches for trending open-source repos via Exa API
- Writes URLs to `github_urls.txt`

**Step 2: Script Generation** (`auto_script_generator.py`)
- Fetches repo data and READMEs from GitHub API
- Generates AI narration scripts → `posts_data.json`

**Step 3: Video + Content** (`components/video/video_automated.py`)
- Generates Seedream background images (per segment, fresh each run)
- Renders title cards and scroll animations via FFmpeg + Pillow
- Creates intro, segments, transitions
- Builds YouTube Shorts and Deep Dives
- Produces content suite (Medium, Reddit, newsletter)
- All output → `deliveries/MM-DD/`

## Prerequisites

1. **Input file exists:** `github_urls.txt` with GitHub URLs (one per line)
2. **Dependencies installed:** Python packages (Pillow, requests, gTTS, anthropic, etc.)
3. **Config:** `config.json` with API keys (wavespeed, minimax, hume_ai, anthropic)

## Re-render Only (Skip Discovery + Scripts)

If you already have `posts_data_longform.json` with audio paths and just want to re-render video:

```bash
python scripts/re_render_video_only.py
```

## Complete Example

```bash
# 1. Run full pipeline
python run_full_pipeline.py

# 2. Find output
ls deliveries/$(date +%m-%d)/
```
