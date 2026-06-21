"""
Crawler Utility
================
Shared async HTTP client used by multiple agents (Security, SEO/A11y, Links).
Centralizing this avoids every agent re-implementing fetch/parse logic and
ensures consistent timeout/retry/robots.txt behavior across the whole audit.
"""

from __future__ import annotations

import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.models.schemas import PageSnapshot

DEFAULT_TIMEOUT = 15.0
USER_AGENT = "WebSentryBot/1.0 (+https://github.com/websentry-audit; agentic-auditor)"


class Crawler:
    def __init__(self, base_url: str, respect_robots_txt: bool = True):
        self.base_url = base_url.rstrip("/")
        self.domain = urlparse(base_url).netloc
        self.respect_robots_txt = respect_robots_txt
        self._robot_parser: RobotFileParser | None = None

    async def _load_robots(self, client: httpx.AsyncClient) -> None:
        if not self.respect_robots_txt:
            return
        robots_url = urljoin(self.base_url, "/robots.txt")
        parser = RobotFileParser()
        try:
            resp = await client.get(robots_url, timeout=5.0)
            if resp.status_code == 200:
                parser.parse(resp.text.splitlines())
            else:
                parser.allow_all = True
        except httpx.HTTPError:
            parser.allow_all = True
        self._robot_parser = parser

    def _can_fetch(self, url: str) -> bool:
        if not self.respect_robots_txt or self._robot_parser is None:
            return True
        return self._robot_parser.can_fetch(USER_AGENT, url)

    def is_internal(self, url: str) -> bool:
        return urlparse(url).netloc in ("", self.domain)

    async def fetch_page(self, client: httpx.AsyncClient, url: str) -> PageSnapshot:
        """Fetch a single page and extract structured data. Never raises;
        errors are captured in PageSnapshot.error so one bad page doesn't
        abort the whole crawl."""
        if not self._can_fetch(url):
            return PageSnapshot(url=url, error="Disallowed by robots.txt")

        start = time.perf_counter()
        try:
            resp = await client.get(
                url, timeout=DEFAULT_TIMEOUT, follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
        except httpx.HTTPError as exc:
            return PageSnapshot(url=url, error=f"Request failed: {exc}")

        snapshot = PageSnapshot(
            url=url,
            status_code=resp.status_code,
            load_time_ms=round(elapsed_ms, 1),
            html_size_bytes=len(resp.content),
            headers={k.lower(): v for k, v in resp.headers.items()},
        )

        content_type = resp.headers.get("content-type", "")
        if "text/html" not in content_type:
            return snapshot

        try:
            soup = BeautifulSoup(resp.text, "html.parser")
            title_tag = soup.find("title")
            snapshot.title = title_tag.get_text(strip=True) if title_tag else None

            meta_desc = soup.find("meta", attrs={"name": "description"})
            snapshot.meta_description = (
                meta_desc.get("content", "").strip() if meta_desc else None
            )

            snapshot.h1_count = len(soup.find_all("h1"))

            imgs = soup.find_all("img")
            snapshot.images_missing_alt = sum(
                1 for img in imgs
                if not img.get("alt") or not img.get("alt").strip()
            )

            links = set()
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if href.startswith(("mailto:", "tel:", "javascript:", "#")):
                    continue
                absolute = urljoin(url, href)
                links.add(absolute)
            snapshot.links_found = list(links)

        except Exception as exc:  # noqa: BLE001 - parsing must never crash the crawl
            snapshot.error = f"HTML parse warning: {exc}"

        return snapshot

    async def crawl(self, max_pages: int = 10) -> list[PageSnapshot]:
        """Breadth-first crawl starting at base_url, internal links only,
        capped at max_pages."""
        visited: set[str] = set()
        queue: list[str] = [self.base_url]
        snapshots: list[PageSnapshot] = []

        async with httpx.AsyncClient() as client:
            await self._load_robots(client)

            while queue and len(snapshots) < max_pages:
                url = queue.pop(0)
                normalized = url.rstrip("/")
                if normalized in visited:
                    continue
                visited.add(normalized)

                snapshot = await self.fetch_page(client, url)
                snapshots.append(snapshot)

                for link in snapshot.links_found:
                    if self.is_internal(link) and link.rstrip("/") not in visited:
                        queue.append(link)

        return snapshots
