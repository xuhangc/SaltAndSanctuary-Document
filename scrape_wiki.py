"""
Salt and Sanctuary Wiki Scraper
Scrapes content from multiple wiki sources and organizes into structured Markdown documents.
"""

import os
import re
import time
import json
import urllib.parse
from collections import defaultdict

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    import subprocess
    subprocess.check_call(['pip', 'install', 'beautifulsoup4', 'requests'])
    import requests
    from bs4 import BeautifulSoup

# === Configuration ===
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
FANDOM_API = "https://saltandsanctuary.fandom.com/api.php"
FEXTRALIFE_BASE = "https://saltandsanctuary.wiki.fextralife.com"
GOOGLE_SITES_URL = "https://sites.google.com/view/saltandsanctuarywiki"
RATE_LIMIT = 0.3
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# === Classification ===
CATEGORIES = {
    "Bosses": ["boss", "boss fight", "bosses"],
    "NPCs": ["npc", "npcs", "merchant", "vendor", "blacksmith", "cleric"],
    "Weapons": ["sword", "greatsword", "axe", "greataxe", "spear", "halberd", "whip",
                "dagger", "hammer", "mace", "reaper", "poleaxe", "weapon", "pistol",
                "crossbow", "bow", "gun", "staff", "wand", "greatscissor", "scythe"],
    "Armor": ["armor", "helm", "helmet", "chest", "legs", "gauntlet", "armour", "set"],
    "Shields": ["shield", "buckler", "greatshield"],
    "Items": ["item", "consumable", "material", "key item", "potion", "salt", "gold"],
    "Spells": ["spell", "incantation", "prayer", "miracle", "magic", "arcane"],
    "Rings": ["ring", "band", "charm", "amulet", "accessory"],
    "Locations": ["location", "area", "zone", "sanctuary", "castle", "village", "forest",
                  "cave", "tomb", "crypt", "tower", "keep"],
    "Enemies": ["enemy", "enemies", "creature", "monster"],
    "Creeds": ["creed", "faction", "covenant", "devotion"],
    "Classes": ["class", "starting class", "knight", "mage", "cleric", "thief", "paladin", "chef"],
    "Skills": ["skill", "skill tree", "node", "ability"],
    "Lore": ["lore", "story", "history", "legend"],
}

# Keywords strongly associated with categories (for title matching)
TITLE_KEYWORDS = {
    "Bosses": ["the third lamb", "the unskinned", "the nameless god", "kraekan wyrm",
               "the sodden knight", "queen of smiles", "the false jester", "the coveted",
               "the dried king", "the bloodless prince", "the untouched inquisitor",
               "ronin cran", "the disemboweled husk", "carsejaw the cruel",
               "the tree of men", "kraekan dragon skourzh", "murdiella mal",
               "that stench most foul", "the architect", "witch of the lake"],
    "Creeds": ["devara", "iron ones", "three", "house of splendor", "stone roots",
               "keepers of fire", "order of the betrayer", "the dark watch"],
    "Classes": ["paladin", "knight", "mage", "cleric", "thief", "pauper", "chef", "hunter"],
}


