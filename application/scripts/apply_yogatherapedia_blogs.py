#!/usr/bin/env python3
"""
Import Yogatherapedia blog posts into Author + BlogPost models.

Replaces existing blog posts/authors with the scraped set (idempotent wipe+reload).

Run inside the webapp container:
  cd /opt/yip && python3 scripts/apply_yogatherapedia_blogs.py
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import django

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'yip.settings')
django.setup()

from django.utils import timezone  # noqa: E402
from blogs.models import Author, BlogPost  # noqa: E402


def parse_dt(value: str | None):
    if not value:
        return timezone.now()
    # WP: 2025-02-15T21:07:54
    try:
        dt = datetime.strptime(value[:19], '%Y-%m-%dT%H:%M:%S')
    except ValueError:
        return timezone.now()
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def main() -> int:
    manifest_path = Path('/opt/yip/data/yogatherapedia_blogs/manifest.json')
    if not manifest_path.exists():
        manifest_path = PROJECT_ROOT / 'data' / 'yogatherapedia_blogs' / 'manifest.json'
    if not manifest_path.exists():
        print(f'Manifest not found: {manifest_path}')
        return 1

    data_dir = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    posts = manifest.get('posts') or []

    image_dest = PROJECT_ROOT / 'static' / 'img' / 'blog_posts'
    image_dest.mkdir(parents=True, exist_ok=True)

    # Fresh import — blog DB was empty in prod; keep it a clean mirror
    deleted_posts = BlogPost.objects.count()
    deleted_authors = Author.objects.count()
    BlogPost.objects.all().delete()
    Author.objects.all().delete()
    print(f'Cleared {deleted_posts} posts, {deleted_authors} authors')

    authors: dict[str, Author] = {}
    created = 0
    for entry in posts:
        key = (entry.get('author_full') or '').strip().lower()
        if key not in authors:
            author = Author.objects.create(
                first_name=(entry.get('author_first') or '')[:20] or None,
                last_name=(entry.get('author_last') or '')[:28] or None,
            )
            authors[key] = author

        author = authors[key]
        image_field = ''
        local = entry.get('local_image')
        if local:
            src = data_dir / 'images' / local
            if src.exists():
                dest = image_dest / local
                if not dest.exists() or dest.stat().st_size != src.stat().st_size:
                    shutil.copy2(src, dest)
                image_field = f'static/img/blog_posts/{local}'
            else:
                print(f'Missing image file: {src}')

        post = BlogPost(
            title=(entry.get('title') or '')[:100] or None,
            body=entry.get('body') or '',
            author=author,
            image=image_field,
        )
        post.save()

        created_dt = parse_dt(entry.get('date'))
        modified_dt = parse_dt(entry.get('modified') or entry.get('date'))
        BlogPost.objects.filter(pk=post.pk).update(
            created=created_dt,
            updated=modified_dt,
        )
        created += 1
        print(f'+ {post.title} ({author.first_name} {author.last_name})')

    print(f'Imported {created} posts, {len(authors)} authors')
    print(f'DB totals: posts={BlogPost.objects.count()} authors={Author.objects.count()}')
    print(
        f'With image: {BlogPost.objects.exclude(image="").count()}, '
        f'without: {BlogPost.objects.filter(image="").count()}'
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
