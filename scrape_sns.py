#!/usr/bin/env python3
"""
Salt and Sanctuary Wiki Scraper
Scrapes data from Fandom and Fextralife wikis, organizes into Markdown files.
"""

import os
import re
import json
import time
import sys

try:
    import requests
except ImportError:
    os.system('pip install requests')
    import requests

try:
    from bs4 import BeautifulSoup
except ImportError:
    os.system('pip install beautifulsoup4')
    from bs4 import BeautifulSoup

# Configuration
FANDOM_API = 'https://saltandsanctuary.fandom.com/api.php'
FEXTRALIFE_BASE = 'https://saltandsanctuary.wiki.fextralife.com'
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}
OUTPUT_DIR = '.'
FEXTRALIFE_MAX_PAGES = 100

EXCLUDED_PREFIXES = [
    'User:', 'Talk:', 'File:', 'Template:', 'Category:',
    'MediaWiki:', 'Module:', 'Board:', 'Thread:', 'Message_Wall:',
    'User_talk:', 'Template_talk:', 'Category_talk:', 'Forum:',
    'Message Wall:', 'Blog:', 'Blog_post:'
]

CATEGORIES = {
    'Bosses': ['boss', 'Boss', 'Bosses'],
    'NPCs': ['npc', 'NPC', 'merchant', 'vendor', 'character', 'NPC', 'Characters'],
    'Weapons': ['weapon', 'sword', 'greatsword', 'axe', 'spear', 'whip', 'dagger', 'hammer', 'mace', 'polearm', 'reaper', 'gun', 'pistol', 'crossbow', 'Weapons', 'Swords', 'Greatswords', 'Axes', 'Spears', 'Whips', 'Daggers', 'Hammers', 'Polearms', 'Reapers'],
    'Armor': ['armor', 'helm', 'helmet', 'chest', 'legs', 'gauntlet', 'Armor', 'Helmets', 'Chest Armor', 'Leg Armor'],
    'Shields': ['shield', 'Shield', 'Shields'],
    'Items': ['item', 'consumable', 'material', 'key item', 'potion', 'arrow', 'bolt', 'Items', 'Consumables', 'Materials', 'Key Items'],
    'Spells': ['spell', 'incantation', 'prayer', 'miracle', 'magic', 'Incantation', 'Prayer', 'Spells', 'Prayers', 'Incantations', 'Magic'],
    'Rings': ['ring', 'Ring', 'charm', 'Rings', 'Charms'],
    'Locations': ['location', 'area', 'sanctuary', 'zone', 'Locations', 'Areas'],
    'Enemies': ['enemy', 'creature', 'monster', 'Enemies', 'Creatures', 'Monsters'],
    'Creeds': ['creed', 'Creed', 'faction', 'Creeds', 'Factions'],
    'Classes': ['class', 'Class', 'starting', 'Classes'],
    'Lore': ['lore', 'story', 'history', 'Lore'],
}

# ============ Part 1: Fandom Wiki ============

def get_all_page_titles():
    """Get all page titles from Fandom wiki via MediaWiki API."""
    print("[Fandom] Fetching all page titles...")
    titles = []
    params = {
        'action': 'query',
        'list': 'allpages',
        'aplimit': '500',
        'format': 'json'
    }

    batch = 0
    while True:
        try:
            resp = requests.get(FANDOM_API, params=params, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"  Error fetching page list: {e}")
            break

        pages = data.get('query', {}).get('allpages', [])
        for page in pages:
            title = page.get('title', '')
            if not any(title.startswith(prefix) for prefix in EXCLUDED_PREFIXES):
                titles.append(title)

        batch += 1
        print(f"  Batch {batch}: got {len(pages)} pages, total valid: {len(titles)}")

        if 'continue' in data:
            params['apcontinue'] = data['continue']['apcontinue']
            time.sleep(0.3)
        else:
            break

    print(f"[Fandom] Total pages found: {len(titles)}")
    return titles


