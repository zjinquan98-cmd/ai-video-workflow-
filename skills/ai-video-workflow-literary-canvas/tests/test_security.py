import importlib.util
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
import sys

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]


def load(name):
    path = SKILL_DIR / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"literary_canvas_security_test_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sys.path.insert(0, str(SKILL_DIR / "tests"))
from fixtures import valid_source  # noqa: E402

SECURITY = load("security")
ROUTING = load("routing")
ENGINE = load("engine")
CLI = load("cli")
FREEZE = load("freeze")
RISK = load("risk")
VALIDATE = load("validate")
CONFIG = json.loads(
    (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
)


class SecurityContractTests(unittest.TestCase):
    def test_main_routing_contract_passes_strict_validation(self):
        self.assertTrue(SECURITY.validate_model_routing(CONFIG, ROUTING.EXPECTED))

    def test_unknown_top_level_route_and_nested_keys_are_rejected(self):
        mutations = []
        top = json.loads(json.dumps(CONFIG))
        top["provider_submission_enabled"] = True
        mutations.append(top)
        route = json.loads(json.dumps(CONFIG))
        route["routes"][0]["provider_submit"] = True
        mutations.append(route)
        defaults = json.loads(json.dumps(CONFIG))
        defaults["routes"][0]["defaults"]["execute"] = True
        mutations.append(defaults)
        adapter = json.loads(json.dumps(CONFIG))
        adapter["evolution"]["adapter"]["endpoint"] = "https://example.invalid"
        mutations.append(adapter)
        for value in mutations:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    SECURITY.validate_model_routing(value, ROUTING.EXPECTED)

    def test_provider_submission_and_verification_cannot_be_enabled(self):
        for mutate in (
            lambda value: value["provider_verification"].__setitem__("live_connection", True),
            lambda value: value["provider_verification"].__setitem__("prices", "VERIFIED"),
            lambda value: value["evolution"]["adapter"].__setitem__("submit_enabled", True),
        ):
            value = json.loads(json.dumps(CONFIG))
            mutate(value)
            with self.assertRaises(ValueError):
                SECURITY.validate_model_routing(value, ROUTING.EXPECTED)

    def test_fallback_cannot_invent_models_or_remove_human_handoff(self):
        invented = json.loads(json.dumps(CONFIG))
        invented["routes"][0]["fallback"][0]["model"] = "unlisted-model"
        with self.assertRaises(ValueError):
            SECURITY.validate_model_routing(invented, ROUTING.EXPECTED)
        no_handoff = json.loads(json.dumps(CONFIG))
        no_handoff["routes"][0]["fallback"].pop()
        with self.assertRaises(ValueError):
            SECURITY.validate_model_routing(no_handoff, ROUTING.EXPECTED)

    def test_execution_defaults_are_locked(self):
        invalid_n = json.loads(json.dumps(CONFIG))
        invalid_n["routes"][4]["defaults"]["n"] = True
        with self.assertRaises(ValueError):
            SECURITY.validate_model_routing(invalid_n, ROUTING.EXPECTED)
        invalid_duration = json.loads(json.dumps(CONFIG))
        invalid_duration["routes"][5]["defaults"]["duration_seconds"] = float("inf")
        with self.assertRaises(ValueError):
            SECURITY.validate_model_routing(invalid_duration, ROUTING.EXPECTED)

    def test_source_validation_rejects_duplicate_ids_and_bad_history_lineage(self):
        duplicate = {"shots": [
            {"shot_id": "same", "storyboard_order": 1},
            {"shot_id": "same", "storyboard_order": 2},
        ]}
        with self.assertRaisesRegex(ValueError, "duplicate shot_id"):
            SECURITY.validate_source(duplicate)
        broken_history = {"shots": [{
            "shot_id": "s", "storyboard_order": 1,
            "history_versions": [{"version_id": "v2", "parent_version_id": "missing"}],
        }]}
        with self.assertRaisesRegex(ValueError, "earlier history version"):
            SECURITY.validate_source(broken_history)

    def test_cli_stdin_confirmation_and_idempotent_local_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audit_dir = root / "audit"
            queue_path = root / "queue.json"
            audit_command = [
                sys.executable,
                str(SKILL_DIR / "tools" / "cli.py"),
                "audit",
                "--input",
                str(SKILL_DIR / "examples" / "storyboard.json"),
                "--output-dir",
                str(audit_dir),
            ]
            audited = subprocess.run(
                audit_command, cwd=REPO_ROOT, capture_output=True, text=True,
            )
            self.assertEqual(audited.returncode, 0, audited.stderr)
            report = json.loads((audit_dir / "audit.json").read_text(encoding="utf-8"))
            dispatch_command = [
                sys.executable,
                str(SKILL_DIR / "tools" / "cli.py"),
                "dispatch",
                "--audit",
                str(audit_dir / "audit.json"),
                "--confirmation-stdin",
                "--plan-hash",
                report["plan_hash"],
                "--output",
                str(queue_path),
            ]
            first = subprocess.run(
                dispatch_command, cwd=REPO_ROOT, input="确认执行阶段B\n",
                capture_output=True, text=True,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            second = subprocess.run(
                dispatch_command, cwd=REPO_ROOT, input="确认执行阶段B\n",
                capture_output=True, text=True,
            )
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertTrue(json.loads(second.stdout)["idempotent"])
            queue = json.loads(queue_path.read_text(encoding="utf-8"))
            self.assertFalse(queue["provider_submission_enabled"])
            self.assertTrue(all(job["provider_submission"] is False for job in queue["jobs"]))

    def test_secure_json_reader_rejects_duplicate_keys_constants_symlinks_and_fifos(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "input.json"
            data.write_text('{"value":1}', encoding="utf-8")
            self.assertEqual(CLI.read(data), {"value": 1})

            data.write_text('{"value":1,"value":2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON object key"):
                CLI.read(data)
            data.write_text('{"value":NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-standard JSON numeric constant"):
                CLI.read(data)

            target = root / "target.json"
            target.write_text('{"safe":true}', encoding="utf-8")
            link = root / "link.json"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                CLI.read_text_secure(link)

            parent = root / "parent"
            parent.symlink_to(root, target_is_directory=True)
            with self.assertRaises(OSError):
                CLI.read_text_secure(parent / "target.json")

            fifo = root / "input.fifo"
            os.mkfifo(fifo)
            with self.assertRaisesRegex(ValueError, "regular file"):
                CLI.read_text_secure(fifo)

    def test_allowlist_is_scoped_and_survives_secret_redaction(self):
        shot = {"shot_id": "S1", "visual_prompt": "检查物体穿模"}
        config = {
            "risk": {"allowlist": [{
                "rule_id": "LC-RISK-VIS-004",
                "node_id": "S1",
                "field_path": "visual_prompt",
                "matched_text": "物体穿模",
                "reason": "approved terminology",
            }]}
        }
        direct = RISK.scan_shot(shot, config)
        self.assertEqual(len(direct["suppressed_allowlist_hits"]), 1)
        redacted = VALIDATE.redact(config)
        safe = RISK.scan_shot(shot, redacted)
        self.assertEqual(len(safe["suppressed_allowlist_hits"]), 1)

    def test_literal_risk_matching_normalizes_nfkc_and_invisible_controls(self):
        result = RISK.scan_shot(
            {
                "shot_id": "normalized",
                "dialogue": "abc and 拒\u200b生词",
            },
            {
                "risk_terms": {"sensitive": ["ＡＢＣ", "拒生词"]},
            },
        )
        hits = result["hits"]
        self.assertEqual(len(hits), 2)
        self.assertEqual(
            {hit["match_start"] for hit in hits},
            {0, 8},
        )
        for hit in hits:
            start, end = hit["match_start"], hit["match_end"]
            self.assertEqual(hit["original_text"][start:end], hit["matched_text"])

        with self.assertRaises(ValueError):
            SECURITY.validate_config({"risk_terms": {"sensitive": ["\u200b"]}})

    def test_freeze_reader_rejects_path_escape_symlinks_and_nonregular_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            safe = root / "safe.bin"
            safe.write_bytes(b"safe")
            self.assertEqual(FREEZE.secure_read_bytes(root, "safe.bin"), b"safe")
            with self.assertRaisesRegex(ValueError, "escapes repository root"):
                FREEZE.secure_read_bytes(root, "../outside.bin")

            target = root / "target.bin"
            target.write_bytes(b"target")
            link = root / "link.bin"
            link.symlink_to(target)
            with self.assertRaises(OSError):
                FREEZE.secure_read_bytes(root, "link.bin")

            parent = root / "linked"
            parent.symlink_to(root, target_is_directory=True)
            with self.assertRaises(OSError):
                FREEZE.secure_read_bytes(root, "linked/target.bin")

            fifo = root / "named-pipe"
            os.mkfifo(fifo)
            with self.assertRaisesRegex(ValueError, "regular file"):
                FREEZE.secure_read_bytes(root, "named-pipe")

    def test_ci_workflow_cannot_self_confirm_phase_b(self):
        workflow = (
            SKILL_DIR.parents[1] / ".github" / "workflows" / "literary-canvas-ci.yml"
        ).read_text(encoding="utf-8")
        self.assertNotIn("cli.py dispatch", workflow)
        self.assertNotIn("--confirmation", workflow)
        self.assertNotIn("local-queue.json", workflow)
        self.assertIn("- main", workflow)
        self.assertIn("- integration/literary-canvas-phase-a-b", workflow)

    def test_secure_atomic_writer_never_follows_symlink_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "outside.txt"
            target.write_text("original", encoding="utf-8")
            link = root / "result.txt"
            link.symlink_to(target)
            CLI.write_text_secure(link, "replacement")
            self.assertEqual(target.read_text(encoding="utf-8"), "original")
            self.assertEqual(link.read_text(encoding="utf-8"), "replacement")
            with self.assertRaises(FileExistsError):
                CLI.write_text_secure(link, "must-not-overwrite", replace=False)
            self.assertEqual(link.read_text(encoding="utf-8"), "replacement")

            parent = root / "linked-parent"
            real_parent = root / "real-parent"
            real_parent.mkdir()
            parent.symlink_to(real_parent, target_is_directory=True)
            with self.assertRaises(OSError):
                CLI.write_text_secure(parent / "new.txt", "blocked")

    def test_phase_b_recomputes_audit_and_binds_current_routing(self):
        report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
        self.assertEqual(report["model_routing_hash"], ENGINE.digest(CONFIG))
        self.assertEqual(report["audit_inputs"]["routing"], CONFIG)
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=CONFIG,
        )
        self.assertFalse(queue["provider_submission_enabled"])
        self.assertFalse(any(job["provider_submission"] for job in queue["jobs"]))
        self.assertEqual(queue["audit_report_hash"], ENGINE.digest(report))
        self.assertEqual(queue["model_routing_hash"], ENGINE.digest(CONFIG))

        changed_routing = json.loads(json.dumps(CONFIG))
        changed_routing["routes"][0]["primary_model"] = "Unreviewed model"
        with self.assertRaisesRegex(ValueError, "model routing config changed"):
            ENGINE.dispatch(
                report, "确认执行阶段B", report["plan_hash"],
                current_routing=changed_routing,
            )

        forged = json.loads(json.dumps(report))
        forged["plan"]["nodes"][0]["active_candidate"] = {"prompt": "forged"}
        forged["plan_hash"] = ENGINE.digest(forged["plan"])
        with self.assertRaisesRegex(ValueError, "recomputed Phase A"):
            ENGINE.dispatch(
                forged, "确认执行阶段B", forged["plan_hash"],
                current_routing=CONFIG,
            )

    def test_config_rejects_nonfinite_timing_and_invisible_empty_risk_terms(self):
        for value in (True, float("nan"), float("inf"), -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    SECURITY.validate_config({
                        "dialogue_timing": {"characters_per_minute": value}
                    })
        for term in ("", "   ", "\u200b", "\ufeff"):
            with self.subTest(term=term):
                with self.assertRaises(ValueError):
                    SECURITY.validate_config({"risk_terms": {"sensitive": [term]}})


    def test_phase_b_rejects_routing_replacement_during_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            routing_path, audit_path, output_path = (root / "routing.json", root / "audit.json", root / "queue.json")
            routing_path.write_text(json.dumps(CONFIG), encoding="utf-8")
            report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            original = CLI.ENGINE.dispatch
            changed = json.loads(json.dumps(CONFIG))
            changed["provider_verification"]["note"] += " concurrent replacement"
            def replace_after_dispatch(*args, **kwargs):
                result = original(*args, **kwargs)
                routing_path.write_text(json.dumps(changed), encoding="utf-8")
                return result
            from unittest.mock import patch
            with patch.object(CLI.ENGINE, "dispatch", side_effect=replace_after_dispatch):
                with self.assertRaisesRegex(ValueError, "changed during Phase B"):
                    CLI.dispatch_to_local_queue(audit_path, "确认执行阶段B", report["plan_hash"], routing_path, output_path)
            self.assertFalse(output_path.exists())

    def test_phase_b_rejects_routing_symlink_swap_during_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            routing_path, audit_path, output_path = (root / "routing.json", root / "audit.json", root / "queue.json")
            target = root / "replacement.json"
            routing_path.write_text(json.dumps(CONFIG), encoding="utf-8")
            target.write_text(json.dumps(CONFIG), encoding="utf-8")
            report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            original = CLI.ENGINE.dispatch
            def swap_to_symlink(*args, **kwargs):
                result = original(*args, **kwargs)
                routing_path.unlink()
                routing_path.symlink_to(target)
                return result
            from unittest.mock import patch
            with patch.object(CLI.ENGINE, "dispatch", side_effect=swap_to_symlink):
                with self.assertRaises(OSError):
                    CLI.dispatch_to_local_queue(audit_path, "确认执行阶段B", report["plan_hash"], routing_path, output_path)
            self.assertFalse(output_path.exists())

    def test_phase_b_rejects_queue_target_symlink_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            routing_path, audit_path, output_path = (root / "routing.json", root / "audit.json", root / "queue.json")
            target = root / "outside.json"
            routing_path.write_text(json.dumps(CONFIG), encoding="utf-8")
            target.write_text('{"do_not_overwrite":true}', encoding="utf-8")
            report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            original = CLI.ENGINE.dispatch
            def swap_queue_target(*args, **kwargs):
                result = original(*args, **kwargs)
                output_path.symlink_to(target)
                return result
            from unittest.mock import patch
            with patch.object(CLI.ENGINE, "dispatch", side_effect=swap_queue_target):
                with self.assertRaises(OSError):
                    CLI.dispatch_to_local_queue(audit_path, "确认执行阶段B", report["plan_hash"], routing_path, output_path)
            self.assertEqual(target.read_text(encoding="utf-8"), '{"do_not_overwrite":true}')
            self.assertTrue(output_path.is_symlink())

    def test_phase_b_rejects_routing_parent_symlink_swap_during_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            routing_parent = root / "routing-parent"
            replacement_parent = root / "replacement-parent"
            routing_parent.mkdir()
            replacement_parent.mkdir()
            routing_path = routing_parent / "routing.json"
            routing_path.write_text(json.dumps(CONFIG), encoding="utf-8")
            (replacement_parent / "routing.json").write_text(
                json.dumps(CONFIG), encoding="utf-8"
            )
            audit_path = root / "audit.json"
            output_path = root / "queue.json"
            report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            original = CLI.ENGINE.dispatch

            def swap_parent_after_dispatch(*args, **kwargs):
                result = original(*args, **kwargs)
                routing_parent.rename(root / "routing-parent-original")
                routing_parent.symlink_to(replacement_parent, target_is_directory=True)
                return result

            from unittest.mock import patch
            with patch.object(CLI.ENGINE, "dispatch", side_effect=swap_parent_after_dispatch):
                with self.assertRaises(OSError):
                    CLI.dispatch_to_local_queue(
                        audit_path, "确认执行阶段B", report["plan_hash"],
                        routing_path, output_path,
                    )
            self.assertFalse(output_path.exists())

    def test_phase_b_rejects_queue_parent_symlink_swap_during_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            routing_path = root / "routing.json"
            routing_path.write_text(json.dumps(CONFIG), encoding="utf-8")
            audit_path = root / "audit.json"
            report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            output_parent = root / "queue-parent"
            outside_parent = root / "outside-parent"
            output_parent.mkdir()
            outside_parent.mkdir()
            output_path = output_parent / "queue.json"
            original = CLI.ENGINE.dispatch

            def swap_output_parent_after_dispatch(*args, **kwargs):
                result = original(*args, **kwargs)
                output_parent.rename(root / "queue-parent-original")
                output_parent.symlink_to(outside_parent, target_is_directory=True)
                return result

            from unittest.mock import patch
            with patch.object(CLI.ENGINE, "dispatch", side_effect=swap_output_parent_after_dispatch):
                with self.assertRaises(OSError):
                    CLI.dispatch_to_local_queue(
                        audit_path, "确认执行阶段B", report["plan_hash"],
                        routing_path, output_path,
                    )
            self.assertFalse((outside_parent / "queue.json").exists())
            self.assertTrue(output_path.parent.is_symlink())

    def test_phase_b_refuses_existing_queue_with_different_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            routing_path, audit_path, output_path = (root / "routing.json", root / "audit.json", root / "queue.json")
            routing_path.write_text(json.dumps(CONFIG), encoding="utf-8")
            report = ENGINE.audit(valid_source(), {"project_id": "p"}, CONFIG)
            audit_path.write_text(json.dumps(report), encoding="utf-8")
            original = '{"foreign_queue":true}'
            output_path.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "different content"):
                CLI.dispatch_to_local_queue(audit_path, "确认执行阶段B", report["plan_hash"], routing_path, output_path)
            self.assertEqual(output_path.read_text(encoding="utf-8"), original)

    def test_cli_dispatch_routes_through_secure_local_queue_helper(self):
        import io
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory:
            audit_path = str(Path(directory) / "audit.json")
            output_path = str(Path(directory) / "queue.json")
            plan_hash = "a" * 64
            argv = [
                "literary-canvas", "dispatch",
                "--audit", audit_path,
                "--confirmation-stdin",
                "--plan-hash", plan_hash,
                "--output", output_path,
            ]
            with patch.object(CLI, "dispatch_to_local_queue", return_value=({"jobs": []}, False)) as secure_dispatch, patch.object(sys, "argv", argv), patch.object(sys, "stdin", io.StringIO("确认执行阶段B\n")), patch.object(sys, "stdout", io.StringIO()):
                CLI.main()

            secure_dispatch.assert_called_once_with(
                audit_path,
                "确认执行阶段B",
                plan_hash,
                SKILL_DIR / "config" / "model-routing.json",
                output_path,
            )

    def test_two_concurrent_phase_b_dispatches_create_one_idempotent_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audit_dir, queue_path = root / "audit", root / "queue.json"
            command = [
                sys.executable, str(SKILL_DIR / "tools" / "cli.py"), "audit",
                "--input", str(SKILL_DIR / "examples" / "storyboard.json"),
                "--output-dir", str(audit_dir),
            ]
            audited = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True)
            self.assertEqual(audited.returncode, 0, audited.stderr)
            report = json.loads((audit_dir / "audit.json").read_text(encoding="utf-8"))
            dispatch = [
                sys.executable, str(SKILL_DIR / "tools" / "cli.py"), "dispatch",
                "--audit", str(audit_dir / "audit.json"),
                "--confirmation-stdin", "--plan-hash", report["plan_hash"],
                "--output", str(queue_path),
            ]
            first = subprocess.Popen(dispatch, cwd=REPO_ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            second = subprocess.Popen(dispatch, cwd=REPO_ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            out1, err1 = first.communicate("确认执行阶段B\n", timeout=30)
            out2, err2 = second.communicate("确认执行阶段B\n", timeout=30)
            self.assertEqual(first.returncode, 0, err1)
            self.assertEqual(second.returncode, 0, err2)
            statuses = [json.loads(out1)["idempotent"], json.loads(out2)["idempotent"]]
            self.assertEqual(sorted(statuses), [False, True])
            queue = json.loads(queue_path.read_text(encoding="utf-8"))
            self.assertFalse(queue["provider_submission_enabled"])
            self.assertTrue(all(job["provider_submission"] is False for job in queue["jobs"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
