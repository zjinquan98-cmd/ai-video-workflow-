"""Static consistency checks for the versioned module interface catalog."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "contracts" / "module-envelope.schema.json"
CATALOG_PATH = ROOT / "contracts" / "module-catalog.json"
EXPECTED = {
    "M01": "story",
    "M02": "character",
    "M03": "cinematography",
    "M04": "video-prompt",
    "M05": "audio-engineering",
    "M06": "editing",
    "M07": "validation",
}


class ModuleContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    def test_schema_declares_versioned_closed_envelope(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["properties"]["schema_version"]["const"], "1.0.0")
        self.assertFalse(self.schema["additionalProperties"])
        required = set(self.schema["required"])
        self.assertTrue({
            "project_id", "task_id", "module_id", "status", "contract_version",
            "module_version", "input_artifacts", "artifacts", "decisions",
            "warnings", "errors", "validation_results",
        }.issubset(required))


    def test_schema_module_identifiers_match_catalog(self):
        self.assertNotIn("example.invalid", self.schema["$id"])
        schema_ids = self.schema["properties"]["module_id"]["enum"]
        self.assertEqual(set(schema_ids), set(EXPECTED))

    def test_catalog_contains_exactly_seven_unique_modules(self):
        modules = self.catalog["modules"]
        self.assertEqual(len(modules), 7)
        self.assertEqual({m["module_id"]: m["slug"] for m in modules}, EXPECTED)
        self.assertEqual(len({m["module_id"] for m in modules}), 7)
        for module in modules:
            self.assertTrue(module["produces"])
            self.assertEqual(len(module["produces"]), len(set(module["produces"])))

    def test_handoffs_reference_known_modules_and_declared_outputs(self):
        producers = {m["module_id"]: set(m["produces"]) for m in self.catalog["modules"]}
        seen = set()
        for handoff in self.catalog["handoffs"]:
            pair = (handoff["from"], handoff["to"])
            with self.subTest(handoff=pair):
                self.assertIn(pair[0], producers)
                self.assertIn(pair[1], producers)
                self.assertNotEqual(pair[0], pair[1])
                self.assertNotIn(pair, seen)
                seen.add(pair)
                self.assertTrue(handoff["required_artifact_types"])
                self.assertTrue(set(handoff["required_artifact_types"]).issubset(producers[pair[0]]))

    def test_all_modules_have_a_path_to_validation_or_are_validation(self):
        edges = {}
        for h in self.catalog["handoffs"]:
            edges.setdefault(h["from"], set()).add(h["to"])
        for start in EXPECTED:
            if start == "M07":
                continue
            visited = set()
            pending = [start]
            while pending:
                current = pending.pop()
                if current in visited:
                    continue
                visited.add(current)
                pending.extend(edges.get(current, set()) - visited)
            with self.subTest(module=start):
                self.assertIn("M07", visited)

    def test_catalog_and_documentation_use_same_contract_version(self):
        self.assertEqual(self.catalog["contract_version"], "1.0.0")
        doc = (ROOT / "docs" / "module-interface-contracts.md").read_text(encoding="utf-8")
        self.assertIn("Contract version:** 1.0.0", doc)
        self.assertIn("contracts/module-envelope.schema.json", doc)
        self.assertIn("contracts/module-catalog.json", doc)



    def test_every_production_module_has_a_typed_validation_handoff(self):
        handoffs = {(h["from"], h["to"]): h for h in self.catalog["handoffs"]}
        for module_id in ("M01", "M02", "M03", "M04", "M05", "M06"):
            with self.subTest(module=module_id):
                handoff = handoffs[(module_id, "M07")]
                self.assertTrue(handoff["required_artifact_types"])

    def test_each_skill_declares_its_module_id_and_synced_copy(self):
        for module_id, slug in EXPECTED.items():
            source_path = ROOT / "skills" / slug / "SKILL.md"
            copy_path = ROOT / ".agents" / "skills" / slug / "SKILL.md"
            source = source_path.read_text(encoding="utf-8")
            project_copy = copy_path.read_text(encoding="utf-8")
            with self.subTest(module=module_id):
                self.assertIn(f"This skill uses module ID `{module_id}`", source)
                self.assertEqual(source, project_copy)

    def test_catalog_declares_schema_and_contract_rules(self):
        self.assertEqual(self.catalog["schema_path"], "contracts/module-envelope.schema.json")
        for key in ("source_of_truth", "traceability", "status", "unknown_fields", "timebase", "synchronization"):
            with self.subTest(rule=key):
                self.assertTrue(self.catalog["rules"].get(key))


if __name__ == "__main__":
    unittest.main()
