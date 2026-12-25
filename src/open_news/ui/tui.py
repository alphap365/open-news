"""Monochrome Textual TUI for open-news."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List, Optional

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Horizontal, Vertical
from textual.widgets import (
    Button, DataTable, Footer, Header, Input, Label, ProgressBar, Static,
)

from open_news import __version__
from open_news.api import search as api_search
from open_news.ui.pipeline import NewsPipeline


BANNER = r"""
 ██████  ██████  ███████ ███    ██        ███    ██ ███████ ██     ██ ███████
██    ██ ██   ██ ██      ████   ██        ████   ██ ██      ██     ██ ██
██    ██ ██████  █████   ██ ██  ██        ██ ██  ██ █████   ██  █  ██ ███████
██    ██ ██      ██      ██  ██ ██        ██  ██ ██ ██      ██ ███ ██      ██
 ██████  ██      ███████ ██   ████        ██   ████ ███████  ███ ███  ███████
"""

CATEGORIES = ["general", "business", "tech", "science", "health", "sports"]
TIME_LIMITS = [("d", "DAY"), ("w", "WEEK"), ("m", "MONTH")]
QUERY_MODES = ["any", "all", "exact_phrase"]
SORTS = ["date", "relevance"]
EXPORT_FORMATS = ["markdown", "json", "jsonld", "csv", "text"]


class OpenNewsApp(App):

    TITLE = f"OPEN-NEWS v{__version__}"
    SUB_TITLE = ""

    CSS = """
    Screen { background: #000000; color: #ffffff; align: center top; overflow-x: auto; }
    Header { background: #000000; color: #ffffff; text-style: bold; border-bottom: solid #333333; height: 1; }
    Footer { background: #000000; color: #666666; border-top: solid #333333; height: 1; }

    .top-tab-bar { align: center middle; height: 3; width: 100%; background: #000000; border-bottom: solid #333333; }
    .tab-btn { margin: 0 1; background: #000000; color: #737373; border: solid #333333; text-style: bold; min-width: 22; text-align: center; }
    .tab-btn:hover { border: solid #737373; color: #ffffff; background: #111111; }
    .tab-btn:focus { border: solid #ffffff; color: #ffffff; background: #222222; }
    .tab-btn-active { margin: 0 1; background: #ffffff; color: #000000; border: solid #ffffff; text-style: bold; min-width: 22; text-align: center; }
    .tab-btn-active:hover { background: #d4d4d4; border: solid #ffffff; color: #000000; }
    .tab-btn-active:focus { background: #ffffff; border: solid #ffffff; color: #000000; text-style: bold; }

    .tab-pane-view { align: center top; width: 100%; height: 1fr; padding: 1 0; overflow-y: auto; }
    .banner-text { text-align: center; color: #ffffff; text-style: bold; margin-top: 1; margin-bottom: 2; width: auto; height: auto; }
    .section-header { text-align: center; color: #ffffff; text-style: bold; margin-top: 0; margin-bottom: 1; width: 100%; }

    .center-input { border: solid #333333; background: #000000; color: #ffffff; width: 72; text-align: center; margin-top: 1; }
    .center-input:focus { border: solid #ffffff; background: #0a0a0a; }
    .settings-input { border: solid #333333; background: #000000; color: #ffffff; width: 66; text-align: center; }
    .settings-input:focus { border: solid #ffffff; background: #0a0a0a; }

    .btn-row { align: center middle; width: 100%; height: 3; margin: 1 0; }
    .btn-primary { border: solid #ffffff; background: #ffffff; color: #000000; margin: 0 1; text-style: bold; min-width: 20; text-align: center; }
    .btn-primary:hover { background: #d4d4d4; border: solid #ffffff; color: #000000; text-style: bold; }
    .btn-primary:focus { background: #ffffff; border: solid #ffffff; color: #000000; text-style: bold; }
    .btn-secondary { border: solid #333333; background: #000000; color: #ffffff; margin: 0 1; text-style: bold; min-width: 16; text-align: center; }
    .btn-secondary:hover { border: solid #666666; background: #111111; color: #ffffff; }
    .btn-secondary:focus { border: solid #ffffff; color: #ffffff; background: #222222; }

    .monitor-card { border: solid #ffffff; background: #000000; padding: 1 2; width: 72; height: auto; margin: 1 0; align: center middle; }
    .monitor-header { color: #ffffff; text-style: bold; text-align: center; width: 100%; margin-bottom: 1; }
    .monitor-track { color: #ffffff; text-align: center; width: 100%; margin-bottom: 1; }
    .monitor-status { color: #888888; text-align: center; width: 100%; margin-top: 1; }
    .monitor-bar { margin: 0 0 1 0; width: 58; }

    .search-table { border: solid #333333; background: #000000; width: 72; height: 12; margin: 1 0; }
    .search-table:focus { border: solid #ffffff; }

    .settings-card { border: solid #333333; background: #000000; padding: 0 1; width: 72; height: auto; align: center middle; }
    .settings-subheader { color: #ffffff; text-style: bold; text-align: center; width: 100%; margin-top: 0; margin-bottom: 0; }

    .toggle-row { align: center middle; width: 100%; height: 3; }
    .toggle-btn { border: solid #333333; background: #000000; color: #737373; margin: 0 1; text-style: bold; min-width: 11; text-align: center; }
    .toggle-btn:hover { border: solid #666666; color: #ffffff; }
    .toggle-btn:focus { border: solid #ffffff; color: #ffffff; background: #222222; }
    .toggle-btn-active { border: solid #ffffff; background: #ffffff; color: #000000; margin: 0 1; text-style: bold; min-width: 11; text-align: center; }
    .toggle-btn-active:hover { background: #d4d4d4; color: #000000; }
    .toggle-btn-active:focus { background: #ffffff; border: solid #ffffff; color: #000000; text-style: bold; }

    .settings-status { color: #ffffff; text-align: center; width: 100%; text-style: bold; margin-top: 0; }
    .hidden { display: none; }
    ProgressBar { margin: 0; }
    Bar > .bar--bar { color: #ffffff; background: #222222; }
    Bar > .bar--complete { color: #ffffff; }
    """

    BINDINGS = [
        Binding("1", "switch_tab('acquire')", "[ 1: Acquire ]", show=True),
        Binding("2", "switch_tab('search')", "[ 2: Live Search ]", show=True),
        Binding("3", "switch_tab('settings')", "[ 3: Settings ]", show=True),
        Binding("f1", "switch_tab('acquire')", "", show=False),
        Binding("f2", "switch_tab('search')", "", show=False),
        Binding("f3", "switch_tab('settings')", "", show=False),
        Binding("tab", "next_tab", "", show=False),
        Binding("ctrl+c", "quit_app", "[ Ctrl+C: Quit ]", show=True),
    ]

    def __init__(
        self,
        category: str = "general",
        language: Optional[str] = None,
        sort_by: str = "date",
    ) -> None:
        super().__init__()
        self.is_running = False
        self.active_tab = "acquire"
        self.search_debounce_task: Optional[asyncio.Task] = None
        self.search_results_cache: List[dict] = []

        # state (mirror of settings toggles)
        self.category = category
        self.time_limit = "d"
        self.query_mode = "any"
        self.sort_by = sort_by
        self.language = language
        self.country = None
        self.export_format = "markdown"
        self.concurrent = 3
        self.summarize = False
        self.full_content = False
        self.js_render = False
        self.topic: Optional[str] = None
        self.topic_mode = "any"
        self.rank_query: Optional[str] = None
        self.rank_method = "auto"
        self.output_dir = Path.home() / "open-news-out"

    # ---- layout ----
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with Horizontal(classes="top-tab-bar"):
            yield Button("ACQUIRE", id="tab-btn-acquire", classes="tab-btn-active")
            yield Button("LIVE SEARCH", id="tab-btn-search", classes="tab-btn")
            yield Button("SETTINGS", id="tab-btn-settings", classes="tab-btn")

        # ACQUIRE
        with Vertical(id="pane-acquire", classes="tab-pane-view"):
            with Center():
                yield Static(Text(BANNER, no_wrap=True), classes="banner-text")
            with Center():
                yield Input(
                    placeholder="Keyword, query, or https://publisher.com ...",
                    id="acquire-input",
                    classes="center-input",
                )
            with Horizontal(classes="btn-row"):
                yield Button("RUN", id="btn-run", classes="btn-primary")
                yield Button("CLEAR", id="btn-clear-input", classes="btn-secondary")

            with Center():
                with Vertical(id="run-monitor", classes="monitor-card hidden"):
                    yield Label("ACQUIRING", id="monitor-title", classes="monitor-header")
                    yield Label("", id="story-info-label", classes="monitor-track")
                    with Center():
                        yield ProgressBar(total=100, show_eta=False, id="story-progress", classes="monitor-bar")
                    with Center():
                        yield ProgressBar(total=100, show_eta=False, id="batch-progress", classes="monitor-bar")
                    yield Label("Status: [ IDLE ]", id="metrics-label", classes="monitor-status")

        # SEARCH
        with Vertical(id="pane-search", classes="tab-pane-view hidden"):
            yield Label("LIVE STORY SEARCH", classes="section-header")
            with Center():
                yield Input(placeholder="Search news as you type...",
                            id="live-search-input", classes="center-input")
            with Center():
                yield DataTable(id="search-data-table",
                                classes="search-table", zebra_stripes=True)
            with Horizontal(classes="btn-row"):
                yield Button("OPEN SELECTED", id="btn-open-selected", classes="btn-primary")
                yield Button("CLEAR", id="btn-clear-search", classes="btn-secondary")

        # SETTINGS
        with Vertical(id="pane-settings", classes="tab-pane-view hidden"):
            with Center():
                with Vertical(classes="settings-card"):
                    yield Label("CATEGORY", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        for c in CATEGORIES:
                            cls = "toggle-btn-active" if c == self.category else "toggle-btn"
                            yield Button(c.upper(), id=f"cat-{c}", classes=cls)

                    yield Label("TIME WINDOW", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        for t, lbl in TIME_LIMITS:
                            cls = "toggle-btn-active" if t == self.time_limit else "toggle-btn"
                            yield Button(lbl, id=f"tl-{t}", classes=cls)

                    yield Label("QUERY MATCHING", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        for q in QUERY_MODES:
                            cls = "toggle-btn-active" if q == self.query_mode else "toggle-btn"
                            yield Button(q.upper(), id=f"qm-{q}", classes=cls)

                    yield Label("SORT BY", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        for s in SORTS:
                            cls = "toggle-btn-active" if s == self.sort_by else "toggle-btn"
                            yield Button(s.upper(), id=f"sort-{s}", classes=cls)

                    yield Label("EXPORT FORMAT", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        for f in EXPORT_FORMATS:
                            cls = "toggle-btn-active" if f == self.export_format else "toggle-btn"
                            yield Button(f.upper(), id=f"exp-{f}", classes=cls)

                    yield Label("CONCURRENCY (1-5)", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        for c in [1, 2, 3, 4, 5]:
                            cls = "toggle-btn-active" if c == self.concurrent else "toggle-btn"
                            yield Button(str(c), id=f"conc-{c}", classes=cls)

                    yield Label("OPTIONS", classes="settings-subheader")
                    with Horizontal(classes="toggle-row"):
                        s_cls = "toggle-btn-active" if self.summarize else "toggle-btn"
                        yield Button(f"SUMMARIZE: {'ON' if self.summarize else 'OFF'}",
                                     id="toggle-summarize", classes=s_cls)
                        f_cls = "toggle-btn-active" if self.full_content else "toggle-btn"
                        yield Button(f"FULL TEXT: {'ON' if self.full_content else 'OFF'}",
                                     id="toggle-fulltext", classes=f_cls)
                        j_cls = "toggle-btn-active" if self.js_render else "toggle-btn"
                        yield Button(f"JS RENDER: {'ON' if self.js_render else 'OFF'}",
                                     id="toggle-js", classes=j_cls)

                    yield Label("OUTPUT DIRECTORY", classes="settings-subheader")
                    yield Input(value=str(self.output_dir),
                                id="setting-output-dir", classes="settings-input")

                    with Horizontal(classes="btn-row"):
                        yield Button("SAVE", id="btn-save-settings", classes="btn-primary")
                    yield Label("", id="settings-status-label", classes="settings-status")

        yield Footer()

    def on_mount(self) -> None:
        t = self.query_one("#search-data-table", DataTable)
        t.cursor_type = "row"
        t.add_columns("NO", "TITLE", "SOURCES", "DATE")

    # ---- tab switching (same as reference) ----
    def action_switch_tab(self, tab: str) -> None:
        self.active_tab = tab
        panes = {
            "acquire": self.query_one("#pane-acquire", Vertical),
            "search": self.query_one("#pane-search", Vertical),
            "settings": self.query_one("#pane-settings", Vertical),
        }
        btns = {
            "acquire": self.query_one("#tab-btn-acquire", Button),
            "search": self.query_one("#tab-btn-search", Button),
            "settings": self.query_one("#tab-btn-settings", Button),
        }
        for k, p in panes.items():
            p.add_class("hidden")
            btns[k].remove_class("tab-btn-active")
            btns[k].add_class("tab-btn")
        panes[tab].remove_class("hidden")
        btns[tab].remove_class("tab-btn")
        btns[tab].add_class("tab-btn-active")
        if tab == "acquire":
            self.query_one("#acquire-input", Input).focus()
        elif tab == "search":
            self.query_one("#live-search-input", Input).focus()

    def action_next_tab(self) -> None:
        order = ["acquire", "search", "settings"]
        self.action_switch_tab(order[(order.index(self.active_tab) + 1) % len(order)])

    def action_quit_app(self) -> None:
        self.exit()

    # ---- buttons ----
    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if not bid:
            return

        if bid == "tab-btn-acquire":
            self.action_switch_tab("acquire")
        elif bid == "tab-btn-search":
            self.action_switch_tab("search")
        elif bid == "tab-btn-settings":
            self.action_switch_tab("settings")

        elif bid == "btn-run":
            q = self.query_one("#acquire-input", Input).value.strip()
            if q:
                self.start_run(q)
        elif bid == "btn-clear-input":
            w = self.query_one("#acquire-input", Input); w.value = ""; w.focus()

        elif bid == "btn-open-selected":
            self.open_selected_search()
        elif bid == "btn-clear-search":
            w = self.query_one("#live-search-input", Input); w.value = ""
            self.query_one("#search-data-table", DataTable).clear()
            self.search_results_cache = []
            w.focus()

        elif bid.startswith("cat-"):
            self.category = bid[4:]; self._refresh("cat-", self.category, CATEGORIES)
        elif bid.startswith("tl-"):
            self.time_limit = bid[3:]; self._refresh("tl-", self.time_limit, [t for t, _ in TIME_LIMITS])
        elif bid.startswith("qm-"):
            self.query_mode = bid[3:]; self._refresh("qm-", self.query_mode, QUERY_MODES)
        elif bid.startswith("sort-"):
            self.sort_by = bid[5:]; self._refresh("sort-", self.sort_by, SORTS)
        elif bid.startswith("exp-"):
            self.export_format = bid[4:]; self._refresh("exp-", self.export_format, EXPORT_FORMATS)
        elif bid.startswith("conc-"):
            self.concurrent = int(bid[5:])
            self._refresh("conc-", str(self.concurrent), ["1", "2", "3", "4", "5"])

        elif bid == "toggle-summarize":
            self.summarize = not self.summarize
            self._flip("#toggle-summarize", "SUMMARIZE", self.summarize)
        elif bid == "toggle-fulltext":
            self.full_content = not self.full_content
            self._flip("#toggle-fulltext", "FULL TEXT", self.full_content)
        elif bid == "toggle-js":
            self.js_render = not self.js_render
            self._flip("#toggle-js", "JS RENDER", self.js_render)

        elif bid == "btn-save-settings":
            out = self.query_one("#setting-output-dir", Input).value.strip()
            if out:
                self.output_dir = Path(out).expanduser()
            self.query_one("#settings-status-label", Label).update("[ SETTINGS SAVED ]")

    def _refresh(self, prefix: str, active: str, values: List[str]) -> None:
        for v in values:
            try:
                btn = self.query_one(f"#{prefix}{v}", Button)
            except Exception:
                continue
            if v == active:
                btn.remove_class("toggle-btn"); btn.add_class("toggle-btn-active")
            else:
                btn.remove_class("toggle-btn-active"); btn.add_class("toggle-btn")

    def _flip(self, selector: str, label: str, on: bool) -> None:
        btn = self.query_one(selector, Button)
        btn.label = f"{label}: {'ON' if on else 'OFF'}"
        btn.remove_class("toggle-btn" if on else "toggle-btn-active")
        btn.add_class("toggle-btn-active" if on else "toggle-btn")

    # ---- input ----
    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "acquire-input":
            q = event.value.strip()
            if q:
                self.start_run(q)
        elif event.input.id == "live-search-input":
            q = event.value.strip()
            if q:
                self.execute_live_search(q)

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id != "live-search-input":
            return
        q = event.value.strip()
        if self.search_debounce_task:
            self.search_debounce_task.cancel()
        if len(q) >= 2:
            self.search_debounce_task = asyncio.create_task(self._debounced_search(q))
        elif not q:
            self.query_one("#search-data-table", DataTable).clear()
            self.search_results_cache = []

    async def _debounced_search(self, q: str) -> None:
        try:
            await asyncio.sleep(0.25)
            self.execute_live_search(q)
        except asyncio.CancelledError:
            pass

    @work(thread=True)
    def execute_live_search(self, query: str) -> None:
        try:
            results = api_search(
                query=query,
                max_results=10,
                country=self.country,
                language=self.language,
                query_mode=self.query_mode,
                sort_by=self.sort_by,
            )
            rows = []
            for idx, r in enumerate(results or [], 1):
                srcs = r.get("sources") or [r.get("source", "")]
                rows.append({
                    "index": idx,
                    "title": r.get("title", "Untitled"),
                    "sources": ", ".join(s for s in srcs if s) or "-",
                    "date": (r.get("publish_date") or r.get("published") or "-")[:10],
                    "url": r.get("url", ""),
                })
            self.app.call_from_thread(self._update_search_table, rows)
        except Exception:
            pass

    def _update_search_table(self, rows: List[dict]) -> None:
        t = self.query_one("#search-data-table", DataTable)
        t.clear()
        self.search_results_cache = rows
        for r in rows:
            t.add_row(str(r["index"]), r["title"], r["sources"], r["date"], key=str(r["index"]))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self.open_selected_search()

    def open_selected_search(self) -> None:
        t = self.query_one("#search-data-table", DataTable)
        if not t.row_count:
            return
        row = t.cursor_row
        if row is not None and row < len(self.search_results_cache):
            url = self.search_results_cache[row].get("url", "")
            if url:
                self.action_switch_tab("acquire")
                w = self.query_one("#acquire-input", Input)
                w.value = url
                self.start_run(url)

    # ---- main worker ----
    def start_run(self, query: str) -> None:
        if self.is_running:
            return
        self.is_running = True
        self.query_one("#run-monitor", Vertical).remove_class("hidden")
        self.query_one("#monitor-title", Label).update("ACQUIRING")
        self.query_one("#story-info-label", Label).update(query)
        self.query_one("#metrics-label", Label).update("Status: [ CONNECTING ]")
        self.query_one("#story-progress", ProgressBar).update(progress=0)
        self.query_one("#batch-progress", ProgressBar).update(progress=0)
        self._run_worker(query)

    @work(thread=True)
    def _run_worker(self, query: str) -> None:
        try:
            stories = NewsPipeline.resolve(
                query,
                category=self.category,
                time_limit=self.time_limit,
                language=self.language,
                country=self.country,
                max_results=10,
                query_mode=self.query_mode,
                sort_by=self.sort_by,
                topic=self.topic,
                topic_mode=self.topic_mode,
                rank_query=self.rank_query,
                rank_method=self.rank_method,
                whitelist=None,
                blacklist=None,
                full_content=self.full_content,
                js=self.js_render,
            )

            total = len(stories)
            self.app.call_from_thread(
                self._on_metadata, stories, total, query
            )

            def on_prog(idx, total_, title, src, status, pct):
                self.app.call_from_thread(
                    self._update_progress_ui, idx, total_, title, src, status, pct, total
                )

            out = NewsPipeline.enrich_and_export(
                stories,
                output_dir=self.output_dir,
                export_format=self.export_format,
                summarize=self.summarize,
                sentence_count=3,
                on_progress=on_prog,
            )
            self.app.call_from_thread(self._on_complete, total, out)
        except Exception as e:
            self.app.call_from_thread(self._on_error, str(e))
        finally:
            self.is_running = False

    def _on_metadata(self, stories, total: int, query: str) -> None:
        self.query_one("#monitor-title", Label).update(f"FOUND {total} STORIES")
        self.query_one("#story-info-label", Label).update(query)

    def _update_progress_ui(self, idx, total, title, src, status, pct, total_all) -> None:
        self.query_one("#monitor-title", Label).update(f"STORY [{idx}/{total}]")
        self.query_one("#story-info-label", Label).update(
            title + (f" — {src}" if src else "")
        )
        self.query_one("#metrics-label", Label).update(f"Status: [ {status.upper()} ]")
        self.query_one("#story-progress", ProgressBar).update(progress=pct)
        if total_all:
            self.query_one("#batch-progress", ProgressBar).update(
                progress=(idx / total_all) * 100.0
            )

    def _on_complete(self, total: int, out_path: Path) -> None:
        self.query_one("#monitor-title", Label).update("COMPLETE")
        self.query_one("#story-info-label", Label).update(f"Processed {total} stories")
        self.query_one("#metrics-label", Label).update(f"Saved to: {out_path}")

    def _on_error(self, msg: str) -> None:
        self.query_one("#monitor-title", Label).update("ERROR")
        self.query_one("#story-info-label", Label).update(msg)
        self.query_one("#metrics-label", Label).update("Status: [ FAILED ]")


def run_interactive_tui(**kwargs) -> None:
    OpenNewsApp(**kwargs).run()


class OpenNewsTUI:
    @classmethod
    def start(cls, category: str = "general",
              language: Optional[str] = None,
              sort_by: str = "date") -> None:
        run_interactive_tui(category=category, language=language, sort_by=sort_by)