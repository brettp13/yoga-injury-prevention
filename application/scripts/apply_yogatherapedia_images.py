#!/usr/bin/env python3
"""
Apply Yogatherapedia images to YogaPose rows.

Copies images into static/img/yogaposes and updates the image field.
Poses not in the Yogatherapedia manifest get an empty image.

Run inside the webapp container:
  cd /opt/yip && python3 scripts/apply_yogatherapedia_images.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import django

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'yip.settings')
django.setup()

from yogaposes.models import YogaPose  # noqa: E402


def main() -> int:
    manifest_path = Path('/opt/yip/data/yogatherapedia_poses/manifest.json')
    if not manifest_path.exists():
        manifest_path = PROJECT_ROOT / 'data' / 'yogatherapedia_poses' / 'manifest.json'
    if not manifest_path.exists():
        print(f'Manifest not found: {manifest_path}')
        return 1

    data_dir = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    by_name = {p['sanskrit_name']: p for p in manifest.get('poses', [])}

    image_dest = PROJECT_ROOT / 'static' / 'img' / 'yogaposes'
    image_dest.mkdir(parents=True, exist_ok=True)

    updated = 0
    cleared = 0
    for pose in YogaPose.objects.all():
        entry = by_name.get(pose.sanskrit_name)
        if not entry:
            if pose.image:
                pose.image = ''
                pose.save(update_fields=['image'])
                cleared += 1
            continue

        src = data_dir / entry['local_image']
        if not src.exists():
            print(f'Missing file for {pose.sanskrit_name}: {src}')
            continue

        dest_name = src.name
        dest = image_dest / dest_name
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dest)

        new_field = f'static/img/yogaposes/{dest_name}'
        if pose.image.name != new_field:
            pose.image = new_field
            pose.save(update_fields=['image'])
        updated += 1

    print(f'Updated images: {updated}')
    print(f'Cleared (no Yogatherapedia image): {cleared}')
    print(
        f'With image: {YogaPose.objects.exclude(image="").count()}, '
        f'without: {YogaPose.objects.filter(image="").count()}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
