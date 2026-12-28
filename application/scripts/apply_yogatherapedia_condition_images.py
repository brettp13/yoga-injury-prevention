#!/usr/bin/env python3
"""
Apply Yogatherapedia condition images to Condition.image_one.

Run inside the webapp container:
  cd /opt/yip && python3 scripts/apply_yogatherapedia_condition_images.py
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

from conditions.models import Condition  # noqa: E402


def main() -> int:
    manifest_path = Path('/opt/yip/data/yogatherapedia_conditions/manifest.json')
    if not manifest_path.exists():
        manifest_path = PROJECT_ROOT / 'data' / 'yogatherapedia_conditions' / 'manifest.json'
    if not manifest_path.exists():
        print(f'Manifest not found: {manifest_path}')
        return 1

    data_dir = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    by_name = {c['condition_name']: c for c in manifest.get('conditions', [])}

    image_dest = PROJECT_ROOT / 'static' / 'img' / 'conditions'
    image_dest.mkdir(parents=True, exist_ok=True)

    updated = 0
    cleared = 0
    for condition in Condition.objects.all():
        entry = by_name.get(condition.name)
        if not entry:
            if condition.image_one:
                condition.image_one = ''
                condition.save(update_fields=['image_one'])
                cleared += 1
            continue

        src = data_dir / entry['local_image']
        if not src.exists():
            print(f'Missing file for {condition.name}: {src}')
            continue

        dest_name = src.name
        dest = image_dest / dest_name
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dest)

        new_field = f'static/img/conditions/{dest_name}'
        if not condition.image_one or condition.image_one.name != new_field:
            condition.image_one = new_field
            condition.save(update_fields=['image_one'])
        updated += 1

    print(f'Updated image_one: {updated}')
    print(f'Cleared: {cleared}')
    print(
        f'With image: {Condition.objects.exclude(image_one="").exclude(image_one__isnull=True).count()}, '
        f'without: {Condition.objects.filter(image_one="").count() + Condition.objects.filter(image_one__isnull=True).count()}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