def classify_page(title, content="", categories_list=None):
    """Classify a page into a directory based on title, content, and wiki categories."""
    title_lower = title.lower()
    content_lower = content.lower() if content else ""

    # Check wiki categories first (from Fandom [[Category:...]])
    if categories_list:
        for cat in categories_list:
            cat_lower = cat.lower()
            if "boss" in cat_lower:
                return "Bosses"
            elif "npc" in cat_lower or "character" in cat_lower:
                return "NPCs"
            elif any(w in cat_lower for w in ["weapon", "sword", "greatsword", "axe", "spear",
                     "dagger", "hammer", "whip", "poleaxe", "reaper", "bow", "gun", "pistol",
                     "crossbow", "staff", "wand", "greatscissor"]):
                return "Weapons"
            elif any(w in cat_lower for w in ["armor", "armour", "helm", "chest piece", "leg"]):
                return "Armor"
            elif "shield" in cat_lower:
                return "Shields"
            elif any(w in cat_lower for w in ["item", "consumable", "material", "key"]):
                return "Items"
            elif any(w in cat_lower for w in ["spell", "magic", "prayer", "incantation", "miracle"]):
                return "Spells"
            elif "ring" in cat_lower or "charm" in cat_lower:
                return "Rings"
            elif any(w in cat_lower for w in ["location", "area", "zone", "sanctuary"]):
                return "Locations"
            elif any(w in cat_lower for w in ["enemy", "enemies", "creature", "monster"]):
                return "Enemies"
            elif "creed" in cat_lower or "faction" in cat_lower:
                return "Creeds"
            elif "class" in cat_lower:
                return "Classes"
            elif "skill" in cat_lower:
                return "Skills"
            elif "lore" in cat_lower:
                return "Lore"

    # Check title against strong keywords
    for category, keywords in TITLE_KEYWORDS.items():
        for kw in keywords:
            if kw in title_lower:
                return category

    # Check title against category keywords
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            if kw in title_lower:
                return category

    # Content-based classification using templates and keywords
    content_snippet = content_lower[:3000]

    # Check for specific wiki templates that indicate page type
    if "{{boss" in content_snippet or "boss_infobox" in content_snippet:
        return "Bosses"
    if "{{weapon" in content_snippet or "weapon_infobox" in content_snippet:
        return "Weapons"
    if "{{armor" in content_snippet or "armor_infobox" in content_snippet or "armour_infobox" in content_snippet:
        return "Armor"
    if "{{shield" in content_snippet or "shield_infobox" in content_snippet:
        return "Shields"
    if "{{item" in content_snippet or "item_infobox" in content_snippet:
        return "Items"
    if "{{spell" in content_snippet or "spell_infobox" in content_snippet:
        return "Spells"
    if "{{ring" in content_snippet or "ring_infobox" in content_snippet:
        return "Rings"
    if "{{npc" in content_snippet or "npc_infobox" in content_snippet or "character_infobox" in content_snippet:
        return "NPCs"
    if "{{enemy" in content_snippet or "enemy_infobox" in content_snippet or "creature_infobox" in content_snippet:
        return "Enemies"
    if "{{location" in content_snippet or "location_infobox" in content_snippet:
        return "Locations"
    if "{{creed" in content_snippet or "creed_infobox" in content_snippet:
        return "Creeds"

    # Check content keywords with scoring
    scores = defaultdict(int)

    # Strong content indicators (worth more points)
    strong_indicators = {
        "Bosses": ["is a boss", "boss in salt", "boss fight", "boss enemy"],
        "NPCs": ["is a npc", "is an npc", "non-player character", "merchant in", "vendor in",
                 "can be found in", "sells", "offers services"],
        "Weapons": ["is a weapon", "is a class", "damage:", "scaling:", "weapon in salt",
                    "can be transmuted", "sword in", "axe in", "dagger in", "spear in",
                    "is a greatsword", "is a hammer"],
        "Armor": ["is armor", "is an armor", "armor set", "defense:", "poise:", "armor in salt",
                  "is a helm", "is a chest", "is legs"],
        "Shields": ["is a shield", "shield in salt", "block:"],
        "Items": ["is an item", "is a consumable", "item in salt", "can be used to",
                  "found in", "dropped by"],
        "Spells": ["is a spell", "is a prayer", "is an incantation", "is a miracle",
                   "magic in salt", "mana cost", "focus cost"],
        "Rings": ["is a ring", "ring in salt", "ring effect", "when equipped"],
        "Locations": ["is a location", "is an area", "area in salt", "sanctuary in",
                      "enemies found here", "can be accessed"],
        "Enemies": ["is an enemy", "is a creature", "enemy in salt", "hostile",
                    "drops:", "found in", "attacks:"],
        "Creeds": ["is a creed", "creed in salt", "devotion", "sanctuary devoted"],
        "Classes": ["starting class", "is a class in salt", "begins with", "starting equipment"],
        "Skills": ["skill tree", "skill node", "requires level", "gray pearl", "black pearl"],
        "Lore": ["lore of", "history of", "legend", "ancient", "the story of"],
    }

    for category, indicators in strong_indicators.items():
        for indicator in indicators:
            if indicator in content_snippet:
                scores[category] += 3

    # Weak content indicators
    for category, keywords in CATEGORIES.items():
        for kw in keywords:
            count = content_snippet.count(kw)
            if count > 0:
                scores[category] += min(count, 3)

    if scores:
        best = max(scores, key=scores.get)
        if scores[best] >= 3:
            return best

    # If page is about a character/person (proper noun style title, content mentions NPC-like things)
    if re.match(r'^[A-Z][a-z]', title) and not " " in title:
        # Single proper noun - likely a character/NPC or enemy
        if any(w in content_snippet for w in ["speak", "talk", "quest", "sell", "buy", "merchant"]):
            return "NPCs"
        if any(w in content_snippet for w in ["attack", "hostile", "damage", "health", "drops"]):
            return "Enemies"
        if any(w in content_snippet for w in ["kingdom", "king", "war", "ancient", "history"]):
            return "Lore"

    return "Misc"


