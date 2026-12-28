import logging
import threading
import time
import datetime
import sys
from logging import Handler
from qtpy import QtCore

LEVEL_STYLES = {
    "CRITICAL": "color: red;",
    "ERROR": "color: red;",
    "WARNING": "color: orange;",
    "INFO": "color: green;",
    "DEBUG": "color: green;",
    "NOTSET": "",
}


class LoggingQObject(QtCore.QObject):
    new_log_signal = QtCore.Signal((str,))


class HtmlHandler(Handler):
    """Sends an HTML-formatted signal for the legacy BaseApp logging widget."""

    def __init__(self, level=logging.NOTSET, buffer_len=500):
        Handler.__init__(self, level=level)
        self.q_object = LoggingQObject()
        self.new_log_signal = self.q_object.new_log_signal

    def emit(self, record: logging.LogRecord):
        self.new_log_signal.emit(self.format(record))

    def format(self, record: logging.LogRecord):
        timestamp = time.strftime(
            "%Y-%m-%dT%H:%M:%S",
            time.localtime(record.created),
        )
        style = LEVEL_STYLES.get(record.levelname, "")
        return (
            f'{timestamp} - <span style="{style}">{record.levelname}</span>: '
            f"<i>{record.name}</i> :<pre>{record.msg}</pre><br>"
        )

class StatusBarHandler(Handler):

    def __init__(
        self,
        level=logging.NOTSET,
        setter=print,
        history_size=5,
        throttle_ms=50,
    ):
        Handler.__init__(self, level=level)
        self.setter = setter
        self.history_size = history_size
        self.throttle_seconds = throttle_ms / 1000.0
        self._history = []
        self._lock = threading.Lock()
        self._last_update = 0.0
        self._timer = None

    @property
    def history(self):
        with self._lock:
            return [entry.copy() for entry in self._history]

    def reset(self):
        with self._lock:
            timer = self._timer
            self._timer = None
            self._history.clear()
            self._last_update = 0.0
        if timer is not None:
            timer.cancel()

    def close(self):
        with self._lock:
            timer = self._timer
            self._timer = None
        if timer is not None:
            timer.cancel()
        super().close()

    def emit(self, record: logging.LogRecord):
        key = (record.levelname, record.name, record.getMessage())
        timestamp = datetime.datetime.fromtimestamp(record.created).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        with self._lock:
            if self._history and self._history[0]["key"] == key:
                entry = self._history[0]
                entry["count"] += 1
            else:
                entry = {
                    "key": key,
                    "timestamp": timestamp,
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                    "count": 1,
                }
                self._history.insert(0, entry)
                del self._history[self.history_size :]
            latest = entry.copy()
            now = time.monotonic()
            elapsed = now - self._last_update

            if elapsed >= self.throttle_seconds:
                self._last_update = now
                timer = None
            elif self._timer is None:
                timer = threading.Timer(
                    self.throttle_seconds - elapsed,
                    self._push_latest,
                )
                timer.daemon = True
                self._timer = timer
                timer.start()
                timer = None
            else:
                timer = None

        if elapsed >= self.throttle_seconds:
            self.setter(self.format_entry(latest))

    def _push_latest(self):
        with self._lock:
            self._timer = None
            self._last_update = time.monotonic()
            latest = self._history[0].copy() if self._history else None
        if latest is not None:
            self.setter(self.format_entry(latest))

    def format_entry(self, entry):
        message = entry["message"]
        lines = message.splitlines()
        if len(lines) > 1:
            first_line = lines[0][:10]
            if len(lines[0]) > 10:
                first_line += "..."
            last_line = lines[-1]
            message = f"{first_line} ... {last_line}"
        if entry["count"] > 1:
            message = f"{message} (x{entry['count']})"
        return f"{entry['level']} | {entry['logger']}: {message}"

    def format(self, record: logging.LogRecord):
        return f"{record.levelname} | {record.name}: {record.getMessage()}"


class CoalescingFileHandler(Handler):
    def __init__(self, fname, level=logging.NOTSET, flush_interval=1.0):
        Handler.__init__(self, level=level)
        self.path = str(fname)
        self.flush_interval = flush_interval
        self._lock = threading.Lock()
        self._closed = False
        self._key = None
        self._count = 0
        self._timestamp = None
        self._level = None
        self._logger = None
        self._message = None
        self._line_offset = None
        self._stream = open(self.path, "w+", encoding="utf-8")
        self._timer = threading.Timer(self.flush_interval, self._periodic_flush)
        self._timer.daemon = True
        self._timer.start()

    def emit(self, record):
        key = (record.levelname, record.name, record.getMessage())
        timestamp = datetime.datetime.fromtimestamp(record.created).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        with self._lock:
            if key == self._key:
                self._count += 1
                self._rewrite_last_line()
            else:
                self._key = key
                self._count = 1
                self._timestamp = timestamp
                self._level = record.levelname
                self._logger = record.name
                self._message = record.getMessage()
                self._line_offset = self._stream.tell()
                self._stream.write(self._format_line())
                self._stream.write("\n")

    def _format_line(self):
        message = self._message
        if self._count > 1:
            message = f"{message} (x{self._count})"
        return (
            f"{self._timestamp}|{self._level}|{self._logger}|{message}"
        )

    def _rewrite_last_line(self):
        self._stream.seek(self._line_offset)
        self._stream.truncate()
        self._stream.write(self._format_line())
        self._stream.write("\n")

    def flush(self):
        with self._lock:
            if self._stream is not None:
                self._stream.flush()

    def _periodic_flush(self):
        with self._lock:
            if self._closed:
                return
            if self._stream is not None:
                self._stream.flush()
            timer = threading.Timer(self.flush_interval, self._periodic_flush)
            timer.daemon = True
            self._timer = timer
            timer.start()

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            timer = self._timer
            self._timer = None
        if timer is not None:
            timer.cancel()
        with self._lock:
            if self._stream is not None:
                self._stream.flush()
                self._stream.close()
                self._stream = None
        super().close()


def new_log_file_handler(fname, level=logging.INFO):
    return CoalescingFileHandler(fname, level=level)


def new_consol_handler(level=logging.DEBUG):
    handler = logging.StreamHandler(sys.stderr)
    handler.setLevel(level)
    return handler
