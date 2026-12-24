# Async web crawler

A small web crawler built with asyncio and aiohttp, one piece at a time. It goes with a tutorial series on PythonTutorial.org:

1. [Fetch pages and find links](https://pythontutorial.org/concurrency/async-web-crawler)
2. [Crawl many pages at once with a queue and workers](https://pythontutorial.org/concurrency/async-web-crawler-queue-workers)

Coming next: robots.txt and rate limits, then retries and a command-line tool. Each part has a git tag here (`async-web-crawler-part-1`, `-part-2`, ...), so you can see the code exactly as it was at the end of that part.

This version doesn't read robots.txt, wait between requests or retry failures yet. Only point it at `test_server.py` or a site you own.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -r requirements.txt

# terminal 1: a local website to crawl
python test_server.py

# terminal 2
python crawler.py http://127.0.0.1:8080/
```

```text
200 http://127.0.0.1:8080/
200 http://127.0.0.1:8080/page/1
...
503 http://127.0.0.1:8080/flaky
...
Crawled 10 URLs in 0.4s
```

## Files

- `test_server.py` - a 100-page local site with a robots.txt, a PDF, a flaky page and an external link
- `steps/` - the first three steps from the tutorial, each runnable on its own
- `crawler.py` - the crawler so far: a queue, workers, and limits on depth, pages and hosts
- `tests/` - tests that crawl the local site and check what the server received

## Tests

```bash
python -m unittest discover tests
```

Tested on Python 3.10, 3.12 and the free-threaded 3.14t, with aiohttp 3.14.
