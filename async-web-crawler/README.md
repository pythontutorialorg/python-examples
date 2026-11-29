# Async web crawler

A small web crawler built with asyncio and aiohttp, one piece at a time. It goes with a tutorial series on PythonTutorial.org:

1. [Fetch pages and find links](https://pythontutorial.org/concurrency/async-web-crawler)

Coming next: crawling many pages at once with a queue and workers, then robots.txt and rate limits, then retries and a command-line tool. Each part has a git tag here (`async-web-crawler-part-1`, `-part-2`, ...), so you can see the code exactly as it was at the end of that part.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install -r requirements.txt

# terminal 1: a local website to crawl
python test_server.py

# terminal 2
python steps/step1_fetch_one_page.py
python steps/step2_find_links.py
```

## Files

- `test_server.py` - a 100-page local site with a robots.txt, a PDF, a flaky page and an external link
- `steps/step1_fetch_one_page.py` - download one page with aiohttp
- `steps/step2_find_links.py` - pull the links out of it with `html.parser`

Tested on Python 3.10, 3.12 and the free-threaded 3.14t, with aiohttp 3.14.
