"""An async web crawler built with asyncio and aiohttp.

This is the version from part 2 of the series: a queue, a few workers, and limits
on what to crawl. It doesn't read robots.txt, wait between requests or retry yet
(parts 3 and 4 add those), so only point it at test_server.py or a site you own.

Step-by-step explanation: https://pythontutorial.org/concurrency/async-web-crawler-queue-workers

Usage:
    python crawler.py http://127.0.0.1:8080/
"""

from __future__ import annotations

import asyncio
import sys
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

import aiohttp

NETWORK_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError)


class LinkParser(HTMLParser):
    """Collects the href of every <a> tag and the text of <title>."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def extract_links(html: str, base_url: str) -> tuple[str, list[str]]:
    """Return the page title and its links as absolute http(s) URLs without #fragments."""
    parser = LinkParser()
    parser.feed(html)
    links = []
    for href in parser.links:
        url, _fragment = urldefrag(urljoin(base_url, href))
        if urlsplit(url).scheme in ("http", "https"):
            links.append(url)
    return parser.title.strip(), links


@dataclass
class Page:
    url: str
    depth: int
    status: int | None = None
    title: str = ""
    links: int = 0
    error: str | None = None


class Crawler:
    def __init__(
        self,
        *,
        workers: int = 5,
        max_depth: int = 2,
        max_pages: int = 100,
        timeout: float = 10,
    ) -> None:
        self.workers = workers
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.timeout = timeout
        self.pages: list[Page] = []
        self.seen: set[str] = set()
        self.hosts: set[str] = set()

    async def run(self, start_url: str) -> list[Page]:
        self.queue: asyncio.Queue[tuple[str, int]] = asyncio.Queue()
        self.hosts.add(urlsplit(start_url).netloc)
        self.enqueue(start_url, 0)

        timeout = aiohttp.ClientTimeout(total=self.timeout)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            self.session = session
            workers = [asyncio.create_task(self.worker()) for _ in range(self.workers)]
            try:
                await self.queue.join()  # wait until every queued URL has been processed
            finally:
                for task in workers:
                    task.cancel()
                await asyncio.gather(*workers, return_exceptions=True)
        return self.pages

    def enqueue(self, url: str, depth: int) -> None:
        if url in self.seen or len(self.seen) >= self.max_pages:
            return
        if urlsplit(url).netloc not in self.hosts:
            return  # stay on the site we started on
        self.seen.add(url)
        self.queue.put_nowait((url, depth))

    async def worker(self) -> None:
        while True:
            url, depth = await self.queue.get()
            try:
                self.pages.append(await self.process(url, depth))
            except Exception as exc:  # one bad page must not stop the worker
                self.pages.append(Page(url, depth, error=f"unexpected error: {exc!r}"))
            finally:
                self.queue.task_done()  # always, or queue.join() would wait forever

    async def process(self, url: str, depth: int) -> Page:
        page = Page(url=url, depth=depth)
        try:
            page.status, final_url, html = await self.fetch(url)
        except NETWORK_ERRORS as exc:
            page.error = str(exc) or type(exc).__name__
            return page

        final_host = urlsplit(final_url).netloc
        if depth == 0:
            self.hosts.add(final_host)  # the start URL may redirect, e.g. to https://www.
        self.seen.add(final_url)
        if html is None or final_host not in self.hosts:
            return page

        page.title, links = extract_links(html, final_url)
        page.links = len(links)
        if depth < self.max_depth:
            for link in links:
                self.enqueue(link, depth + 1)
        return page

    async def fetch(self, url: str) -> tuple[int, str, str | None]:
        """GET a URL. Returns (status, final URL, HTML or None)."""
        async with self.session.get(url) as response:
            html = None
            if response.content_type == "text/html":
                html = await response.text(errors="replace")
            return response.status, str(response.url), html


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"
    crawler = Crawler()
    started = time.perf_counter()
    asyncio.run(crawler.run(url))
    elapsed = time.perf_counter() - started
    for page in crawler.pages:
        print(page.status or page.error, page.url)
    print(f"Crawled {len(crawler.pages)} URLs in {elapsed:.1f}s")


if __name__ == "__main__":
    main()
