#!/usr/bin/env python3
"""Command-line interface for open-news."""

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, cast

from .api import (
    discover_and_get,
    fetch,
    get_article,
    search,
    search_site,
    stream_search,
)
from .processing.batch import batch_summarize, search_and_summarize
from .processing.cluster import cluster_articles
from .processing.rank import rank_articles
from .processing.token_filter import filter_articles

__all__ = ["main"]


# ----------------------------------------------------------------------
# User preferences, read from a hand-edited JSON file.
# Only used to set argparse *defaults* — any flag the person actually
# passes on the command line still wins.
# ----------------------------------------------------------------------

_CONFIG_PATH = os.path.expanduser("~/.config/open-news/config.json")


def _load_user_config() -> Dict[str, Any]:
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def save_config(data: Dict[str, Any]) -> None:
    """Merge and persist user config. Used by the TUI's SAVE SETTINGS button."""
    merged = _load_user_config()
    merged.update(data)
    try:
        os.makedirs(os.path.dirname(_CONFIG_PATH), exist_ok=True)
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


_CONFIG = _load_user_config()


# ----------------------------------------------------------------------
# Minimal color helper — no dependency, disables itself when not useful.
# ----------------------------------------------------------------------


class _Color:
    def __init__(self) -> None:
        self.enabled = (
            sys.stdout.isatty()
            and os.environ.get("NO_COLOR") is None
            and os.environ.get("TERM") != "dumb"
        )
        if self.enabled and os.name == "nt":
            try:
                import colorama  # optional, only used if already installed

                colorama.init()
            except ImportError:
                # ANSI works natively on Windows 10+ terminals anyway;
                # if it doesn't render cleanly, NO_COLOR=1 is the escape hatch.
                pass

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def bold(self, t):
        return self._wrap("1", t)

    def dim(self, t):
        return self._wrap("2", t)

    def cyan(self, t):
        return self._wrap("36", t)

    def green(self, t):
        return self._wrap("32", t)

    def yellow(self, t):
        return self._wrap("33", t)

    def red(self, t):
        return self._wrap("31", t)


C = _Color()


# ----------------------------------------------------------------------
# Output rendering
# ----------------------------------------------------------------------


def _save(data: Any, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str, ensure_ascii=False)
    print(C.dim(f"Saved to {path}"), file=sys.stderr)


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, default=str, ensure_ascii=False))


def _print_articles_pretty(articles: List[Dict]) -> None:
    if not articles:
        print(C.yellow("No articles found."))
        return
    for i, a in enumerate(articles, 1):
        title = a.get("title") or "Untitled"
        sources = a.get("sources") or []
        if not sources:
            source = a.get("source") or a.get("meta", {}).get("site_name") or ""
            sources = [source] if source else []
        source = ", ".join(sources)
        date = a.get("published") or a.get("publish_date") or ""
        url = a.get("url") or ""
        print(f"{C.bold(f'[{i}]')} {C.cyan(title)}")
        meta_bits = [b for b in (source, date) if b]
        if meta_bits:
            print(f"    {C.dim(' | '.join(meta_bits))}")
        print(f"    {url}")
        similar_articles = a.get("similar_articles") or []
        if similar_articles:
            print(f"    {C.dim('Similar coverage:')}")
            for related in similar_articles[:5]:
                related_source = (
                    related.get("source")
                    or related.get("meta", {}).get("site_name")
                    or "Unknown source"
                )
                related_title = related.get("title") or "Untitled"
                related_url = related.get("url") or ""
                print(f"      {related_source}: {related_title} {related_url}".rstrip())
            if len(similar_articles) > 5:
                print(f"      {C.dim(f'+{len(similar_articles) - 5} more reports')}")
    print(C.dim(f"\n{len(articles)} article(s)."))


