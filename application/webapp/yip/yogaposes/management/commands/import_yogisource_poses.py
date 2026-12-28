"""
Load scraped YogiSource pose articles into the YogaPose table.

Expects manifest.json + images/ produced by application/scripts/scrape_yogisource_poses.py
(default location: webapp/yip/data/yogisource_poses/).

Usage:
  python manage.py import_yogisource_poses
  python manage.py import_yogisource_poses --clear
"""

import json
import re
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from yogaposes.models import YogaPose


def clean_info_html(raw_html: str) -> str:
    """Strip YogiSource page chrome and keep the article body."""
    html = raw_html or ''
    html = re.sub(
        r'^.*?YogiSource\.com Staff\s*<br>\s*&copy;Yoga People, LLC \d+\s*<br><br>\s*',
        '',
        html,
        count=1,
        flags=re.I | re.S,
    )
    html = re.sub(
        r'^.*?&copy;Yoga People, LLC \d+\s*<br><br>\s*',
        '',
        html,
        count=1,
        flags=re.I | re.S,
    )
    html = re.sub(r'</td>\s*</tr>.*$', '', html, flags=re.I | re.S)
    html = re.sub(r'<img src=""[^>]*>', '', html, flags=re.I)
    return html.strip()


class Command(BaseCommand):
    help = 'Import yoga poses from the YogiSource scrape manifest'

    def add_arguments(self, parser):
        parser.add_argument(
            '--manifest',
            default='',
            help='Path to manifest.json (default: BASE_DIR/data/yogisource_poses/manifest.json)',
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Delete existing YogaPose rows before importing',
        )
        parser.add_argument(
            '--skip-existing',
            action='store_true',
            help='Skip poses whose sanskrit_name already exists',
        )

    def handle(self, *args, **options):
        if options['manifest']:
            manifest_path = Path(options['manifest'])
        else:
            manifest_path = Path(settings.BASE_DIR) / 'data' / 'yogisource_poses' / 'manifest.json'

        if not manifest_path.exists():
            self.stderr.write(self.style.ERROR(f'Manifest not found: {manifest_path}'))
            return

        data_dir = manifest_path.parent
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        poses = manifest.get('poses', [])

        if options['clear']:
            deleted, _ = YogaPose.objects.all().delete()
            self.stdout.write(f'Cleared {deleted} existing pose(s)')

        created = 0
        skipped = 0
        errors = 0

        for entry in poses:
            sanskrit = entry.get('sanskrit_name', '').strip()
            english = entry.get('english_name', '').strip()
            if not sanskrit:
                self.stderr.write('Skipping entry with no sanskrit_name')
                errors += 1
                continue

            if options['skip_existing'] and YogaPose.objects.filter(sanskrit_name=sanskrit).exists():
                skipped += 1
                continue

            image_rel = entry.get('local_image', '')
            image_path = data_dir / image_rel
            if not image_path.exists():
                self.stderr.write(self.style.WARNING(
                    f'Missing image for {sanskrit}: {image_path}'
                ))
                errors += 1
                continue

            info = clean_info_html(entry.get('info_html', ''))
            pose = YogaPose(
                sanskrit_name=sanskrit,
                english_name=english or sanskrit,
                info=info,
            )

            with image_path.open('rb') as image_file:
                pose.image.save(image_path.name, File(image_file), save=False)

            pose.save()
            created += 1
            self.stdout.write(f'  imported {sanskrit}')

        self.stdout.write(self.style.SUCCESS(
            f'Done: {created} imported, {skipped} skipped, {errors} errors '
            f'(total in DB: {YogaPose.objects.count()})'
        ))
