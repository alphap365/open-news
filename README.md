# Open News — Deprecated

> **Open News is deprecated and archived. Development has moved to
> [rsnews](https://github.com/alphap365/rsnews) — install it from PyPI:
> https://pypi.org/project/rsnews/**

This repository is read-only as of 2026-12-25. Version `1.0.8` is the
final release; it exists only to point existing users at the successor.
No further features or fixes will be made here.

## Why

Open News began as a Python toolkit (`open-news-api` on PyPI). Its
successor, **rsnews**, is a ground-up rewrite in pure Rust with the
same acquisition → extraction → processing → export pipeline:

- **Faster** — measured on identical workloads: offline processing
  ~15× the Python implementation, feed parsing ~20× `feedparser`,
  article extraction ~5× `trafilatura`, and Google News search that
  actually decodes publisher URLs (~3.3s vs ~34s here, where decoding
  currently fails against Google's redirect behaviour).
- **Single binary** — discovery (Google/Bing/Yahoo/DuckDuckGo/GDELT),
  RSS/OPML/sitemap discovery, extraction, clustering, ranking,
  summarization, and all exports in one 6.7 MB pure-Rust executable.
- **Same workflows** — CLI, Python wrapper, and MCP server included.

## Migration

| Open News (Python) | rsnews |
|---|---|
| `pip install open-news-api` | `pip install rsnews` (or `uv add rsnews`) |
| `from open_news import fetch, search, get_article` | `import rsnews` — same-named functions returning dicts |
| `open-news fetch/search/extract/discover/…` | `rsnews fetch/search/extract/discover/…` |
| `open-news-mcp` | `rsnews-mcp` (cargo build `--features mcp`) |
| Docs in `docs/` | https://github.com/alphap365/rsnews (`README.md`, `docs/API.md`) |

```python
# before
from open_news import search
stories = search("climate policy", country="IN", max_results=5)

# after
import rsnews
stories = rsnews.search("climate policy", country="IN", limit=5)
```

## Status

- Repository: archived (read-only) after the 1.0.8 release
- PyPI `open-news-api`: no further uploads planned
- Issues/PRs: closed — please use the rsnews repository instead

Thank you to everyone who used, contributed to, and filed issues
against Open News. The successor lives at
**https://github.com/alphap365/rsnews**.
