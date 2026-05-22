from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, Tag

BASE_URL = "http://homeoint.org/books/boericmm/"
OUTPUT_FILE = Path("boericke_remedies.json")
FAILED_FILE = Path("failed_urls.txt")
REQUEST_DELAY = 0.75
LETTERS = "abcdefghijklmnopqrstuvwxyz"

SESSION = requests.Session()
SESSION.headers.update(
    {"User-Agent": "Mozilla/5.0 (compatible; BoerickeScraper/1.0)"}
)


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def fetch_url(url: str) -> str | None:
    try:
        response = SESSION.get(url, timeout=60)
        response.raise_for_status()
        return response.text
    except requests.RequestException as exc:
        print(f"  ERROR fetching {url}: {exc}", file=sys.stderr)
        return None


def log_failed_url(url: str) -> None:
    with FAILED_FILE.open("a", encoding="utf-8") as handle:
        handle.write(url + "\n")


def fetch_letter_index(letter: str) -> str | None:
    letter = letter.lower()
    url = urljoin(BASE_URL, f"{letter}.htm")
    return fetch_url(url)


def parse_remedy_links(html: str, letter: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    blockquote = soup.find("blockquote")
    if not blockquote:
        return []

    links: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for anchor in blockquote.find_all("a", href=True):
        href = anchor["href"].strip()
        if not href.endswith(".htm") or href.startswith("../"):
            continue

        abbreviation = clean_text(anchor.get_text()).upper()
        if not abbreviation:
            continue

        source_url = urljoin(urljoin(BASE_URL, f"{letter.lower()}.htm"), href)
        if source_url in seen_urls:
            continue
        seen_urls.add(source_url)

        index_full_name = ""
        parent = anchor.parent
        if parent:
            line_text = clean_text(parent.get_text(" ", strip=True))
            if "------>" in line_text:
                _, _, rest = line_text.partition("------>")
                index_full_name = clean_text(rest.split("(")[0])

        links.append(
            {
                "abbreviation": abbreviation,
                "source_url": source_url,
                "index_full_name": index_full_name,
            }
        )

    return links


KNOWN_SECTIONS = frozenset(
    {
        "Abdomen",
        "Back",
        "Bladder",
        "Blood",
        "Breasts",
        "Causation",
        "Chest",
        "Clinical",
        "Ears",
        "Extremities",
        "Eyes",
        "Face",
        "Female",
        "Fever",
        "Food",
        "General",
        "Genitals",
        "Head",
        "Heart",
        "Kidneys",
        "Limbs",
        "Lungs",
        "Male",
        "Mind",
        "Modalities",
        "Mouth",
        "Neck",
        "Nose",
        "Rectum",
        "Relationship",
        "Relationships",
        "Respiratory",
        "Skin",
        "Sleep",
        "Stomach",
        "Stool",
        "Throat",
        "Urine",
        "Urinary",
        "Dose",
    }
)

_SECTION_PATTERN = "|".join(
    re.escape(name) for name in sorted(KNOWN_SECTIONS, key=len, reverse=True)
)
SECTION_SPLIT = re.compile(rf"\b({_SECTION_PATTERN})\.--\s*")


def _find_title_paragraph(soup: BeautifulSoup) -> Tag | None:
    for anchor in soup.find_all("a", attrs={"name": True}):
        parent = anchor.find_parent("p")
        if parent and parent.find("b"):
            return parent

    for bold in soup.find_all("b"):
        text = bold.get_text("\n", strip=True)
        if not text or ".--" in text:
            continue
        upper_text = text.upper()
        if "MATERIA MEDICA" in upper_text or "BOERICKE" in upper_text:
            continue
        lines = [clean_text(line) for line in text.split("\n") if clean_text(line)]
        if not lines:
            continue
        if len(lines[0]) > 8 and lines[0] == lines[0].upper():
            return bold.find_parent("p") or bold.parent
    return None


def _parse_title_paragraph(title_p: Tag) -> tuple[str, str | None]:
    bold = title_p.find("b") if hasattr(title_p, "find") else None
    if not bold:
        text = clean_text(title_p.get_text("\n", strip=True))
        return text, None

    lines = [
        clean_text(line)
        for line in bold.get_text("\n", strip=True).split("\n")
        if clean_text(line) and not (line.startswith("(") and line.endswith(")"))
    ]
    if not lines:
        return "", None
    if len(lines) == 1:
        return _split_title_and_common(lines[0])
    full_name = lines[0]
    common_name = lines[1] if len(lines[1]) < 80 else None
    return full_name, common_name


def _split_title_and_common(title_text: str) -> tuple[str, str | None]:
    title_text = clean_text(title_text)
    if not title_text:
        return "", None

    parts = title_text.split()
    for idx in range(1, len(parts)):
        token = parts[idx]
        if token and token[0].islower():
            return " ".join(parts[:idx]), " ".join(parts[idx:])
    return title_text, None


def _find_content_container(title_p: Tag) -> Tag:
    node = title_p
    best = title_p
    for _ in range(15):
        parent = node.parent
        if parent is None or parent.name in {"html", "[document]"}:
            break
        text = parent.get_text()
        if ".--" in text and len(text) > len(best.get_text()) + 50:
            best = parent
        node = parent
    return best


def _extract_body_text(container: Tag, common_name: str | None) -> str:
    text = clean_text(container.get_text(" ", strip=True))

    if common_name and common_name in text:
        text = text.split(common_name, 1)[1].strip()
    else:
        for bold in container.find_all("b"):
            title_text = clean_text(bold.get_text("\n", strip=True))
            if title_text and ".--" not in title_text:
                if title_text in text:
                    text = text.split(title_text, 1)[-1].strip()
                break

    for stop in ("Copyright ©", "Copyright"):
        if stop in text:
            text = text.split(stop)[0].strip()
    if text.endswith(" Home"):
        text = text[:-5].strip()
    return text


def _parse_body_text(
    body_text: str,
) -> tuple[str, dict[str, str], str | None]:
    parts = SECTION_SPLIT.split(body_text)
    if len(parts) < 2:
        return body_text, {}, None

    general = clean_text(parts[0])
    sections: dict[str, str] = {}
    relationships: str | None = None

    index = 1
    while index < len(parts) - 1:
        name = clean_text(parts[index])
        content = clean_text(parts[index + 1])
        index += 2
        if not name:
            continue
        if name in {"Relationship", "Relationships"}:
            relationships = clean_text(
                f"{relationships} {content}".strip() if relationships else content
            )
        else:
            if name in sections:
                sections[name] = clean_text(f"{sections[name]} {content}")
            else:
                sections[name] = content

    return general, sections, relationships


def scrape_remedy_page(
    html: str,
    abbreviation: str,
    letter: str,
    source_url: str,
    index_full_name: str = "",
) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "html.parser")
    title_p = _find_title_paragraph(soup)
    if not title_p:
        return None

    full_name, common_name = _parse_title_paragraph(title_p)
    if not full_name and index_full_name:
        full_name = index_full_name

    container = _find_content_container(title_p)
    body_text = _extract_body_text(container, common_name)
    general, sections, relationships = _parse_body_text(body_text)

    if not full_name:
        title_tag = soup.find("title")
        if title_tag:
            full_name = clean_text(title_tag.get_text()).split("-")[0].strip()

    return {
        "abbreviation": abbreviation.upper(),
        "full_name": full_name or abbreviation,
        "common_name": common_name,
        "source_url": source_url,
        "letter": letter.upper(),
        "general": general,
        "sections": sections,
        "relationships": relationships,
    }


