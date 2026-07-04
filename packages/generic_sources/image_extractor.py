from __future__ import annotations

import re
from typing import Any
from xml.etree.ElementTree import Element


def _strip_html(value: str) -> str:
    return re.sub(r"<[^>]+>", "", value or "").strip()


def extract_image_metadata(
    *,
    item: Element | None = None,
    description_html: str = "",
    article_url: str = "",
    source_name: str = "",
) -> dict[str, str]:
    if item is not None:
        for child in list(item):
            tag = child.tag.lower()
            if tag.endswith("thumbnail") or tag.endswith("content"):
                url = (child.attrib.get("url") or child.attrib.get("href") or "").strip()
                if url:
                    return {
                        "thumbnail": url,
                        "source_url": article_url,
                        "source_name": source_name,
                        "license_label": "",
                    }
            if tag.endswith("enclosure"):
                media_type = (child.attrib.get("type") or "").lower()
                if "image" in media_type:
                    url = (child.attrib.get("url") or child.attrib.get("href") or "").strip()
                    if url:
                        return {
                            "thumbnail": url,
                            "source_url": article_url,
                            "source_name": source_name,
                            "license_label": "",
                        }

    match = re.search(r'<img[^>]+src="([^"]+)"', description_html or "", re.I)
    if match:
        return {
            "thumbnail": match.group(1).strip(),
            "source_url": article_url,
            "source_name": source_name,
            "license_label": "",
        }

    cleaned = _strip_html(description_html)
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return {
            "thumbnail": cleaned.split()[0],
            "source_url": article_url,
            "source_name": source_name,
            "license_label": "",
        }
    return {"thumbnail": "", "source_url": "", "source_name": "", "license_label": ""}
