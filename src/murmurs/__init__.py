"""murmurs: read Apple Voice Memos and the transcripts Apple stores inside each recording.
Read-only, standard library only."""

from .library import (
    DEFAULT_LIBRARY,
    AppleLibraryUnreadable,
    AppleSchemaChanged,
    Recording,
    read_recordings,
)
from .store import MemoNotFound, Store
from .tsrp import Word, extract, paragraphs, words_from_payload

__version__ = "0.1.0"
__all__ = [
    "DEFAULT_LIBRARY",
    "AppleLibraryUnreadable",
    "AppleSchemaChanged",
    "MemoNotFound",
    "Recording",
    "Store",
    "Word",
    "__version__",
    "extract",
    "paragraphs",
    "read_recordings",
    "words_from_payload",
]
