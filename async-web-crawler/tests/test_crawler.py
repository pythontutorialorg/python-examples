"""Tests run against the local test server. From the async-web-crawler folder:

    python -m unittest discover tests
"""

import time
import unittest
from urllib.parse import urlsplit

from aiohttp.test_utils import TestServer

from crawler import Crawler, extract_links
from test_server import HITS, make_app


class ExtractLinksTest(unittest.TestCase):
    def test_resolves_relative_links_and_drops_the_rest(self):
        html = (
            "<title> Hello </title>"
            '<a href="/a">A</a> <a href="b#top">B</a> <a href="https://other.com/x">X</a>'
            '<a href="mailto:me@example.com">mail</a> <a>no href</a>'
        )
        title, links = extract_links(html, "https://site.com/dir/page")
        self.assertEqual(title, "Hello")
        self.assertEqual(links, ["https://site.com/a", "https://site.com/dir/b", "https://other.com/x"])


class CrawlerTest(unittest.IsolatedAsyncioTestCase):
    async def crawl(self, pages=31, robots_status=200, **options):
        app = make_app(pages=pages, robots_status=robots_status)
        server = TestServer(app, host="127.0.0.1")
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.hits = app[HITS]
        options = {"delay": 0, "max_depth": 10, "max_pages": 1000, **options}
        found = await Crawler(**options).run(str(server.make_url("/")))
        return {urlsplit(page.url).path: page for page in found}

    async def test_finds_every_page_on_the_site_and_nothing_else(self):
        pages = await self.crawl()
        expected = {"/", "/files/report.pdf", "/flaky", "/private/admin"}
        expected |= {f"/page/{n}" for n in range(1, 31)}
        self.assertEqual(set(pages), expected)

    async def test_requests_each_page_once(self):
        await self.crawl()
        self.assertEqual(self.hits["/"], 1)  # the "/#details" link is the same page
        self.assertTrue(all(self.hits[f"/page/{n}"] == 1 for n in range(1, 31)))

    async def test_respects_robots_txt(self):
        pages = await self.crawl()
        self.assertEqual(self.hits["/private/admin"], 0)
        self.assertEqual(pages["/private/admin"].error, "blocked by robots.txt")

    async def test_robots_server_error_means_crawl_nothing(self):
        pages = await self.crawl(robots_status=500)
        self.assertEqual(list(pages), ["/"])
        self.assertEqual(self.hits["/"], 0)

    async def test_missing_robots_txt_means_everything_is_allowed(self):
        pages = await self.crawl(robots_status=404)
        self.assertEqual(pages["/private/admin"].status, 200)

    async def test_does_not_parse_non_html(self):
        pages = await self.crawl()
        self.assertEqual(pages["/files/report.pdf"].status, 200)
        self.assertEqual(pages["/files/report.pdf"].links, 0)

    async def test_stops_at_max_depth(self):
        pages = await self.crawl(max_depth=1)
        self.assertLessEqual(max(page.depth for page in pages.values()), 1)
        self.assertIn("/page/2", pages)
        self.assertNotIn("/page/3", pages)

    async def test_stops_at_max_pages(self):
        pages = await self.crawl(max_pages=5)
        self.assertEqual(len(pages), 5)

    async def test_delay_spaces_out_requests_to_the_same_host(self):
        start = time.monotonic()
        await self.crawl(pages=7, delay=0.05)
        # 7 pages + the PDF + /flaky = 9 requests, so at least 8 gaps.
        self.assertGreaterEqual(time.monotonic() - start, 8 * 0.05)


if __name__ == "__main__":
    unittest.main()
