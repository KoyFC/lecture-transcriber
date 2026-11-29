"""Description and verification of a file that lives behind a URL."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

_CHUNK_SIZE = 1024 * 1024


class VerificationError(Exception):
    """A file did not match its expected size or SHA-256."""


def sha256_of(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class RemoteFile:
    """Where a file comes from and what it must look like once downloaded."""

    url: str
    size: int
    sha256: str

    def verify(self, path: Path) -> None:
        """Raise ``VerificationError`` unless ``path`` has the expected size and SHA-256."""
        actual_size = path.stat().st_size
        if actual_size != self.size:
            raise VerificationError(
                f"size mismatch for {self.url}: expected {self.size}, got {actual_size}"
            )
        actual_hash = sha256_of(path)
        if actual_hash != self.sha256.lower():
            raise VerificationError(
                f"SHA-256 mismatch for {self.url}: expected {self.sha256.lower()}, "
                f"got {actual_hash}"
            )

    def is_satisfied_by(self, path: Path) -> bool:
        """Return True if ``path`` exists and passes ``verify``."""
        if not path.is_file():
            return False
        try:
            self.verify(path)
        except VerificationError:
            return False
        return True
