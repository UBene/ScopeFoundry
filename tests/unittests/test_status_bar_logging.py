import logging
import unittest

from ScopeFoundry.base_app.base_microscope_app import BaseMicroscopeApp
from ScopeFoundry.base_app.logging_handlers import StatusBarHandler


class StatusBarLoggingTests(unittest.TestCase):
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
