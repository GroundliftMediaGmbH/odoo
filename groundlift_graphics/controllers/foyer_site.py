"""Public event cards used by the GROUNDLIFT entrance display.

Only the two fixed listing URLs are ever contacted by the Odoo worker. Image
URLs are displayed by the browser. Cards can enrich, never publish, an event.
"""
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import requests
from lxml import etree, html

_logger = logging.getLogger(__name__)
BERLIN = ZoneInfo("Europe/Berlin")
LISTING = "https://groundlift.de/public-events.php"
_CANONICAL = "https://www.groundlift.de/public-events.php"
_MAX_PAGE_SIZE = 2 * 1024 * 1024
_SOLD = r"(?:ausverkauft|sold[\s-]*out)"
_PREFIX = re.compile(r"^\s*[\[(]?\s*" + _SOLD + r"(?=$|[\s!.,:)\]\-–—|])[\])!.,:\s\-–—|]*", re.I)
_SUFFIX = re.compile(r"(?:^|[\s(\[\-–—|:]+)" + _SOLD + r"[\])!.\s]*$", re.I)
_NEGATED = re.compile(r"\b(?:nicht|not|fast|nahezu|beinahe|bald|almost|nearly)\s+" + _SOLD + r"\b", re.I)


def day_bounds(utc_now):
    """The two UTC-naive domain bounds for a local calendar day (23–25 h)."""
    local = utc_now.replace(tzinfo=timezone.utc).astimezone(BERLIN)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return tuple(
        boundary.astimezone(timezone.utc).replace(tzinfo=None)
        for boundary in (start, start + timedelta(days=1))
    )


def clean_title(title):
    title = (title or "").strip()
    if _NEGATED.search(title):
        return title
    return _PREFIX.sub("", _SUFFIX.sub("", title)).strip()


def sold_label(title, description=""):
    title = title or ""
    return bool(_PREFIX.search(description or "")
                or (not _NEGATED.search(title) and (_PREFIX.search(title) or _SUFFIX.search(title))))


def image_url(value):
    """Discard unsafe schemes, userinfo, malformed URLs and export logo placeholders."""
    value = (value or "").strip()
    if not value or "\\" in value or any(ord(char) < 32 for char in value):
        return ""
    try:
        parts = urlsplit(urljoin(LISTING, value))
        if (parts.scheme not in ("https", "http") or not parts.hostname
                or parts.username is not None or parts.password is not None
                or parts.port not in (None, 80, 443)
                or re.fullmatch(r"/web/image/website/\d+/logo/?", parts.path)):
            return ""
        return parts._replace(scheme="https", netloc=parts.hostname, fragment="").geturl()
    except ValueError:
        return ""


def _card_value(card, xpath):
    values = card.xpath(xpath)
    if not values:
        return ""
    node = values[0]
    return " ".join((node if isinstance(node, str) else node.text_content()).split())


def _event_ref(link, image):
    # Direct ticket links, including external shops, are optional. Never use
    # a number from an unrelated ticket shop as an Odoo reference.
    for value, pattern in (
        (link, r"/event/(?:[^/]*-)?(\d+)(?:/|$)"),
        (image, r"/web/image/event\.event/(\d+)/"),
    ):
        try:
            parts = urlsplit(value)
        except ValueError:
            continue
        if parts.hostname == "groundlift.odoo.com":
            match = re.search(pattern, parts.path)
            if match:
                return match.group(1)
    return ""


def parse_cards(source):
    tree = html.fromstring(source, parser=html.HTMLParser(encoding="utf-8", no_network=True))
    cards = []
    for card in tree.xpath('//article[contains(concat(" ", normalize-space(@class), " "), " event-card-new ")]'):
        raw = _card_value(card, './/meta[@itemprop="startDate"]/@content')
        try:
            start = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if start.tzinfo is None:
            start = start.replace(tzinfo=BERLIN)
        title = (_card_value(card, './meta[@itemprop="name"]/@content')
                 or _card_value(card, './/h3 | .//h2'))
        if not title:
            continue
        description = (_card_value(card, './/meta[@itemprop="description"]/@content')
                       or _card_value(card, './/*[contains(@class,"event-short-description")]'))
        image = image_url(_card_value(card, './/img[@itemprop="image"]/@src')
                          or _card_value(card, './/img/@data-src | .//img/@src'))
        link = _card_value(card, './meta[@itemprop="url"]/@content | .//a[contains(@class,"btn-ticket")]/@href')
        availability = _card_value(card, './/*[@itemprop="availability"]/@content | .//*[@itemprop="availability"]/@href')
        price = _card_value(card, './/*[@itemprop="price"]/@content')
        currency = _card_value(card, './/*[@itemprop="priceCurrency"]/@content')
        valid_price = currency.upper() == "EUR" and re.fullmatch(r"\d{1,5}(?:[.,]\d{1,2})?", price)
        cards.append({
            "ref": _event_ref(link, image),
            "start": start.astimezone(timezone.utc).replace(tzinfo=None, second=0, microsecond=0),
            "name": title,
            "image": image,
            "category": _card_value(card, './/*[contains(@class,"event-cat-tag")]'),
            "sold": sold_label(title, description) or availability.rstrip("/").lower().endswith("/soldout"),
            "price": price.replace(".", ",") + " €" if valid_price else "",
        })
    return cards


def match_card(cards, event):
    """Match the exact start and reference or an unambiguous title, never just a day."""
    minute = event.date_begin.replace(second=0, microsecond=0)
    name = " ".join(clean_title(event.name).casefold().split())
    matches = []
    for card in cards:
        if card["start"] != minute:
            continue
        if card["ref"]:
            if card["ref"] == str(event.id):
                return card
        elif name and " ".join(clean_title(card["name"]).casefold().split()) == name:
            matches.append(card)
    return matches[0] if len(matches) == 1 else {}


@lru_cache(maxsize=1)
def _load_cards(minute):
    # Cache only the public website for one minute per worker, never ORM objects.
    deadline = time.monotonic() + 6
    try:
        for location in (LISTING, _CANONICAL):
            with requests.get(location, timeout=(2, 3), allow_redirects=False, stream=True) as response:
                if response.is_redirect and location == LISTING:
                    continue
                if response.status_code != 200:
                    raise ValueError("HTTP %s" % response.status_code)
                data = bytearray()
                for part in response.iter_content(chunk_size=65536):
                    if time.monotonic() > deadline:
                        raise ValueError("Zeitüberschreitung beim Laden der Eventseite")
                    data.extend(part)
                    if len(data) > _MAX_PAGE_SIZE:
                        raise ValueError("Eventseite zu groß")
                return parse_cards(bytes(data))
    except (requests.RequestException, ValueError, etree.LxmlError) as error:
        _logger.warning("Foyer: Eventseite nicht lesbar (%s), verwende Odoo-Daten.", error)
    return []


def public_cards():
    return _load_cards(int(time.monotonic() // 60))
