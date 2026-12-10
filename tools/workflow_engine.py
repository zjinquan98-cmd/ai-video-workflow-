#!/usr/bin/env python3
"""Deterministic workflow contract router for seven-module artifact handoffs.

This engine validates module envelopes and checks catalog-declared handoff
requirements. It does not execute creative skills or call generation services.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate

ROOT = Path(__file__).resolve().parents[1]


class WorkflowError(ValueError):
    pass


class WorkflowEngine:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self.catalog = json.loads(
            (self.root / "contracts/module-catalog.json").read_text(encoding="utf-8")
        )
        self.modules = {item["module_id"]: item for item in self.catalog["modules"]}

    def validate_envelope(self, envelope: dict[str, Any]) -> list[str]:
        errors = validate("module_envelope", envelope)
        if errors:
            return errors

        module_id = envelope["module_id"]
        module = self.modules.get(module_id)
        if module is None:
            return [f"module_id {module_id!r} is not registered"]

        declared = set(module["produces"])
        seen: set[str] = set()
        for index, artifact in enumerate(envelope.get("artifacts", [])):
            artifact_type = artifact["artifact_type"]
            if artifact_type not in declared:
                errors.append(
                    f"artifacts[{index}] type {artifact_type!r} is not declared "
                    f"as an output of {module_id}"
                )
            if artifact["source_module_id"] != module_id:
                errors.append(
                    f"artifacts[{index}] source_module_id must match envelope module_id {module_id}"
                )
            artifact_id = artifact["artifact_id"]
            if artifact_id in seen:
                errors.append(f"duplicate artifact_id {artifact_id!r}")
            seen.add(artifact_id)
        return errors

    def check_handoff(
        self,
        producer_envelope: dict[str, Any],
        consumer_module_id: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        errors = self.validate_envelope(producer_envelope)
        if errors:
            raise WorkflowError("producer envelope invalid: " + "; ".join(errors))

        producer_id = producer_envelope["module_id"]
        if consumer_module_id not in self.modules:
            raise WorkflowError(f"unknown consumer module {consumer_module_id!r}")

        matching = [
            edge for edge in self.catalog["handoffs"]
            if edge["from"] == producer_id and edge["to"] == consumer_module_id
        ]
        if not matching:
            raise WorkflowError(f"no catalog handoff is declared from {producer_id} to {consumer_module_id}")
        if producer_envelope["status"] != "PASS":
            raise WorkflowError(
                f"handoff blocked: producer status is {producer_envelope['status']}, not PASS"
            )

        if context is not None and not isinstance(context, dict):
            raise WorkflowError("handoff context must be a JSON object")
        context = context if context is not None else {}
        for edge in matching:
            condition_id = edge.get("condition_id")
            if condition_id is not None and context.get(condition_id) is not True:
                raise WorkflowError(
                    f"conditional handoff {producer_id} -> {consumer_module_id} blocked: "
                    f"context must explicitly set {condition_id}=true"
                )

        required = {
            artifact_type
            for edge in matching
            for artifact_type in edge["required_artifact_types"]
        }
        supplied = {
            artifact["artifact_type"]
            for artifact in producer_envelope.get("artifacts", [])
        }
        missing = sorted(required - supplied)
        if missing:
            raise WorkflowError("handoff missing required artifact types: " + ", ".join(missing))

        return {
            "status": "PASS",
            "producer_module_id": producer_id,
            "consumer_module_id": consumer_module_id,
            "contract_version": self.catalog["contract_version"],
            "required_artifact_types": sorted(required),
            "provided_artifact_types": sorted(required & supplied),
            "conditions_satisfied": {
                edge["condition_id"]: True
                for edge in matching if edge.get("condition_id") is not None
            },
            "message": "Catalog-declared handoff requirements are satisfied.",
            "scope": "Envelope, explicit handoff conditions, and artifact-type routing only; downstream module execution is not performed.",
        }

    def module_summary(self) -> list[dict[str, Any]]:
        return [
            {
                "module_id": item["module_id"],
                "slug": item["slug"],
                "name": item["name"],
                "produces": item["produces"],
            }
            for item in self.catalog["modules"]
        ]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkflowError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise WorkflowError(f"JSON input {path} must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("list-modules", help="List registered modules and output types")

    validate_parser = subparsers.add_parser("validate-envelope", help="Validate a module envelope")
    validate_parser.add_argument("--input", required=True, type=Path)

    handoff_parser = subparsers.add_parser("check-handoff", help="Check one producer-to-consumer handoff")
    handoff_parser.add_argument("--producer-envelope", required=True, type=Path)
    handoff_parser.add_argument("--consumer", required=True, choices=[f"M0{i}" for i in range(1, 8)])
    handoff_parser.add_argument(
        "--context",
        type=Path,
        help="Optional JSON object containing explicit boolean handoff conditions",
    )

    args = parser.parse_args()
    engine = WorkflowEngine()
    try:
        if args.command == "list-modules":
            print(json.dumps({"modules": engine.module_summary()}, indent=2))
            return 0
        if args.command == "validate-envelope":
            envelope = _read_json(args.input)
            errors = engine.validate_envelope(envelope)
            if errors:
                print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
                return 1
            print(json.dumps({"status": "PASS", "module_id": envelope["module_id"]}, indent=2))
            return 0
        if args.command == "check-handoff":
            envelope = _read_json(args.producer_envelope)
            context = _read_json(args.context) if args.context else None
            result = engine.check_handoff(envelope, args.consumer, context=context)
            print(json.dumps(result, indent=2))
            return 0
    except WorkflowError as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
