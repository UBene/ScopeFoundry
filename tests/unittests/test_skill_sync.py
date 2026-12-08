import json
import importlib.util
import tempfile
import unittest
from pathlib import Path

module_path = Path(__file__).resolve().parents[2] / "base_app" / "skill_sync.py"
spec = importlib.util.spec_from_file_location("skill_sync", module_path)
skill_sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skill_sync)
MANIFEST_NAME = skill_sync.MANIFEST_NAME
compare_semver = skill_sync.compare_semver
sync_shipped_skills = skill_sync.sync_shipped_skills


class SkillSyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.implementation = self.root / "app"
        self.source = self.root / "resources"
        self.implementation.mkdir()
        self.source.mkdir()

    def add_source(self, name, version, content=None):
        skill_directory = self.source / f"{name}-v{version}"
        skill_directory.mkdir(parents=True)
        (skill_directory / "SKILL.md").write_text(
            content or f"# {name} {version}\n",
            encoding="utf-8",
        )
        return skill_directory

    def destination(self, name):
        return self.implementation / ".agents" / "skills" / name

    def manifest(self):
        path = self.destination("unused").parent / MANIFEST_NAME
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def test_installs_skill_under_unversioned_destination(self):
        self.add_source("scopefoundry-components", "2.4.1")

        result = sync_shipped_skills(self.implementation, self.source)

        self.assertEqual(result.installed, ("scopefoundry-components",))
        self.assertTrue(
            (self.destination("scopefoundry-components") / "SKILL.md").is_file()
        )
        self.assertEqual(
            self.manifest(),
            {"scopefoundry-components": "2.4.1"},
        )

    def test_updates_only_for_higher_semver(self):
        self.add_source("scopefoundry-components", "2.4.1", "old")
        sync_shipped_skills(self.implementation, self.source)
        self.add_source("scopefoundry-components", "2.4.2", "new")

        result = sync_shipped_skills(self.implementation, self.source)

        skill_file = self.destination("scopefoundry-components") / "SKILL.md"
        self.assertEqual(result.updated, ("scopefoundry-components",))
        self.assertEqual(skill_file.read_text(encoding="utf-8"), "new")

        other_source = self.root / "lower"
        other_source.mkdir()
        (other_source / "scopefoundry-components-v2.3.0").mkdir()
        (other_source / "scopefoundry-components-v2.3.0" / "SKILL.md").write_text(
            "lower",
            encoding="utf-8",
        )
        result = sync_shipped_skills(self.implementation, other_source)
        self.assertEqual(result.updated, ())
        self.assertEqual(skill_file.read_text(encoding="utf-8"), "new")

    def test_removes_obsolete_managed_skill(self):
        self.add_source("scopefoundry-components", "2.4.1")
        sync_shipped_skills(self.implementation, self.source)
        empty_source = self.root / "empty"
        empty_source.mkdir()

        result = sync_shipped_skills(self.implementation, empty_source)

        self.assertEqual(result.removed, ("scopefoundry-components",))
        self.assertFalse(self.destination("scopefoundry-components").exists())
        self.assertEqual(self.manifest(), {})

    def test_preserves_application_owned_skill_directory(self):
        destination = self.destination("scopefoundry-components")
        destination.mkdir(parents=True)
        (destination / "SKILL.md").write_text("application-owned", encoding="utf-8")
        empty_source = self.root / "empty"
        empty_source.mkdir()

        sync_shipped_skills(self.implementation, empty_source)

        self.assertEqual(
            (destination / "SKILL.md").read_text(encoding="utf-8"),
            "application-owned",
        )

    def test_malformed_manifest_does_not_modify_skills(self):
        skills_directory = self.destination("unused").parent
        skills_directory.mkdir(parents=True)
        (skills_directory / MANIFEST_NAME).write_text("{broken", encoding="utf-8")
        destination = self.destination("scopefoundry-components")
        destination.mkdir(parents=True)
        (destination / "SKILL.md").write_text("application-owned", encoding="utf-8")
        self.add_source("scopefoundry-components", "2.4.1", "packaged")

        result = sync_shipped_skills(self.implementation, self.source)

        self.assertTrue(result.errors)
        self.assertEqual(
            (destination / "SKILL.md").read_text(encoding="utf-8"),
            "application-owned",
        )

    def test_semver_comparison(self):
        self.assertGreater(compare_semver("2.4.1", "2.4.0"), 0)
        self.assertGreater(compare_semver("2.4.0", "2.4.0-rc.1"), 0)
        self.assertGreater(compare_semver("2.4.0-beta.2", "2.4.0-beta.1"), 0)


if __name__ == "__main__":
    unittest.main()
