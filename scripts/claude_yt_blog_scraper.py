#!/usr/bin/env python3
"""Scrape entrepreneurship YouTube transcripts and blogs/RSS feeds into Markdown."""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BASE_DIR = Path("/Users/anantraj/Desktop/NECCC/V-Business-Intelligence")
OUTPUT_DIR = BASE_DIR / "knowledge_library" / "scraped_academy"
YT_TMP_DIR = Path("/tmp/vbi_yt")
YTDLP_BIN = "/opt/homebrew/bin/yt-dlp"
REQUEST_TIMEOUT = 10
MAX_INSIGHTS_CHARS = 6000
MAX_FEED_ITEMS = 5

YT_QUERIES = [
    "Y Combinator startup unit economics",
    "Think School Indian business case study",
    "Garry Tan startup GTM",
    "Stanford eCorner entrepreneurship",
    "IIT Bombay NEC pitch",
]

BLOG_SOURCES = [
    ("paulgraham", "https://paulgraham.com/articles.html"),
    ("seths_blog", "https://seths.blog/feed/"),
    ("a16z", "https://a16z.com/feed/"),
    ("ecell_nec", "https://ecell.in/nec/"),
    ("firstround", "https://review.firstround.com/feed/"),
]

STOPWORDS = {
    "about", "above", "after", "again", "against", "all", "also", "and", "any",
    "are", "because", "been", "before", "being", "below", "between", "both",
    "but", "can", "could", "did", "does", "doing", "down", "during", "each",
    "few", "for", "from", "further", "had", "has", "have", "having", "here",
    "hers", "herself", "him", "himself", "his", "how", "into", "its", "itself",
    "just", "more", "most", "myself", "nor", "not", "now", "off", "once",
    "only", "other", "our", "ours", "ourselves", "out", "over", "own", "same",
    "she", "should", "some", "such", "than", "that", "the", "their", "theirs",
    "them", "themselves", "then", "there", "these", "they", "this", "those",
    "through", "too", "under", "until", "very", "was", "were", "what", "when",
    "where", "which", "while", "who", "whom", "why", "will", "with", "would",
    "you", "your", "yours", "yourself", "yourselves", "startup", "video",
    "transcript", "youtube", "http", "https", "www", "com",
}

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


def slugify(text: str, max_len: int = 80) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not cleaned:
        cleaned = "untitled"
    return cleaned[:max_len].strip("-") or "untitled"


def truncate_text(text: str, limit: int = MAX_INSIGHTS_CHARS) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or text[:limit]).strip() + "..."


def extract_keywords(title: str, text: str, seed_terms: list[str] | None = None, limit: int = 10) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    for term in seed_terms or []:
        t = term.strip().lower()
        if t and t not in seen:
            seen.add(t)
            candidates.append(t)

    freq: dict[str, int] = {}
    for word in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", f"{title} {title} {text[:3000]}"):
        w = word.lower().strip("-")
        if len(w) < 3 or w in STOPWORDS or w.isdigit():
            continue
        freq[w] = freq.get(w, 0) + 1

    for word, _ in sorted(freq.items(), key=lambda kv: (-kv[1], kv[0])):
        if word not in seen:
            seen.add(word)
            candidates.append(word)
        if len(candidates) >= limit:
            break

    return candidates[:limit]


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    cleaned = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?i)<(br|p|div|li|h[1-6]|tr|blockquote)[^>]*>", "\n", cleaned)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in cleaned.splitlines()]
    lines = [line for line in lines if line]
    return "\n\n".join(lines)


