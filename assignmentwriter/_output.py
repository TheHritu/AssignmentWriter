"""Stage exports beside their destinations and publish only after encoding succeeds."""

from __future__ import annotations

import os
import shutil
from contextlib import ExitStack
from pathlib import Path
from tempfile import mkdtemp
from typing import Iterable


class OutputBatch:
    """Keep RAM bounded by staging encoded files, including multi-page image sets.

    Each replacement is atomic on the destination filesystem. If publishing a later
    file fails, restore earlier files from the same batch. This is not a filesystem
    transaction across process termination or power loss.
    """

    def __init__(self, *, sources: Iterable[Path] = (), overwrite: bool = True):
        """Reserve sources against replacement and remember whether overwrite is allowed."""
        self._reserved = {Path(p).resolve() for p in sources}
        self._overwrite = overwrite
        self._stack = ExitStack()
        self._folders: dict[Path, Path] = {}
        self._files: list[tuple[Path, Path]] = []

    def __enter__(self):
        """Return this batch so callers can stage all outputs before publication."""
        return self

    def stage(self, dest: Path) -> Path:
        """Reserve dest and return a temporary path with the same suffix for the encoder."""
        resolved = dest.resolve()
        if resolved in self._reserved:
            raise ValueError(f"Output conflicts with an input or another output: {dest}")
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"Choose a regular file for output: {dest}")
        if not self._overwrite and dest.exists():
            raise FileExistsError(f"Output already exists: {dest}")
        self._reserved.add(resolved)
        parent = resolved.parent
        if parent not in self._folders:
            parent.mkdir(parents=True, exist_ok=True)
            temp = mkdtemp(prefix=".assignment-", dir=parent)
            self._stack.callback(shutil.rmtree, temp)
            self._folders[parent] = Path(temp)
        staged = self._folders[parent] / f"{len(self._files)}{dest.suffix}"
        self._files.append((staged, resolved))
        return staged

    def _publish(self) -> None:
        # Avoid a backup for the common case of one atomic replacement.
        """Publish all completed files, rolling back earlier replacements if a later one fails."""
        if len(self._files) == 1 and self._overwrite:
            staged, dest = self._files[0]
            os.replace(staged, dest)
            return

        published = []
        try:
            for staged, dest in self._files:
                previous = None
                if not self._overwrite:
                    # Publish a complete file exclusively, even if a competing writer
                    # created the destination after stage(). FAT lacks hard links.
                    try:
                        os.link(staged, dest)
                    except FileExistsError:
                        raise
                    except OSError:
                        with dest.open("xb"):
                            pass
                    else:
                        published.append((dest, None))
                        continue
                elif dest.exists():
                    previous = staged.with_name(staged.name + ".backup")
                    try:
                        os.link(dest, previous)
                    except OSError:
                        shutil.copy2(dest, previous)
                try:
                    os.replace(staged, dest)
                except BaseException:
                    if not self._overwrite:
                        dest.unlink(missing_ok=True)
                    raise
                published.append((dest, previous))
        except BaseException as publish_error:
            failed = []
            for dest, previous in reversed(published):
                try:
                    if previous is None:
                        dest.unlink(missing_ok=True)
                    else:
                        os.replace(previous, dest)
                except OSError as exc:
                    failed.append(f"{dest} (backup: {previous}): {exc}")
            if failed:
                # Never clean up the only surviving copies of the user's files.
                self._stack.pop_all()
                raise OSError(
                    "Could not roll back output. Check " + ", ".join(failed)
                ) from publish_error
            raise

    def __exit__(self, exc_type, exc, tb):
        """Publish if exc_type is None. Clean up and let exc propagate with traceback tb."""
        try:
            if exc_type is None:
                self._publish()
        finally:
            self._stack.close()