def sanitize_filename(title):
    """Convert page title to a safe filename."""
    filename = title.replace(" ", "_")
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    filename = filename.strip("_.")
    if not filename:
        filename = "untitled"
    return filename[:100] + ".md"


def extract_wiki_categories(wikitext):
    """Extract [[Category:...]] from wikitext."""
    cats = re.findall(r'\[\[Category:([^\]|]+)', wikitext, re.IGNORECASE)
    return cats


def extract_description_from_wikitext(wikitext):
    """Extract in-game description from wikitext."""
    descriptions = []

    # Look for |description= in infobox templates
    desc_match = re.search(r'\|description\s*=\s*(.+?)(?:\n\||\n\}\})', wikitext, re.DOTALL)
    if desc_match:
        desc = desc_match.group(1).strip()
        if desc and desc != "N/A":
            descriptions.append(desc)

    # Look for ==Description== or ==In-Game Description== sections
    desc_section = re.search(
        r'==\s*(?:In-Game )?Description\s*==\s*\n(.*?)(?=\n==|\Z)',
        wikitext, re.DOTALL | re.IGNORECASE
    )
    if desc_section:
        desc = desc_section.group(1).strip()
        if desc:
            descriptions.append(desc)

    # Look for {{Quote|...}} templates
    quotes = re.findall(r'\{\{[Qq]uote\|([^}]+)\}\}', wikitext)
    for q in quotes:
        parts = q.split("|")
        descriptions.append(parts[0].strip())

    return descriptions


