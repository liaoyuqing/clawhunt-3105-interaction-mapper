"""InteractionRecordMapper for source_type=interaction_record imports."""

from .models import CONTENT_MAX_CHARS, INTERACTION_TYPES, InteractionDraft, Issue, RowResult
from .runner import build_mapper, deduplicate, read_source, run, run_rows

__all__ = [
    "CONTENT_MAX_CHARS",
    "INTERACTION_TYPES",
    "InteractionDraft",
    "Issue",
    "RowResult",
    "build_mapper",
    "deduplicate",
    "read_source",
    "run",
    "run_rows",
]

__version__ = "1.0.0"
