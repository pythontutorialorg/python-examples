"""Step 3: crawl many pages at once with a queue and a few worker tasks.

No robots.txt, rate limit or retries yet: only use this against the test server.

Start the test server first:  python test_server.py
Then run:                     python steps/step3_queue_and_workers.py
"""

import asyncio
import sys
import time
from urllib.parse import urlsplit

import aiohttp

from step2_find_links import extract_links

WORKERS = 10
MAX_PAGES = 100


async def crawl(start_url: str) -> set[str]:
    host = urlsplit(start_url).netloc
    queue = asyncio.Queue()
    seen = {start_url}
    queue.put_nowait(start_url)

    async def worker(session):
        while True:
            url = await queue.get()
            try:
                async with session.get(url) as response:
                    if response.content_type != "text/html":
                        continue
                    html = await response.text()
                print(response.status, url)
                for link in extract_links(html, str(response.url)):
                    if urlsplit(link).netloc == host and link not in seen and len(seen) < MAX_PAGES:
                        seen.add(link)
                        queue.put_nowait(link)
            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                print("failed:", url, exc)
            finally:
                queue.task_done()

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        workers = [asyncio.create_task(worker(session)) for _ in range(WORKERS)]
        await queue.join()  # returns once every queued URL has called task_done()
        for task in workers:
            task.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
    return seen


if __name__ == "__main__":
    start = time.perf_counter()
    urls = asyncio.run(crawl(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"))
    print(f"{len(urls)} URLs in {time.perf_counter() - start:.1f}s")
