#!/usr/bin/env python3
"""
Fetch medical-condition images from Yogatherapedia WP media API and map them
onto Condition.image_one.

Usage (local):
  python3 application/scripts/fetch_yogatherapedia_condition_images.py

Apply into DB (in webapp container):
  cd /opt/yip && python3 scripts/apply_yogatherapedia_condition_images.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / 'application' / 'data' / 'yogatherapedia_conditions'
IMAGE_DIR = OUT_DIR / 'images'
MEDIA_API = 'https://yogatherapedia.org/wp-json/wp/v2/media'

# Condition name -> extra search aliases (normalized later)
ALIASES = {
    'Abdominal Hernia': ['hernia abdominal', 'hernia'],
    'Hernia (abdominal)': ['hernia abdominal', 'abdominal hernia'],
    'After Breast Cancer Surgery': ['breast cancer'],
    'Arthritis (facet), Facet Syndrome': ['facet syndrome', 'facet arthritis'],
    'Facet Arthritis': ['facet syndrome', 'facet arthritis'],
    'Facet Syndrome': ['facet syndrome'],
    'Asthma': ['asthma one form of copd', 'asthma'],
    'Asthma, one form of COPD': ['asthma one form of copd', 'asthma'],
    'Cervical Herniated Disc': ['herniated cervical disc', 'hernia cervical disc'],
    'Herniated Cervical Disc': ['herniated cervical disc', 'hernia cervical disc'],
    'Coronary Artery Disease': ['coronary arterial disease', 'coronary artery disease'],
    'Coronary Arterial Disease': ['coronary arterial disease'],
    'Diabetes Mellitis': ['diabetes mellitus', 'diabetes mellitis', 'diabetes'],
    'GERD': ['gerd'],
    'GERD - Gastroesophageal Reflux Disease.': ['gerd gastroesophageal reflux disease', 'gerd'],
    'Herniated Lumbar Disc': ['herniated lumbar disc'],
    'Herniated Lumbar Intervertebral Disc(s)': ['herniated lumbar disc', 'herniated lumbar intervertebral'],
    'Herniated Lumbar Nucleus Pulposus': ['herniated lumbar disc', 'herniated lumbar nucleus'],
    'Knee Arthritis': ['arthritis knee'],
    'Quadratus Lumborum Soasm': ['quadratus lumborum spasm', 'quadratus lumborum'],
    'Restless Leg Syndrome': ['restless legs syndrome', 'restless leg syndrome'],
    'Sacroiliac Joint Derangement': [
        'sacroiliac joint derangement',
        'sacriiliac joint derangement',  # typo on Yogatherapedia
        'si derangement sacroiliac joint derangement',
    ],
    'SI Derangement, Sacroiliac Joint Derangement': [
        'si derangement sacroiliac joint derangement',
        'sacroiliac joint derangement',
        'sacriiliac joint derangement',
    ],
    'Spondylolisthesis (anterolisthesis)': ['spondylolisthesis', 'anterolisthesis'],
    'Spondylolisthesis(retrolisthesis)': ['spondylolisthesis', 'retrolisthesis'],
    'Spinal Fracture (anterior vertebral body, wedge fracture)': ['spinal fracture'],
    'Spinal Fracture (vertebral body), Compression Fracture': [
        'spinal fracture vertebral body compression fracture',
        'spinal fracture',
        'compression fracture',
    ],
    'Pregnancy (second and third trimesters)': ['pregnancy second and third trimesters', 'pregnancy'],
    'Thoracic outlet Syndrome': ['thoracic outlet syndrome'],
    'Thoracic Outlet Syndrome': ['thoracic outlet syndrome'],
    'Nosebleed': ['nosebleed', 'epistaxis'],
    'Lasik Surgery': ['lasik surgery', 'lasik'],
    'Torn Abductors': ['torn abductors', 'torn abductor'],
    'Torn Adductor': ['torn adductor'],
    'Torn Hamstring': ['torn hamstring'],
}


def norm(s: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', (s or '').lower())


def fetch_media_library() -> list[dict]:
    items: list[dict] = []
    for page in range(1, 100):
        url = f'{MEDIA_API}?per_page=100&page={page}'
        result = subprocess.run(
            ['curl', '-fsSL', '-A', 'Mozilla/5.0 (compatible; YIP-image-fetch/1.0)', url],
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            break
        batch = json.loads(result.stdout.decode('utf-8'))
        if not batch:
            break
        items.extend(batch)
        print(f'Media page {page}: {len(batch)} (total {len(items)})')
        if len(batch) < 100:
            break
        time.sleep(0.1)
    return items


def is_pose_image(stem: str, slug: str, title: str) -> bool:
    blob = norm(f'{stem} {slug} {title}')
    # Pose files almost always contain "asana" or are known pose stems
    if 'asana' in blob:
        return True
    pose_tokens = (
        'tadasana', 'balasana', 'savasana', 'sukhasana', 'vrksasana', 'halasana',
        'ustrasana', 'uttanasana', 'virabhadra', 'svanasana', 'namaskar', 'padmasana',
    )
    return any(t in blob for t in pose_tokens)


def media_index(items: list[dict]) -> list[dict]:
    indexed = []
    for it in items:
        src = it.get('source_url') or ''
        mime = it.get('mime_type') or ''
        if not src or not mime.startswith('image/') or mime == 'image/svg+xml':
            continue
        fname = src.rsplit('/', 1)[-1]
        stem = re.sub(r'-\d+x\d+$', '', fname.rsplit('.', 1)[0])
        slug = it.get('slug') or ''
        title = (it.get('title') or {}).get('rendered', '')
        if is_pose_image(stem, slug, title):
            continue
        keys = {norm(stem), norm(slug), norm(title)}
        keys.discard('')
        indexed.append({
            'src': src,
            'fname': fname,
            'stem': stem,
            'mime': mime,
            'keys': keys,
        })
    return indexed


def condition_keys(name: str) -> list[str]:
    keys: list[str] = []

    def add(s: str) -> None:
        n = norm(s)
        if n and n not in keys:
            keys.append(n)

    add(name)
    for part in re.split(r'[,/]', name):
        add(part.strip())
    add(re.sub(r'\s*\([^)]*\)', '', name))
    add(re.split(r'\s+-\s+', name)[0].rstrip('.'))
    for alias in ALIASES.get(name, []):
        add(alias)
    return keys


def score_match(pk: str, mk: str) -> int:
    if not pk or not mk:
        return 0
    if pk == mk:
        return 100
    if len(pk) >= 6 and pk in mk:
        return 80 - (len(mk) - len(pk))
    if len(mk) >= 6 and mk in pk:
        return 70 - (len(pk) - len(mk))
    return 0


def pick_media(name: str, indexed: list[dict], used: set[str]) -> dict | None:
    best = None
    best_score = 0
    for pk in condition_keys(name):
        for item in indexed:
            for mk in item['keys']:
                sc = score_match(pk, mk)
                if sc <= 0:
                    continue
                if item['mime'] == 'image/png':
                    sc += 2
                elif 'jpeg' in item['mime'] or 'jpg' in item['mime']:
                    sc += 1
                if item['src'] in used:
                    sc -= 3
                if pk == condition_keys(name)[0] and mk == pk:
                    sc += 20
                if sc > best_score:
                    best_score = sc
                    best = item
    if best and best_score >= 70:
        return best
    return None


def download(url: str, dest: Path) -> bool:
    result = subprocess.run(
        ['curl', '-fsSL', '-A', 'Mozilla/5.0 (compatible; YIP-image-fetch/1.0)',
         '-o', str(dest), url],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0 and dest.exists() and dest.stat().st_size > 0


def load_condition_names() -> list[str]:
    """Prefer snapshot file for local runs; fall back to live DB."""
    snapshot = OUT_DIR / 'condition_names.json'
    if snapshot.exists():
        return json.loads(snapshot.read_text(encoding='utf-8'))
    try:
        project = REPO_ROOT / 'application'
        if str(project) not in sys.path:
            sys.path.insert(0, str(project))
        os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'yip.settings')
        import django
        django.setup()
        from conditions.models import Condition
        return list(Condition.objects.order_by('name').values_list('name', flat=True))
    except Exception as exc:
        raise SystemExit(f'No condition names available: {exc}')


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    names = load_condition_names()
    (OUT_DIR / 'condition_names.json').write_text(json.dumps(names, indent=2) + '\n', encoding='utf-8')
    print(f'Conditions: {len(names)}')

    print('Fetching media library...')
    items = fetch_media_library()
    indexed = media_index(items)
    print(f'Indexed non-pose images: {len(indexed)}')
    (OUT_DIR / 'media_api.json').write_text(json.dumps(items, indent=2) + '\n', encoding='utf-8')

    found: list[dict] = []
    missing: list[str] = []
    used: set[str] = set()

    for name in names:
        match = pick_media(name, indexed, used)
        if not match:
            print(f'MISS {name}')
            missing.append(name)
            continue
        dest_name = match['fname'].replace('/', '_')
        dest = IMAGE_DIR / dest_name
        if not dest.exists() or dest.stat().st_size == 0:
            if not download(match['src'], dest):
                print(f'FAIL {name} <- {match["src"]}')
                missing.append(name)
                continue
        used.add(match['src'])
        print(f'OK   {name} -> {dest_name}')
        found.append({
            'condition_name': name,
            'source_url': match['src'],
            'local_image': f'images/{dest_name}',
            'matched_stem': match['stem'],
        })
        time.sleep(0.03)

    manifest = {
        'source': MEDIA_API,
        'found_count': len(found),
        'missing_count': len(missing),
        'conditions': found,
        'missing': missing,
    }
    (OUT_DIR / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'\nFound {len(found)}/{len(names)}. Missing: {len(missing)}')
    for name in missing:
        print(f'  - {name}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