def fetch_url(url: str, timeout: int = REQUEST_TIMEOUT) -> str | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            raw = resp.read()
            try:
                return raw.decode(charset, errors="replace")
            except LookupError:
                return raw.decode("utf-8", errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        return None


def parse_vtt(vtt_path: Path) -> str:
    try:
        raw = vtt_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""

    timestamp_re = re.compile(r"^\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}\s*-->\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}")
    header_re = re.compile(r"^(?:WEBVTT|Kind:|Language:|NOTE\b|STYLE\b|REGION\b)", re.IGNORECASE)

    cleaned_lines: list[str] = []
    prev_norm = ""

    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if header_re.match(line):
            continue
        if timestamp_re.match(line):
            continue
        if line.isdigit():
            continue

        line = re.sub(r"<[^>]+>", " ", line)
        line = html.unescape(line)
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue

        norm = line.lower()
        if norm == prev_norm:
            continue
        if prev_norm and norm.startswith(prev_norm) and len(norm) > len(prev_norm):
            cleaned_lines[-1] = line
            prev_norm = norm
            continue

        cleaned_lines.append(line)
        prev_norm = norm

    return " ".join(cleaned_lines)


def write_markdown(
    out_dir: Path,
    slug: str,
    title: str,
    source_url: str,
    content_type: str,
    keywords: list[str],
    insights: str,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{slug}.md"
    counter = 2
    while target.exists():
        target = out_dir / f"{slug}-{counter}.md"
        counter += 1

    safe_insights = truncate_text(insights, MAX_INSIGHTS_CHARS)
    kw_str = ", ".join(keywords) if keywords else "entrepreneurship, startups"

    md = (
        f"# {title.strip() or 'Untitled'}\n\n"
        f"- **Title**: {title.strip() or 'Untitled'}\n"
        f"- **SourceURL**: {source_url}\n"
        f"- **Type**: {content_type}\n"
        f"- **Trigger Keywords**: {kw_str}\n\n"
        f"## Core Insights\n\n"
        f"{safe_insights}\n"
    )
    target.write_text(md, encoding="utf-8")
    return target


def scrape_youtube(out_dir: Path) -> list[str]:
    saved: list[str] = []
    if not Path(YTDLP_BIN).exists():
        return saved

    if YT_TMP_DIR.exists():
        shutil.rmtree(YT_TMP_DIR, ignore_errors=True)
    YT_TMP_DIR.mkdir(parents=True, exist_ok=True)

    processed_ids: set[str] = set()

    for query in YT_QUERIES:
        before_vtts = {p.name for p in YT_TMP_DIR.glob("*.vtt")}
        cmd = [
            YTDLP_BIN,
            "--write-auto-subs",
            "--write-subs",
            "--sub-lang",
            "en",
            "--skip-download",
            "--no-warnings",
            "--write-info-json",
            "--ignore-errors",
            "-o",
            "/tmp/vbi_yt/%(id)s",
            f"ytsearch2:{query}",
        ]
        try:
            subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
                check=False,
            )
        except (subprocess.SubprocessError, OSError):
            continue

        new_vtts = sorted(
            p for p in YT_TMP_DIR.glob("*.vtt") if p.name not in before_vtts
        )
        for vtt_path in new_vtts:
            vid_id = vtt_path.name.split(".", 1)[0]
            if not vid_id or vid_id in processed_ids:
                continue

            transcript = parse_vtt(vtt_path)
            if len(transcript) < 80:
                continue

            title = f"YouTube Video {vid_id}"
            source_url = f"https://www.youtube.com/watch?v={vid_id}"
            seed_terms = [w.lower() for w in query.split() if len(w) > 2]

            info_path = YT_TMP_DIR / f"{vid_id}.info.json"
            if info_path.exists():
                try:
                    info = json.loads(info_path.read_text(encoding="utf-8", errors="replace"))
                    title = info.get("title") or title
                    source_url = info.get("webpage_url") or source_url
                    for tag in info.get("tags") or []:
                        if isinstance(tag, str) and len(tag) <= 30:
                            seed_terms.append(tag.lower())
                except (OSError, json.JSONDecodeError):
                    pass

            processed_ids.add(vid_id)
            keywords = extract_keywords(title, transcript, seed_terms=seed_terms)
            slug = slugify(f"yt-{vid_id}-{title}", max_len=75)
            out_path = write_markdown(
                out_dir=out_dir,
                slug=slug,
                title=title,
                source_url=source_url,
                content_type="YouTube Transcript",
                keywords=keywords,
                insights=transcript,
            )
            saved.append(str(out_path))

    return saved


def extract_html_title(raw_html: str, fallback: str) -> str:
    match = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw_html)
    if not match:
        return fallback
    title = html.unescape(re.sub(r"\s+", " ", match.group(1))).strip()
    return title or fallback


