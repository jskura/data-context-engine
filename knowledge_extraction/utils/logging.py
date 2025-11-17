"""
Structured logging utilities for the knowledge extraction platform.

This module provides a centralized logging configuration with support for
structured logging, contextual information, and multiple output formats.
"""

import logging
import sys
import json
from typing import Optional, Dict, Any
from datetime import datetime
from pathlib import Path


class StructuredFormatter(logging.Formatter):
    """
    Formatter that outputs structured JSON logs.

    Each log record is formatted as a JSON object with consistent fields
    for easy parsing and analysis.
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        Format a log record as JSON.

        Args:
            record: Log record to format

        Returns:
            str: JSON-formatted log entry
        """
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Add extra fields from the record
        if hasattr(record, "extra_fields"):
            log_data.update(record.extra_fields)

        return json.dumps(log_data, default=str)


class ContextualFormatter(logging.Formatter):
    """
    Human-readable formatter with contextual information.

    Formats logs in a readable format suitable for console output.
    """

    COLORS = {
        "DEBUG": "\033[36m",      # Cyan
        "INFO": "\033[32m",       # Green
        "WARNING": "\033[33m",    # Yellow
        "ERROR": "\033[31m",      # Red
        "CRITICAL": "\033[35m",   # Magenta
        "RESET": "\033[0m",       # Reset
    }

    def __init__(self, use_colors: bool = True):
        """
        Initialize formatter.

        Args:
            use_colors: Whether to use ANSI colors in output
        """
        super().__init__(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        self.use_colors = use_colors

    def format(self, record: logging.LogRecord) -> str:
        """
        Format a log record with optional colors.

        Args:
            record: Log record to format

        Returns:
            str: Formatted log entry
        """
        if self.use_colors and sys.stderr.isatty():
            # Add color to level name
            level_color = self.COLORS.get(record.levelname, self.COLORS["RESET"])
            reset_color = self.COLORS["RESET"]
            record.levelname = f"{level_color}{record.levelname}{reset_color}"

        return super().format(record)


class LoggerAdapter(logging.LoggerAdapter):
    """
    Logger adapter that adds contextual information to log records.

    This allows adding persistent context (like plugin name, extraction ID)
    to all log messages from a particular logger instance.
    """

    def process(self, msg: str, kwargs: Any) -> tuple:
        """
        Process the logging message and keyword arguments.

        Args:
            msg: Log message
            kwargs: Keyword arguments

        Returns:
            tuple: Processed message and kwargs
        """
        # Add extra fields to the record
        extra = kwargs.get("extra", {})
        extra.update(self.extra)
        kwargs["extra"] = extra

        return msg, kwargs


def setup_logging(
    level: str = "INFO",
    log_file: Optional[Path] = None,
    structured: bool = False,
    use_colors: bool = True,
) -> None:
    """
    Configure logging for the application.

    This should be called once at application startup to configure the
    root logger and all child loggers.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional file path for file logging
        structured: Whether to use structured JSON logging
        use_colors: Whether to use colors in console output

    Example:
        >>> setup_logging(level="DEBUG", log_file=Path("extraction.log"))
        >>> logger = get_logger(__name__)
        >>> logger.info("Extraction started")
    """
    # Convert level string to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove existing handlers
    root_logger.handlers.clear()

    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)

    # Set formatter
    if structured:
        console_formatter = StructuredFormatter()
    else:
        console_formatter = ContextualFormatter(use_colors=use_colors)

    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # Create file handler if specified
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(numeric_level)

        # Always use structured format for file logs
        file_formatter = StructuredFormatter()
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)

    # Log initial message
    root_logger.info(
        f"Logging configured: level={level}, structured={structured}, file={log_file}"
    )


def get_logger(
    name: str,
    context: Optional[Dict[str, Any]] = None
) -> logging.Logger:
    """
    Get a logger instance with optional context.

    Args:
        name: Logger name (typically __name__)
        context: Optional context dict to add to all log messages

    Returns:
        logging.Logger: Configured logger instance

    Example:
        >>> logger = get_logger(__name__, context={"plugin": "BigQueryExtractor"})
        >>> logger.info("Starting extraction")
        # Output: ... | INFO | module | plugin=BigQueryExtractor | Starting extraction
    """
    logger = logging.getLogger(name)

    if context:
        # Wrap logger in adapter to add context
        return LoggerAdapter(logger, context)

    return logger


class LogContext:
    """
    Context manager for temporary logging context.

    Example:
        >>> logger = get_logger(__name__)
        >>> with LogContext(logger, extraction_id="abc123"):
        ...     logger.info("Processing batch")
        # Output includes extraction_id=abc123
    """

    def __init__(self, logger: logging.Logger, **context):
        """
        Initialize context manager.

        Args:
            logger: Logger to add context to
            **context: Context key-value pairs
        """
        self.logger = logger
        self.context = context
        self.original_logger = None

    def __enter__(self):
        """Enter context."""
        # If logger is already an adapter, extract the base logger
        if isinstance(self.logger, LoggerAdapter):
            base_logger = self.logger.logger
            # Merge contexts
            merged_context = {**self.logger.extra, **self.context}
            self.original_logger = self.logger
            return LoggerAdapter(base_logger, merged_context)
        else:
            return LoggerAdapter(self.logger, self.context)

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Exit context."""
        # Restore original logger if needed
        if self.original_logger:
            return self.original_logger


def log_execution_time(logger: logging.Logger, operation: str):
    """
    Decorator to log execution time of a function.

    Args:
        logger: Logger to use
        operation: Name of the operation being timed

    Example:
        >>> logger = get_logger(__name__)
        >>> @log_execution_time(logger, "BigQuery extraction")
        ... def extract_bigquery():
        ...     # extraction logic
        ...     pass
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            start_time = datetime.now()
            logger.info(f"Starting {operation}")

            try:
                result = func(*args, **kwargs)
                duration = (datetime.now() - start_time).total_seconds()
                logger.info(
                    f"Completed {operation}",
                    extra={"extra_fields": {"duration_seconds": duration}}
                )
                return result
            except Exception as e:
                duration = (datetime.now() - start_time).total_seconds()
                logger.error(
                    f"Failed {operation}: {str(e)}",
                    extra={"extra_fields": {"duration_seconds": duration}},
                    exc_info=True
                )
                raise

        return wrapper
    return decorator
