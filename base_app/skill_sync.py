import json
import logging
import os
import re
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Dict, Iterable, Optional


MANIFEST_NAME = ".scopefoundry-skills.json"
SOURCE_ROOT_PACKAGE = "ScopeFoundry._resources.skills"
SOURCE_NAME_PATTERN = re.compile(
    r"^(scopefoundry-.+)-v(\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)$"
)


@dataclass
class SkillSyncResult:
    installed: tuple
    updated: tuple
    removed: tuple
    errors: tuple


def parse_semver(version: str) -> Optional[tuple]:
    match = re.fullmatch(
        r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?",
        version,
    )
    if not match:
        return None
    prerelease = tuple(match.group(4).split(".")) if match.group(4) else None
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease


def compare_semver(left: str, right: str) -> int:
    left_version = parse_semver(left)
    right_version = parse_semver(right)
    if left_version is None or right_version is None:
        raise ValueError("Skill versions must use semantic versioning")

    left_core = left_version[:3]
    right_core = right_version[:3]
    if left_core != right_core:
        return (left_core > right_core) - (left_core < right_core)

    left_pre = left_version[3]
    right_pre = right_version[3]
    if left_pre is None and right_pre is None:
        return 0
    if left_pre is None:
        return 1
    if right_pre is None:
        return -1

    for left_part, right_part in zip(left_pre, right_pre):
        if left_part == right_part:
            continue
        left_numeric = left_part.isdigit()
        right_numeric = right_part.isdigit()
        if left_numeric and right_numeric:
            return (int(left_part) > int(right_part)) - (
                int(left_part) < int(right_part)
            )
        if left_numeric != right_numeric:
            return -1 if left_numeric else 1
        return (left_part > right_part) - (left_part < right_part)
    return (len(left_pre) > len(right_pre)) - (len(left_pre) < len(right_pre))


def _copy_traversable(source, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        child_destination = destination / child.name
        if child.is_dir():
            _copy_traversable(child, child_destination)
        else:
            child_destination.write_bytes(child.read_bytes())


def _replace_directory(source, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging_directory = Path(
        tempfile.mkdtemp(prefix=".scopefoundry-skill-", dir=str(destination.parent))
    )
    staged_skill = staging_directory / destination.name

    try:
        if isinstance(source, Path):
            shutil.copytree(source, staged_skill)
        else:
            _copy_traversable(source, staged_skill)

        backup = None
        if destination.exists():
            backup = destination.parent / (
                "." + destination.name + ".scopefoundry-backup-" + uuid.uuid4().hex
            )
            os.replace(destination, backup)

        try:
            os.replace(staged_skill, destination)
        except Exception:
            if backup is not None and backup.exists():
                os.replace(backup, destination)
            raise

        if backup is not None:
            shutil.rmtree(backup)
    finally:
        shutil.rmtree(staging_directory, ignore_errors=True)


def _read_manifest(skills_directory: Path) -> tuple:
    manifest_path = skills_directory / MANIFEST_NAME
    if not manifest_path.is_file():
        return {}, None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as err:
        return {}, err
    if not isinstance(manifest, dict):
        return {}, ValueError("Skill manifest must contain a JSON object")
    return {str(name): str(version) for name, version in manifest.items()}, None


def _write_manifest(skills_directory: Path, manifest: Dict[str, str]) -> None:
    skills_directory.mkdir(parents=True, exist_ok=True)
    manifest_path = skills_directory / MANIFEST_NAME
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(skills_directory),
        prefix=".scopefoundry-skills-",
        delete=False,
    ) as temporary:
        json.dump(manifest, temporary, indent=2, sort_keys=True)
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    os.replace(temporary_path, manifest_path)


def _discover_sources(source_root) -> Dict[str, tuple]:
    discovered = {}
    for source in source_root.iterdir():
        if not source.is_dir():
            continue
        match = SOURCE_NAME_PATTERN.fullmatch(source.name)
        if not match:
            continue
        skill_name, version = match.groups()
        if parse_semver(version) is None:
            continue
        skill_file = source.joinpath("SKILL.md")
        if not skill_file.is_file():
            continue
        previous = discovered.get(skill_name)
        if previous is None or compare_semver(version, previous[0]) > 0:
            discovered[skill_name] = (version, source)
    return discovered


def sync_shipped_skills(
    implementation_path: Path,
    source_root=None,
    logger=None,
) -> SkillSyncResult:
    log = logger or logging.getLogger(__name__)
    skills_directory = implementation_path / ".agents" / "skills"
    manifest, manifest_error = _read_manifest(skills_directory)
    errors = []
    if manifest_error is not None:
        errors.append(f"Could not read {skills_directory / MANIFEST_NAME}: {manifest_error}")
        for error in errors:
            log.warning("ScopeFoundry Skill synchronization: %s", error)
        return SkillSyncResult((), (), (), tuple(errors))

    if source_root is None:
        source_root = resources.files(SOURCE_ROOT_PACKAGE)
    try:
        sources = _discover_sources(source_root)
    except Exception as err:
        return SkillSyncResult((), (), (), (f"Could not discover shipped Skills: {err}",))

    installed = []
    updated = []
    removed = []

    for skill_name, (source_version, source) in sorted(sources.items()):
        destination = skills_directory / skill_name
        previous_version = manifest.get(skill_name)
        try:
            if previous_version is None:
                _replace_directory(source, destination)
                manifest[skill_name] = source_version
                installed.append(skill_name)
            elif parse_semver(previous_version) is None:
                errors.append(
                    f"{skill_name}: invalid installed Skill version {previous_version}"
                )
            elif compare_semver(source_version, previous_version) > 0:
                _replace_directory(source, destination)
                manifest[skill_name] = source_version
                updated.append(skill_name)
        except Exception as err:
            errors.append(f"{skill_name}: {err}")

    for skill_name in sorted(set(manifest) - set(sources)):
        destination = skills_directory / skill_name
        try:
            if destination.exists():
                shutil.rmtree(destination)
            removed.append(skill_name)
            del manifest[skill_name]
        except Exception as err:
            errors.append(f"{skill_name}: could not remove obsolete Skill: {err}")

    try:
        if manifest:
            _write_manifest(skills_directory, manifest)
        elif (skills_directory / MANIFEST_NAME).is_file():
            (skills_directory / MANIFEST_NAME).unlink()
    except Exception as err:
        errors.append(
            f"Could not write {skills_directory / MANIFEST_NAME}: {err}"
        )

    for error in errors:
        log.warning("ScopeFoundry Skill synchronization: %s", error)

    return SkillSyncResult(
        tuple(installed),
        tuple(updated),
        tuple(removed),
        tuple(errors),
    )
