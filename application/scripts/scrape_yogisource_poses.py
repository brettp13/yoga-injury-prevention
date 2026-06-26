#!/usr/bin/env python3
"""
Scrape yoga pose articles from YogiSource.com (category 144 / section 9).

Source (with permission): http://yogisource.com/ydc/enlighten/Enlighten_Category.asp?cat=144&section=9

Outputs:
  application/data/yogisource_poses/manifest.json
  application/data/yogisource_poses/images/<filename>

Usage:
  python3 application/scripts/scrape_yogisource_poses.py
"""

from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

BASE = 'http://yogisource.com'
CATEGORY_URL = f'{BASE}/ydc/enlighten/Enlighten_Category.asp?cat=144&section=9'
USER_AGENT = 'Mozilla/5.0 (compatible; YIP-scraper/1.0)'
REQUEST_DELAY_SEC = 0.4

REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = REPO_ROOT / 'application' / 'data' / 'yogisource_poses'
IMAGE_DIR = OUTPUT_DIR / 'images'


class ArticleLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._in_link = False
        self._href = ''
        self._text = ''

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        href = dict(attrs).get('href', '')
        if 'enlighten_document.asp' not in href.lower():
            return
        self._in_link = True
        self._href = href
        self._text = ''

    def handle_endtag(self, tag):
        if tag == 'a' and self._in_link:
            title = html.unescape(self._text.strip())
            if title:
                self.links.append((title, self._href))
            self._in_link = False

    def handle_data(self, data):
        if self._in_link:
            self._text += data


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read().decode('latin-1', errors='replace')


def download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as response:
        dest.write_bytes(response.read())


def normalize_article_url(href: str) -> str:
    href = html.unescape(href).replace('§ion', 'section')
    id_match = re.search(r'[?&]ID=(\d+)', href, re.I)
    if not id_match:
        raise ValueError(f'No article ID in href: {href}')

    section_match = re.search(r'[?&]section=(\d+)', href, re.I)
    section = section_match.group(1) if section_match else '9'

    return (
        f'{BASE}/ydc/enlighten/enlighten_document.asp'
        f'?ID={id_match.group(1)}&section={section}&cat=yoga%20poses'
    )


def category_page_urls() -> list[str]:
    urls = [CATEGORY_URL]
    for page in range(2, 8):
        urls.append(
            f'{BASE}/ydc/enlighten/Enlighten_Category.asp?cat=144&NextPageNumber={page}'
        )
    return urls


def collect_article_links() -> list[dict]:
    seen: set[str] = set()
    articles: list[dict] = []

    for page_url in category_page_urls():
        parser = ArticleLinkParser()
        parser.feed(fetch(page_url))
        for list_title, href in parser.links:
            article_url = normalize_article_url(href)
            key = article_url.lower()
            if key in seen:
                continue
            seen.add(key)
            articles.append({'list_title': list_title, 'url': article_url})
        time.sleep(REQUEST_DELAY_SEC)

    return articles


def extract_image_filename(page_html: str) -> str | None:
    match = re.search(r'filestorage\\CMS\\([^"\\]+)', page_html, flags=re.I)
    if match:
        return match.group(1)
    match = re.search(r'/filestorage/CMS/([^"\s>]+)', page_html, flags=re.I)
    if match:
        return match.group(1)
    return None


def extract_title(page_html: str) -> str:
    match = re.search(r'<h2>(.*?)</h2>', page_html, flags=re.I | re.S)
    if not match:
        return ''
    return html.unescape(re.sub(r'\s+', ' ', match.group(1))).strip()


def extract_body_html(page_html: str) -> str:
    match = re.search(r'<h2>.*?</h2>(.*?)(?:<form action="/ydc/enlighten/ArticleMail\.asp"|</table>)', page_html, flags=re.I | re.S)
    if not match:
        return ''
    body = match.group(1)
    body = re.sub(r'<img[^>]*filestorage\\CMS\\[^>]*>', '', body, flags=re.I)
    body = re.sub(r'<p style="text-align:\s*right;"><em>Copyright.*?</em></p>', '', body, flags=re.I | re.S)
    return body.strip()


def split_pose_names(title: str) -> tuple[str, str]:
    if ':' in title:
        left, right = title.split(':', 1)
        return left.strip(), right.strip()
    return title.strip(), title.strip()


def scrape_article(article: dict) -> dict | None:
    page_html = fetch(article['url'])
    image_filename = extract_image_filename(page_html)
    if not image_filename:
        return None

    title = extract_title(page_html) or article['list_title']
    sanskrit_name, english_name = split_pose_names(title)
    image_url = f'{BASE}/filestorage/CMS/{urllib.parse.quote(image_filename)}'
    local_image = f'images/{image_filename}'

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    image_path = IMAGE_DIR / image_filename
    if not image_path.exists():
        download(image_url, image_path)
        time.sleep(REQUEST_DELAY_SEC)
    elif image_path.stat().st_size == 0:
        download(image_url, image_path)

    return {
        'source_url': article['url'],
        'list_title': article['list_title'],
        'title': title,
        'sanskrit_name': sanskrit_name,
        'english_name': english_name,
        'image_filename': image_filename,
        'image_url': image_url,
        'local_image': local_image,
        'info_html': extract_body_html(page_html),
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    articles = collect_article_links()
    print(f'Found {len(articles)} article links')

    scraped: list[dict] = []
    skipped: list[dict] = []

    for index, article in enumerate(articles, start=1):
        print(f'[{index}/{len(articles)}] {article["list_title"]}')
        try:
            record = scrape_article(article)
        except Exception as exc:
            skipped.append({'article': article, 'error': str(exc)})
            print(f'  ERROR: {exc}')
            continue

        if record is None:
            skipped.append({'article': article, 'error': 'no pose image found'})
            print('  skipped (no image)')
            continue

        scraped.append(record)
        print(f'  saved {record["local_image"]}')

    manifest = {
        'source_category_url': CATEGORY_URL,
        'scraped_at_unix': int(time.time()),
        'article_count': len(articles),
        'pose_count': len(scraped),
        'skipped_count': len(skipped),
        'poses': scraped,
        'skipped': skipped,
    }

    manifest_path = OUTPUT_DIR / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'\nWrote {len(scraped)} poses to {manifest_path}')
    print(f'Images in {IMAGE_DIR}')


if __name__ == '__main__':
    main()
