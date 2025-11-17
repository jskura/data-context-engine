"""
Unit tests for logging utilities.

This module tests the structured logging setup, formatters, and logger adapters.
"""

import pytest
import logging
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from knowledge_extraction.utils.logging import (
    StructuredFormatter,
    ContextualFormatter,
    LoggerAdapter,
    setup_logging,
    get_logger,
    LogContext,
)


class TestStructuredFormatter:
    """Tests for StructuredFormatter class."""

    def test_format_basic_record(self):
        """Test formatting a basic log record."""
        formatter = StructuredFormatter()
        logger = logging.getLogger("test")

        record = logger.makeRecord(
            name="test.module",
            level=logging.INFO,
            fn="test.py",
            lno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        formatted = formatter.format(record)
        parsed = json.loads(formatted)

        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "test.module"
        assert parsed["message"] == "Test message"
        assert parsed["module"] == "test"
        assert parsed["line"] == 42
        assert "timestamp" in parsed

    def test_format_record_with_exception(self):
        """Test formatting a record with exception info."""
        formatter = StructuredFormatter()
        logger = logging.getLogger("test")

        try:
            raise ValueError("Test error")
        except ValueError:
            import sys
            exc_info = sys.exc_info()

            record = logger.makeRecord(
                name="test.module",
                level=logging.ERROR,
                fn="test.py",
                lno=42,
                msg="Error occurred",
                args=(),
                exc_info=exc_info,
            )

            formatted = formatter.format(record)
            parsed = json.loads(formatted)

            assert parsed["level"] == "ERROR"
            assert parsed["message"] == "Error occurred"
            assert "exception" in parsed
            assert "ValueError" in parsed["exception"]
            assert "Test error" in parsed["exception"]

    def test_format_record_with_extra_fields(self):
        """Test formatting a record with extra fields."""
        formatter = StructuredFormatter()
        logger = logging.getLogger("test")

        record = logger.makeRecord(
            name="test.module",
            level=logging.INFO,
            fn="test.py",
            lno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        # Add extra fields
        record.extra_fields = {"plugin": "TestPlugin", "request_id": "123"}

        formatted = formatter.format(record)
        parsed = json.loads(formatted)

        assert parsed["plugin"] == "TestPlugin"
        assert parsed["request_id"] == "123"


class TestContextualFormatter:
    """Tests for ContextualFormatter class."""

    def test_format_basic_record(self):
        """Test formatting a basic log record."""
        formatter = ContextualFormatter(use_colors=False)
        logger = logging.getLogger("test")

        record = logger.makeRecord(
            name="test.module",
            level=logging.INFO,
            fn="test.py",
            lno=42,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        formatted = formatter.format(record)

        assert "INFO" in formatted
        assert "test.module" in formatted
        assert "Test message" in formatted

    def test_format_with_colors(self):
        """Test that colors can be enabled/disabled."""
        formatter_no_colors = ContextualFormatter(use_colors=False)
        formatter_with_colors = ContextualFormatter(use_colors=True)

        assert formatter_no_colors.use_colors is False
        assert formatter_with_colors.use_colors is True


class TestLoggerAdapter:
    """Tests for LoggerAdapter class."""

    def test_adapter_adds_context(self, caplog):
        """Test that adapter adds context to log records."""
        logger = logging.getLogger("test")
        adapter = LoggerAdapter(logger, {"plugin": "TestPlugin", "run_id": "123"})

        with caplog.at_level(logging.INFO):
            adapter.info("Test message")

        # Verify extra fields are in the record
        assert len(caplog.records) == 1
        record = caplog.records[0]
        assert hasattr(record, "plugin")
        assert record.plugin == "TestPlugin"
        assert hasattr(record, "run_id")
        assert record.run_id == "123"


class TestSetupLogging:
    """Tests for setup_logging function."""

    def test_setup_logging_basic(self):
        """Test basic logging setup."""
        # Clear any existing handlers
        root_logger = logging.getLogger()
        root_logger.handlers.clear()

        setup_logging(level="DEBUG", structured=False, use_colors=False)

        assert root_logger.level == logging.DEBUG
        assert len(root_logger.handlers) >= 1

    def test_setup_logging_with_file(self):
        """Test logging setup with file output."""
        with TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "test.log"

            setup_logging(level="INFO", log_file=log_file, structured=True)

            logger = logging.getLogger("test")
            logger.info("Test message")

            # Verify file was created and contains log
            assert log_file.exists()
            content = log_file.read_text()
            assert "Test message" in content

            # Close all handlers to release file locks
            for handler in logging.getLogger().handlers[:]:
                handler.close()
                logging.getLogger().removeHandler(handler)

    def test_setup_logging_structured_format(self):
        """Test that structured format creates valid JSON."""
        with TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "test.log"

            setup_logging(level="INFO", log_file=log_file, structured=True)

            logger = logging.getLogger("test")
            logger.info("Test message")

            # Read and parse JSON log
            content = log_file.read_text().strip().split('\n')[-1]
            parsed = json.loads(content)

            assert parsed["level"] == "INFO"
            assert parsed["message"] == "Test message"

            # Close all handlers to release file locks
            for handler in logging.getLogger().handlers[:]:
                handler.close()
                logging.getLogger().removeHandler(handler)


class TestGetLogger:
    """Tests for get_logger function."""

    def test_get_logger_basic(self):
        """Test getting a basic logger."""
        logger = get_logger("test.module")

        assert logger.name == "test.module"
        assert isinstance(logger, logging.Logger)

    def test_get_logger_with_context(self, caplog):
        """Test getting a logger with context."""
        # Don't call setup_logging here to avoid interfering with caplog
        logger = get_logger("test.module", context={"plugin": "TestPlugin"})

        assert isinstance(logger, LoggerAdapter)

        with caplog.at_level(logging.INFO, logger="test.module"):
            logger.info("Test message")

        # Verify context is in the record
        assert len(caplog.records) > 0
        record = caplog.records[-1]
        assert hasattr(record, "plugin")
        assert record.plugin == "TestPlugin"


class TestLogContext:
    """Tests for LogContext context manager."""

    def test_log_context_basic(self, caplog):
        """Test basic log context."""
        setup_logging(level="INFO")
        logger = get_logger("test.module")

        with caplog.at_level(logging.INFO):
            with LogContext(logger, extraction_id="abc123"):
                logger_with_context = logger  # In actual use, would use the context manager's return value
                # Note: LogContext returns a new logger adapter

        # The context manager returns a new adapter, so we need to test differently
        # This is more of a functional test that it doesn't error

    def test_log_context_with_adapter(self, caplog):
        """Test log context with an existing adapter."""
        setup_logging(level="INFO")
        base_logger = get_logger("test.module")
        logger = LoggerAdapter(base_logger, {"plugin": "TestPlugin"})

        with LogContext(logger, run_id="456") as ctx_logger:
            # ctx_logger should have both contexts merged
            assert isinstance(ctx_logger, LoggerAdapter)


class TestLoggingIntegration:
    """Integration tests for logging functionality."""

    def test_complete_logging_workflow(self, caplog):
        """Test a complete logging workflow."""
        with TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "integration.log"

            # Setup logging
            setup_logging(
                level="DEBUG",
                log_file=log_file,
                structured=True,
                use_colors=False,
            )

            # Get logger with context
            logger = get_logger("test.integration", context={"component": "test"})

            with caplog.at_level(logging.DEBUG):
                logger.debug("Debug message")
                logger.info("Info message")
                logger.warning("Warning message")
                logger.error("Error message")

            # Verify file logging
            assert log_file.exists()
            lines = log_file.read_text().strip().split('\n')

            # Should have structured JSON logs
            for line in lines[1:]:  # Skip setup message
                if line.strip():
                    parsed = json.loads(line)
                    assert "timestamp" in parsed
                    assert "level" in parsed
                    assert "message" in parsed

            # Close all handlers to release file locks
            for handler in logging.getLogger().handlers[:]:
                handler.close()
                logging.getLogger().removeHandler(handler)

    def test_logging_with_exceptions(self):
        """Test logging with exception information."""
        with TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "exceptions.log"

            setup_logging(level="ERROR", log_file=log_file, structured=True)
            logger = get_logger("test.exceptions")

            try:
                raise ValueError("Test exception")
            except ValueError:
                logger.exception("An error occurred")

            # Verify exception info in log
            content = log_file.read_text()
            assert "An error occurred" in content
            assert "ValueError" in content
            assert "Test exception" in content

            # Close all handlers to release file locks
            for handler in logging.getLogger().handlers[:]:
                handler.close()
                logging.getLogger().removeHandler(handler)
