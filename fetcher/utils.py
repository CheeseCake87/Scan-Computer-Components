import asyncio
import logging
from pathlib import Path
from typing import Self

import nodriver as uc
from bs4 import BeautifulSoup

l = logging.getLogger('daily-runner')

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/91.0.4472.124 Safari/537.36"
}


async def _start_browser(attempts: int = 4):
    """Start nodriver's Chrome, retrying the initial CDP connection.

    A cold Chrome launch (first launch after a reboot or a Chrome update, or
    while macOS re-verifies the app) can take longer than nodriver's built-in
    ~2.75s connect budget, which surfaces as the misleading
    "Failed to connect to browser / running as root" error. Retrying gives the
    browser time to come up.
    """
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return await uc.start(headless=False, sandbox=False)
        except Exception as e:  # noqa: BLE001 - nodriver raises a bare Exception here
            last_error = e
            l.warning(f"Browser start failed (attempt {attempt}/{attempts}): {e}")
            await asyncio.sleep(3)
    raise RuntimeError(f"Could not start browser after {attempts} attempts") from last_error


class Fetcher:
    """A single long-lived browser that loads each URL in its own tab.

    The browser is started lazily on the first fetch and kept open for the
    lifetime of the session; every ``fetch`` opens a fresh tab and closes it
    afterwards, so cookies/consent accepted in one tab carry over to the next.
    Use as an async context manager so the browser is always stopped.
    """

    def __init__(self, settle: float = 10):
        self._browser = None
        self._settle = settle

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.close()

    async def close(self) -> None:
        if self._browser is not None:
            self._browser.stop()
            self._browser = None

    async def fetch(self, url: str) -> str:
        if self._browser is None:
            self._browser = await _start_browser()

        tab = await self._browser.get(url, new_tab=True)
        try:
            await tab.sleep(self._settle)
            return await tab.get_content()
        finally:
            await tab.close()


async def fetch_html(fetcher: Fetcher, url: str, html_file: Path) -> str:
    l.info(f"Fetching HTML from {url}")

    result = await fetcher.fetch(url)

    html_file.write_text(result, encoding="utf-8")

    return result


def mix_soup(html: str):
    s = BeautifulSoup(html, "html.parser")
    return s.find_all("li", class_="product")


def morph_to_int(price) -> float:
    if price == "999999.00":
        return 0
    try:
        return int(
            price.replace(",", "").replace("$", "").replace("£", "").replace(".", "")
        )
    except ValueError:
        return 0


def check_availability(product_flags, price):
    if price == "999999.00":
        return "Unavailable"

    if product_flags:
        if isinstance(product_flags, str):
            if product_flags.startswith("000000"):
                return "Out of Stock"

    return "In Stock"


def process_products(products: list):
    col = {}
    for m_prod in products:
        ln_number = m_prod.find("span", class_="linkNo")

        col[ln_number.text] = {
            "ln_number": ln_number.text,
            "manufacturer": m_prod.attrs.get("data-manufacturer"),
            "description": m_prod.attrs.get("data-description")
            .replace("™", "")
            .replace("/", ""),
            "price": morph_to_int(m_prod.attrs.get("data-price")),
            "availability": check_availability(
                m_prod.attrs.get("data-productflags"), m_prod.attrs.get("data-price")
            ),
        }

    return col


def apply_filter(parent_key: str, collection: dict) -> dict:
    processed: dict = {}

    for key, value in collection.items():
        lower_desc = value["description"].lower()

        if value["availability"] != "In Stock":
            continue

        if value["manufacturer"] in ["klevv", "Club 3D"]:
            continue

        if "refurbished" in lower_desc:
            continue

        if "bundle" in lower_desc:
            continue

        if "cpu" in parent_key:
            if " matx" in lower_desc:
                continue
            if " atx" in lower_desc:
                continue
            if " e-atx" in lower_desc:
                continue
            if " mitx" in lower_desc:
                continue
            if " mini-itx" in lower_desc:
                continue

        processed[key] = value

    return processed
