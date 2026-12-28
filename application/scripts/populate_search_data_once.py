#!/usr/bin/env python3
"""
Import search data using the canonical pose list from Poses_and_contraindications.docx
(application/data/canonical_poses.json). YogiSource scrape supplies images/info where
names match. Conditions/contraindications/workarounds come from the spreadsheet.

Run inside the webapp container:
  cd /opt/yip && python3 scripts/populate_search_data_once.py --reset /path/to/contradictions_and_workarounds.xlsm
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from difflib import get_close_matches
from pathlib import Path

import django
import openpyxl
from django.utils.text import slugify

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'yip.settings')
django.setup()

from conditions.models import Condition  # noqa: E402
from yogaposes.models import BeneficialPoses, WorkAroundYogaPose, YogaPose  # noqa: E402


# Spreadsheet / legacy names -> canonical Word-doc Sanskrit name
SPREADSHEET_TO_CANONICAL = {
    'Janusirsasana': 'Janusirsasana',
    'Parivrtta Janusirsasana': 'Parivrtta Janusirsasana',
    'Upavistha Konasana': 'Upavista Konasana',
    'Upavista Konasana with Prop': 'Upavista Konasana using prop',
    'Upavista Konasana with prop': 'Upavista Konasana using prop',
    'Marychyasana I': 'Marichyasana I',
    'Marychyasana III': 'Marichyasana III',
    'Marichyasana': 'Marichyasana III',
    'Marichyasana III': 'Marichyasana III',
    'Marichyasana I': 'Marichyasana I',
    'Matsyendrasana': 'Ardha Matsyendrasana I',
    'Jathara Parivarthanasana': 'Jathara Parivartanasana',
    'Prasarita Padottanasana': 'Prasarita Padottanasana I',
    'Setu Bandha Sarvangasana': 'Setubandha Sarvangasana I',
    'Vriksasana': 'Vrksasana',
    'Supta Padangusthasana I': 'Supta Padangusthasana I with props',
    'Supta Padangusthasana I with Props': 'Supta Padangusthasana I with props',
    'Malasana': 'Malasana (Prep I)',
    'Malasana Prep I': 'Malasana (Prep I)',
    'Malasana Prep II': 'Malasana (Prep II)',
    'Mayurasana': 'Mayurasana (with props)',
    'Mayurasana with Props': 'Mayurasana (with props)',
    'Tolasana': 'Tolasana with props',
    'Tolasana with Props': 'Tolasana with props',
    'Urdhva Mukha Svanasana': 'Urdhva Mukha Svanasana',
    'Chataranga Dandasana': 'Chaturanga Dandasana',
    'Dwi Pada Dandasana': 'Dwi Pada Viparita Dandasana',
    'Ardha Baddha Padma Janusirsasana': 'Ardha Baddha Padma Paschimottanasana',
    'Bharadvajrasana I': 'Bharadvajasana I',
    'Bharadvajrasana II': 'Bharadvajasana II',
    'Chatushpadasana': 'Chatushpadasana (with belt)',
    'Eka Pada  Sarvangasana (with chair)': 'Eka Pada Sarvangasana (with chair)',
    'Parivrtta Ardha Chandrasana': 'Ardha Chandrasana, Parivrtta',
    'Supta Baddha Konasana': 'Supta Baddha Konasana (with bolsters)',
    'Surya Namaskar (only 1 part shown)': 'Surya Namaskar(only one part shown)',
    'Anantasana': 'Anantasana',
    'Krounchasana': 'Krounchasana',
    'Parivrtta Trikonasana': 'Parivrtta Trikonasana',
    'Dhanurasana': 'Dhanurasana',
    'Sukhasana': 'Sukhasana',
    'Bhujangasana II': 'Bhujangasana II',
    'Parsva Sarvangasana': 'Parsva Sarvangasana',
}

# Canonical Sanskrit -> YogiSource manifest sanskrit_name (when not obvious)
CANONICAL_TO_YOGISOURCE = {
    'Adho Mukha Svanasana': 'Adho Mukha Svanasana - The Doward Facing Dog Pose',
    'Janusirsasana': 'Janu Sirsasana',
    'Parivrtta Janusirsasana': 'Parivrtta Janu Sirsasana',
    'Marichyasana I': 'Marichyasana III',
    'Marichyasana III': 'Marichyasana III',
    'Prasarita Padottanasana I': 'Prasarita Padottanasana',
    'Setubandha Sarvangasana I': 'Setu Bandha Sarvangasana',
    'Setubandha Sarvangasana II': 'Setu Bandha Sarvangasana',
    'Salamba Setu Bandhasana': 'Setu Bandha Sarvangasana',
    'Utthita Trikonasana': 'Uttita Trikonasana - Triangle Pose',
    'Upavista Konasana': 'Upavistha Konasana',
    'Upavista Konasana using prop': 'Upavistha Konasana',
    'Supta Baddha Konasana (with bolsters)': 'Supta Baddha Konasana - Reclining Bound Angle Pose',
    'Salamba Sarvangasana I': 'The Shoulder Stand (Salamba Sarvangasana)',
    'Surya Namaskar(only one part shown)': 'Sun Salutation',
    'Uttana Padasana': 'Uttanasana',
    'Urdhva Dhanurasana I': 'Dhanurasana (Bow Pose)',
    'Dhanurasana': 'Dhanurasana (Bow Pose)',
    'Urdhva Mukha Svanasana': 'Urdhva Muhka Svanasana',
    'Dwi Pada Viparita Dandasana': 'Eka Pada Viparita Dandasana',
    'Ardha Chandrasana, Parivrtta': 'Ardha Chandrasana',
    'Krounchasana': 'Krounchasana (Heron Pose)',
    'Sukhasana': 'Sukhasana',
    'Savasana': 'Relax Completely',
    'Virasana': 'Virasana',
    'Supta Virasana': 'Supta Virasana',
    'Parsvottanasana': 'Parsvottanasana',
    'Trianga Mukhaikapada Paschimottanasana': 'Triang Mukhaikapada Paschimottanasana',
    'Ardha Matsyendrasana I': 'Ardha Matsyendrasana',
    'Parighasana': 'Parighasana',
    'Supta Padangusthasana I with props': 'Supta Padangusthasana',
    'Supta Padangusthasana II': 'Supta Padangusthasana',
    'Utthita Hasta Padangusthasana': 'Utthita Hasta Padangusthasana',
    'Utthita Parsvakonasana': 'Utthita Parsvakonasana',
    'Urdhva Dhanurasana I': 'Urdhva Dhanurasana',
}

INSTRUCTION_MARKERS = re.compile(
    r'\b(blanket|avoid|gradually|after \d|use |do pose|hold |limit |reduce |keep |best to|'
    r'not |only |if |degrees|minutes|seconds|wall|chair|block|belt|pain|'
    r'see reference|video|practice of|dvd|meditation|nauli|warrior)\b',
    re.I,
)


def base_pose_name(name: str) -> str:
    name = str(name or '').strip()
    name = re.sub(r'\s+', ' ', name)
    return name.strip()


def norm_key(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', name.lower())


def clean_info_html(raw_html: str) -> str:
    html = raw_html or ''
    html = re.sub(
        r'^.*?YogiSource\.com Staff\s*<br>\s*&copy;Yoga People, LLC \d+\s*<br><br>\s*',
        '',
        html,
        count=1,
        flags=re.I | re.S,
    )
    html = re.sub(r'</td>\s*</tr>.*$', '', html, flags=re.I | re.S)
    return html.strip()


def looks_like_instruction(text: str) -> bool:
    text = str(text or '').strip()
    if not text:
        return True
    if INSTRUCTION_MARKERS.search(text):
        return True
    if len(text) > 80:
        return True
    if text.lower().startswith(('several ', 'tighten ', 'substitute ', 'prop ')):
        return True
    return False


def unique_slug(name: str, existing: set[str]) -> str:
    base = slugify(name)[:90] or 'condition'
    candidate = base
    n = 2
    while candidate in existing:
        suffix = f'-{n}'
        candidate = f'{base[: 100 - len(suffix)]}{suffix}'
        n += 1
    existing.add(candidate)
    return candidate


def clear_search_data() -> None:
    WorkAroundYogaPose.objects.all().delete()
    BeneficialPoses.objects.all().delete()
    YogaPose.objects.all().delete()
    Condition.objects.all().delete()
    print('Cleared conditions, poses, and related mappings')


def load_canonical_poses(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, list) or not data:
        raise ValueError(f'Invalid canonical pose list: {path}')
    return data


def load_yogisource_index(manifest_path: Path) -> dict[str, dict]:
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    index: dict[str, dict] = {}
    for entry in manifest.get('poses', []):
        sanskrit = entry.get('sanskrit_name', '').strip()
        if not sanskrit:
            continue
        keys = {
            sanskrit,
            norm_key(sanskrit),
            re.sub(r'\s*\([^)]*\)', '', sanskrit).strip(),
            re.sub(r'\s*:\s*.*$', '', sanskrit).strip(),
        }
        for variant in {
            entry.get('english_name', ''),
            entry.get('list_title', ''),
            entry.get('title', ''),
        }:
            if variant:
                keys.add(str(variant).strip())
                keys.add(norm_key(variant))
                keys.add(re.sub(r'\s*\([^)]*\)', '', str(variant)).strip())
                keys.add(re.sub(r'\s*:\s*.*$', '', str(variant)).strip())
        for key in keys:
            if key:
                index[key] = entry
                index[norm_key(key)] = entry
    return index


def match_yogisource_entry(canonical_name: str, yogi_index: dict[str, dict]) -> dict | None:
    if canonical_name in CANONICAL_TO_YOGISOURCE:
        key = CANONICAL_TO_YOGISOURCE[canonical_name]
        hit = yogi_index.get(key) or yogi_index.get(norm_key(key))
        if hit:
            return hit

    candidates = [
        canonical_name,
        re.sub(r'\s*\([^)]*\)', '', canonical_name).strip(),
        re.sub(r'\s*,\s*Parivrtta\s*$', '', canonical_name, flags=re.I).strip(),
        re.sub(r'\s+(I|II|III)\s*$', '', canonical_name).strip(),
        re.sub(r'\s+with props?\s*$', '', canonical_name, flags=re.I).strip(),
        re.sub(r'\s+using prop\s*$', '', canonical_name, flags=re.I).strip(),
    ]
    # Trianga / Triang spelling used on YogiSource
    if canonical_name.startswith('Trianga '):
        candidates.append(canonical_name.replace('Trianga ', 'Triang ', 1))

    for candidate in candidates:
        if not candidate:
            continue
        if candidate in yogi_index:
            return yogi_index[candidate]
        nk = norm_key(candidate)
        if nk in yogi_index:
            return yogi_index[nk]

    # Prefix match against unique sanskrit keys (avoid matching wrong poses via short prefixes)
    nk = norm_key(canonical_name)
    if len(nk) >= 8:
        unique_entries = {
            e.get('sanskrit_name'): e
            for e in yogi_index.values()
            if e.get('sanskrit_name')
        }
        for sanskrit, entry in unique_entries.items():
            ynk = norm_key(sanskrit)
            if ynk.startswith(nk) or nk.startswith(ynk):
                shorter, longer = sorted([nk, ynk], key=len)
                if len(shorter) >= 8 and len(longer) - len(shorter) <= 12:
                    return entry

    yogi_names = list({e.get('sanskrit_name', '') for e in yogi_index.values() if e.get('sanskrit_name')})
    close = get_close_matches(canonical_name, yogi_names, n=1, cutoff=0.88)
    if close:
        return yogi_index.get(close[0])
    return None


def import_canonical_poses(canonical_poses: list[dict], manifest_path: Path) -> dict[str, YogaPose]:
    data_dir = manifest_path.parent
    image_dest_dir = PROJECT_ROOT / 'static' / 'img' / 'yogaposes'
    image_dest_dir.mkdir(parents=True, exist_ok=True)
    yogi_index = load_yogisource_index(manifest_path)

    lookup: dict[str, YogaPose] = {}
    with_image = 0
    without_image = 0

    for item in canonical_poses:
        sanskrit = item['sanskrit_name']
        english = item.get('english_name', '').strip() or sanskrit
        entry = match_yogisource_entry(sanskrit, yogi_index)
        image_field = ''
        info = ''

        if entry:
            image_rel = entry.get('local_image', '')
            image_path = data_dir / image_rel
            if image_path.exists():
                dest_name = image_path.name
                dest_path = image_dest_dir / dest_name
                if not dest_path.exists():
                    shutil.copy2(image_path, dest_path)
                image_field = f'static/img/yogaposes/{dest_name}'
                with_image += 1
            else:
                without_image += 1
            info = clean_info_html(entry.get('info_html', ''))
        else:
            without_image += 1

        pose = YogaPose.objects.create(
            sanskrit_name=sanskrit,
            english_name=english,
            info=info,
            image=image_field,
        )
        lookup[sanskrit] = pose
        lookup[norm_key(sanskrit)] = pose

    print(
        f'Imported {len(canonical_poses)} canonical poses '
        f'({with_image} with YogiSource images, {without_image} without image)'
    )
    return lookup


def resolve_to_canonical(
    name: str, canonical_names: set[str], lookup: dict[str, YogaPose]
) -> YogaPose | None:
    raw = str(name or '').strip()
    if not raw or raw.lower().startswith('strain in abductors'):
        return None

    if raw in canonical_names:
        return lookup.get(raw) or lookup.get(norm_key(raw))
    if raw in SPREADSHEET_TO_CANONICAL:
        canonical = SPREADSHEET_TO_CANONICAL[raw]
        if canonical in canonical_names:
            return lookup.get(canonical) or lookup.get(norm_key(canonical))

    if looks_like_instruction(raw):
        return None

    for candidate in [raw, base_pose_name(raw)]:
        if candidate in lookup:
            return lookup[candidate]
        if norm_key(candidate) in lookup:
            return lookup[norm_key(candidate)]
        if candidate in canonical_names:
            return lookup.get(candidate) or lookup.get(norm_key(candidate))
        if candidate in SPREADSHEET_TO_CANONICAL:
            mapped = SPREADSHEET_TO_CANONICAL[candidate]
            if mapped in canonical_names:
                return lookup.get(mapped) or lookup.get(norm_key(mapped))

    close = get_close_matches(raw, list(canonical_names), n=1, cutoff=0.92)
    if close:
        return lookup.get(close[0])
    return None


def parse_pose_names(
    text: str, canonical_names: set[str], lookup: dict[str, YogaPose]
) -> list[YogaPose]:
    if not text or looks_like_instruction(text):
        return []
    text = str(text)
    text = re.sub(r'\s+I and II\b', ' I, II', text, flags=re.I)
    parts = re.split(r',|/|\band\b', text)
    poses = []
    seen = set()
    for part in parts:
        pose = resolve_to_canonical(part.strip(' .;'), canonical_names, lookup)
        if pose and pose.id not in seen:
            poses.append(pose)
            seen.add(pose.id)
    return poses


def get_or_create_condition(
    name: str, description: str, cache: dict[str, Condition], slugs: set[str]
) -> Condition:
    name = name.strip()
    if name in cache:
        return cache[name]
    condition = Condition.objects.create(
        name=name,
        slug=unique_slug(name, slugs),
        description=description or '',
    )
    cache[name] = condition
    return condition


def workaround_text(col5, col6):
    notes = str(col6 or '').strip()
    primary = str(col5 or '').strip()
    if notes:
        return f'{primary}\n{notes}' if primary and primary != notes else notes
    return primary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('xlsm', help='Path to contradictions_and_workarounds.xlsm')
    parser.add_argument('--reset', action='store_true', help='Clear existing search data before import')
    args = parser.parse_args()

    xlsm_path = Path(args.xlsm)
    if not xlsm_path.exists():
        print(f'File not found: {xlsm_path}')
        return 1

    canonical_path = Path('/opt/yip/data/canonical_poses.json')
    if not canonical_path.exists():
        # Local/dev fallback
        canonical_path = PROJECT_ROOT / 'data' / 'canonical_poses.json'
    if not canonical_path.exists():
        print(f'Canonical pose list not found: {canonical_path}')
        return 1

    manifest_path = Path('/opt/yip/data/yogisource_poses/manifest.json')
    if not manifest_path.exists():
        manifest_path = PROJECT_ROOT / 'data' / 'yogisource_poses' / 'manifest.json'
    if not manifest_path.exists():
        print(f'YogiSource manifest not found: {manifest_path}')
        return 1

    canonical_poses = load_canonical_poses(canonical_path)
    canonical_names = {p['sanskrit_name'] for p in canonical_poses}
    expected_count = len(canonical_poses)

    if args.reset or not YogaPose.objects.exists():
        clear_search_data()
    elif YogaPose.objects.count() != expected_count:
        print(
            f'Pose count is {YogaPose.objects.count()}, expected {expected_count}; '
            're-run with --reset to rebuild from canonical_poses.json'
        )
        return 1

    if not YogaPose.objects.exists():
        lookup = import_canonical_poses(canonical_poses, manifest_path)
    else:
        lookup = {p.sanskrit_name: p for p in YogaPose.objects.all()}
        for p in YogaPose.objects.all():
            lookup[norm_key(p.sanskrit_name)] = p

    wb = openpyxl.load_workbook(xlsm_path, read_only=True, data_only=True)

    condition_descriptions: dict[str, str] = {}
    for i, row in enumerate(wb['Contraindications by Number'].iter_rows(values_only=True)):
        if i == 0:
            continue
        name, desc = row[1], row[2]
        if name:
            condition_descriptions[str(name).strip()] = str(desc or '').strip()

    conditions: dict[str, Condition] = {}
    slugs: set[str] = set()
    for name, description in sorted(condition_descriptions.items()):
        conditions[name] = get_or_create_condition(name, description, conditions, slugs)
    print(f'Conditions: {len(conditions)}')

    workaround_by_pose: dict[int, list[str]] = defaultdict(list)
    contraindication_pairs = 0
    skipped_poses = 0
    skipped_names: list[str] = []
    workaround_records = 0

    for i, row in enumerate(wb['Kims Conditions Pose w a NO'].iter_rows(values_only=True)):
        if i == 0:
            continue
        condition_name = str(row[0] or '').strip()
        pose_name = str(row[2] or '').strip()
        if not condition_name or not pose_name:
            continue

        condition = get_or_create_condition(
            condition_name,
            condition_descriptions.get(condition_name, ''),
            conditions,
            slugs,
        )

        pose = resolve_to_canonical(pose_name, canonical_names, lookup)
        if not pose:
            skipped_poses += 1
            if pose_name not in skipped_names:
                skipped_names.append(pose_name)
            continue

        pose.contraindicated_conditions.add(condition)
        contraindication_pairs += 1

        text = workaround_text(row[5], row[6])
        if text:
            label = f'{condition_name}: {text}'
            if label not in workaround_by_pose[pose.id]:
                workaround_by_pose[pose.id].append(label)

            wa = WorkAroundYogaPose.objects.create(
                title=f'{pose.sanskrit_name} / {condition_name}',
                description=text,
            )
            wa.yogapose.add(pose)
            wa.condition.add(condition)
            for alt_pose in parse_pose_names(str(row[5] or ''), canonical_names, lookup):
                wa.workaround_yogapose.add(alt_pose)
            workaround_records += 1

    for pose_id, lines in workaround_by_pose.items():
        YogaPose.objects.filter(id=pose_id).update(workaround_text='\n'.join(lines))

    print(f'Contraindication links: {contraindication_pairs} (skipped pose rows: {skipped_poses})')
    if skipped_names:
        print('Skipped pose names (first 20):', skipped_names[:20])
    print(f'WorkAroundYogaPose rows: {workaround_records}')

    beneficial_count = 0
    for i, row in enumerate(wb['Conditions Yoga Helps'].iter_rows(values_only=True)):
        if i == 0:
            continue
        condition_name = str(row[0] or '').strip()
        poses_text = row[1]
        why_help = str(row[2] or '').strip()
        if not condition_name:
            continue

        condition = get_or_create_condition(
            condition_name,
            condition_descriptions.get(condition_name, ''),
            conditions,
            slugs,
        )
        beneficial, _ = BeneficialPoses.objects.update_or_create(
            condition=condition,
            defaults={'why_these_poses_help': why_help},
        )
        beneficial.poses.clear()
        for pose in parse_pose_names(str(poses_text or ''), canonical_names, lookup):
            beneficial.poses.add(pose)
            beneficial_count += 1

    wb.close()

    print(f'Beneficial pose links: {beneficial_count}')
    print(f'Final counts — conditions: {Condition.objects.count()}, poses: {YogaPose.objects.count()}')
    print('Done at', datetime.utcnow().isoformat() + 'Z')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
