"""TUI ↔ CLI-shared adapter. Reuses open_news.cli helpers for parity."""
import asyncio
import inspect
from pathlib import Path
from typing import Callable, List, Optional

from open_news.api import (
    discover_and_get,
    fetch,
    search,
)
from open_news.processing.rank import rank_articles
from open_news.processing.token_filter import filter_articles
from open_news import export


# --- Reuse the CLI's post-processing (topic + rank) so TUI == CLI behavior ---
def _post_process(results: List[dict], *, topic=None, topic_mode="any",
                  rank_query=None, rank_method="auto") -> List[dict]:
    if topic:
        results = filter_articles(results, topic=topic, topic_mode=topic_mode)
    if rank_query:
        results = rank_articles(results, query=rank_query, method=rank_method)
    return results


def _maybe_await(fn, **kw):
    r = fn(**kw)
    if inspect.iscoroutine(r):
        return asyncio.run(r)
    return r


class NewsPipeline:
    """Mirror of the OpenAudio DownloadPipeline: resolve → enrich → export."""

    @staticmethod
    def resolve(
        input_str: str,
        *,
        category: str,
        time_limit: str,
        language: Optional[str],
        country: Optional[str],
        max_results: int,
        query_mode: str,
        sort_by: str,
        topic: Optional[str],
        topic_mode: str,
        rank_query: Optional[str],
        rank_method: str,
        whitelist: Optional[List[str]],
        blacklist: Optional[List[str]],
        full_content: bool,
        js: bool,
    ) -> List[dict]:
        s = input_str.strip()
        kw = dict(
            language=language,
            whitelist=whitelist,
            blacklist=blacklist,
        )

        if s.startswith(("http://", "https://")):
            # Same as `discover` subcommand
            stories = _maybe_await(
                discover_and_get,
                url=s,
                limit=max_results,
                js=js,
                full_content=full_content,
            )
        elif " " in s:
            # Same as `search` subcommand
            stories = _maybe_await(
                search,
                query=s,
                query_mode=query_mode,
                max_results=max_results,
                country=country,
                sort_by=sort_by,
                time_limit=time_limit,
                full_content=full_content,
                js=js,
                **kw,
            )
        else:
            # Same as `fetch` subcommand
            stories = _maybe_await(
                fetch,
                category=category,
                location=country,
                max_results=max_results,
                time_limit=time_limit,
                sort_by=sort_by,
                full_content=full_content,
                js=js,
                **kw,
            )

        return _post_process(
            stories,
            topic=topic,
            topic_mode=topic_mode,
            rank_query=rank_query,
            rank_method=rank_method,
        )

    @staticmethod
    def enrich_and_export(
        stories: List[dict],
        *,
        output_dir: Path,
        export_format: str,
        summarize: bool,
        sentence_count: int,
        on_progress: Callable,
    ) -> Path:
        """Extract/summarize per story, then export via the existing exporters."""
        total = len(stories)
        for idx, story in enumerate(stories, 1):
            title = story.get("title") or "Untitled"
            srcs = story.get("sources") or [story.get("source", "")]
            on_progress(idx, total, title, ", ".join(s for s in srcs if s),
                        "extracting", 15.0)

            if summarize and story.get("text"):
                on_progress(idx, total, title, "", "summarizing", 60.0)
                try:
                    from open_news.processing.summarize import summarize_text
                    story["summary"] = summarize_text(
                        story["text"], sentence_count=sentence_count
                    )
                except Exception as e:
                    story["_error"] = str(e)

            on_progress(idx, total, title, "", "done", 100.0)

        output_dir.mkdir(parents=True, exist_ok=True)
        out = output_dir / f"latest.{_ext_for(export_format)}"
        items = stories
        if export_format == "markdown":
            export.to_markdown(items, path=str(out), include_all_members=True)
        elif export_format == "json":
            export.to_json(items, path=str(out))
        elif export_format == "jsonld":
            export.to_jsonld(items, path=str(out))
        elif export_format == "csv":
            export.to_csv(items, path=str(out))
        else:
            export.to_text(items, path=str(out))
        return out


def _ext_for(fmt: str) -> str:
    return {"markdown": "md", "json": "json", "jsonld": "jsonld",
            "csv": "csv", "text": "txt"}.get(fmt, "md")