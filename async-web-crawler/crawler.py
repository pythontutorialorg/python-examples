"""An async web crawler built with asyncio and aiohttp.

This is the version from part 3 of the series: a queue and workers that stay on
one site, read robots.txt, wait between requests to the same host and say who
they are. Part 4 adds retries and a command-line tool.

Step-by-step explanation: https://pythontutorial.org/concurrency/async-web-crawler-robots-rate-limits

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
from urllib.robotparser import RobotFileParser

import aiohttp

# Identify your crawler. For real crawls, add a URL or email where site owners can reach you.
USER_AGENT = "python-examples-crawler/1.0"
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


class HostLimiter:
    """Makes requests to the same host start at least `delay` seconds apart."""

    def __init__(self) -> None:
        self._next_start: dict[str, float] = {}

    async def wait(self, host: str, delay: float) -> None:
        # No lock needed: nothing awaits between reading and updating _next_start,
        # so no other task can run in between.
        now = time.monotonic()
        start = max(now, self._next_start.get(host, 0.0))
        self._next_start[host] = start + delay
        if start > now:
            await asyncio.sleep(start - now)


class Crawler:
    def __init__(
        self,
        *,
        workers: int = 5,
        max_depth: int = 2,
        max_pages: int = 100,
        delay: float = 0.5,
        timeout: float = 10,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.workers = workers
        self.max_depth = max_depth
        self.max_pages = max_pages
        self.delay = delay
        self.timeout = timeout
        self.user_agent = user_agent
        self.pages: list[Page] = []
        self.seen: set[str] = set()
        self.hosts: set[str] = set()
        self.limiter = HostLimiter()
        self.robots: dict[str, asyncio.Task[RobotFileParser]] = {}

    async def run(self, start_url: str) -> list[Page]:
        self.queue: asyncio.Queue[tuple[str, int]] = asyncio.Queue()
        self.hosts.add(urlsplit(start_url).netloc)
        self.enqueue(start_url, 0)

        timeout = aiohttp.ClientTimeout(total=self.timeout)
        headers = {"User-Agent": self.user_agent}
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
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
        robots = await self.get_robots(url)
        if not robots.can_fetch(self.user_agent, url):
            page.error = "blocked by robots.txt"
            return page
        delay = max(self.delay, robots.crawl_delay(self.user_agent) or 0)

        try:
            page.status, final_url, html = await self.fetch(url, delay)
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

    async def fetch(self, url: str, delay: float) -> tuple[int, str, str | None]:
        """GET a URL once its host is free. Returns (status, final URL, HTML or None)."""
        await self.limiter.wait(urlsplit(url).netloc, delay)
        async with self.session.get(url) as response:
            html = None
            if response.content_type == "text/html":
                html = await response.text(errors="replace")
            return response.status, str(response.url), html

    async def get_robots(self, url: str) -> RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.robots:
            # Store the task, not the result, so workers that ask at the same time
            # share one download instead of each fetching robots.txt.
            self.robots[origin] = asyncio.create_task(self.load_robots(origin))
        return await self.robots[origin]

    async def load_robots(self, origin: str) -> RobotFileParser:
        robots = RobotFileParser()
        try:
            async with self.session.get(f"{origin}/robots.txt") as response:
                if response.status >= 500:
                    robots.disallow_all = True  # server error: assume nothing is allowed (RFC 9309)
                elif response.status >= 400:
                    robots.allow_all = True  # no robots.txt: everything is allowed
                else:
                    robots.parse((await response.text(errors="replace")).splitlines())
        except NETWORK_ERRORS:
            robots.disallow_all = True
        return robots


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