def wikitext_to_markdown(wikitext, title=""):
    """Convert Fandom wikitext to Markdown."""
    if not wikitext:
        return ""

    text = wikitext

    # Remove noinclude/includeonly tags
    text = re.sub(r'<noinclude>.*?</noinclude>', '', text, flags=re.DOTALL)
    text = re.sub(r'<includeonly>.*?</includeonly>', '', text, flags=re.DOTALL)

    # Remove infobox templates entirely (they contain structured data we extract separately)
    text = re.sub(r'\{\{[^{}]*Infobox[^{}]*(?:\{\{[^{}]*\}\}[^{}]*)*\}\}', '', text, flags=re.IGNORECASE | re.DOTALL)
    # Remove nested templates with up to 2 levels of nesting
    def remove_deep_templates(t, depth=3):
        for _ in range(depth):
            t = re.sub(r'\{\{(?:[^{}]|\{\{[^{}]*\}\})*\}\}', '', t)
        return t

    # Remove File: and Image: links first (before general link processing)
    text = re.sub(r'\[\[(?:File|Image):[^\]]*\]\]', '', text, flags=re.IGNORECASE)
    # Remove standalone File: references
    text = re.sub(r'(?:^|\n)File:[^\n]*', '', text)
    text = re.sub(r'\bFile:[^\s\]|]+(?:\|[^\n]*)?', '', text)

    # Remove Category links
    text = re.sub(r'\[\[Category:[^\]]*\]\]', '', text, flags=re.IGNORECASE)

    # Remove interwiki links (e.g., ru:..., es:...)
    text = re.sub(r'^\[\[[a-z]{2,3}:[^\]]*\]\]\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^[a-z]{2}:[^\n]+$', '', text, flags=re.MULTILINE)

    # Convert headings
    text = re.sub(r'=====(.+?)=====', r'##### \1', text)
    text = re.sub(r'====(.+?)====', r'#### \1', text)
    text = re.sub(r'===(.+?)===', r'### \1', text)
    text = re.sub(r'==(.+?)==', r'## \1', text)

    # Convert bold and italic
    text = re.sub(r"'''(.+?)'''", r'**\1**', text)
    text = re.sub(r"''(.+?)''", r'*\1*', text)

    # Convert links [[Link|Display]] -> Display, [[Link]] -> Link
    text = re.sub(r'\[\[[^]]*\|([^\]]+)\]\]', r'\1', text)
    text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)

    # Convert external links [url text] -> text
    text = re.sub(r'\[https?://[^\s\]]+ ([^\]]+)\]', r'\1', text)
    text = re.sub(r'\[https?://[^\]]+\]', '', text)

    # Convert bullet lists
    text = re.sub(r'^\*\*\*\*\s*', '        - ', text, flags=re.MULTILINE)
    text = re.sub(r'^\*\*\*\s*', '      - ', text, flags=re.MULTILINE)
    text = re.sub(r'^\*\*\s*', '    - ', text, flags=re.MULTILINE)
    text = re.sub(r'^\*\s*', '- ', text, flags=re.MULTILINE)

    # Convert numbered lists (but not heading markers)
    text = re.sub(r'^##(?!#)\s+', '1. ', text, flags=re.MULTILINE)

    # Handle templates - extract text content
    # {{Main|page}} -> See: page
    text = re.sub(r'\{\{[Mm]ain\|([^}]+)\}\}', r'*See: \1*', text)
    # {{Quote|text|source}} -> blockquote
    text = re.sub(r'\{\{[Qq]uote\|([^|}]+)(?:\|[^}]*)?\}\}', r'> \1', text)
    # Remove remaining templates
    text = remove_deep_templates(text)

    # Remove remaining HTML tags but keep content
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<ref[^>]*>.*?</ref>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<ref[^>]*/>', '', text, flags=re.IGNORECASE)
    text = re.sub(r'<gallery[^>]*>.*?</gallery>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<tabber>.*?</tabber>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<[^>]+>', '', text)

    # Clean up table markup (basic conversion)
    text = re.sub(r'\{\|[^\n]*\n', '', text)
    text = re.sub(r'\|\}', '', text)
    text = re.sub(r'^\|-[^\n]*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\![^\n]*$', '', text, flags=re.MULTILINE)
    # Table cells: |cell1||cell2 or | cell content
    text = re.sub(r'^\|[^\n]*$', '', text, flags=re.MULTILINE)

    # Remove thumb/frame image references
    text = re.sub(r'\[thumb[^\]]*\]', '', text)
    text = re.sub(r'\[frame[^\]]*\]', '', text)

    # Clean up properties/stats lines that look like |key=value
    text = re.sub(r'^\|[a-zA-Z_-]+=.*$', '', text, flags=re.MULTILINE)

    # Clean up multiple blank lines
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()

    return text