def _print_article_pretty(article: Dict) -> None:
    title = article.get("title") or "Untitled"
    print(C.bold(C.cyan(title)))
    print(C.dim("-" * min(70, max(20, len(title)))))
    source = article.get("source") or ""
    date = article.get("publish_date") or ""
    if source or date:
        print(C.dim(f"{source}  {date}".strip()))
    authors = article.get("authors") or []
    if authors:
        print(f"By: {', '.join(authors)}")
    print(f"URL: {article.get('url', '')}")
    text = (article.get("text") or "").strip()
    if text:
        print()
        print(text[:2000])
        if len(text) > 2000:
            print(C.dim("\n[truncated — full text in JSON/--save output]"))
    else:
        print(C.yellow("\nNo article text extracted from this URL."))


def _print_summaries_pretty(results: List[Dict]) -> None:
    ok = [r for r in results if r.get("status") == "success"]
    failed = [r for r in results if r.get("status") != "success"]
    for r in ok:
        print(C.bold(C.cyan(r.get("title") or r.get("url", "Untitled"))))
        print(f"  {r.get('summary', '')}")
        print(C.dim(f"  {r.get('url', '')}"))
        print()
    if failed:
        print(C.red(f"{len(failed)} failed:"))
        for r in failed:
            print(f"  {r.get('url', '')} — {r.get('error', 'unknown error')}")
    print(C.dim(f"{len(ok)}/{len(results)} succeeded."))


def _print_clusters_pretty(clusters: List[Dict]) -> None:
    if not clusters:
        print(C.yellow("No clusters found."))
        return
    for c in clusters:
        cid = c.get("id", "?")
        label = c.get("label") or f"Cluster {cid}"
        size = c.get("size", 0)
        sources = c.get("sources") or []
        print(f"{C.bold(f'[{cid}]')} {C.cyan(label)}  {C.dim(f'({size} article(s))')}")
        if sources:
            shown = ", ".join(sources[:5])
            more = f" +{len(sources) - 5}" if len(sources) > 5 else ""
            print(f"    {C.dim('Sources: ' + shown + more)}")
        rep = c.get("representative") or {}
        rep_url = rep.get("url", "")
        if rep_url:
            print(f"    {rep_url}")
    print(C.dim(f"\n{len(clusters)} cluster(s)."))


def _emit(data: Any, args: argparse.Namespace, kind: str) -> None:
    """Route output to JSON / pretty / --save / --export-* per the shared output flags."""
    if getattr(args, "save", None):
        _save(data, args.save)

    if args.format == "json":
        _print_json(data)
    elif kind == "articles":
        _print_articles_pretty(data)
    elif kind == "article":
        _print_article_pretty(data)
    elif kind == "summaries":
        _print_summaries_pretty(data)
    elif kind == "clusters":
        _print_clusters_pretty(data)
    else:
        _print_json(data)

    # Clean exports (independent of --save / --format)
    md_path = getattr(args, "export_md", None)
    json_path = getattr(args, "export_json", None)
    jsonld_path = getattr(args, "export_jsonld", None)
    csv_path = getattr(args, "export_csv", None)
    text_path = getattr(args, "export_text", None)
    if not any((md_path, json_path, jsonld_path, csv_path, text_path)):
        return

    export_items = [data] if isinstance(data, dict) else list(data)
    try:
        from . import export as _export

        if md_path:
            _export.to_markdown(
                export_items,
                path=md_path,
                title=getattr(args, "export_title", None),
                include_all_members=getattr(args, "export_all_members", False),
            )
            print(C.dim(f"Markdown export written to {md_path}"), file=sys.stderr)
        if json_path:
            _export.to_json(export_items, path=json_path)
            print(C.dim(f"JSON export written to {json_path}"), file=sys.stderr)
        if jsonld_path:
            _export.to_jsonld(export_items, path=jsonld_path)
            print(C.dim(f"JSON-LD export written to {jsonld_path}"), file=sys.stderr)
        if csv_path:
            _export.to_csv(export_items, path=csv_path)
            print(C.dim(f"CSV export written to {csv_path}"), file=sys.stderr)
        if text_path:
            _export.to_text(export_items, path=text_path)
            print(C.dim(f"Text export written to {text_path}"), file=sys.stderr)
    except Exception as e:
        print(C.red(f"Export failed: {e}"), file=sys.stderr)


def _csv_list(value: Optional[str]) -> Optional[List[str]]:
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


