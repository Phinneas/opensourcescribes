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