def batch_fetch_content(titles):
    """Fetch wikitext content for pages in batches of 50."""
    print("[Fandom] Fetching page content...")
    pages_data = {}

    for i in range(0, len(titles), 50):
        batch_titles = titles[i:i+50]
        params = {
            'action': 'query',
            'titles': '|'.join(batch_titles),
            'prop': 'revisions',
            'rvprop': 'content',
            'rvslots': 'main',
            'format': 'json'
        }

        try:
            resp = requests.get(FANDOM_API, params=params, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"  Error fetching batch at {i}: {e}")
            time.sleep(0.3)
            continue

        query_pages = data.get('query', {}).get('pages', {})
        for page_id, page_info in query_pages.items():
            if int(page_id) < 0:
                continue
            title = page_info.get('title', '')
            revisions = page_info.get('revisions', [])
            if revisions:
                slots = revisions[0].get('slots', {})
                main_slot = slots.get('main', {})
                content = main_slot.get('*', '')
                if not content:
                    content = revisions[0].get('*', '')
                pages_data[title] = content

        if (i // 50 + 1) % 5 == 0 or i + 50 >= len(titles):
            print(f"  Fetched {min(i+50, len(titles))}/{len(titles)} pages")

        time.sleep(0.3)

    print(f"[Fandom] Successfully fetched content for {len(pages_data)} pages")
    return pages_data


def extract_categories_from_wikitext(wikitext):
    """Extract categories from wikitext."""
    cats = re.findall(r'\[\[Category:([^\]|]+)', wikitext)
    return [c.strip() for c in cats]


def extract_infobox_params(wikitext):
    """Extract key parameters from infobox templates."""
    params = {}
    # Match infobox content
    infobox_match = re.search(r'\{\{[Ii]nfobox[^}]*\n(.*?)\}\}', wikitext, re.DOTALL)
    if not infobox_match:
        infobox_match = re.search(r'\{\{[^}]*[Ii]nfobox[^}]*\n(.*?)\}\}', wikitext, re.DOTALL)

    if infobox_match:
        content = infobox_match.group(1)
        for match in re.finditer(r'\|(\w+)\s*=\s*(.+?)(?=\n\||\n\}\}|$)', content, re.DOTALL):
            key = match.group(1).strip()
            value = match.group(2).strip()
            if value:
                params[key] = value

    return params


def extract_description(wikitext, infobox_params):
    """Extract in-game description from wikitext."""
    # Try infobox params first
    for key in ['description', 'desc', 'effect', 'location', 'info']:
        if key in infobox_params and infobox_params[key]:
            val = infobox_params[key]
            val = re.sub(r"'''(.+?)'''", r'**\1**', val)
            val = re.sub(r"''(.+?)''", r'*\1*', val)
            val = re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', r'\2', val)
            val = re.sub(r'\[\[([^\]]+)\]\]', r'\1', val)
            return val.strip()

    # Try Quote template
    quote_match = re.search(r'\{\{[Qq]uote\|([^}]+)\}\}', wikitext)
    if quote_match:
        return quote_match.group(1).strip()

    # Try description sections
    for section_name in ['Description', 'In-Game Description', 'In-game Description', 'Game Description']:
        pattern = rf'=={{0,1}}\s*{section_name}\s*=={{0,1}}\s*\n(.*?)(?=\n==|\Z)'
        match = re.search(pattern, wikitext, re.DOTALL)
        if match:
            text = match.group(1).strip()
            text = re.sub(r"'''(.+?)'''", r'**\1**', text)
            text = re.sub(r"''(.+?)''", r'*\1*', text)
            text = re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', r'\2', text)
            text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)
            if text:
                return text

    return None