def _apply_post_processing(results: List[Dict], args: argparse.Namespace) -> List[Dict]:
    """Topic filter + optional re-rank, applied after the pipeline.
    Kept outside run_pipeline() so the processing config (FetchConfig /
    SearchConfig) doesn't need to grow new fields."""
    topic = getattr(args, "topic", None)
    if topic:
        results = filter_articles(
            results,
            topic=topic,
            topic_mode=getattr(args, "topic_mode", "any"),
        )
    rank_query = getattr(args, "rank_query", None)
    if rank_query:
        results = rank_articles(
            results,
            query=rank_query,
            method=getattr(args, "rank_method", "auto"),
        )
    return results


# ----------------------------------------------------------------------
# Shared argument groups
# ----------------------------------------------------------------------


def _add_output_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--format",
        choices=["pretty", "json"],
        default=_CONFIG.get("format", "pretty"),
        help="Output style (default: pretty, or your configured default). Use json for scripting/piping.",
    )
    p.add_argument(
        "--save",
        metavar="FILE",
        help="Also write the raw JSON result to FILE (includes internal keys).",
    )
    p.add_argument(
        "--export-md", metavar="FILE", help="Write a clean Markdown export to FILE."
    )
    p.add_argument(
        "--export-json",
        metavar="FILE",
        help="Write a clean, schema-versioned JSON export to FILE.",
    )
    p.add_argument(
        "--export-jsonld",
        metavar="FILE",
        help="Write Schema.org JSON-LD to FILE.",
    )
    p.add_argument("--export-csv", metavar="FILE", help="Write structured CSV to FILE.")
    p.add_argument(
        "--export-text",
        metavar="FILE",
        help="Write labeled plain-text context to FILE.",
    )
    p.add_argument(
        "--export-title",
        metavar="TITLE",
        help="Document title for the Markdown export.",
    )
    p.add_argument(
        "--export-all-members",
        action="store_true",
        help="Markdown export: include every cluster member, not just the representative.",
    )


def _add_filter_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--whitelist",
        metavar="DOMAINS",
        help="Comma-separated domains to keep, e.g. bbc.com,reuters.com",
    )
    p.add_argument(
        "--blacklist", metavar="DOMAINS", help="Comma-separated domains to drop."
    )
    p.add_argument(
        "--topic",
        metavar="TERMS",
        help="Topic filter (comma-separated). Matches title/description/text/category/keywords.",
    )
    p.add_argument(
        "--topic-mode",
        choices=["any", "all", "exact_phrase"],
        default="any",
        help="How --topic terms combine (default: any).",
    )


def _add_rank_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--rank-query",
        metavar="QUERY",
        help="Re-rank results by relevance to this query (BM25 if bm25s is installed, else TF-IDF).",
    )
    p.add_argument(
        "--rank-method",
        choices=["auto", "bm25", "tfidf", "basic"],
        default="auto",
        help="Ranking backend (default: auto = bm25 > tfidf).",
    )


def _add_fetch_content_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--full-content",
        action="store_true",
        help="Crawl+extract full text for each result.",
    )
    p.add_argument(
        "--js",
        action="store_true",
        help="Use headless-browser rendering for --full-content/extract.",
    )


