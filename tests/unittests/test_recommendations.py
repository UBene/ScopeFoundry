import tempfile
import unittest
import os
import sys
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qtpy import QtWidgets

from ScopeFoundry.recommendations import (
    Recommendation,
    RecommendationAction,
    RecommendationEngine,
)
from ScopeFoundry.base_app.recommendations_ui import (
    RecommendationApplicationAdapter,
    RecommendationsUI,
)


class RecommendationEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.project = Path(self.temp.name) / "project"
        self.implementation = self.project / "demo"
        self.implementation.mkdir(parents=True)
        self.app_config = self.implementation / "demo.scopefoundry"

    def tearDown(self):
        self.temp.cleanup()

    def engine(self):
        entry = self.implementation / "demo_app.py"
        entry.write_text("from ScopeFoundry import BaseMicroscopeApp\n", encoding="utf-8")
        return RecommendationEngine(
            project_folder=self.project,
            implementation_path=self.implementation,
            application_config_path=self.app_config,
            application_entry_path=entry,
        )

    def test_project_association_is_active_until_recheck_resolves_it(self):
        engine = self.engine()
        ids = {item.id for item in engine.refresh()}
        self.assertIn("project-association", ids)

        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        ids = {item.id for item in engine.refresh()}
        self.assertNotIn("project-association", ids)

    def test_legacy_config_recommends_migration_and_deletion(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        legacy = self.project / "tools_defaults.ini"
        legacy.write_text("[tools]\nauthor=demo\n", encoding="utf-8")

        engine = self.engine()
        record = next(
            item for item in engine.refresh()
            if item.id == "legacy-tools-config"
        )
        action_ids = {action.id for action in record.actions}
        self.assertEqual(
            action_ids,
            {"migrate-tools-config", "delete-legacy-tools-config"},
        )

        result = engine.resolve(
            record.id,
            "migrate-tools-config",
            {"recommendation_id": record.id},
        )
        self.assertTrue(result.changed)
        self.assertFalse(legacy.exists())
        self.assertFalse(
            any(item.id == "legacy-tools-config" for item in engine.refresh())
        )

    def test_legacy_config_in_implementation_is_detected_and_migrated(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        legacy = self.implementation / "tools_defaults.ini"
        legacy.write_text("[new hardware]\nauthors = Demo\n", encoding="utf-8")

        engine = self.engine()
        record = next(
            item for item in engine.refresh()
            if item.id == "legacy-tools-config"
        )
        result = engine.resolve(
            record.id,
            "migrate-tools-config",
            {"recommendation_id": record.id},
        )

        self.assertTrue(result.changed)
        self.assertFalse(legacy.exists())
        marker = self.project / ".scopefoundry" / "tools.ini"
        self.assertIn(
            "authors",
            marker.read_text(encoding="utf-8"),
        )
        self.assertFalse(
            any(
                item.id == "legacy-tools-config"
                for item in engine.refresh()
            )
        )

    def test_scopefoundry_update_recommendation_requires_pyproject(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        engine = self.engine()

        self.assertFalse(
            any(
                item.id == "scopefoundry-update"
                for item in engine.refresh()
            )
        )

        (self.project / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry"]\n',
            encoding="utf-8",
        )
        engine.set_update_probe_result({
            "installed": "2.4.1",
            "latest": "2.5.0",
            "update_available": True,
        })
        record = next(
            item for item in engine.refresh()
            if item.id == "scopefoundry-update"
        )
        self.assertEqual(record.severity, "orange")
        self.assertEqual(
            {action.id for action in record.actions},
            {"update-scopefoundry"},
        )

    def test_project_recommendation_dismissal_persists_on_refresh(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        (self.project / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry"]\n',
            encoding="utf-8",
        )
        engine = self.engine()
        engine.set_update_probe_result({"error": "Network unavailable"})
        record = next(
            item for item in engine.refresh()
            if item.id == "scopefoundry-update-check"
        )
        engine.resolve(
            record.id,
            "dismiss",
            {"recommendation_id": record.id},
        )
        dismissed = next(
            item for item in engine.refresh()
            if item.id == "scopefoundry-update-check"
        )

        self.assertEqual(dismissed.state, "dismissed")
        status_file = self.project / ".scopefoundry" / "recommendations.json"
        self.assertTrue(status_file.is_file())
        self.assertIn(
            "scopefoundry-update-check",
            status_file.read_text(encoding="utf-8"),
        )

    def test_scopefoundry_update_check_failure_is_blue(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        (self.project / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry"]\n',
            encoding="utf-8",
        )
        engine = self.engine()
        engine.set_update_probe_result({"error": "Network unavailable"})
        record = next(
            item for item in engine.refresh()
            if item.id == "scopefoundry-update-check"
        )
        self.assertEqual(record.severity, "blue")
        self.assertIn("Network unavailable", record.message)

    def test_scopefoundry_update_probe_is_recomputed(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        (self.project / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry"]\n',
            encoding="utf-8",
        )
        engine = self.engine()
        engine.set_update_probe_result({
            "installed": "2.5.0",
            "latest": "2.5.0",
            "update_available": False,
        })
        first = {item.id for item in engine.refresh()}
        engine.set_update_probe_result({"error": "Network unavailable"})
        second = {item.id for item in engine.refresh()}
        self.assertNotIn("scopefoundry-update-check", first)
        self.assertIn("scopefoundry-update-check", second)

    def test_scopefoundry_update_is_hidden_when_no_new_version(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        (self.project / "pyproject.toml").write_text(
            '[project]\ndependencies = ["ScopeFoundry"]\n',
            encoding="utf-8",
        )
        engine = self.engine()
        engine.set_update_probe_result({
            "installed": "2.5.0",
            "latest": "2.5.0",
            "update_available": False,
        })
        ids = {item.id for item in engine.refresh()}
        self.assertNotIn("scopefoundry-update", ids)
        self.assertNotIn("scopefoundry-update-check", ids)

    def test_top_severity_is_active_and_not_dismissed(self):
        engine = self.engine()
        self.assertEqual(engine.top_severity(), "orange")

        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text("{}", encoding="utf-8")
        record = next(
            item for item in engine.refresh()
            if item.id == "project-association"
        )
        self.assertEqual(engine.top_severity(), "orange")

        engine.resolve(
            record.id,
            "dismiss",
            {"recommendation_id": record.id},
        )
        self.assertIsNone(engine.top_severity())

    def test_git_recommendation_blocks_git_features(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        engine = self.engine()
        with patch("ScopeFoundry.recommendations.shutil.which", return_value=None):
            result = engine.query_feature("github-publish")
        self.assertFalse(result.available)
        self.assertIn("git-availability", result.reasons)

    def test_select_project_folder_action_converts_and_resolves(self):
        engine = self.engine()
        converted = Path(self.temp.name) / "converted"
        converted.mkdir()
        record = next(
            item for item in engine.refresh()
            if item.id == "project-association"
        )

        result = engine.resolve(
            record.id,
            "select-project-folder",
            {"project_folder": str(converted)},
        )

        self.assertTrue(result.changed)
        self.assertTrue(
            (converted / ".scopefoundry" / "tools.ini").is_file()
        )
        self.assertFalse(
            any(
                item.id == "project-association"
                for item in engine.refresh()
            )
        )

    def test_application_launcher_recommendation_requires_resolved_project(self):
        engine = self.engine()
        self.assertFalse(
            any(
                item.id == "application-launcher"
                for item in engine.refresh()
            )
        )

        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text(
            '{"project_folder": ".."}\n',
            encoding="utf-8",
        )
        record = next(
            item for item in engine.refresh()
            if item.id == "application-launcher"
        )
        self.assertEqual(record.severity, "blue")
        self.assertEqual(
            {action.id for action in record.actions},
            {"create-app-launcher"},
        )

        result = engine.resolve(
            record.id,
            "create-app-launcher",
            {},
        )
        self.assertTrue(result.changed)
        if os.name == "nt" or sys.platform.startswith("win"):
            launcher = self.project / "demo_app.bat"
        elif sys.platform == "darwin":
            launcher = self.implementation / "demo_app.command"
        else:
            launcher = self.implementation / "demo_app.sh"
        self.assertTrue(launcher.is_file())
        content = launcher.read_text(encoding="utf-8")
        self.assertIn("uv run python -m demo.demo_app", content)
        self.assertFalse(
            any(
                item.id == "application-launcher"
                for item in engine.refresh()
            )
        )

    def test_dismissal_is_persisted_and_restore_rechecks(self):
        (self.project / ".scopefoundry").mkdir(parents=True)
        (self.project / ".scopefoundry" / "tools.ini").write_text(
            "[tools]\n",
            encoding="utf-8",
        )
        self.app_config.write_text("{}", encoding="utf-8")
        engine = self.engine()
        record = next(
            item for item in engine.refresh()
            if item.id == "project-association"
        )

        result = engine.resolve(
            record.id,
            "dismiss",
            {"recommendation_id": record.id},
        )
        self.assertTrue(result.changed)
        dismissed = next(
            item for item in engine.refresh()
            if item.id == "project-association"
        )
        self.assertEqual(dismissed.state, "dismissed")
        self.assertTrue(
            (self.app_config.is_file())
        )

        restored = engine.resolve(
            record.id,
            "restore-dismissed",
            {"recommendation_id": record.id},
        )
        self.assertTrue(restored.changed)
        self.assertEqual(
            next(
                item.state for item in engine.refresh()
                if item.id == "project-association"
            ),
            "active",
        )

    def test_application_adapter_delegates_refresh_and_rebuild(self):
        engine = self.engine()

        class ConfigurationHandler:
            def get_project_folder(self):
                return None

        class Application:
            configuration_handler = ConfigurationHandler()
            implementation_path = self.implementation
            microscope_config_path = self.app_config
            implementation_file = self.implementation / "demo_app.py"
            recommendation_engine = engine

        app = Application()
        adapter = RecommendationApplicationAdapter(app, engine)

        self.assertEqual(adapter.refresh(), engine.refresh())
        rebuilt = adapter.rebuild_engine(self.project)
        self.assertIs(app.recommendation_engine, rebuilt)
        self.assertIsNone(adapter.get_project_folder())

    def test_preferences_ui_renders_active_recommendation_card(self):
        engine = self.engine()
        app_qt = QtWidgets.QApplication.instance()
        if app_qt is None:
            app_qt = QtWidgets.QApplication([])

        class ConfigurationHandler:
            def get_project_folder(self):
                return None

        class Application:
            ui = QtWidgets.QWidget()
            configuration_handler = ConfigurationHandler()
            implementation_path = self.implementation
            microscope_config_path = self.app_config
            implementation_file = self.implementation / "demo_app.py"
            recommendation_engine = engine

        app = Application()
        recommendations_ui = RecommendationsUI(app)
        widget = recommendations_ui.new_recommendations_preferences_widget()

        layout = widget.layout()
        group_boxes = [
            layout.itemAt(index).widget()
            for index in range(layout.count())
            if isinstance(layout.itemAt(index).widget(), QtWidgets.QGroupBox)
        ]
        self.assertEqual(
            [box.title() for box in group_boxes],
            ["Project Folder association unresolved"],
        )
        button = QtWidgets.QPushButton()
        recommendations_ui.set_recommendation_button(button)
        self.assertFalse(button.isHidden())
        self.assertIn(
            "background-color",
            button.styleSheet(),
        )

    def test_custom_check_and_action_are_supported(self):
        engine = self.engine()
        engine.register_check(
            "custom-feature",
            lambda context: Recommendation(
                id="custom-feature",
                title="Custom feature unavailable",
                message="Resolve the custom prerequisite.",
                severity="orange",
                scope="application",
                blocked_features=("custom-feature",),
                actions=(RecommendationAction("custom-action", "Resolve"),),
            ),
        )
        engine.register_action(
            "custom-action",
            lambda context, parameters: True,
        )
        result = engine.query_feature("custom-feature")
        self.assertFalse(result.available)
        self.assertIn("custom-feature", result.reasons)
        resolution = engine.resolve(
            "custom-feature",
            "custom-action",
            {},
        )
        self.assertTrue(resolution.changed)


if __name__ == "__main__":
    unittest.main()