def convert_wikitext_to_markdown(wikitext, title):
    """Convert wikitext to Markdown."""
    if not wikitext:
        return ''

    # Extract categories before removing them
    categories = extract_categories_from_wikitext(wikitext)

    # Extract infobox params
    infobox_params = extract_infobox_params(wikitext)

    # Extract description
    description = extract_description(wikitext, infobox_params)

    # Remove templates we don't want
    text = wikitext
    text = re.sub(r'\[\[Category:[^\]]+\]\]', '', text)

    # Remove infobox (complex nested braces)
    # Simple approach: remove lines that are part of infobox
    text = re.sub(r'\{\{[Ii]nfobox.*?\}\}', '', text, flags=re.DOTALL)
    text = re.sub(r'\{\{[Nn]avbox.*?\}\}', '', text, flags=re.DOTALL)
    text = re.sub(r'\{\{[Ss]tub.*?\}\}', '', text)
    text = re.sub(r'\{\{[Cc]leanup.*?\}\}', '', text)

    # Convert headers
    text = re.sub(r'====\s*(.+?)\s*====', r'#### \1', text)
    text = re.sub(r'===\s*(.+?)\s*===', r'### \1', text)
    text = re.sub(r'==\s*(.+?)\s*==', r'## \1', text)

    # Convert formatting
    text = re.sub(r"'''(.+?)'''", r'**\1**', text)
    text = re.sub(r"''(.+?)''", r'*\1*', text)

    # Convert links
    text = re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', r'[\2]', text)
    text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)

    # Convert external links
    text = re.sub(r'\[https?://[^\s\]]+ ([^\]]+)\]', r'\1', text)
    text = re.sub(r'\[https?://[^\]]+\]', '', text)

    # Convert lists
    lines = text.split('\n')
    new_lines = []
    for line in lines:
        if line.startswith('****'):
            line = '      - ' + line[4:].strip()
        elif line.startswith('***'):
            line = '    - ' + line[3:].strip()
        elif line.startswith('**') and not line.startswith('** '):
            # Could be bold or list - check if it looks like a list
            if re.match(r'^\*\*[^*]', line) and not re.match(r'^\*\*.*\*\*', line):
                line = '  - ' + line[2:].strip()
        elif line.startswith('*') and not line.startswith('**'):
            line = '- ' + line[1:].strip()
        elif line.startswith('#'):
            # Numbered list
            depth = len(line) - len(line.lstrip('#'))
            line = '  ' * (depth - 1) + '1. ' + line[depth:].strip()
        new_lines.append(line)
    text = '\n'.join(new_lines)

    # Remove remaining templates (simple ones)
    text = re.sub(r'\{\{[^{}]{0,100}\}\}', '', text)

    # Clean up
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()

    # Build final markdown
    md = f'# {title}\n\n'

    if description:
        md += '## In-Game Description\n\n'
        # Format as blockquote
        desc_lines = description.split('\n')
        md += '\n'.join(f'> {line}' if line.strip() else '>' for line in desc_lines)
        md += '\n\n'

    if infobox_params:
        useful_params = {k: v for k, v in infobox_params.items()
                        if k not in ('image', 'name', 'description', 'desc') and v}
        if useful_params:
            md += '## Properties\n\n'
            for key, value in useful_params.items():
                value = re.sub(r"'''(.+?)'''", r'**\1**', value)
                value = re.sub(r"''(.+?)''", r'*\1*', value)
                value = re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', r'\2', value)
                value = re.sub(r'\[\[([^\]]+)\]\]', r'\1', value)
                md += f'- **{key.replace("_", " ").title()}**: {value}\n'
            md += '\n'

    if text:
        md += text + '\n'

    return md, categories


# ============ Part 2: Fextralife ============