def load_existing_remedies() -> tuple[list[dict[str, Any]], set[str]]:
    if not OUTPUT_FILE.exists():
        return [], set()

    with OUTPUT_FILE.open(encoding="utf-8") as handle:
        data = json.load(handle)

    scraped_urls = {item["source_url"] for item in data if "source_url" in item}
    return data, scraped_urls


def save_output(remedies: list[dict[str, Any]]) -> None:
    remedies_sorted = sorted(
        remedies,
        key=lambda item: (item.get("letter", ""), item.get("abbreviation", "")),
    )
    with OUTPUT_FILE.open("w", encoding="utf-8") as handle:
        json.dump(remedies_sorted, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def scrape_all() -> None:
    remedies, scraped_urls = load_existing_remedies()
    if not FAILED_FILE.exists():
        FAILED_FILE.write_text("", encoding="utf-8")

    total_scraped = len(remedies)

    for letter in LETTERS:
        html = fetch_letter_index(letter)
        time.sleep(REQUEST_DELAY)
        if not html:
            log_failed_url(urljoin(BASE_URL, f"{letter}.htm"))
            print(f"[{letter.upper()}] Failed to fetch index page")
            continue

        links = parse_remedy_links(html, letter)
        total_for_letter = len(links)
        letter_count = 0

        for link in links:
            source_url = link["source_url"]
            if source_url in scraped_urls:
                letter_count += 1
                continue

            page_html = fetch_url(source_url)
            time.sleep(REQUEST_DELAY)

            if not page_html:
                log_failed_url(source_url)
                continue

            remedy = scrape_remedy_page(
                page_html,
                link["abbreviation"],
                letter,
                source_url,
                link.get("index_full_name", ""),
            )

            if remedy is None:
                log_failed_url(source_url)
                print(f"  Failed to parse: {source_url}")
                continue

            remedies.append(remedy)
            scraped_urls.add(source_url)
            total_scraped += 1
            letter_count += 1
            save_output(remedies)

            print(
                f"[{letter.upper()}] Scraped {letter_count}/{total_for_letter} - "
                f"{remedy['full_name']}"
            )

        print(f"[{letter.upper()}] Letter complete ({letter_count} remedies)")

    print(f"\nDone. Total remedies: {total_scraped}")
    print(f"Output: {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    scrape_all()
