#!/usr/bin/env python3
"""
Fetch pose images from Yogatherapedia using:
  https://yogatherapedia.org/wp-content/uploads/2025/02/{slug}.png

Slug = Sanskrit/Hindi name, lowercased, with spaces and commas removed
(plus a few fallback normalizations for parentheticals / other punctuation
/ roman numerals).

Writes images to application/data/yogatherapedia_poses/images/ and a
manifest mapping sanskrit_name -> local image path.

Usage:
  python3 application/scripts/fetch_yogatherapedia_images.py
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CANONICAL = REPO_ROOT / 'application' / 'data' / 'canonical_poses.json'
OUT_DIR = REPO_ROOT / 'application' / 'data' / 'yogatherapedia_poses'
IMAGE_DIR = OUT_DIR / 'images'
BASE = 'https://yogatherapedia.org/wp-content/uploads/2025/02'


def slug_candidates(name: str) -> list[str]:
    base = name.strip().lower()
    cands: list[str] = []

    def add(s: str) -> None:
        s = s.strip()
        if s and s not in cands:
            cands.append(s)

    # Primary rule: lowercase, spaces and commas removed
    add(re.sub(r'[\s,]+', '', base))
    # Strip other punctuation too
    add(re.sub(r'[^a-z0-9]+', '', base))
    # Drop parentheticals / trailing with-props style notes
    no_paren = re.sub(r'\s*\([^)]*\)', '', base).strip()
    no_paren = re.sub(r'\s+with props?\s*$', '', no_paren, flags=re.I).strip()
    no_paren = re.sub(r'\s+using prop\s*$', '', no_paren, flags=re.I).strip()
    add(re.sub(r'[\s,]+', '', no_paren))
    add(re.sub(r'[^a-z0-9]+', '', no_paren))
    # Drop trailing roman numerals
    no_roman = re.sub(r'\s*(iii|ii|i)\s*$', '', no_paren, flags=re.I).strip()
    add(re.sub(r'[\s,]+', '', no_roman))
    add(re.sub(r'[^a-z0-9]+', '', no_roman))
    # Comma variants: "Ardha Chandrasana, Parivrtta" -> also try reversed order
    if ',' in base:
        left, right = [x.strip() for x in base.split(',', 1)]
        add(re.sub(r'[\s,]+', '', f'{right}{left}'))
        add(re.sub(r'[^a-z0-9]+', '', f'{right} {left}'))
        add(re.sub(r'[\s,]+', '', left))
        add(re.sub(r'[^a-z0-9]+', '', left))
    return cands


def http_code(url: str) -> str:
    result = subprocess.run(
        ['curl', '-sI', '-A', 'Mozilla/5.0 (compatible; YIP-image-fetch/1.0)',
         '-o', '/dev/null', '-w', '%{http_code}', url],
        capture_output=True,
        text=True,
        check=False,
    )
    return (result.stdout or '').strip()


def download(url: str, dest: Path) -> bool:
    result = subprocess.run(
        ['curl', '-fsSL', '-A', 'Mozilla/5.0 (compatible; YIP-image-fetch/1.0)',
         '-o', str(dest), url],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0 and dest.exists() and dest.stat().st_size > 0


def main() -> int:
    poses = json.loads(CANONICAL.read_text(encoding='utf-8'))
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    found: list[dict] = []
    missing: list[str] = []

    for pose in poses:
        sanskrit = pose['sanskrit_name']
        english = pose.get('english_name', '')
        matched_slug = None
        for slug in slug_candidates(sanskrit):
            url = f'{BASE}/{slug}.png'
            if http_code(url) == '200':
                matched_slug = slug
                break
            time.sleep(0.05)

        if not matched_slug:
            print(f'MISS {sanskrit}')
            missing.append(sanskrit)
            continue

        url = f'{BASE}/{matched_slug}.png'
        # Keep unique local filenames even if slugs collide across variants
        dest_name = f'{matched_slug}.png'
        dest = IMAGE_DIR / dest_name
        if not dest.exists() or dest.stat().st_size == 0:
            if not download(url, dest):
                print(f'FAIL download {sanskrit} <- {url}')
                missing.append(sanskrit)
                continue
        print(f'OK   {sanskrit} -> {matched_slug}.png')
        found.append({
            'sanskrit_name': sanskrit,
            'english_name': english,
            'slug': matched_slug,
            'source_url': url,
            'local_image': f'images/{dest_name}',
        })
        time.sleep(0.05)

    manifest = {
        'source': BASE + '/{slug}.png',
        'found_count': len(found),
        'missing_count': len(missing),
        'poses': found,
        'missing': missing,
    }
    (OUT_DIR / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'\nFound {len(found)}/{len(poses)}. Manifest: {OUT_DIR / "manifest.json"}')
    if missing:
        print('Still missing:')
        for name in missing:
            print(f'  - {name}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
