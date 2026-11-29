"""A small local website to try the crawler on, so you never hammer a real site.

Every page links to two child pages, so /page/0 .. /page/N form a tree. The home
page also carries the awkward links a real crawler has to deal with: an external
site, a page blocked by robots.txt, a PDF, a page that fails once, a mailto link.

Run it:  python test_server.py --pages 200 --latency 0.1
Then point the scripts in this folder at http://127.0.0.1:8080/
"""

import argparse
import asyncio
from collections import Counter

from aiohttp import web

ROBOTS_TXT = "User-agent: *\nDisallow: /private/\n"
HITS = web.AppKey("hits", Counter)  # request count per path, for the tests


def page_html(n: int, pages: int) -> str:
    self_url = "/" if n == 0 else f"/page/{n}"
    links = [f'<a href="/page/{c}">Page {c}</a>' for c in (2 * n + 1, 2 * n + 2) if c < pages]
    links.append('<a href="/">Home</a>')  # already seen
    links.append(f'<a href="{self_url}#details">Details</a>')  # same page, with a #fragment
    if n == 0:
        links += [
            '<a href="https://example.com/">Another site</a>',  # different host
            '<a href="/private/admin">Admin</a>',  # disallowed in robots.txt
            '<a href="/files/report.pdf">Report (PDF)</a>',  # not HTML
            '<a href="/flaky">Sometimes fails</a>',  # 503 the first time
            '<a href="mailto:hello@example.com">Email us</a>',  # not http(s)
        ]
    body = "\n".join(links)
    return f"<!doctype html><html><head><title>Page {n}</title></head><body>\n{body}\n</body></html>"


def make_app(pages: int = 100, latency: float = 0.0, robots_status: int = 200) -> web.Application:
    hits: Counter[str] = Counter()

    @web.middleware
    async def count_and_delay(request, handler):
        hits[request.path] += 1
        if latency:
            await asyncio.sleep(latency)  # pretend to be a server on the other side of the world
        return await handler(request)

    async def robots(request):
        if robots_status != 200:
            return web.Response(status=robots_status)
        return web.Response(text=ROBOTS_TXT)

    async def home(request):
        return web.Response(text=page_html(0, pages), content_type="text/html")

    async def page(request):
        n = int(request.match_info["n"])
        if n >= pages:
            raise web.HTTPNotFound()
        return web.Response(text=page_html(n, pages), content_type="text/html")

    async def flaky(request):
        if hits["/flaky"] == 1:
            return web.Response(status=503, headers={"Retry-After": "0"})
        return web.Response(text="<title>Flaky</title>It worked this time.", content_type="text/html")

    async def private(request):
        return web.Response(text="<title>Secret</title>Crawlers should not be here.", content_type="text/html")

    async def report(request):
        return web.Response(body=b"%PDF-1.4 not really a PDF", content_type="application/pdf")

    app = web.Application(middlewares=[count_and_delay])
    app[HITS] = hits
    app.router.add_get("/robots.txt", robots)
    app.router.add_get("/", home)
    app.router.add_get(r"/page/{n:\d+}", page)
    app.router.add_get("/flaky", flaky)
    app.router.add_get("/private/{name}", private)
    app.router.add_get("/files/report.pdf", report)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Serve a small fake website for the crawler.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--pages", type=int, default=100, help="number of /page/N pages")
    parser.add_argument("--latency", type=float, default=0.1, help="seconds before each response")
    args = parser.parse_args()
    web.run_app(make_app(args.pages, args.latency), host=args.host, port=args.port)
