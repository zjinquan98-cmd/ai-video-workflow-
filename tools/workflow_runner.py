#!/usr/bin/env python3
"""Run an ordered multi-module workflow through a configured external adapter."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.module_executor import execute_module, ModuleExecutionError
from tools.workflow_engine import WorkflowEngine, WorkflowError
from tools.validate_artifact import validate as validate_artifact

ROOT = Path(__file__).resolve().parents[1]
PLAN_SCHEMA = ROOT / "contracts/workflow-run-plan.schema.json"
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class WorkflowRunError(RuntimeError):
    pass


def _validate_plan(plan: dict[str, Any]) -> None:
    schema = json.loads(PLAN_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(plan))
    if errors:
        raise ValueError("workflow plan schema invalid: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        ))
    if not SAFE_ID.fullmatch(plan["workflow_id"]):
        raise ValueError("workflow_id must be a safe filesystem identifier")
    task_ids = [task["task_id"] for task in plan["tasks"]]
    if len(task_ids) != len(set(task_ids)):
        raise ValueError("task_id values must be unique")
    for task in plan["tasks"]:
        if not SAFE_ID.fullmatch(task["task_id"]):
            raise ValueError(f"unsafe task_id: {task['task_id']!r}")


def _overall_status(records: list[dict[str, Any]]) -> str:
    statuses = [record["status"] for record in records]
    if "FAIL" in statuses:
        return "FAIL"
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if "NOT RUN" in statuses:
        return "NOT RUN"
    return "PASS"


def _write_report(output_root: Path, report: dict[str, Any]) -> None:
    errors = validate_artifact("workflow_run_report", report)
    if errors:
        raise WorkflowRunError("workflow run report invalid: " + "; ".join(errors))
    path = output_root / "workflow-run-report.json"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def run_workflow(
    plan: dict[str, Any],
    adapter_command: list[str],
    output_root: Path,
    repo_root: Path = ROOT,
    timeout_seconds: int = 900,
) -> dict[str, Any]:
    _validate_plan(plan)
    if not isinstance(adapter_command, list) or not adapter_command or not all(
        isinstance(part, str) and part for part in adapter_command
    ):
        raise ValueError("adapter command must be a non-empty argv string array")
    resolved_root = repo_root.resolve()
    resolved_output = output_root.resolve()
    if resolved_root not in resolved_output.parents:
        raise ValueError("workflow output root must be inside the repository workspace")
    if output_root.exists():
        raise ValueError(f"workflow output root already exists: {output_root}")
    output_root.mkdir(parents=True)

    engine = WorkflowEngine(root=repo_root)
    task_records: list[dict[str, Any]] = []
    successful_by_module: dict[str, list[dict[str, Any]]] = {}
    started = datetime.now(timezone.utc).isoformat()
    stop = False

    for task in plan["tasks"]:
        if stop:
            task_records.append({
                "task_id": task["task_id"], "module_id": task["module_id"],
                "status": "NOT RUN", "details": "Not started because an upstream task did not PASS.",
                "artifact_count": 0, "output_directory": None, "adapter_metadata": {},
            })
            continue

        module_id = task["module_id"]
        input_artifacts = list(task.get("input_artifacts", []))
        try:
            incoming_edges = [
                edge for edge in engine.catalog["handoffs"] if edge["to"] == module_id
            ]
            for edge in incoming_edges:
                producer_records = successful_by_module.get(edge["from"], [])
                if not producer_records:
                    raise WorkflowRunError(
                        f"{task['task_id']} blocked: required producer {edge['from']} "
                        f"has no prior PASS task in this workflow"
                    )
                producer = producer_records[-1]
                handoff = engine.check_handoff(producer["envelope"], module_id)
                required_types = set(handoff["required_artifact_types"])
                for artifact in producer["envelope"].get("artifacts", []):
                    if artifact["artifact_type"] not in required_types:
                        continue
                    artifact_path = (producer["output_directory"] / artifact["content_ref"]).resolve()
                    if resolved_root not in artifact_path.parents or not artifact_path.is_file():
                        raise WorkflowRunError(
                            f"producer artifact file missing or outside workspace: {artifact['artifact_id']}"
                        )
                    input_artifacts.append({
                        "artifact_id": artifact["artifact_id"],
                        "artifact_type": artifact["artifact_type"],
                        "version": artifact["version"],
                        "source_module_id": artifact["source_module_id"],
                        "source_task_id": artifact["source_task_id"],
                        "content_ref": str(artifact_path.relative_to(resolved_root)),
                        **({"media_type": artifact["media_type"]} if artifact.get("media_type") else {}),
                    })

            ids = [artifact["artifact_id"] for artifact in input_artifacts]
            if len(ids) != len(set(ids)):
                raise WorkflowRunError(f"{task['task_id']} has duplicate input artifact IDs")

            request = {
                "request_version": "1.0.0",
                "project_id": plan["project_id"],
                "task_id": task["task_id"],
                "module_id": module_id,
                "module_version": task["module_version"],
                "user_instruction": task["user_instruction"],
                "input_artifacts": input_artifacts,
            }
            task_output = output_root / task["task_id"]
            execution = execute_module(
                request, adapter_command, task_output, repo_root=repo_root,
                timeout_seconds=timeout_seconds,
            )
            envelope_path = task_output / "module-envelope.json"
            envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
            task_records.append({
                "task_id": task["task_id"], "module_id": module_id,
                "status": envelope["status"],
                "details": f"External adapter completed with envelope status {envelope['status']}.",
                "artifact_count": len(envelope.get("artifacts", [])),
                "output_directory": str(task_output.relative_to(resolved_root)),
                "adapter_metadata": execution.get("adapter_metadata", {}),
            })
            if envelope["status"] == "PASS":
                successful_by_module.setdefault(module_id, []).append({
                    "envelope": envelope, "output_directory": task_output,
                })
            else:
                stop = True
        except (WorkflowRunError, WorkflowError, ModuleExecutionError, OSError, ValueError, KeyError) as exc:
            task_records.append({
                "task_id": task["task_id"], "module_id": module_id,
                "status": "BLOCKED", "details": str(exc),
                "artifact_count": 0, "output_directory": None, "adapter_metadata": {},
            })
            stop = True

    statuses = [record["status"] for record in task_records]
    report = {
        "report_version": "1.0.0",
        "workflow_id": plan["workflow_id"],
        "project_id": plan["project_id"],
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": _overall_status(task_records),
        "task_count": len(plan["tasks"]),
        "pass_count": statuses.count("PASS"),
        "fail_count": statuses.count("FAIL"),
        "blocked_count": statuses.count("BLOCKED"),
        "not_run_count": statuses.count("NOT RUN"),
        "tasks": task_records,
        "scope_boundary": "Modules are executed only through the configured external adapter. A synthetic adapter test is not live AI-provider execution.",
    }
    _write_report(output_root, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--adapter-command", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        command = json.loads(args.adapter_command.read_text(encoding="utf-8"))
        report = run_workflow(plan, command, args.output_root, timeout_seconds=args.timeout_seconds)
    except (OSError, json.JSONDecodeError, ValueError, WorkflowRunError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "pass_count": report["pass_count"],
        "fail_count": report["fail_count"],
        "blocked_count": report["blocked_count"],
        "not_run_count": report["not_run_count"],
        "report": str(args.output_root / "workflow-run-report.json"),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