# ----------------------------------------------------------------------
# Parser
# ----------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="open-news",
        description="Fetch, search, and extract news articles from the command line.",
        epilog=(
            "Examples:\n"
            "  open-news fetch --category tech --limit 5\n"
            '  open-news search "artificial intelligence" --mode all --exclude sports\n'
            '  open-news search "ai safety" --topic "policy,EU" --rank-query "eu ai act" \\\n'
            "      --export-md ai.md --export-json ai.json\n"
            "  open-news cluster --query openai --limit 40 --drop-singletons \\\n"
            "      --export-md clusters.md --export-all-members\n"
            "  open-news extract https://example.com/article --save article.json\n"
            "  open-news discover https://www.bbc.com --limit 10\n"
            '  open-news search-site "climate policy" reuters.com\n'
            "  open-news summarize https://example.com/a https://example.com/b\n"
            "  open-news export ai.json --md ai.md\n"
            "  open-news tui\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Print the installed open-news version and exit.",
    )
    subparsers = parser.add_subparsers(dest="command")

    # Defaults from ~/.config/open-news/config.json, if present (see
    # _load_user_config above). Explicit CLI flags always override these.
    cfg_category = _CONFIG.get("category", "general")
    cfg_language = _CONFIG.get("language")
    cfg_sort = _CONFIG.get("sort_by", "date")

    # --- fetch ---
    fetch_p = subparsers.add_parser("fetch", help="Fetch live category/location news.")
    fetch_p.add_argument(
        "--category",
        default=cfg_category,
        choices=[
            "general",
            "business",
            "tech",
            "sports",
            "health",
            "science",
            "entertainment",
        ],
    )
    fetch_p.add_argument("--location", help="Country/region code, e.g. us, in.")
    fetch_p.add_argument("--limit", type=int, default=10)
    fetch_p.add_argument(
        "--language", default=cfg_language, help="ISO 639-1 language code, e.g. en."
    )
    fetch_p.add_argument(
        "--sort", default=cfg_sort, choices=["date", "relevance", "popularity"]
    )
    fetch_p.add_argument(
        "--time-limit",
        default="d",
        choices=["d", "w", "m"],
        help="Recency window (day/week/month).",
    )
    _add_fetch_content_args(fetch_p)
    _add_filter_args(fetch_p)
    _add_rank_args(fetch_p)
    _add_output_args(fetch_p)

    # --- search ---
    search_p = subparsers.add_parser(
        "search", help="Search news by keyword (Google News)."
    )
    search_p.add_argument("query", help="Search terms.")
    search_p.add_argument(
        "--mode", default="any", choices=["any", "all", "exact_phrase"]
    )
    search_p.add_argument(
        "--exclude", metavar="TERMS", help="Comma-separated terms to exclude."
    )
    search_p.add_argument("--limit", type=int, default=10)
    search_p.add_argument(
        "--language", default=cfg_language, help="ISO 639-1 language code."
    )
    # NOTE: search only supports date/relevance ranking (no popularity
    # clustering pass) — this mirrors config.VALID_SORT_SEARCH exactly so
    # an invalid combination is rejected here, at the CLI layer, with a
    # clear argparse error instead of a ValueError from deep in the stack.
    search_p.add_argument(
        "--sort",
        default=cfg_sort if cfg_sort in ("date", "relevance") else "date",
        choices=["date", "relevance"],
    )
    search_p.add_argument(
        "--time-limit",
        default="d",
        choices=["d", "w", "m"],
        help="Ignored if --start-date/--end-date is given.",
    )
    search_p.add_argument(
        "--start-date",
        metavar="YYYY-MM-DD",
        help="Custom date range start (inclusive).",
    )
    search_p.add_argument(
        "--end-date", metavar="YYYY-MM-DD", help="Custom date range end (inclusive)."
    )
    search_p.add_argument(
        "--country",
        metavar="CC",
        help="ISO 3166-1 alpha-2 region code, e.g. us, in, gb.",
    )
    search_p.add_argument(
        "--stream",
        type=int,
        metavar="SECONDS",
        help="Live refresh: poll every SECONDS (>=5) and print only newly-seen articles. Ctrl+C to stop.",
    )
    _add_fetch_content_args(search_p)
    _add_filter_args(search_p)
    _add_rank_args(search_p)
    _add_output_args(search_p)

    # --- extract ---
    extract_p = subparsers.add_parser(
        "extract", help="Extract a single article from a URL."
    )
    extract_p.add_argument("url", help="Article URL.")
    extract_p.add_argument(
        "--js", action="store_true", help="Use headless-browser rendering."
    )
    extract_p.add_argument("--timeout", type=int, default=15)
    _add_output_args(extract_p)

    # --- discover ---
    discover_p = subparsers.add_parser(
        "discover", help="Discover articles from a website (RSS or crawl)."
    )
    discover_p.add_argument("url", help="Website URL (homepage or section page).")
    discover_p.add_argument("--limit", type=int, default=10)
    discover_p.add_argument(
        "--max-pages", type=int, default=None, help="Crawl page budget (default: auto)."
    )
    discover_p.add_argument(
        "--max-depth",
        type=int,
        default=None,
        help="Crawl link-hop depth (default: auto).",
    )
    discover_p.add_argument(
        "--js", action="store_true", help="Use headless-browser crawling."
    )
    discover_p.add_argument(
        "--no-rss", action="store_true", help="Skip RSS discovery and crawl directly."
    )
    discover_p.add_argument(
        "--full-content",
        action="store_true",
        help="Enrich RSS-path results with full text.",
    )
    _add_output_args(discover_p)

    # --- search-site ---
    site_p = subparsers.add_parser("search-site", help="Search a single news domain.")
    site_p.add_argument("keyword", help="Search terms.")
    site_p.add_argument("domain", help="Domain to search within, e.g. reuters.com.")
    site_p.add_argument("--limit", type=int, default=10)
    site_p.add_argument("--mode", default="any", choices=["any", "all", "exact_phrase"])
    site_p.add_argument("--language", help="ISO 639-1 language code.")
    site_p.add_argument("--topic", metavar="TERMS")
    site_p.add_argument(
        "--topic-mode", choices=["any", "all", "exact_phrase"], default="any"
    )
    _add_fetch_content_args(site_p)
    _add_rank_args(site_p)
    _add_output_args(site_p)

    # --- cluster ---
    cluster_p = subparsers.add_parser(
        "cluster",
        help="Group related articles into story clusters (title similarity).",
        description=(
            "Source articles from a keyword search or a category feed, then "
            "group similar coverage by title. Exact URL duplicates are merged "
            "while distinct source articles remain available in each story."
        ),
    )
    cluster_p.add_argument("--query", help="Keyword search to source articles.")
    cluster_p.add_argument(
        "--category",
        choices=[
            "general",
            "business",
            "tech",
            "sports",
            "health",
            "science",
            "entertainment",
        ],
        help="Category feed to source articles.",
    )
    cluster_p.add_argument(
        "--location", help="Region code for --category, e.g. us, in."
    )
    cluster_p.add_argument(
        "--limit", type=int, default=30, help="Max source articles before clustering."
    )
    cluster_p.add_argument(
        "--threshold",
        type=float,
        default=0.75,
        help="Title similarity cutoff 0..1 (higher = tighter; default 0.75).",
    )
    cluster_p.add_argument("--min-cluster-size", type=int, default=1)
    cluster_p.add_argument(
        "--drop-singletons",
        action="store_true",
        help="Only keep clusters with 2+ articles.",
    )
    cluster_p.add_argument(
        "--sort-clusters", choices=["score", "size", "date"], default="score"
    )
    cluster_p.add_argument("--language", default=cfg_language)
    cluster_p.add_argument("--time-limit", default="d", choices=["d", "w", "m"])
    cluster_p.add_argument("--topic", metavar="TERMS")
    cluster_p.add_argument(
        "--topic-mode", choices=["any", "all", "exact_phrase"], default="any"
    )
    cluster_p.add_argument("--rank-query", metavar="QUERY")
    cluster_p.add_argument(
        "--rank-method", choices=["auto", "bm25", "tfidf", "basic"], default="auto"
    )
    cluster_p.add_argument("--whitelist", metavar="DOMAINS")
    cluster_p.add_argument("--blacklist", metavar="DOMAINS")
    _add_output_args(cluster_p)

    # --- summarize ---
    summarize_p = subparsers.add_parser(
        "summarize", help="Summarize one or more article URLs, or a topic search."
    )
    summarize_p.add_argument("urls", nargs="*", help="Article URLs to summarize.")
    summarize_p.add_argument(
        "--query", help="Instead of URLs, search this topic and summarize the results."
    )
    summarize_p.add_argument(
        "--limit", type=int, default=10, help="Result limit when using --query."
    )
    summarize_p.add_argument(
        "--sentences", type=int, default=3, help="Sentences per summary."
    )
    summarize_p.add_argument(
        "--workers", type=int, default=5, help="Concurrent fetch/extract threads."
    )
    summarize_p.add_argument("--js", action="store_true")
    _add_output_args(summarize_p)

    # --- export (re-export a saved JSON file) ---
    export_p = subparsers.add_parser(
        "export",
        help="Re-export a saved JSON file to Markdown and/or clean JSON.",
        description=(
            "Reads a JSON file produced by --save or an export option and writes "
            "Markdown, JSON, JSON-LD, CSV, and/or plain text without re-fetching."
        ),
    )
    export_p.add_argument("input", help="Input JSON file.")
    export_p.add_argument("--md", metavar="FILE", help="Write Markdown to FILE.")
    export_p.add_argument("--json", metavar="FILE", help="Write clean JSON to FILE.")
    export_p.add_argument("--jsonld", metavar="FILE", help="Write Schema.org JSON-LD.")
    export_p.add_argument("--csv", metavar="FILE", help="Write structured CSV.")
    export_p.add_argument("--text", metavar="FILE", help="Write labeled plain text.")
    export_p.add_argument("--title", help="Document title for the Markdown export.")
    export_p.add_argument(
        "--all-members",
        action="store_true",
        help="Markdown: include all cluster members, not just representatives.",
    )

    # --- tui ---
    tui_p = subparsers.add_parser(
        "tui",
        help="Launch the interactive terminal UI.",
        description=(
            "Launch the monochrome interactive TUI for acquire / live-search / "
            "settings. Uses the same API and post-processing as the CLI subcommands."
        ),
    )
    tui_p.add_argument(
        "--category",
        default=cfg_category,
        choices=[
            "general",
            "business",
            "tech",
            "sports",
            "health",
            "science",
            "entertainment",
        ],
        help="Initial category (overrides config default).",
    )
    tui_p.add_argument(
        "--language",
        default=cfg_language,
        help="Initial ISO 639-1 language code.",
    )
    tui_p.add_argument(
        "--sort",
        default=cfg_sort if cfg_sort in ("date", "relevance") else "date",
        choices=["date", "relevance"],
        help="Initial sort order.",
    )

    return parser


