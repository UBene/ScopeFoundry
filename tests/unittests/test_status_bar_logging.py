import logging
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from ScopeFoundry.base_app.base_microscope_app import BaseMicroscopeApp
from ScopeFoundry.logged_quantity.logged_quantity import LoggedQuantity
from ScopeFoundry.base_app.logging_handlers import (
    CoalescingFileHandler,
    StatusBarHandler,
)


class StatusBarLoggingTests(unittest.TestCase):
    def test_qt_binding_loggers_ignore_warning_noise(self):
        app = SimpleNamespace()
        BaseMicroscopeApp._setup_logging_core(app)

        self.assertEqual(logging.getLogger("PyQt6").level, logging.ERROR)
        self.assertEqual(logging.getLogger("PySide6").level, logging.ERROR)
        self.assertEqual(logging.getLogger("Qt").level, logging.ERROR)

    def test_status_bar_multiline_message_shows_first_ten_and_last_line(self):
        handler = StatusBarHandler(logging.INFO)
        entry = {
            "level": "WARNING",
            "logger": "ScopeFoundry.Component",
            "message": "First line is much longer\nmiddle line\nlast line",
            "count": 1,
        }

        self.assertEqual(
            handler.format_entry(entry),
            "WARNING | ScopeFoundry.Component: "
            "First line... ... last line",
        )
    def test_status_bar_action_definition_is_extracted(self):
        from ScopeFoundry.presentations.presentation_shell import PresentationShell

        self.assertEqual(
            PresentationShell._status_bar_action_definition(
                "hw/hardware1/value read_from_hardware called "
                "when not connected --> Connect hw/hardware1"
            ),
            "Connect hw/hardware1",
        )

    def test_read_from_hardware_warning_adds_connect_action(self):
        lq = LoggedQuantity("value")
        lq.path = "hw/hardware1/value"
        lq.log = Mock()

        lq.read_from_hardware()

        lq.log.warning.assert_called_once_with(
            "hw/hardware1/value read_from_hardware called "
            "when not connected to hardware --> Connect hw/hardware1"
        )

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