def fetch_fextralife_links(url):
    """Fetch a Fextralife page and extract internal wiki links."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')

        links = set()
        content_div = soup.find('div', {'id': 'wiki-content-block'}) or soup.find('div', class_='wiki-content')
        if not content_div:
            content_div = soup.find('main') or soup

        for a in content_div.find_all('a', href=True):
            href = a['href']
            if href.startswith('/') and not href.startswith('//'):
                # Internal link
                page_name = href.lstrip('/')
                if page_name and '+' in page_name or page_name.replace('%20', ' ').replace('+', ' ').strip():
                    links.add(page_name)
            elif FEXTRALIFE_BASE in href:
                page_name = href.replace(FEXTRALIFE_BASE + '/', '')
                if page_name:
                    links.add(page_name)

        return links
    except Exception as e:
        print(f"  Error fetching Fextralife page {url}: {e}")
        return set()


def fetch_fextralife_page(page_path):
    """Fetch and convert a Fextralife page to markdown."""
    url = f"{FEXTRALIFE_BASE}/{page_path}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, 'html.parser')

        # Get title
        title_elem = soup.find('h1') or soup.find('title')
        title = title_elem.get_text().strip() if title_elem else page_path.replace('+', ' ')
        title = title.replace(' | Salt and Sanctuary Wiki', '').replace(' - Salt and Sanctuary Wiki', '')

        # Get main content
        content_div = soup.find('div', {'id': 'wiki-content-block'})
        if not content_div:
            content_div = soup.find('div', class_='wiki-content')
        if not content_div:
            content_div = soup.find('div', {'id': 'content'})

        if not content_div:
            return None, title

        # Remove unwanted elements
        for elem in content_div.find_all(['script', 'style', 'nav', 'aside']):
            elem.decompose()
        for elem in content_div.find_all(class_=re.compile(r'ad|sidebar|nav|menu|footer|comment')):
            elem.decompose()

        # Convert to markdown
        md = f'# {title}\n\n'
        md += html_to_markdown(content_div)

        return md, title
    except Exception as e:
        print(f"  Error fetching {url}: {e}")
        return None, page_path.replace('+', ' ')


def html_to_markdown(element):
    """Convert HTML element to markdown."""
    md = ''

    for child in element.children:
        if isinstance(child, str):
            text = child.strip()
            if text:
                md += text + ' '
            continue

        if not hasattr(child, 'name'):
            continue

        tag = child.name

        if tag in ['h1', 'h2', 'h3', 'h4', 'h5']:
            level = int(tag[1])
            text = child.get_text().strip()
            if text:
                md += '\n' + '#' * level + ' ' + text + '\n\n'
        elif tag == 'p':
            text = child.get_text().strip()
            if text:
                md += text + '\n\n'
        elif tag == 'ul':
            for li in child.find_all('li', recursive=False):
                text = li.get_text().strip()
                if text:
                    md += '- ' + text + '\n'
            md += '\n'
        elif tag == 'ol':
            for i, li in enumerate(child.find_all('li', recursive=False), 1):
                text = li.get_text().strip()
                if text:
                    md += f'{i}. ' + text + '\n'
            md += '\n'
        elif tag == 'table':
            md += convert_table(child) + '\n\n'
        elif tag == 'blockquote':
            text = child.get_text().strip()
            if text:
                lines = text.split('\n')
                md += '\n'.join(f'> {line}' for line in lines) + '\n\n'
        elif tag in ['div', 'section', 'article']:
            md += html_to_markdown(child)
        elif tag == 'br':
            md += '\n'
        elif tag in ['strong', 'b']:
            text = child.get_text().strip()
            if text:
                md += f'**{text}**'
        elif tag in ['em', 'i']:
            text = child.get_text().strip()
            if text:
                md += f'*{text}*'
        elif tag == 'a':
            text = child.get_text().strip()
            if text:
                md += text
        elif tag == 'img':
            pass  # Skip images
        else:
            text = child.get_text().strip()
            if text:
                md += text + ' '

    return md


def convert_table(table):
    """Convert HTML table to markdown table."""
    rows = table.find_all('tr')
    if not rows:
        return ''

    md_rows = []
    for row in rows:
        cells = row.find_all(['th', 'td'])
        cell_texts = [cell.get_text().strip().replace('|', '\\|').replace('\n', ' ')[:80] for cell in cells]
        if cell_texts:
            md_rows.append('| ' + ' | '.join(cell_texts) + ' |')

    if not md_rows:
        return ''

    # Add separator after header
    if len(md_rows) > 1:
        num_cols = md_rows[0].count('|') - 1
        separator = '| ' + ' | '.join(['---'] * num_cols) + ' |'
        md_rows.insert(1, separator)

    return '\n'.join(md_rows)


# ============ Part 3: Classification ============

def classify_page(title, categories_list, content=''):
    """Classify a page into a category based on its wiki categories and title/content keywords."""
    # Check wiki categories first
    all_text = ' '.join(categories_list) + ' ' + title + ' ' + content[:500]

    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw in categories_list:
                return category

    # Check title and content
    title_lower = title.lower()
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw.lower() in title_lower:
                return category

    # Check content keywords
    content_lower = content[:1000].lower() if content else ''
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw.lower() in content_lower:
                return category

    return 'Misc'


# ============ Part 4: Output ============

def sanitize_filename(title):
    """Convert title to valid filename."""
    name = title.replace(' ', '_')
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'_+', '_', name)
    name = name.strip('_')
    if not name:
        name = 'unnamed'
    return name + '.md'


def write_page(category, title, content):
    """Write a page to the appropriate category directory."""
    dir_path = os.path.join(OUTPUT_DIR, category)
    os.makedirs(dir_path, exist_ok=True)

    filename = sanitize_filename(title)
    filepath = os.path.join(dir_path, filename)

    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return filepath
    except Exception as e:
        print(f"  Error writing {filepath}: {e}")
        return None


# ============ Part 5: README ============

def generate_readme(category_files, stats):
    """Generate README.md with table of contents."""
    md = '# Salt and Sanctuary - Game Document\n\n'
    md += 'A comprehensive collection of game data from Salt and Sanctuary, '
    md += 'sourced from the Fandom Wiki and Fextralife Wiki.\n\n'
    md += '## Table of Contents\n\n'

    # Sort categories
    sorted_cats = sorted(category_files.keys())

    for cat in sorted_cats:
        files = category_files[cat]
        md += f'- [{cat}](#{cat.lower()}) ({len(files)} pages)\n'

    md += '\n---\n\n'

    for cat in sorted_cats:
        files = sorted(category_files[cat], key=lambda x: x[0])
        md += f'## {cat}\n\n'
        for title, filepath in files:
            rel_path = filepath.replace('\\', '/')
            md += f'- [{title}]({rel_path})\n'
        md += '\n'

    md += '---\n\n'
    md += '## Statistics\n\n'
    md += f'- **Total Pages**: {stats["total"]}\n'
    md += f'- **Pages with Descriptions**: {stats["with_desc"]}\n'
    md += f'- **Source: Fandom Wiki**: {stats["fandom"]}\n'
    md += f'- **Source: Fextralife Wiki**: {stats["fextralife"]}\n\n'
    md += '### Per-Category Counts\n\n'
    for cat in sorted_cats:
        md += f'- **{cat}**: {len(category_files[cat])}\n'

    md += '\n---\n\n'
    md += '*Generated by automated wiki scraper.*\n'

    readme_path = os.path.join(OUTPUT_DIR, 'README.md')
    with open(readme_path, 'w', encoding='utf-8') as f:
        f.write(md)
    print(f"[Output] README.md written")


# ============ Main ============

def main():
    start_time = time.time()

    # Track stats
    stats = {'total': 0, 'with_desc': 0, 'fandom': 0, 'fextralife': 0}
    category_files = {}
    fandom_titles_set = set()

    # ---- Part 1: Fandom ----
    print("=" * 60)
    print("PART 1: Fandom Wiki")
    print("=" * 60)

    titles = get_all_page_titles()
    if not titles:
        print("ERROR: No titles retrieved from Fandom. Exiting.")
        return

    pages_data = batch_fetch_content(titles)

    print("\n[Fandom] Converting wikitext to Markdown...")
    fandom_count = 0
    desc_count = 0

    for title, wikitext in pages_data.items():
        if not wikitext or len(wikitext.strip()) < 10:
            continue

        # Skip redirect pages
        if wikitext.strip().upper().startswith('#REDIRECT'):
            continue

        fandom_titles_set.add(title.lower().strip())

        md_content, wiki_categories = convert_wikitext_to_markdown(wikitext, title)

        if not md_content or len(md_content.strip()) < 20:
            continue

        # Check if has description
        has_desc = '## In-Game Description' in md_content
        if has_desc:
            desc_count += 1

        # Classify
        category = classify_page(title, wiki_categories, wikitext)

        # Write file
        filepath = write_page(category, title, md_content)
        if filepath:
            if category not in category_files:
                category_files[category] = []
            category_files[category].append((title, filepath))
            fandom_count += 1

        if fandom_count % 50 == 0:
            print(f"  Processed {fandom_count} pages...")

    stats['fandom'] = fandom_count
    stats['with_desc'] = desc_count
    print(f"[Fandom] Done: {fandom_count} pages written, {desc_count} with descriptions")

    # ---- Part 2: Fextralife ----
    print("\n" + "=" * 60)
    print("PART 2: Fextralife Wiki (Supplementary)")
    print("=" * 60)

    # Fetch main pages and extract links
    print("[Fextralife] Fetching main wiki pages...")
    all_links = set()

    for url in [
        f'{FEXTRALIFE_BASE}/Salt+and+Sanctuary+Wiki',
        f'{FEXTRALIFE_BASE}/Weapons',
    ]:
        links = fetch_fextralife_links(url)
        all_links.update(links)
        time.sleep(0.3)

    print(f"[Fextralife] Found {len(all_links)} links")

    # Filter out pages already in Fandom data
    new_links = []
    for link in all_links:
        page_title = link.replace('+', ' ').replace('%20', ' ').strip()
        if page_title.lower() not in fandom_titles_set and page_title:
            # Skip non-content links
            if any(page_title.startswith(p) for p in ['Special:', 'File:', 'Category:']):
                continue
            new_links.append(link)

    print(f"[Fextralife] {len(new_links)} pages not in Fandom data")
    new_links = new_links[:FEXTRALIFE_MAX_PAGES]

    fextra_count = 0
    for i, link in enumerate(new_links):
        md_content, title = fetch_fextralife_page(link)
        if md_content and len(md_content.strip()) > 50:
            category = classify_page(title, [], md_content)
            filepath = write_page(category, title, md_content)
            if filepath:
                if category not in category_files:
                    category_files[category] = []
                category_files[category].append((title, filepath))
                fextra_count += 1

        if (i + 1) % 10 == 0:
            print(f"  Fetched {i+1}/{len(new_links)} Fextralife pages ({fextra_count} written)")

        time.sleep(0.3)

    stats['fextralife'] = fextra_count
    print(f"[Fextralife] Done: {fextra_count} pages written")

    # ---- Part 5: README ----
    print("\n" + "=" * 60)
    print("PART 5: Generating README")
    print("=" * 60)

    stats['total'] = fandom_count + fextra_count
    generate_readme(category_files, stats)

    # Final statistics
    elapsed = time.time() - start_time
    print("\n" + "=" * 60)
    print("FINAL STATISTICS")
    print("=" * 60)
    print(f"Total pages written: {stats['total']}")
    print(f"  - From Fandom: {stats['fandom']}")
    print(f"  - From Fextralife: {stats['fextralife']}")
    print(f"Pages with descriptions: {stats['with_desc']}")
    print(f"\nPer-category counts:")
    for cat in sorted(category_files.keys()):
        print(f"  {cat}: {len(category_files[cat])}")
    print(f"\nTotal time: {elapsed:.1f} seconds")


if __name__ == '__main__':
    main()
