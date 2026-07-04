from __future__ import annotations

import re
from html import unescape
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlparse

import requests


META_PATTERNS = {
    "og:image": re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', re.I),
    "twitter:image": re.compile(r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)["\']', re.I),
    "og:title": re.compile(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', re.I),
    "og:description": re.compile(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']', re.I),
}


def http_get(url: str, config: dict[str, Any], **kwargs: Any) -> requests.Response:
    headers = kwargs.pop("headers", {})
    merged_headers = {"User-Agent": config["user_agent"]}
    merged_headers.update(headers)
    response = requests.get(url, timeout=config["download_timeout"], headers=merged_headers, **kwargs)
    response.raise_for_status()
    return response


def search_duckduckgo(query: str, config: dict[str, Any]) -> list[str]:
    url = f"https://www.bing.com/search?format=rss&q={quote_plus(query)}"
    response = http_get(url, config)
    xml = response.text
    links = re.findall(r"<link>(https?://[^<]+)</link>", xml, re.I)
    cleaned: list[str] = []
    for link in links:
        resolved = unescape(link)
        if resolved.startswith("//"):
            resolved = f"https:{resolved}"
        if "duckduckgo.com/l/?" in resolved or "bing.com/ck/a?" in resolved:
            parsed = urlparse(resolved)
            for key in ["uddg", "u"]:
                values = parse_qs(parsed.query).get(key, [])
                if values:
                    resolved = unescape(values[0])
                    break
        if "bing.com" in urlparse(resolved).netloc:
            continue
        if resolved.startswith("http") and resolved not in cleaned:
            cleaned.append(resolved)
    return cleaned


def extract_meta_preview(url: str, config: dict[str, Any]) -> dict[str, str]:
    try:
        response = http_get(url, config)
    except Exception:
        return {}
    html = response.text
    result: dict[str, str] = {}
    for key, pattern in META_PATTERNS.items():
        match = pattern.search(html)
        if match:
            result[key] = unescape(match.group(1))
    return result


def safe_account_from_url(url: str) -> str:
    parsed = urlparse(url)
    segments = [segment for segment in parsed.path.split("/") if segment]
    if not segments:
        return ""
    return segments[0].lstrip("@")


def detect_visual_type(text: str) -> str:
    lower = (text or "").lower()
    if any(term in lower for term in ["gif", "reaction gif", "tenor", "giphy"]):
        return "reaction_gif"
    if any(term in lower for term in ["meme", "viral", "reaction", "reel", "tweet", "reddit"]):
        return "meme_post"
    return "image_post"
