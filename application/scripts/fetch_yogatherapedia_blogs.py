#!/usr/bin/env python3
"""
Fetch blog posts from Yogatherapedia WordPress API and download featured images.

Writes:
  application/data/yogatherapedia_blogs/manifest.json
  application/data/yogatherapedia_blogs/images/<file>

Usage:
  python3 application/scripts/fetch_yogatherapedia_blogs.py
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / 'application' / 'data' / 'yogatherapedia_blogs'
IMAGE_DIR = OUT_DIR / 'images'
POSTS_API = 'https://yogatherapedia.org/wp-json/wp/v2/posts'


def curl_json(url: str) -> object:
    r = subprocess.run(
        ['curl', '-fsSL', '-A', 'Mozilla/5.0', '--compressed', url],
        capture_output=True,
    )
    r.check_returncode()
    return json.loads(r.stdout.decode('utf-8', 'replace'))


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return
    r = subprocess.run(
        ['curl', '-fsSL', '-A', 'Mozilla/5.0', '--compressed', '-o', str(dest), url],
        capture_output=True,
    )
    r.check_returncode()


def split_title_author(raw_title: str) -> tuple[str, str]:
    """Titles are usually 'Article Title – Guest Author'."""
    title = html.unescape(raw_title or '').strip()
    title = re.sub(r'\s+', ' ', title)
    for sep in (' – ', ' — ', ' - '):
        if sep in title:
            left, right = title.rsplit(sep, 1)
            left, right = left.strip(), right.strip()
            if left and right and len(right) <= 40:
                return left, right
    return title, 'YogaTherapedias'


def split_name(full: str) -> tuple[str, str]:
    parts = full.strip().split()
    if not parts:
        return 'Unknown', 'Author'
    if len(parts) == 1:
        return parts[0][:20], ''
    return parts[0][:20], ' '.join(parts[1:])[:28]


def featured_url(post: dict) -> str | None:
    media = (post.get('_embedded') or {}).get('wp:featuredmedia') or []
    if not media:
        return None
    return media[0].get('source_url') or None


def local_image_name(url: str, wp_id: int) -> str:
    # Keep names short: ImageField default max_length is 100
    # ("static/img/blog_posts/" is already 23 chars).
    path = urlparse(url).path
    ext = Path(path).suffix.lower() or '.jpg'
    if ext not in {'.jpg', '.jpeg', '.png', '.gif', '.webp'}:
        ext = '.jpg'
    return f'{wp_id}{ext}'


def fetch_all_posts() -> list[dict]:
    posts: list[dict] = []
    page = 1
    while True:
        url = f'{POSTS_API}?per_page=100&page={page}&_embed=1'
        try:
            batch = curl_json(url)
        except subprocess.CalledProcessError:
            break
        if not isinstance(batch, list) or not batch:
            break
        posts.extend(batch)
        print(f'page {page}: {len(batch)} posts')
        page += 1
        if page > 50:
            break
        time.sleep(0.2)
    return posts


def main() -> int:
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    posts = fetch_all_posts()
    print(f'Total posts from API: {len(posts)}')

    entries = []
    for post in posts:
        wp_id = post['id']
        raw_title = (post.get('title') or {}).get('rendered', '')
        title, author_full = split_title_author(raw_title)
        first, last = split_name(author_full)
        body = (post.get('content') or {}).get('rendered', '') or ''
        # Normalize WP spacing / empty paragraphs a bit
        body = body.strip()
        img_url = featured_url(post)
        local_image = None
        if img_url:
            local_image = local_image_name(img_url, wp_id)
            dest = IMAGE_DIR / local_image
            try:
                download(img_url, dest)
                print(f'  image OK {local_image}')
            except subprocess.CalledProcessError as e:
                print(f'  image FAIL {img_url}: {e}')
                local_image = None

        entries.append(
            {
                'wp_id': wp_id,
                'slug': post.get('slug'),
                'link': post.get('link'),
                'title': title,
                'author_full': author_full,
                'author_first': first,
                'author_last': last,
                'date': post.get('date'),
                'modified': post.get('modified'),
                'body': body,
                'featured_url': img_url,
                'local_image': local_image,
            }
        )

    # Oldest first so import order is chronological; API returns newest first
    entries.sort(key=lambda e: e.get('date') or '')

    manifest = {
        'source': 'https://yogatherapedia.org/blog-2/',
        'api': POSTS_API,
        'count': len(entries),
        'posts': entries,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / 'manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + '\n',
        encoding='utf-8',
    )
    with_img = sum(1 for e in entries if e.get('local_image'))
    print(f'Wrote {len(entries)} posts ({with_img} with images) -> {OUT_DIR}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
