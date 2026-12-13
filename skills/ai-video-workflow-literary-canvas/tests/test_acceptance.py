import importlib.util
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TEST_FILE = Path(__file__).resolve()
SKILL_DIR = TEST_FILE.parents[1]
REPO_ROOT = SKILL_DIR.parents[1]


def load_from_path(module_name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {module_name} from {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = load_from_path("literary_canvas_acceptance_engine", SKILL_DIR / "tools" / "engine.py")
FREEZE = load_from_path("literary_canvas_acceptance_freeze", SKILL_DIR / "tools" / "freeze.py")
CLI = load_from_path("literary_canvas_acceptance_cli", SKILL_DIR / "tools" / "cli.py")
audit = ENGINE.audit


class Acceptance(unittest.TestCase):

    def test_cli_secure_writer_creates_nested_outputs_and_replaces_final_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "outside.txt"
            target.write_text("untouched", encoding="utf-8")
            output = root / "new" / "nested" / "audit.json"
            CLI.write_text_secure(output, '{"ok": true}')
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), {"ok": True})

            link = root / "new" / "nested" / "queue.json"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable")
            CLI.write_text_secure(link, '{"queued": true}')
            self.assertFalse(link.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"), "untouched")
            self.assertEqual(json.loads(link.read_text(encoding="utf-8")), {"queued": True})

    def test_cli_secure_writer_rejects_symlinked_parent_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "outside"
            outside.mkdir()
            (outside / "keep.txt").write_text("untouched", encoding="utf-8")
            link = root / "linked-parent"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable")
            with self.assertRaises(OSError):
                CLI.write_text_secure(link / "queue.json", '{"queued": true}')
            self.assertFalse((outside / "queue.json").exists())
            self.assertEqual((outside / "keep.txt").read_text(encoding="utf-8"), "untouched")

    def test_cli_secure_reader_rejects_final_and_parent_symlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "outside.json"
            outside.write_text('{"safe": true}', encoding="utf-8")
            final_link = root / "final-link.json"
            parent = root / "linked-parent"
            try:
                final_link.symlink_to(outside)
                parent.symlink_to(root, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable")
            with self.assertRaises(OSError):
                CLI.read(final_link)
            with self.assertRaises(OSError):
                CLI.read(parent / "outside.json")
            self.assertEqual(json.loads(outside.read_text(encoding="utf-8")), {"safe": True})

    def test_cli_and_freeze_readers_reject_fifo_without_blocking(self):
        if not hasattr(os, "mkfifo") or not hasattr(os, "O_NONBLOCK"):
            self.skipTest("POSIX FIFO support is unavailable")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fifo = root / "input.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                CLI.read(fifo)
            with self.assertRaises(ValueError):
                FREEZE.secure_read_bytes(root, "input.fifo")

    def test_cli_secure_reader_accepts_regular_external_input(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            path.write_text('{"safe": true}', encoding="utf-8")
            self.assertEqual(CLI.read(path), {"safe": True})

    def test_cli_rejects_nonstandard_json_numbers_and_duplicate_object_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            for payload in ('{"value": NaN}', '{"value": Infinity}', '{"value": 1, "value": 2}'):
                with self.subTest(payload=payload):
                    path.write_text(payload, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        CLI.read(path)
        with self.assertRaises(ValueError):
            ENGINE.digest({"value": float("nan")})

    def test_cli_relative_paths_are_repository_root_anchored(self):
        with tempfile.TemporaryDirectory() as outside_cwd:
            output_dir = Path(outside_cwd) / "audit-output"
            result = subprocess.run(
                [
                    sys.executable,
                    str(SKILL_DIR / "tools" / "cli.py"),
                    "audit",
                    "--input",
                    "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                    "--output-dir",
                    str(output_dir),
                ],
                cwd=outside_cwd,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["dispatch"])
            self.assertTrue((output_dir / "audit.json").is_file())
            self.assertTrue((output_dir / "audit.md").is_file())


    def test_cli_phase_b_preserves_existing_symlink_queue_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output_dir = root / "audit"
            target = root / "protected.json"
            queue_path = root / "queue.json"
            base = [sys.executable, str(SKILL_DIR / "tools" / "cli.py")]
            audit_result = subprocess.run(
                base + [
                    "audit", "--input",
                    "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                    "--output-dir", str(output_dir),
                ],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(audit_result.returncode, 0, msg=audit_result.stderr)
            report = json.loads((output_dir / "audit.json").read_text(encoding="utf-8"))
            target.write_text('{"preserve": true}', encoding="utf-8")
            try:
                queue_path.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable")
            result = subprocess.run(
                base + [
                    "dispatch", "--audit", str(output_dir / "audit.json"),
                    "--confirmation", "确认执行阶段B",
                    "--plan-hash", report["plan_hash"],
                    "--output", str(queue_path),
                ],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(queue_path.is_symlink())
            self.assertEqual(
                target.read_text(encoding="utf-8"),
                '{"preserve": true}',
            )

    def test_cli_phase_b_refuses_to_overwrite_an_existing_queue(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output_dir = root / "audit"
            queue_path = root / "queue.json"
            base = [sys.executable, str(SKILL_DIR / "tools" / "cli.py")]
            audit_result = subprocess.run(
                base + [
                    "audit", "--input",
                    "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                    "--output-dir", str(output_dir),
                ],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(audit_result.returncode, 0, msg=audit_result.stderr)
            report = json.loads((output_dir / "audit.json").read_text(encoding="utf-8"))
            queue_path.write_text('{"preserve": true}', encoding="utf-8")
            result = subprocess.run(
                base + [
                    "dispatch", "--audit", str(output_dir / "audit.json"),
                    "--confirmation", "确认执行阶段B",
                    "--plan-hash", report["plan_hash"],
                    "--output", str(queue_path),
                ],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                queue_path.read_text(encoding="utf-8"),
                '{"preserve": true}',
            )

    def test_ci_never_dispatches_phase_b_or_uploads_local_queue(self):
        workflow_path = REPO_ROOT / ".github" / "workflows" / "literary-canvas-ci.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertNotIn("cli.py dispatch", workflow)
        self.assertNotIn("--confirmation", workflow)
        self.assertNotIn("local-queue.json", workflow)
        self.assertIn("      - main", workflow)
        self.assertIn("      - feature/literary-canvas-chatgpt", workflow)

    def test_cli_phase_b_is_exact_confirmation_and_local_queue_only(self):
        with tempfile.TemporaryDirectory() as temp:
            output_dir = Path(temp) / "audit"
            queue_path = Path(temp) / "queue.json"
            base = [
                sys.executable,
                str(SKILL_DIR / "tools" / "cli.py"),
            ]
            audit_result = subprocess.run(
                base + [
                    "audit",
                    "--input",
                    "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                    "--output-dir",
                    str(output_dir),
                ],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(audit_result.returncode, 0, msg=audit_result.stderr)
            report = json.loads((output_dir / "audit.json").read_text(encoding="utf-8"))
            ambiguous = subprocess.run(
                base + [
                    "dispatch", "--audit", str(output_dir / "audit.json"),
                    "--confirmation", "继续", "--plan-hash", report["plan_hash"],
                    "--output", str(queue_path),
                ],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(ambiguous.returncode, 0)
            self.assertFalse(queue_path.exists())
            approved = subprocess.run(
                base + [
                    "dispatch", "--audit", str(output_dir / "audit.json"),
                    "--confirmation", "确认执行阶段B", "--plan-hash", report["plan_hash"],
                    "--output", str(queue_path),
                ],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(approved.returncode, 0, msg=approved.stderr)
            queue = json.loads(queue_path.read_text(encoding="utf-8"))
            self.assertFalse(queue["provider_submission_enabled"])
            self.assertEqual(queue["audit_report_hash"], ENGINE.digest(report))
            self.assertEqual(queue["model_routing_hash"], report["model_routing_hash"])
            self.assertTrue(all(job["execution"] == "LOCAL_QUEUE_ONLY" for job in queue["jobs"]))

    def test_freeze_manifest_rejects_path_traversal_and_symlink_targets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root.parent / (root.name + "-outside.txt")
            outside.write_text("outside", encoding="utf-8")
            try:
                with self.assertRaises(ValueError):
                    FREEZE.secure_read_bytes(root, "../" + outside.name)
                link = root / "linked.txt"
                try:
                    link.symlink_to(outside)
                except (OSError, NotImplementedError):
                    self.skipTest("symlink creation is unavailable")
                with self.assertRaises(OSError):
                    FREEZE.secure_read_bytes(root, "linked.txt")
            finally:
                outside.unlink(missing_ok=True)

    def test_freeze_output_replaces_symlink_without_touching_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "outside.txt"
            target.write_text("untouched", encoding="utf-8")
            link = root / "manifest.json"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlink creation is unavailable")
            FREEZE.write_text_secure(link, '{"files": {}}')
            self.assertFalse(link.is_symlink())
            self.assertEqual(target.read_text(encoding="utf-8"), "untouched")

    def test_iso_01_frozen_commit(self):
        self.assertEqual(FREEZE.ORIGINAL_COMMIT, "21953b70a26c57596e32c225f4042f9758269b19")

    def test_iso_02_skill_copies(self):
        a = SKILL_DIR / "SKILL.md"
        b = REPO_ROOT / ".agents/skills/ai-video-workflow-literary-canvas/SKILL.md"
        self.assertTrue(a.is_file() and b.is_file())
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_iso_03_namespace(self):
        self.assertTrue((SKILL_DIR / "config/model-routing.json").is_file())

    def test_iso_04_read_only_boundary(self):
        source = (SKILL_DIR / "tools/engine.py").read_text(encoding="utf-8")
        self.assertNotIn("tools.continuity_engine", source)

    def test_freeze_manifest_cannot_shrink_or_rewrite_the_frozen_inventory(self):
        files = FREEZE.inventory(REPO_ROOT)
        first_path = next(iter(files))
        for tampered in (
            {},
            {first_path: files[first_path]},
            {
                **files,
                first_path: {
                    **files[first_path],
                    "sha256": "0" * 64,
                },
            },
        ):
            with self.subTest(entry_count=len(tampered)):
                with self.assertRaisesRegex(ValueError, "does not match the frozen original commit"):
                    FREEZE.verify(REPO_ROOT, {"files": tampered})

    def test_iso_05_freeze(self):
        files = FREEZE.inventory(REPO_ROOT)
        self.assertGreater(len(files), 100)
        result = FREEZE.verify(REPO_ROOT, {"files": files})
        self.assertEqual(result["checked"], len(files))
        self.assertEqual(
            (result["modified"], result["deleted"], result["unexpected_added"]),
            (0, 0, 0),
        )
        self.assertTrue(result["original_paths_git_clean"])

    def test_iso_06_phase_a_only(self):
        result = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1}]},
            {"project_id": "p"},
        )
        self.assertFalse(result["dispatch_performed"])

    def test_iso_07_hash(self):
        result = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1}]},
            {"project_id": "p"},
        )
        self.assertEqual(len(result["plan_hash"]), 64)

    def test_iso_08_no_live_provider(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        self.assertFalse(config["provider_verification"]["live_connection"])
        self.assertTrue(all(x["verification"] == "UNVERIFIED" for x in config["routes"]))


    def test_model_routing_contract_is_complete_and_non_executable(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        self.assertTrue(ENGINE.validate_model_routing(config))

    def test_model_routing_rejects_missing_and_duplicate_capabilities(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        missing = json.loads(json.dumps(config))
        missing["routes"].pop()
        with self.assertRaises(ValueError):
            ENGINE.validate_model_routing(missing)
        duplicate = json.loads(json.dumps(config))
        duplicate["routes"][-1]["capability"] = duplicate["routes"][0]["capability"]
        with self.assertRaises(ValueError):
            ENGINE.validate_model_routing(duplicate)

    def test_model_routing_rejects_duplicate_variants_and_contract_fields(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        for field in ("variants", "input", "output"):
            with self.subTest(field=field):
                changed = json.loads(json.dumps(config))
                route = changed["routes"][0]
                route[field].append(route[field][0])
                with self.assertRaisesRegex(ValueError, f"{field} must not contain duplicate"):
                    ENGINE.validate_model_routing(changed)

    def test_model_routing_limits_fallback_and_optional_upgrade_scope(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        non_video = json.loads(json.dumps(config))
        route = next(item for item in non_video["routes"] if item["capability"] == "scene_mood")
        route["fallback"] = {"model": "Unapproved fallback", "mode": "degrade"}
        with self.assertRaisesRegex(ValueError, "fallback is only supported for video"):
            ENGINE.validate_model_routing(non_video)
        non_keyframe = json.loads(json.dumps(config))
        route = next(item for item in non_keyframe["routes"] if item["capability"] == "video")
        route["optional_upgrade"] = "Unapproved upgrade"
        with self.assertRaisesRegex(ValueError, "optional_upgrade is only supported for keyframes"):
            ENGINE.validate_model_routing(non_keyframe)

    def test_model_routing_enforces_planning_and_disabled_capability_modes(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        for capability, invalid_mode in (
            ("character_anchors", "disabled"),
            ("scene_mood", "disabled"),
            ("shot_breakdown", "disabled"),
            ("prompt_style", "disabled"),
            ("keyframes", "planning_only"),
            ("video", "planning_only"),
        ):
            with self.subTest(capability=capability):
                changed = json.loads(json.dumps(config))
                route = next(item for item in changed["routes"] if item["capability"] == capability)
                route["defaults"]["mode"] = invalid_mode
                with self.assertRaisesRegex(ValueError, "defaults.mode for"):
                    ENGINE.validate_model_routing(changed)

    def test_model_routing_rejects_provider_activation_or_unverified_claims(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        for mutate in (
            lambda value: value["provider_verification"].update(live_connection=True),
            lambda value: value["evolution"]["adapter"].update(submit_enabled=True),
            lambda value: value["routes"][0].update(verification="VERIFIED"),
            lambda value: value["routes"][0].update(provider_model_id="invented-id"),
            lambda value: value["routes"][0].update(primary_model=" "),
        ):
            changed = json.loads(json.dumps(config))
            mutate(changed)
            with self.assertRaises(ValueError):
                ENGINE.validate_model_routing(changed)


    def test_canvas_version_lineage_rejects_duplicates_and_invalid_parents(self):
        source = {"shots": [{
            "shot_id": "s", "storyboard_order": 1,
            "candidate": {"version_id": "v3"},
            "history_versions": [
                {"version_id": "v1"},
                {"version_id": "v2", "parent_version_id": "v1"},
            ],
        }]}
        self.assertEqual(
            audit(source, {})["plan"]["nodes"][0]["history_versions"][1]["version_id"],
            "v2",
        )
        duplicate = json.loads(json.dumps(source))
        duplicate["shots"][0]["history_versions"].append({"version_id": "v3"})
        with self.assertRaises(ValueError):
            audit(duplicate, {})
        broken_parent = json.loads(json.dumps(source))
        broken_parent["shots"][0]["history_versions"][1]["parent_version_id"] = "missing"
        with self.assertRaises(ValueError):
            audit(broken_parent, {})
        malformed = json.loads(json.dumps(source))
        malformed["shots"][0]["history_versions"][0] = "not-an-object"
        with self.assertRaises(ValueError):
            audit(malformed, {})

    def test_canvas_active_candidate_parent_must_reference_history(self):
        source = {"shots": [{
            "shot_id": "s", "storyboard_order": 1,
            "candidate": {"version_id": "v2", "parent_version_id": "v1"},
            "history_versions": [{"version_id": "v1"}],
        }]}
        audit(source, {})
        broken = json.loads(json.dumps(source))
        broken["shots"][0]["candidate"]["parent_version_id"] = "missing"
        with self.assertRaisesRegex(ValueError, "candidate.parent_version_id must reference"):
            audit(broken, {})
        no_version = json.loads(json.dumps(source))
        no_version["shots"][0]["candidate"].pop("version_id")
        with self.assertRaisesRegex(ValueError, "requires a non-empty candidate version_id"):
            audit(no_version, {})

    def test_canvas_candidates_and_history_are_copied_into_the_audit(self):
        source = {"shots": [{
            "shot_id": "s", "storyboard_order": 1,
            "candidate": {"prompt": "original"},
            "history_versions": [{"version_id": "v1", "prompt": "old"}],
        }]}
        report = audit(source, {})
        report["plan"]["nodes"][0]["active_candidate"]["prompt"] = "changed"
        report["plan"]["nodes"][0]["history_versions"][0]["prompt"] = "changed"
        self.assertEqual(source["shots"][0]["candidate"]["prompt"], "original")
        self.assertEqual(source["shots"][0]["history_versions"][0]["prompt"], "old")

    def test_r_01_original_hard_rules(self):
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("read-only", skill)
        self.assertIn("axis", skill)

    def test_style_guard_normalizes_punctuation_unicode_and_invisible_controls(self):
        protected_aliases = (
            "camera.position",
            "camera/position",
            "camera:position",
            "camera position",
            "cameraPosition",
            "camera\u200bposition",
            "ｃａｍｅｒａ＿ｐｏｓｉｔｉｏｎ",
            "ＰＲＯＰ－ＳＴＡＴＥ",
            "axis\u200bline",
        )
        for key in protected_aliases:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    ENGINE.merge_style({}, {key: "override"})

    def test_style_guard_does_not_match_longer_unrelated_identifiers(self):
        for key in ("camera_positioning", "prop_stateful", "axis_lineage"):
            with self.subTest(key=key):
                self.assertEqual(ENGINE.merge_style({}, {key: "allowed"}), {key: "allowed"})

    def test_r_02_style_guard(self):
        with self.assertRaises(ValueError):
            ENGINE.merge_style({}, {"camera": "override"})

    def test_r_03_dialogue_contract(self):
        timing = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "停一下。"}]},
            {"project_id": "p"},
        )["plan"]["nodes"][0]["dialogue_timing"]
        for key in (
            "estimated_character_count",
            "pause_points",
            "recommended_read_seconds",
            "total_shot_seconds",
        ):
            self.assertIn(key, timing)

    def test_r_04_canvas_states(self):
        plan = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1}]},
            {"project_id": "p"},
        )["plan"]
        self.assertEqual(
            set(plan["canvas"]["allowed_states"]),
            {"pending_confirm", "flagged_hold", "approved", "retry_needed"},
        )

    def test_r_05_risk_draft_first(self):
        cfg = {"project_id": "p", "risk_terms": {"sensitive": ["X"]}}
        result = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "X"}]},
            cfg,
        )
        self.assertTrue(result["plan"]["risk_review"]["draft_created_before_notice"])
        self.assertEqual(result["plan"]["nodes"][0]["status"], "flagged_hold")

    def test_risk_screen_is_configured_literal_matching_not_a_safety_classifier(self):
        source = {"shots": [{
            "shot_id": "s", "storyboard_order": 1,
            "dialogue": "内容没有命中已配置词表",
        }]}
        config = {"risk_terms": {
            "sensitive": [], "prohibited_generation": [], "visual_breakdown": [],
        }}
        report = audit(source, config)
        self.assertEqual(report["risk_notice"], [])
        self.assertEqual(report["plan"]["nodes"][0]["status"], "pending_confirm")
        self.assertEqual(report["audit_inputs"]["config"], config)

        configured = json.loads(json.dumps(config))
        configured["risk_terms"]["sensitive"] = ["命中词"]
        flagged = audit({
            "shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "前缀命中词后缀"}]
        }, configured)
        self.assertEqual(flagged["plan"]["nodes"][0]["status"], "flagged_hold")
        self.assertEqual(flagged["risk_notice"][0]["hits"][0]["term"], "命中词")

    def test_r_06_model_names(self):
        text = (SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8")
        for name in (
            "Nano Banana 3 / gemini-nano-banana-2.1",
            "GPT-6 / GPT-6 Pro / GPT-6 Sol",
            "Gemini 4 Neon / Gemini 4 Carbon",
            "HappyWan / HappyWan Prime",
            "GPT-Image-2.5 Flare 快版",
            "Seedance 2.5",
            "Seedance 2.0",
        ):
            self.assertIn(name, text)


    def test_phase_b_rejects_non_phase_a_and_tampered_dispatch_contracts(self):
        source = {"shots": [{"shot_id": "s", "storyboard_order": 1}]}
        report = audit(source, {})
        invalid_reports = []
        wrong_phase = json.loads(json.dumps(report))
        wrong_phase["phase"] = "B"
        invalid_reports.append(wrong_phase)
        already_dispatched = json.loads(json.dumps(report))
        already_dispatched["dispatch_performed"] = True
        invalid_reports.append(already_dispatched)
        provider_enabled = json.loads(json.dumps(report))
        provider_enabled["plan"]["dispatch"]["provider_submission_enabled"] = True
        provider_enabled["plan_hash"] = ENGINE.digest(provider_enabled["plan"])
        invalid_reports.append(provider_enabled)
        for invalid in invalid_reports:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    ENGINE.dispatch(invalid, "确认执行阶段B", invalid.get("plan_hash"))

    def test_phase_b_rejects_flagged_hold_even_with_valid_hash(self):
        report = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "BLOCK"}]},
            {"risk_terms": {"sensitive": ["BLOCK"]}},
        )
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold")
        with self.assertRaises(PermissionError):
            ENGINE.dispatch(report, "确认执行阶段B", report["plan_hash"])

    def test_phase_b_recomputes_audit_inputs_and_rejects_forged_reports(self):
        source = {"shots": [{"shot_id": "s", "storyboard_order": 1}]}
        report = audit(source, {})
        self.assertEqual(report["audit_inputs"], {"source": source, "config": {}, "routing": None})

        missing_inputs = json.loads(json.dumps(report))
        del missing_inputs["audit_inputs"]
        with self.assertRaises(ValueError):
            ENGINE.dispatch(missing_inputs, "确认执行阶段B", missing_inputs["plan_hash"])

        forged_plan = json.loads(json.dumps(report))
        forged_plan["plan"]["nodes"][0]["active_candidate"] = {"prompt": "forged"}
        forged_plan["plan_hash"] = ENGINE.digest(forged_plan["plan"])
        with self.assertRaisesRegex(ValueError, "recomputed Phase A"):
            ENGINE.dispatch(forged_plan, "确认执行阶段B", forged_plan["plan_hash"])

        forged_risk_notice = json.loads(json.dumps(report))
        forged_risk_notice["risk_notice"] = [{"shot_id": "s", "hits": []}]
        with self.assertRaisesRegex(ValueError, "recomputed Phase A"):
            ENGINE.dispatch(forged_risk_notice, "确认执行阶段B", forged_risk_notice["plan_hash"])

    def test_phase_b_rejects_duplicate_or_invalid_nodes(self):
        report = audit({"shots": [{"shot_id": "s", "storyboard_order": 1}]}, {})
        report["plan"]["nodes"].append(dict(report["plan"]["nodes"][0]))
        report["plan_hash"] = ENGINE.digest(report["plan"])
        with self.assertRaises(ValueError):
            ENGINE.dispatch(report, "确认执行阶段B", report["plan_hash"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
