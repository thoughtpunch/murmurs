"""murmurs: read Apple Voice Memos and the transcripts Apple stores inside each recording.
Read-only, standard library only."""
from .library import AppleLibraryUnreadable, AppleSchemaChanged, DEFAULT_LIBRARY, Recording, read_recordings
from .store import MemoNotFound, Store
from .tsrp import Word, extract, paragraphs, words_from_payload

__version__ = "0.2.0"
__all__ = ["AppleLibraryUnreadable", "AppleSchemaChanged", "DEFAULT_LIBRARY", "MemoNotFound", "Recording",
           "Store", "Word", "extract", "paragraphs", "read_recordings", "words_from_payload"]
