"""Content-addressed archive of original source files.

Every downloaded or locally supplied file is stored once under the SHA-256
of its bytes, so a release can always point back to the exact bytes its
provisions were extracted from.
"""

import hashlib
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path

from backend.sources.models import FileFormat
from backend.sources.registry import hash_file

EXTENSIONS: dict[FileFormat, str] = {
    FileFormat.HTML: ".html",
    FileFormat.PDF: ".pdf",
    FileFormat.XML: ".xml",
    FileFormat.DOCX: ".docx",
    FileFormat.TEXT: ".txt",
}

_COPY_CHUNK_BYTES = 1 << 20


class ArchiveError(Exception):
    """An archived file is missing, empty, or does not match its hash."""


class Archive:
    def __init__(self, root: Path):
        self.root = root

    def path_for(self, sha256: str, file_format: FileFormat) -> Path:
        return self.root / sha256[:2] / f"{sha256}{EXTENSIONS[file_format]}"

    def contains(self, sha256: str, file_format: FileFormat) -> bool:
        path = self.path_for(sha256, file_format)
        return path.is_file() and hash_file(path) == sha256

    def verified_path(self, sha256: str, file_format: FileFormat) -> Path:
        """The archived file, after checking its bytes still hash to ``sha256``."""
        path = self.path_for(sha256, file_format)
        if not path.is_file():
            raise ArchiveError(f"archived file {path} is missing")
        actual = hash_file(path)
        if actual != sha256:
            raise ArchiveError(f"archived file {path} hashes to {actual}, not {sha256}")
        return path

    def store_chunks(self, chunks: Iterable[bytes], file_format: FileFormat) -> str:
        """Write a byte stream into the archive and return its SHA-256.

        The bytes go to a temporary file first and are moved into place only
        once complete, so an interrupted download never leaves a partial file
        under a valid hash. An empty stream is rejected.
        """
        tmp_dir = self.root / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        fd, tmp_name = tempfile.mkstemp(dir=tmp_dir)
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                for chunk in chunks:
                    digest.update(chunk)
                    size += len(chunk)
                    handle.write(chunk)
            if size == 0:
                raise ArchiveError("refusing to archive an empty file")
            sha256 = digest.hexdigest()
            target = self.path_for(sha256, file_format)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp_path, target)
            return sha256
        finally:
            tmp_path.unlink(missing_ok=True)

    def store_file(self, path: Path, file_format: FileFormat) -> str:
        """Archive a local file, skipping the copy when its bytes are already stored."""
        sha256 = hash_file(path)
        if self.contains(sha256, file_format):
            return sha256
        with path.open("rb") as handle:
            stored = self.store_chunks(iter(lambda: handle.read(_COPY_CHUNK_BYTES), b""), file_format)
        if stored != sha256:
            raise ArchiveError(f"{path} changed while it was being archived")
        return stored
