import logging
import tempfile
import time
import unittest
from pathlib import Path

from ScopeFoundry.base_app.base_microscope_app import BaseMicroscopeApp
from ScopeFoundry.base_app.logging_handlers import (
    CoalescingFileHandler,
    StatusBarHandler,
)


class StatusBarLoggingTests(unittest.TestCase):
    def test_status_bar_handler_has_no_history_callback(self):
        handler = StatusBarHandler(logging.INFO)
        self.assertFalse(hasattr(handler, "history_callback"))

    def test_status_bar_message_max_width_is_95_percent(self):
        self.assertEqual(
            BaseMicroscopeApp._status_bar_message_max_width(1000),
            950,
        )

    def test_status_bar_severity_format_is_split_from_message(self):
        msg = "WARNING | ScopeFoundry.Component: Loaded hardware"
        formatted = BaseMicroscopeApp._format_status_bar_message(msg)
        self.assertIn('<span style="color:#B26A00;">WARNING</span>', formatted)
        self.assertIn(" | ScopeFoundry.Component: Loaded hardware", formatted)

    def test_format_includes_severity_logger_and_interpolated_message(self):
        messages = []
        handler = StatusBarHandler(logging.INFO, messages.append)
        record = logging.LogRecord(
            "ScopeFoundry.Component",
            logging.WARNING,
            __file__,
            1,
            "Loaded %s",
            ("hardware",),
            None,
        )

        handler.emit(record)

        self.assertEqual(
            messages,
            ["WARNING | ScopeFoundry.Component: Loaded hardware"],
        )

    def test_status_bar_coalesces_consecutive_equal_entries(self):
        messages = []
        handler = StatusBarHandler(logging.INFO, messages.append)
        record = logging.LogRecord(
            "ScopeFoundry.Component",
            logging.WARNING,
            __file__,
            1,
            "Loaded hardware",
            (),
            None,
        )

        handler.emit(record)
        handler.emit(record)
        time.sleep(0.06)

        self.assertEqual(handler.history[0]["count"], 2)
        self.assertEqual(
            messages[-1],
            "WARNING | ScopeFoundry.Component: Loaded hardware (x2)",
        )

    def test_status_bar_keeps_only_newest_five_entries(self):
        handler = StatusBarHandler(logging.INFO)
        for index in range(7):
            record = logging.LogRecord(
                f"Logger.{index}",
                logging.INFO,
                __file__,
                1,
                f"Message {index}",
                (),
                None,
            )
            handler.emit(record)

        self.assertEqual(len(handler.history), 5)
        self.assertEqual(handler.history[0]["logger"], "Logger.6")

    def test_status_bar_reset_clears_history(self):
        handler = StatusBarHandler(logging.INFO)
        record = logging.LogRecord(
            "ScopeFoundry.Component",
            logging.INFO,
            __file__,
            1,
            "Loaded hardware",
            (),
            None,
        )

        handler.emit(record)
        handler.reset()

        self.assertEqual(handler.history, [])

    def test_file_handler_coalesces_last_line_and_counts_repeats(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scopefoundry.log"
            handler = CoalescingFileHandler(path, logging.DEBUG)
            record = logging.LogRecord(
                "ScopeFoundry.Component",
                logging.WARNING,
                __file__,
                1,
                "Loaded hardware",
                (),
                None,
            )

            handler.emit(record)
            handler.emit(record)
            handler.flush()

            content = path.read_text(encoding="utf-8")
            handler.close()

        self.assertIn("|WARNING|ScopeFoundry.Component|Loaded hardware (x2)", content)
