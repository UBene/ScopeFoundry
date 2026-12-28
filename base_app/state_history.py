import datetime
import json
import shutil
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple


class StateHistoryApplicationAdapter:
    def __init__(self, app):
        self.app = app
        self.presentation = getattr(app, "_presentation", None)

    def get_setting_paths(self) -> Iterable[str]:
        return self.app.get_setting_paths()

    def setting_is_read_only(self, path: str) -> bool:
        return bool(self.app.get_lq(path).ro)

    def read_settings(self) -> Dict[str, object]:
        setting_paths = [
            path
            for path in self.get_setting_paths()
            if not self.setting_is_read_only(path)
        ]
        return self.app.read_settings(setting_paths, ini_string_value=True)

    def save_settings(self, path: Path, settings: Mapping[str, object]) -> None:
        self.app.settings_save_dict(path, settings)

    def load_settings(self, path: Path) -> None:
        self.app.settings_load_ini(
            path,
            ignore_hw_connect=False,
            show_report=False,
        )

    def get_window_positions(self) -> Dict[str, object]:
        if getattr(self.app, "no_ui", False):
            return {}
        if hasattr(self.app, "presentation"):
            return self.app.get_window_positions()
        return {
            "main": {
                "geometry": self.presentation.dialog_parent().geometry().getRect(),
            }
        }

    def read_window_positions(self, path: Path) -> Dict[str, object]:
        return self.app.read_window_positions_file(path)

    def save_window_positions(
        self,
        path: Path,
        positions: Mapping[str, object],
    ) -> None:
        self.app.save_window_positions_file(path, positions)

    def load_window_positions(self, path: Path) -> None:
        self.app.load_window_positions_json(path)


class StateHistoryStore:
    def __init__(self, history_dir: Path, application):
        self.history_dir = Path(history_dir)
        self.app = application
        self.history_dir.mkdir(parents=True, exist_ok=True)

    def set_history_dir(self, history_dir: Path) -> None:
        self.history_dir = Path(history_dir)
        self.history_dir.mkdir(parents=True, exist_ok=True)

    def entry_paths(self) -> List[Tuple[str, Path]]:
        entries = []
        if not self.history_dir.is_dir():
            return entries
        for entry_dir in self.history_dir.iterdir():
            metadata_path = entry_dir / "metadata.json"
            if not entry_dir.is_dir() or not metadata_path.is_file():
                continue
            try:
                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )
            except (OSError, json.JSONDecodeError):
                continue
            entries.append(
                (metadata.get("timestamp", entry_dir.name), entry_dir)
            )
        return sorted(entries)

    def create(self, reason: str) -> Path:
        self.history_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.datetime.now().astimezone()
        entry_name = timestamp.strftime("%Y%m%d_%H%M%S_%f")
        entry_dir = self.history_dir / entry_name
        entry_dir.mkdir()
        try:
            settings = self.app.read_settings()
            self.app.save_settings(
                entry_dir / "settings.ini",
                settings,
            )
            positions = self.app.get_window_positions()
            self.app.save_window_positions(
                entry_dir / "window_positions.json",
                positions,
            )
            metadata = {
                "timestamp": timestamp.isoformat(),
                "reason": reason,
            }
            (entry_dir / "metadata.json").write_text(
                json.dumps(metadata, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception:
            shutil.rmtree(entry_dir, ignore_errors=True)
            raise
        return entry_dir

    def read_metadata(self, entry_dir: Path) -> Dict[str, object]:
        metadata_path = entry_dir / "metadata.json"
        return json.loads(metadata_path.read_text(encoding="utf-8"))

    def load_settings(self, entry_name: str) -> bool:
        entry_dir = self.history_dir / entry_name
        settings_path = entry_dir / "settings.ini"
        if not settings_path.is_file():
            return False
        self.app.load_settings(settings_path)
        return True

    def load_window_positions(
        self,
        entry_name: str,
    ) -> bool:
        entry_dir = self.history_dir / entry_name
        positions_path = entry_dir / "window_positions.json"
        if not positions_path.is_file():
            return False
        self.app.load_window_positions(positions_path)
        return True

    def prune(self, max_entries: int) -> None:
        entries = self.entry_paths()
        for _, entry_dir in entries[: -max_entries]:
            shutil.rmtree(entry_dir, ignore_errors=True)

    def trim(self, max_entries: int) -> None:
        entries = sorted(self.history_dir.iterdir(), key=lambda path: path.name)
        for i, entry_dir in enumerate(entries):
            if i < len(entries) - max_entries:
                shutil.rmtree(entry_dir, ignore_errors=True)


class StateHistoryManager:
    max_entries = 40

    def __init__(
        self,
        app,
        history_dir: Path,
        application=None,
        store=None,
    ):
        self.app = app
        self.application = application or StateHistoryApplicationAdapter(app)
        self.store = store or StateHistoryStore(history_dir, self.application)
        self.history_dir = self.store.history_dir
        self._cursor = None
        self._restoring = False

    def set_history_dir(self, history_dir: Path) -> None:
        self.history_dir = Path(history_dir)
        self.store.set_history_dir(history_dir)

    def entry_paths(self) -> List[Tuple[str, Path]]:
        return self.store.entry_paths()

    def prune(self) -> None:
        self.store.prune(self.max_entries)

    def save_snapshot(self, reason: str) -> Optional[Path]:
        if self._restoring:
            return None
        try:
            entry_dir = self.store.create(reason)
            self._cursor = None
            self.prune()
            return entry_dir
        except Exception:
            if hasattr(self.app, "log"):
                self.app.log.exception("Could not save app history snapshot")
            return None

    def undo_index(self) -> int:
        entries = self.entry_paths()
        for i, (_, entry_dir) in enumerate(entries):
            if entry_dir.name == self._cursor:
                return i
        return len(entries) - 1

    def undo_latest(self, checked: bool = False) -> None:
        entries = self.entry_paths()
        idx = self.undo_index()
        if idx <= 0:
            return
        self.restore_snapshot(entries[idx - 1][1].name)

    def redo_latest(self, checked: bool = False) -> None:
        entries = self.entry_paths()
        idx = self.undo_index()
        if idx >= len(entries) - 1:
            return
        self.restore_snapshot(entries[idx + 1][1].name)

    def restore_snapshot(
        self,
        entry_name: str,
        restore_window_positions: bool = False,
    ) -> None:
        self._restoring = True
        try:
            if not self.store.load_settings(entry_name):
                return
            if restore_window_positions:
                self.store.load_window_positions(entry_name)
        finally:
            self._restoring = False
        self._cursor = entry_name

    def trim_history_dir(self) -> None:
        self.store.trim(self.max_entries)
