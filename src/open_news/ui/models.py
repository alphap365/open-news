from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class StoryStatus(str, Enum):
    ACQUIRING = "acquiring"
    EXTRACTING = "extracting"
    SUMMARIZING = "summarizing"
    EXPORTING = "exporting"
    DONE = "done"
    FAILED = "failed"


@dataclass
class StoryProgress:
    status: StoryStatus
    current_index: int = 0
    total: int = 0
    title: str = ""
    source: str = ""
    detail: str = ""
    percent: float = 0.0


@dataclass
class RunOptions:
    category: str = "general"
    time_limit: str = "w"          # d | w | m
    language: Optional[str] = "en"
    country: Optional[str] = "in"
    max_results: int = 10
    query_mode: str = "all"        # any | all | exact_phrase
    sort_by: str = "date"          # date | relevance
    topic: List[str] = field(default_factory=list)
    topic_mode: str = "any"
    whitelist: List[str] = field(default_factory=list)
    blacklist: List[str] = field(default_factory=list)
    full_content: bool = False
    js_render: bool = False
    rank_query: str = ""
    rank_method: str = "auto"      # auto | bm25 | tfidf | basic
    cluster_threshold: float = 0.75
    drop_singletons: bool = False
    summarize: bool = False
    sentence_count: int = 3
    export_format: str = "markdown"  # markdown | json | jsonld | csv | text
    output_dir: Path = field(default_factory=lambda: Path("open-news-out"))
    concurrent_downloads: int = 3

    def to_download_options_compat(self) -> Dict[str, Any]:
        """Kept so worker code can be reasoned about like the audio pipeline."""
        return {
            "category": self.category,
            "time_limit": self.time_limit,
            "language": self.language,
            "country": self.country,
            "max_results": self.max_results,
            "query_mode": self.query_mode,
            "sort_by": self.sort_by,
            "topic": self.topic,
            "topic_mode": self.topic_mode,
            "whitelist": self.whitelist,
            "blacklist": self.blacklist,
            "full_content": self.full_content,
            "js": self.js_render,
            "cluster_threshold": self.cluster_threshold,
            "drop_singletons": self.drop_singletons,
        }