"""Paywall detection from feed content.

Pure functions, no I/O. Only a positive marker excludes an article: an item with no
body, or a body we don't recognise, is never flagged. Detection looks at the shape of
the HTML rather than at words, because free posts talk about paywalls and the
"Read more" label is localised.
"""
from typing import Callable, List, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

PAYWALLED = "paywalled"


def _same_page(a: str, b: str) -> bool:
    """Compare two URLs by host and path, ignoring scheme, `www.`, query, fragment and a trailing slash."""
    def key(url: str):
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        return host, parsed.path.rstrip("/")

    ka, kb = key(a), key(b)
    return bool(ka[0]) and ka == kb


def _substack_read_more(content_html: str, item_link: str) -> bool:
    """Substack feeds truncate paid posts to a preview whose last block is a paragraph
    holding nothing but a link back to the post itself ("Read more")."""
    soup = BeautifulSoup(content_html, "html.parser")
    last = next((n for n in reversed(soup.contents)
                 if isinstance(n, Tag) or (isinstance(n, NavigableString) and n.strip())), None)
    if not isinstance(last, Tag) or last.name != "p":
        return False
    links = last.find_all("a")
    if len(links) != 1:
        return False
    link = links[0]
    # The link must be the whole paragraph, not a link inside a sentence.
    if last.get_text().strip() != link.get_text().strip():
        return False
    href = link.get("href")
    return bool(href) and _same_page(href, item_link)


# Per-platform detectors; add Ghost, Beehiiv, ... here as their fetchers land.
_DETECTORS: List[Callable[[str, str], bool]] = [_substack_read_more]


def detect_paywall(content_html: Optional[str], item_link: str) -> Optional[str]:
    """Return a reason code if the feed item is a truncated paid post, else None."""
    if not content_html or not content_html.strip() or not item_link:
        return None
    for detector in _DETECTORS:
        if detector(content_html, item_link):
            return PAYWALLED
    return None
