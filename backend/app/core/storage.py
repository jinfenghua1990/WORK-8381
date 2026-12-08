"""Storage interface; implementations must preserve archived content."""
from dataclasses import dataclass
from typing import BinaryIO, Protocol


@dataclass(frozen=True)
class StoredObject:
    key: str
    sha256: str
    size: int


class ObjectStorage(Protocol):
    def put(self, source: BinaryIO) -> StoredObject:
        """Archive content without overwriting an existing object."""
        ...

    def open_verified(self, key: str) -> BinaryIO:
        """Open an object only after verifying its content hash."""
        ...
