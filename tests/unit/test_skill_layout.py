"""Repository-level checks for the seven Codex project skills.

Run from the repository root:
    python -m unittest discover -s tests/unit -v

These tests do not prove runtime skill discovery or invocation by Codex.
"""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
SKILLS = (
    "story",
    "character",
    "cinematography",
    "video-prompt",
    "audio-engineering",
    "editing",
    "validation",
)


def read_skill(path: Path) -> str:
    if not path.is_file():
        raise AssertionError(f"Missing skill file: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise AssertionError("SKILL.md must begin with YAML frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise AssertionError("YAML frontmatter closing delimiter is missing") from exc

    fields: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip('"').strip("'")
    return fields


class SkillLayoutTests(unittest.TestCase):
    def test_all_seven_source_and_project_copies_exist(self) -> None:
        for name in SKILLS:
            with self.subTest(skill=name):
                source = ROOT / "skills" / name / "SKILL.md"
                project_copy = ROOT / ".agents" / "skills" / name / "SKILL.md"
                self.assertTrue(source.is_file(), f"Missing source: {source}")
                self.assertTrue(project_copy.is_file(), f"Missing project copy: {project_copy}")

    def test_all_skill_frontmatter_has_name_and_description(self) -> None:
        for name in SKILLS:
            with self.subTest(skill=name):
                for path in (
                    ROOT / "skills" / name / "SKILL.md",
                    ROOT / ".agents" / "skills" / name / "SKILL.md",
                ):
                    metadata = parse_frontmatter(read_skill(path))
                    self.assertEqual(metadata.get("name"), name)
                    self.assertTrue(metadata.get("description"), "description must not be empty")

    def test_source_and_project_copies_are_identical(self) -> None:
        for name in SKILLS:
            with self.subTest(skill=name):
                source = read_skill(ROOT / "skills" / name / "SKILL.md")
                project_copy = read_skill(ROOT / ".agents" / "skills" / name / "SKILL.md")
                self.assertEqual(source, project_copy)

    def test_module_map_documents_all_seven_source_and_discovery_paths(self) -> None:
        module_map = (ROOT / "docs" / "module-map.md").read_text(encoding="utf-8")
        for name in SKILLS:
            with self.subTest(skill=name):
                self.assertIn(f"`skills/{name}/SKILL.md`", module_map)
                self.assertIn(f"`.agents/skills/{name}/SKILL.md`", module_map)

    def test_kling_adapter_and_regression_pack_are_discoverable_and_scoped(self) -> None:
        adapter = (ROOT / "docs" / "kling-model-adapter.md").read_text(encoding="utf-8")
        regression = (ROOT / "docs" / "kling-prompt-regression-tests.md").read_text(encoding="utf-8")
        source = read_skill(ROOT / "skills" / "video-prompt" / "SKILL.md")
        project_copy = read_skill(ROOT / ".agents" / "skills" / "video-prompt" / "SKILL.md")
        self.assertEqual(source, project_copy)
        self.assertIn("Kling Video Model Adapter", source)
        self.assertIn("Kling Prompt Regression Pack", source)
        for required in ("Omni Reference", "Keyframes", "Kling 4.0 Flash", "Coming soon", "NOT RUN"):
            self.assertIn(required, adapter)
        for case in (
            "K01", "K02", "K03", "K04", "K05",
            "K06", "K07", "K08", "K09", "K10",
        ):
            self.assertIn(f"## {case}", regression)
        self.assertIn("All generation cases are **NOT RUN**", regression)

    def test_validation_skill_release_gate_requires_original_review_input(self) -> None:
        source = read_skill(ROOT / "skills" / "validation" / "SKILL.md")
        project_copy = read_skill(ROOT / ".agents" / "skills" / "validation" / "SKILL.md")
        self.assertEqual(source, project_copy)
        self.assertIn("--visual-review-input path/to/visual-review-input.json", source)
        self.assertIn("original reviewer-authored input", source)
        self.assertIn("SHA-256 hashes for every evidence input", source)

    def test_skill_readiness_producers_match_module_dependencies(self) -> None:
        import json
        import re

        catalog = json.loads(
            (ROOT / "contracts" / "module-catalog.json").read_text(encoding="utf-8")
        )
        consumers = {
            "character": "M02",
            "cinematography": "M03",
            "video-prompt": "M04",
            "audio-engineering": "M05",
            "editing": "M06",
            "validation": "M07",
        }
        for name, consumer in consumers.items():
            with self.subTest(skill=name):
                source = read_skill(ROOT / "skills" / name / "SKILL.md")
                copy = read_skill(ROOT / ".agents" / "skills" / name / "SKILL.md")
                self.assertEqual(source, copy)
                # Feedback edges from later modules are iterative outputs,
                # not prerequisites for the earlier consumer's first pass.
                expected = sorted(
                    {
                        edge["from"] for edge in catalog["handoffs"]
                        if edge["to"] == consumer
                        and int(edge["from"][1:]) < int(consumer[1:])
                    },
                    key=lambda module: int(module[1:]),
                )
                actual = re.findall(
                    r"--producer-envelope\s+path/to/(M\d+)-envelope\.json",
                    source,
                )
                self.assertEqual(actual, expected)
                self.assertIn(f"--consumer {consumer}", source)

        story = read_skill(ROOT / "skills" / "story" / "SKILL.md")
        self.assertNotIn("check-readiness", story)

    def test_module_map_has_no_obsolete_audio_directory(self) -> None:
        module_map = (ROOT / "docs" / "module-map.md").read_text(encoding="utf-8")
        self.assertNotIn("skills/audio/", module_map)


if __name__ == "__main__":
    unittest.main()
