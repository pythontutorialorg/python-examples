"""Step 1: fetch one page with aiohttp.

Start the test server first:  python test_server.py
Then run:                     python steps/step1_fetch_one_page.py
"""

import asyncio
import sys

import aiohttp


async def main(url: str) -> None:
    timeout = aiohttp.ClientTimeout(total=10)  # never wait forever for a slow server
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url) as response:
            html = await response.text()
            print(response.status, response.content_type, len(html), "characters")
            print(html[:200])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/"))