# ----------------------------------------------------------------------
# Dispatch
# ----------------------------------------------------------------------


def _run(args: argparse.Namespace) -> None:
    if args.command == "fetch":
        results = cast(
            List[Dict],
            fetch(
                category=args.category,
                location=args.location,
                max_results=args.limit,
                language=args.language,
                sort_by=args.sort,
                time_limit=args.time_limit,
                full_content=args.full_content,
                js=args.js,
                whitelist=_csv_list(args.whitelist),
                blacklist=_csv_list(args.blacklist),
            ),
        )
        results = _apply_post_processing(results, args)
        _emit(results, args, "articles")

    elif args.command == "search":
        if args.stream:
            stream = stream_search(
                args.query,
                refresh_interval=args.stream,
                query_mode=args.mode,
                exclude_terms=_csv_list(args.exclude),
                country=args.country,
                max_results=args.limit,
                language=args.language,
                sort_by=args.sort,
                full_content=args.full_content,
                js=args.js,
                whitelist=_csv_list(args.whitelist),
                blacklist=_csv_list(args.blacklist),
            )
            print(
                C.dim(
                    f"Streaming search results for {args.query!r} every {args.stream}s "
                    "(Ctrl+C to stop)..."
                ),
                file=sys.stderr,
            )
            try:
                for new_articles in stream:
                    new_articles = _apply_post_processing(new_articles, args)
                    _emit(new_articles, args, "articles")
            except KeyboardInterrupt:
                print(C.dim("\nStream stopped."), file=sys.stderr)
            return
        results = cast(
            List[Dict],
            search(
                query=args.query,
                query_mode=args.mode,
                exclude_terms=_csv_list(args.exclude),
                max_results=args.limit,
                language=args.language,
                sort_by=args.sort,
                time_limit=args.time_limit,
                start_date=args.start_date,
                end_date=args.end_date,
                country=args.country,
                full_content=args.full_content,
                js=args.js,
                whitelist=_csv_list(args.whitelist),
                blacklist=_csv_list(args.blacklist),
            ),
        )
        results = _apply_post_processing(results, args)
        _emit(results, args, "articles")

    elif args.command == "extract":
        article = get_article(args.url, timeout=args.timeout, js=args.js)
        _emit(article, args, "article")

    elif args.command == "discover":
        articles = discover_and_get(
            args.url,
            limit=args.limit,
            max_pages=args.max_pages,
            max_depth=args.max_depth,
            js=args.js,
            prefer_rss=not args.no_rss,
            full_content=args.full_content,
        )
        _emit(articles, args, "articles")

    elif args.command == "search-site":
        articles = search_site(
            args.keyword,
            args.domain,
            limit=args.limit,
            query_mode=args.mode,
            language=args.language,
            full_content=args.full_content,
            js=args.js,
        )
        articles = _apply_post_processing(articles, args)
        _emit(articles, args, "articles")

    elif args.command == "cluster":
        if args.query:
            source = cast(
                List[Dict],
                search(
                    args.query,
                    max_results=args.limit,
                    language=args.language,
                    time_limit=args.time_limit,
                    whitelist=_csv_list(args.whitelist),
                    blacklist=_csv_list(args.blacklist),
                ),
            )
        elif args.category:
            source = cast(
                List[Dict],
                fetch(
                    category=args.category,
                    location=args.location,
                    max_results=args.limit,
                    language=args.language,
                    time_limit=args.time_limit,
                    whitelist=_csv_list(args.whitelist),
                    blacklist=_csv_list(args.blacklist),
                ),
            )
        else:
            raise SystemExit(
                "cluster: provide --query or --category to source articles"
            )

        clusters = cluster_articles(
            source,
            threshold=args.threshold,
            min_cluster_size=args.min_cluster_size,
            topic=args.topic,
            topic_mode=args.topic_mode,
            rank_query=args.rank_query,
            rank_method=args.rank_method,
            sort_by=args.sort_clusters,
            drop_singletons=args.drop_singletons,
        )
        _emit(clusters, args, "clusters")

    elif args.command == "summarize":
        if args.query:
            results = cast(
                List[Dict],
                search_and_summarize(
                    args.query,
                    limit=args.limit,
                    sentence_count=args.sentences,
                    max_workers=args.workers,
                    js=args.js,
                ),
            )
        elif args.urls:
            results = cast(
                List[Dict],
                batch_summarize(
                    args.urls,
                    sentence_count=args.sentences,
                    max_workers=args.workers,
                    js=args.js,
                ),
            )
        else:
            raise SystemExit("summarize: provide one or more URLs, or --query TOPIC")
        _emit(results, args, "summaries")

    elif args.command == "export":
        if not any((args.md, args.json, args.jsonld, args.csv, args.text)):
            raise SystemExit(
                "export: provide one or more of --md, --json, --jsonld, --csv, --text"
            )
        with open(args.input, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if isinstance(payload, dict):
            items = payload.get("clusters") or payload.get("articles") or []
        else:
            items = payload

        from . import export as _export

        if args.md:
            _export.to_markdown(
                items,
                path=args.md,
                title=args.title,
                include_all_members=args.all_members,
            )
            print(C.dim(f"Wrote {args.md}"), file=sys.stderr)
        if args.json:
            _export.to_json(items, path=args.json)
            print(C.dim(f"Wrote {args.json}"), file=sys.stderr)
        if args.jsonld:
            _export.to_jsonld(items, path=args.jsonld)
            print(C.dim(f"Wrote {args.jsonld}"), file=sys.stderr)
        if args.csv:
            _export.to_csv(items, path=args.csv)
            print(C.dim(f"Wrote {args.csv}"), file=sys.stderr)
        if args.text:
            _export.to_text(items, path=args.text)
            print(C.dim(f"Wrote {args.text}"), file=sys.stderr)

    elif args.command == "tui":
        from .ui.tui import OpenNewsTUI

        OpenNewsTUI.start(
            category=args.category,
            language=args.language,
            sort_by=args.sort,
        )


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.version:
        from . import __version__

        print(f"open-news {__version__}")
        return

    if not args.command:
        parser.print_help()
        return

    try:
        _run(args)
    except KeyboardInterrupt:
        print(C.dim("\nCancelled."), file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(C.red(f"Error: {e}"), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()