def build_page_markdown(title, content_md, descriptions=None):
    """Build final markdown file content."""
    lines = [f"# {title}\n"]

    if descriptions:
        lines.append("## In-Game Description\n")
        for desc in descriptions:
            # Clean wiki markup from description
            clean_desc = re.sub(r"'''(.+?)'''", r'\1', desc)
            clean_desc = re.sub(r"''(.+?)''", r'\1', clean_desc)
            clean_desc = re.sub(r'\[\[[^]]*\|([^\]]+)\]\]', r'\1', clean_desc)
            clean_desc = re.sub(r'\[\[([^\]]+)\]\]', r'\1', clean_desc)
            clean_desc = re.sub(r'\{\{[^}]*\}\}', '', clean_desc)
            clean_desc = clean_desc.strip()
            if clean_desc:
                lines.append(f"> {clean_desc}\n")
        lines.append("")

    if content_md:
        # Remove any leading "## Properties" section that just has raw template data
        content_md = re.sub(r'^## Properties\s*\n(?:\s*\n)*', '', content_md)
        # Remove empty sections
        content_md = re.sub(r'^(#{2,} [^\n]+)\s*\n(?=#{2,} |\Z)', '', content_md, flags=re.MULTILINE)
        lines.append(content_md)

    result = "\n".join(lines)
    # Final cleanup: remove excessive whitespace
    result = re.sub(r'\n{4,}', '\n\n\n', result)
    return result.strip() + "\n"


# === Fandom Wiki Scraper ===
def get_all_fandom_pages():
    """Get all page titles from Fandom wiki using allpages API."""
    all_pages = []
    params = {
        "action": "query",
        "list": "allpages",
        "aplimit": "500",
        "format": "json",
    }

    print("[Fandom] Fetching page list...")
    while True:
        try:
            resp = requests.get(FANDOM_API, params=params, headers=HEADERS, timeout=30)
            data = resp.json()
        except Exception as e:
            print(f"[Fandom] Error fetching page list: {e}")
            break

        pages = data.get("query", {}).get("allpages", [])
        for page in pages:
            # Skip non-article namespaces
            if page.get("ns", 0) == 0:
                all_pages.append(page["title"])

        # Check for continuation
        if "continue" in data:
            params["apcontinue"] = data["continue"]["apcontinue"]
            time.sleep(RATE_LIMIT)
        else:
            break

    print(f"[Fandom] Found {len(all_pages)} pages")
    return all_pages


def fetch_fandom_pages_batch(titles):
    """Fetch wikitext content for a batch of page titles (max 50)."""
    params = {
        "action": "query",
        "titles": "|".join(titles),
        "prop": "revisions",
        "rvprop": "content",
        "rvslots": "main",
        "format": "json",
    }

    try:
        resp = requests.get(FANDOM_API, params=params, headers=HEADERS, timeout=30)
        data = resp.json()
    except Exception as e:
        print(f"[Fandom] Error fetching batch: {e}")
        return {}

    results = {}
    pages = data.get("query", {}).get("pages", {})
    for page_id, page_data in pages.items():
        if int(page_id) < 0:
            continue  # Missing page
        title = page_data.get("title", "")
        revisions = page_data.get("revisions", [])
        if revisions:
            slots = revisions[0].get("slots", {})
            content = slots.get("main", {}).get("*", "")
            if not content:
                content = revisions[0].get("*", "")
            results[title] = content

    return results


def scrape_fandom():
    """Main Fandom scraping function."""
    pages = get_all_fandom_pages()
    if not pages:
        print("[Fandom] No pages found, skipping.")
        return {}

    all_content = {}
    batch_size = 50

    for i in range(0, len(pages), batch_size):
        batch = pages[i:i+batch_size]
        print(f"[Fandom] Fetching batch {i//batch_size + 1}/{(len(pages)-1)//batch_size + 1} ({len(batch)} pages)")

        batch_results = fetch_fandom_pages_batch(batch)
        all_content.update(batch_results)
        time.sleep(RATE_LIMIT)

    print(f"[Fandom] Successfully fetched {len(all_content)} pages")
    return all_content


# === Fextralife Wiki Scraper ===
def get_fextralife_links(url):
    """Get all wiki page links from a Fextralife page."""
    links = set()
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code != 200:
            print(f"[Fextralife] Failed to fetch {url}: {resp.status_code}")
            return links

        soup = BeautifulSoup(resp.text, "html.parser")

        # Find links within the wiki content area
        content_area = soup.find("div", {"id": "wiki-content-block"})
        if not content_area:
            content_area = soup.find("div", {"class": "wiki-content"})
        if not content_area:
            content_area = soup

        for a in content_area.find_all("a", href=True):
            href = a["href"]
            if href.startswith("/") and not href.startswith("//"):
                full_url = FEXTRALIFE_BASE + href
                # Filter out non-wiki pages
                if "/file/" not in href.lower() and "/user/" not in href.lower():
                    links.add(full_url)
            elif href.startswith(FEXTRALIFE_BASE):
                links.add(href)
    except Exception as e:
        print(f"[Fextralife] Error fetching links from {url}: {e}")

    return links


