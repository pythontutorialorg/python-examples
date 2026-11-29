"""Step 2: find the links on a page.

Start the test server first:  python test_server.py
Then run:                     python steps/step2_find_links.py
"""

import asyncio
import sys
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

import aiohttp


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)


def extract_links(html: str, base_url: str) -> list[str]:
    parser = LinkParser()
    parser.feed(html)
    links = []
    for href in parser.links:
        url, _fragment = urldefrag(urljoin(base_url, href))  # make absolute, drop #part
        if urlsplit(url).scheme in ("http", "https"):  # skip mailto:, javascript:, ...
            links.append(url)
    return links


async def main(url: str) -> None:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async with session.get(url) as response:
            html = await response.text()
            for link in extract_links(html, str(response.url)):
                print(link)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"))