def scrape_paul_graham(out_dir: Path, index_url: str) -> list[str]:
    saved: list[str] = []
    index_html = fetch_url(index_url)
    if not index_html:
        return saved

    skip_pages = {"index.html", "articles.html", "rss.html", "bio.html", "books.html"}
    links: list[tuple[str, str]] = []
    seen_urls: set[str] = set()

    for href, anchor_text in re.findall(r'(?is)<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', index_html):
        href_clean = href.strip()
        if not re.match(r"^[A-Za-z0-9_-]+\.html$", href_clean):
            continue
        if href_clean.lower() in skip_pages:
            continue
        full_url = urllib.parse.urljoin(index_url, href_clean)
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)
        clean_anchor = html.unescape(re.sub(r"<[^>]+>", "", anchor_text)).strip()
        links.append((full_url, clean_anchor))
        if len(links) >= 5:
            break

    for essay_url, anchor_title in links:
        essay_html = fetch_url(essay_url)
        if not essay_html:
            continue
        title = extract_html_title(essay_html, anchor_title or essay_url)
        text = strip_html(essay_html)
        if len(text) < 100:
            continue
        keywords = extract_keywords(title, text, seed_terms=["paul graham", "essays", "startups"])
        slug = slugify(f"blog-pg-{title}", max_len=75)
        out_path = write_markdown(
            out_dir=out_dir,
            slug=slug,
            title=title,
            source_url=essay_url,
            content_type="Blog Essay",
            keywords=keywords,
            insights=text,
        )
        saved.append(str(out_path))

    return saved


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(elem: ET.Element, names: tuple[str, ...]) -> str:
    for child in elem:
        if _local_name(child.tag) in names:
            parts = [child.text or ""]
            for sub in child:
                parts.append(ET.tostring(sub, encoding="unicode", method="xml"))
            joined = "".join(parts).strip()
            if joined:
                return joined
    return ""


def scrape_rss_or_atom(out_dir: Path, source_name: str, feed_url: str) -> list[str]:
    saved: list[str] = []
    xml_text = fetch_url(feed_url)
    if not xml_text:
        return saved

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return saved

    items = [el for el in root.iter() if _local_name(el.tag) in ("item", "entry")]
    for item in items[:MAX_FEED_ITEMS]:
        raw_title = _child_text(item, ("title",))
        title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip() or f"{source_name} Post"

        link = ""
        for child in item:
            if _local_name(child.tag) == "link":
                href = child.attrib.get("href", "").strip()
                text_link = (child.text or "").strip()
                if href and child.attrib.get("rel", "alternate") in ("alternate", ""):
                    link = href
                    break
                if text_link:
                    link = text_link
                    break
        if not link:
            link = feed_url

        raw_body = _child_text(item, ("encoded", "content", "description", "summary"))
        body_text = strip_html(raw_body)

        if len(body_text) < 400 and link.startswith("http") and link != feed_url:
            page_html = fetch_url(link)
            if page_html:
                page_text = strip_html(page_html)
                if len(page_text) > len(body_text):
                    body_text = page_text

        if len(body_text) < 80:
            continue

        keywords = extract_keywords(title, body_text, seed_terms=[source_name.replace("_", " "), "entrepreneurship"])
        slug = slugify(f"blog-{source_name}-{title}", max_len=75)
        out_path = write_markdown(
            out_dir=out_dir,
            slug=slug,
            title=title,
            source_url=link,
            content_type="Blog Post",
            keywords=keywords,
            insights=body_text,
        )
        saved.append(str(out_path))

    return saved


def scrape_webpage(out_dir: Path, source_name: str, page_url: str) -> list[str]:
    saved: list[str] = []
    raw_html = fetch_url(page_url)
    if not raw_html:
        return saved

    title = extract_html_title(raw_html, source_name)
    text = strip_html(raw_html)
    if len(text) < 80:
        return saved

    keywords = extract_keywords(title, text, seed_terms=[source_name.replace("_", " "), "entrepreneurship", "nec"])
    slug = slugify(f"blog-{source_name}-{title}", max_len=75)
    out_path = write_markdown(
        out_dir=out_dir,
        slug=slug,
        title=title,
        source_url=page_url,
        content_type="Blog / Web Page",
        keywords=keywords,
        insights=text,
    )
    saved.append(str(out_path))
    return saved


def scrape_blogs(out_dir: Path) -> list[str]:
    saved: list[str] = []
    for name, url in BLOG_SOURCES:
        if "paulgraham.com/articles.html" in url:
            saved.extend(scrape_paul_graham(out_dir, url))
        elif url.rstrip("/").endswith("feed"):
            saved.extend(scrape_rss_or_atom(out_dir, name, url))
        else:
            saved.extend(scrape_webpage(out_dir, name, url))
    return saved


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    yt_files = scrape_youtube(OUTPUT_DIR)
    blog_files = scrape_blogs(OUTPUT_DIR)
    all_files = yt_files + blog_files

    stats = {
        "yt_count": len(yt_files),
        "blog_count": len(blog_files),
        "files": all_files,
    }
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