def scrape_fextralife_page(url):
    """Scrape a single Fextralife wiki page and convert to markdown."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code != 200:
            return None, None

        soup = BeautifulSoup(resp.text, "html.parser")

        # Get title
        title_el = soup.find("h1", {"class": "page-title"})
        if not title_el:
            title_el = soup.find("h1")
        title = title_el.get_text(strip=True) if title_el else ""

        if not title:
            # Extract from URL
            path = urllib.parse.urlparse(url).path
            title = urllib.parse.unquote(path.strip("/").replace("+", " "))

        # Get content
        content_area = soup.find("div", {"id": "wiki-content-block"})
        if not content_area:
            content_area = soup.find("div", {"class": "wiki-content"})
        if not content_area:
            return title, ""

        # Convert HTML to markdown
        md_lines = []
        descriptions = []

        for element in content_area.children:
            if not hasattr(element, 'name'):
                text = str(element).strip()
                if text:
                    md_lines.append(text)
                continue

            if element.name in ['h1', 'h2', 'h3', 'h4', 'h5']:
                level = int(element.name[1])
                text = element.get_text(strip=True)
                md_lines.append(f"\n{'#' * (level + 1)} {text}\n")
            elif element.name == 'p':
                text = element.get_text(strip=True)
                if text:
                    # Check for description/flavor text (often in italics)
                    em = element.find("em")
                    if em and len(em.get_text()) > len(text) * 0.7:
                        descriptions.append(em.get_text(strip=True))
                    else:
                        md_lines.append(text + "\n")
            elif element.name == 'ul':
                for li in element.find_all("li", recursive=False):
                    md_lines.append(f"- {li.get_text(strip=True)}")
                md_lines.append("")
            elif element.name == 'ol':
                for i, li in enumerate(element.find_all("li", recursive=False), 1):
                    md_lines.append(f"{i}. {li.get_text(strip=True)}")
                md_lines.append("")
            elif element.name == 'table':
                # Simple table conversion
                rows = element.find_all("tr")
                if rows:
                    for row_idx, row in enumerate(rows):
                        cells = row.find_all(["th", "td"])
                        cell_texts = [c.get_text(strip=True) for c in cells]
                        md_lines.append("| " + " | ".join(cell_texts) + " |")
                        if row_idx == 0:
                            md_lines.append("|" + "|".join(["---"] * len(cells)) + "|")
                    md_lines.append("")
            elif element.name == 'blockquote':
                text = element.get_text(strip=True)
                if text:
                    descriptions.append(text)

        content_md = "\n".join(md_lines)
        return title, (descriptions, content_md)

    except Exception as e:
        print(f"[Fextralife] Error scraping {url}: {e}")
        return None, None


def scrape_fextralife():
    """Main Fextralife scraping function."""
    print("[Fextralife] Collecting page links...")

    starting_pages = [
        f"{FEXTRALIFE_BASE}/Salt+and+Sanctuary+Wiki",
        f"{FEXTRALIFE_BASE}/Weapons",
        f"{FEXTRALIFE_BASE}/Armor",
        f"{FEXTRALIFE_BASE}/Spells",
        f"{FEXTRALIFE_BASE}/Items",
        f"{FEXTRALIFE_BASE}/Bosses",
        f"{FEXTRALIFE_BASE}/NPCs",
        f"{FEXTRALIFE_BASE}/Locations",
        f"{FEXTRALIFE_BASE}/Creeds",
        f"{FEXTRALIFE_BASE}/Classes",
    ]

    all_links = set()
    for url in starting_pages:
        links = get_fextralife_links(url)
        all_links.update(links)
        time.sleep(RATE_LIMIT)
        print(f"[Fextralife] Found {len(links)} links from {url.split('/')[-1]}")

    print(f"[Fextralife] Total unique links: {len(all_links)}")

    # Fetch individual pages
    results = {}
    count = 0
    max_pages = 300  # Limit to keep within time bounds

    for url in list(all_links)[:max_pages]:
        title, content = scrape_fextralife_page(url)
        if title and content:
            results[title] = content
            count += 1
            if count % 20 == 0:
                print(f"[Fextralife] Scraped {count}/{min(len(all_links), max_pages)} pages")
        time.sleep(RATE_LIMIT)

    print(f"[Fextralife] Successfully scraped {len(results)} pages")
    return results


# === Google Sites Scraper ===
def scrape_google_sites():
    """Attempt to scrape Google Sites wiki (best effort)."""
    print("[Google Sites] Attempting to fetch...")
    results = {}

    try:
        resp = requests.get(GOOGLE_SITES_URL, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            print(f"[Google Sites] HTTP {resp.status_code}, skipping.")
            return results

        soup = BeautifulSoup(resp.text, "html.parser")

        # Check if content is actually rendered
        body_text = soup.get_text(strip=True)
        if len(body_text) < 200:
            print("[Google Sites] Content appears JS-rendered, skipping.")
            return results

        # Try to extract some content
        main = soup.find("main") or soup.find("article") or soup.find("div", {"role": "main"})
        if main:
            text = main.get_text(separator="\n", strip=True)
            if len(text) > 100:
                results["Google_Sites_Content"] = text
                print(f"[Google Sites] Extracted some content ({len(text)} chars)")
        else:
            print("[Google Sites] No main content found, skipping.")
    except Exception as e:
        print(f"[Google Sites] Error: {e}, skipping.")

    return results


# === Main Processing ===
def process_and_save():
    """Main function to scrape, process, and save all content."""
    start_time = time.time()

    # Create category directories (clean existing ones first)
    categories_list = list(CATEGORIES.keys()) + ["Misc"]
    for cat in categories_list:
        cat_dir = os.path.join(OUTPUT_DIR, cat)
        if os.path.isdir(cat_dir):
            for f in os.listdir(cat_dir):
                if f.endswith(".md"):
                    os.remove(os.path.join(cat_dir, f))
        os.makedirs(cat_dir, exist_ok=True)

    stats = {
        "total_pages": 0,
        "pages_with_descriptions": 0,
        "category_counts": defaultdict(int),
        "sources": {"fandom": 0, "fextralife": 0, "google_sites": 0},
    }

    saved_titles = set()  # Track what we've already saved (for dedup)

    # --- Phase 1: Fandom Wiki ---
    print("\n" + "="*60)
    print("PHASE 1: Scraping Fandom Wiki")
    print("="*60)

    fandom_content = scrape_fandom()

    for title, wikitext in fandom_content.items():
        if not wikitext or len(wikitext.strip()) < 20:
            continue

        # Skip utility/meta pages
        if any(x in title for x in [":", "Template:", "Category:", "User:", "File:", "MediaWiki:"]):
            if not title.startswith("Category:"):
                continue

        # Extract categories and description
        wiki_cats = extract_wiki_categories(wikitext)
        descriptions = extract_description_from_wikitext(wikitext)

        # Convert wikitext to markdown
        content_md = wikitext_to_markdown(wikitext, title)

        if not content_md and not descriptions:
            continue

        # Classify
        category = classify_page(title, wikitext, wiki_cats)

        # Build final markdown
        final_md = build_page_markdown(title, content_md, descriptions)

        # Save file
        filename = sanitize_filename(title)
        filepath = os.path.join(OUTPUT_DIR, category, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(final_md)

        saved_titles.add(title.lower().strip())
        stats["total_pages"] += 1
        stats["category_counts"][category] += 1
        stats["sources"]["fandom"] += 1
        if descriptions:
            stats["pages_with_descriptions"] += 1

    print(f"\n[Fandom] Saved {stats['sources']['fandom']} pages")

    # --- Phase 2: Fextralife Wiki ---
    print("\n" + "="*60)
    print("PHASE 2: Scraping Fextralife Wiki")
    print("="*60)

    fextralife_content = scrape_fextralife()

    for title, data in fextralife_content.items():
        title_normalized = title.lower().strip()

        # Skip if already have from Fandom (exact match only)
        if title_normalized in saved_titles:
            continue

        descriptions, content_md = data if isinstance(data, tuple) else ([], data)

        if not content_md and not descriptions:
            continue

        # Classify
        full_content = content_md if isinstance(content_md, str) else ""
        category = classify_page(title, full_content)

        # Build markdown
        final_md = build_page_markdown(title, content_md if isinstance(content_md, str) else "",
                                        descriptions if isinstance(descriptions, list) else [])

        # Save
        filename = sanitize_filename(title)
        filepath = os.path.join(OUTPUT_DIR, category, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(final_md)

        saved_titles.add(title_normalized)
        stats["total_pages"] += 1
        stats["category_counts"][category] += 1
        stats["sources"]["fextralife"] += 1
        if descriptions:
            stats["pages_with_descriptions"] += 1

    print(f"\n[Fextralife] Added {stats['sources']['fextralife']} new pages")

    # --- Phase 3: Google Sites ---
    print("\n" + "="*60)
    print("PHASE 3: Attempting Google Sites")
    print("="*60)

    google_content = scrape_google_sites()
    for title, content in google_content.items():
        filename = sanitize_filename(title)
        filepath = os.path.join(OUTPUT_DIR, "Misc", filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"# {title}\n\n{content}\n")
        stats["total_pages"] += 1
        stats["category_counts"]["Misc"] += 1
        stats["sources"]["google_sites"] += 1

    # --- Generate README.md ---
    print("\n" + "="*60)
    print("Generating README.md")
    print("="*60)

    generate_readme(stats, categories_list)

    # --- Final Statistics ---
    elapsed = time.time() - start_time
    print("\n" + "="*60)
    print("SCRAPING COMPLETE")
    print("="*60)
    print(f"Total pages saved: {stats['total_pages']}")
    print(f"Pages with descriptions: {stats['pages_with_descriptions']}")
    print(f"Time elapsed: {elapsed:.1f}s")
    print(f"\nSources:")
    print(f"  Fandom Wiki: {stats['sources']['fandom']} pages")
    print(f"  Fextralife Wiki: {stats['sources']['fextralife']} pages")
    print(f"  Google Sites: {stats['sources']['google_sites']} pages")
    print(f"\nPages per category:")
    for cat in sorted(stats["category_counts"].keys()):
        print(f"  {cat}: {stats['category_counts'][cat]}")


def generate_readme(stats, categories_list):
    """Generate README.md with table of contents."""
    readme_lines = [
        "# Salt and Sanctuary Wiki Documentation",
        "",
        "A comprehensive collection of Salt and Sanctuary game information, scraped from multiple wiki sources.",
        "",
        "## Sources",
        "",
        "- [Salt and Sanctuary Fandom Wiki](https://saltandsanctuary.fandom.com/)",
        "- [Salt and Sanctuary Fextralife Wiki](https://saltandsanctuary.wiki.fextralife.com/)",
        "",
        f"**Total Pages: {stats['total_pages']}**",
        "",
        "## Table of Contents",
        "",
    ]

    for cat in categories_list:
        cat_dir = os.path.join(OUTPUT_DIR, cat)
        if not os.path.isdir(cat_dir):
            continue

        files = sorted([f for f in os.listdir(cat_dir) if f.endswith(".md")])
        if not files:
            continue

        readme_lines.append(f"### {cat} ({len(files)} pages)")
        readme_lines.append("")

        for f in files:
            display_name = f[:-3].replace("_", " ")
            readme_lines.append(f"- [{display_name}]({cat}/{f})")

        readme_lines.append("")

    readme_path = os.path.join(OUTPUT_DIR, "README.md")
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write("\n".join(readme_lines))

    print(f"[README] Generated with {stats['total_pages']} total pages")


if __name__ == "__main__":
    process_and_save()
