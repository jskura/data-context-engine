"""
Pagination checkpoint support for resumable extraction.

This module provides checkpointing functionality to save extraction progress
and resume after failures, especially useful for large catalog extractions.

Example:
    >>> checkpoint = PaginationCheckpoint("/tmp/extraction_checkpoint.json")
    >>> state = checkpoint.load()
    >>> if state:
    ...     # Resume from previous run
    ...     page_token = state["page_token"]
    ...     entries_processed = state["entries_processed"]
    >>> # ... do extraction ...
    >>> checkpoint.save(page_token="next_token", entries_processed=1500)
    >>> checkpoint.clear()  # After successful completion
"""

import json
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from knowledge_extraction.utils.logging import get_logger


class PaginationCheckpoint:
    """
    Save pagination state to resume extraction after failures.

    Enables resumable extraction for large catalogs by periodically
    saving pagination tokens and progress.

    Features:
    - Atomic file writes (no partial state)
    - Timestamp tracking
    - Metadata storage
    - Auto-cleanup on success

    Example:
        >>> checkpoint = PaginationCheckpoint("/tmp/dataplex_checkpoint.json")
        >>> # Check for previous state
        >>> state = checkpoint.load()
        >>> if state:
        ...     print(f"Resuming from {state['entries_processed']} entries")
        >>> # ... extraction loop ...
        >>> checkpoint.save(page_token="token123", entries_processed=1500)
        >>> # On success
        >>> checkpoint.clear()
    """

    def __init__(self, checkpoint_file: Optional[Path] = None):
        """
        Initialize checkpoint manager.

        Args:
            checkpoint_file: Path to checkpoint file
                If None, checkpointing is disabled (no-op mode)

        Example:
            >>> # With checkpointing
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")

            >>> # Without checkpointing (disabled)
            >>> checkpoint = PaginationCheckpoint(None)
        """
        self.checkpoint_file = Path(checkpoint_file) if checkpoint_file else None
        self._logger = get_logger(__name__)

    def save(
        self,
        page_token: Optional[str] = None,
        entries_processed: int = 0,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        Save current pagination state.

        Uses atomic file writes to ensure checkpoint integrity.

        Args:
            page_token: Current pagination token
            entries_processed: Number of entries processed so far
            metadata: Additional metadata to save
                (e.g., {"last_entry_id": "...", "batch_number": 15})

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> checkpoint.save(
            ...     page_token="eyJpZCI6MTIzfQ==",
            ...     entries_processed=1500,
            ...     metadata={"last_entry_group": "bigquery"}
            ... )
        """
        if not self.checkpoint_file:
            return  # Checkpointing disabled

        checkpoint_data = {
            "page_token": page_token,
            "entries_processed": entries_processed,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {},
        }

        try:
            # Ensure parent directory exists
            self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)

            # Write checkpoint atomically (write to temp, then rename)
            temp_file = self.checkpoint_file.with_suffix(".tmp")
            with open(temp_file, 'w') as f:
                json.dump(checkpoint_data, f, indent=2)

            # Atomic rename (replaces existing file)
            temp_file.replace(self.checkpoint_file)

            self._logger.debug(
                "Saved checkpoint",
                extra={
                    "checkpoint_file": str(self.checkpoint_file),
                    "entries_processed": entries_processed,
                    "has_token": page_token is not None,
                }
            )

        except Exception as e:
            self._logger.warning(
                f"Failed to save checkpoint: {e}",
                extra={
                    "checkpoint_file": str(self.checkpoint_file),
                    "error": str(e),
                }
            )

    def load(self) -> Optional[Dict[str, Any]]:
        """
        Load previous pagination state.

        Returns:
            Checkpoint data dictionary or None if no checkpoint exists

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> state = checkpoint.load()
            >>> if state:
            ...     print(f"Resuming from: {state['timestamp']}")
            ...     page_token = state["page_token"]
            ...     entries_processed = state["entries_processed"]
            ... else:
            ...     print("Starting fresh extraction")
        """
        if not self.checkpoint_file or not self.checkpoint_file.exists():
            return None

        try:
            with open(self.checkpoint_file, 'r') as f:
                checkpoint_data = json.load(f)

            self._logger.info(
                "Loaded checkpoint",
                extra={
                    "checkpoint_file": str(self.checkpoint_file),
                    "entries_processed": checkpoint_data.get("entries_processed"),
                    "checkpoint_age": checkpoint_data.get("timestamp"),
                }
            )

            return checkpoint_data

        except json.JSONDecodeError as e:
            self._logger.error(
                f"Checkpoint file is corrupted (invalid JSON): {e}",
                extra={"checkpoint_file": str(self.checkpoint_file)}
            )
            return None

        except Exception as e:
            self._logger.error(
                f"Failed to load checkpoint: {e}",
                extra={
                    "checkpoint_file": str(self.checkpoint_file),
                    "error": str(e),
                }
            )
            return None

    def clear(self):
        """
        Clear checkpoint after successful extraction.

        Removes the checkpoint file, indicating extraction completed successfully.

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> # ... successful extraction ...
            >>> checkpoint.clear()  # Remove checkpoint
        """
        if not self.checkpoint_file:
            return  # Checkpointing disabled

        try:
            if self.checkpoint_file.exists():
                self.checkpoint_file.unlink()
                self._logger.info(
                    "Cleared checkpoint",
                    extra={"checkpoint_file": str(self.checkpoint_file)}
                )
        except Exception as e:
            self._logger.warning(
                f"Failed to clear checkpoint: {e}",
                extra={"checkpoint_file": str(self.checkpoint_file)}
            )

    def exists(self) -> bool:
        """
        Check if checkpoint file exists.

        Returns:
            True if checkpoint exists, False otherwise

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> if checkpoint.exists():
            ...     print("Previous extraction found")
            ... else:
            ...     print("Starting new extraction")
        """
        return self.checkpoint_file is not None and self.checkpoint_file.exists()

    def get_checkpoint_age_seconds(self) -> Optional[float]:
        """
        Get age of checkpoint in seconds.

        Returns:
            Age in seconds or None if checkpoint doesn't exist or has no timestamp

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> if checkpoint.exists():
            ...     age = checkpoint.get_checkpoint_age_seconds()
            ...     if age and age > 3600:  # 1 hour
            ...         print(f"Warning: Checkpoint is {age/3600:.1f} hours old")
        """
        if not self.exists():
            return None

        state = self.load()
        if not state or "timestamp" not in state:
            return None

        try:
            checkpoint_time = datetime.fromisoformat(state["timestamp"])
            now = datetime.now()
            age = (now - checkpoint_time).total_seconds()
            return age
        except (ValueError, TypeError):
            return None

    def get_summary(self) -> Optional[Dict[str, Any]]:
        """
        Get summary of checkpoint state without fully loading.

        Returns:
            Dictionary with checkpoint summary or None if doesn't exist

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> summary = checkpoint.get_summary()
            >>> if summary:
            ...     print(f"Checkpoint: {summary['entries_processed']} entries")
            ...     print(f"Age: {summary['age_hours']:.1f} hours")
        """
        if not self.exists():
            return None

        state = self.load()
        if not state:
            return None

        age_seconds = self.get_checkpoint_age_seconds()

        return {
            "entries_processed": state.get("entries_processed", 0),
            "has_token": state.get("page_token") is not None,
            "timestamp": state.get("timestamp"),
            "age_seconds": age_seconds,
            "age_hours": age_seconds / 3600 if age_seconds else None,
            "metadata": state.get("metadata", {}),
        }

    def validate(self) -> bool:
        """
        Validate checkpoint file integrity.

        Returns:
            True if checkpoint is valid, False otherwise

        Example:
            >>> checkpoint = PaginationCheckpoint("/tmp/checkpoint.json")
            >>> if checkpoint.exists() and not checkpoint.validate():
            ...     print("Checkpoint is corrupted, starting fresh")
            ...     checkpoint.clear()
        """
        if not self.exists():
            return False

        state = self.load()
        if not state:
            return False

        # Check required fields
        required_fields = ["entries_processed", "timestamp"]
        for field in required_fields:
            if field not in state:
                self._logger.warning(
                    f"Checkpoint missing required field: {field}",
                    extra={"checkpoint_file": str(self.checkpoint_file)}
                )
                return False

        # Validate timestamp format
        try:
            datetime.fromisoformat(state["timestamp"])
        except (ValueError, TypeError):
            self._logger.warning(
                "Checkpoint has invalid timestamp format",
                extra={"checkpoint_file": str(self.checkpoint_file)}
            )
            return False

        return True
