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
    flat_project = {
        "id": "test_bg_flat", "name": "test/bg", "description": "demo project",
        "stars": 1200, "forks": 45, "language": "Python", "topics": ["ai"],
    }
    art_project = {
        "id": "test_bg_art", "name": "test/bg", "description": "demo project",
        "stars": 1200, "forks": 45, "language": "Python", "topics": ["ai"],
    }
    flat = suite._render_title_card_image(flat_project)
    art = suite._render_title_card_image(art_project, str(STUB))
    check("title card files exist", flat.exists() and art.exists())
    h1 = hashlib.md5(flat.read_bytes()).hexdigest()
    h2 = hashlib.md5(art.read_bytes()).hexdigest()
    check("title card with bg differs from flat", h1 != h2)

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

if __name__ == "__main__":
    test_disabled_without_key()
    test_prompt_variation()
    test_title_card_uses_bg()
    test_scroll_uses_bg()
    print(f"\n{len(PASS)} checks passed")
