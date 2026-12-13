"""Literary Canvas CLI: Phase A audit, Phase B local queue only.

Hardening: strict JSON parsing (duplicate keys / NaN rejected), bounded
input size, atomic writes, no writing through symlinks, no silent
overwrite of unrelated files, idempotent dispatch, clear exit codes
(0 ok, 2 usage/input error, 3 confirmation/gate refusal), and the
confirmation phrase may be supplied via stdin instead of argv.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]


def _load(name):
    path = SKILL_DIR / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"literary_canvas_cli_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = _load("engine")
VALIDATE = _load("validate")


def resolve_path(value):
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def read(path):
    return VALIDATE.strict_load_file(resolve_path(path))


def _guard_overwrite(path: Path, *, kind: str) -> None:
    """Refuse to clobber an existing file that is not a previous output."""
    if path.is_symlink():
        raise ValueError(f"refusing to write through symlink: {path}")
    if not path.exists():
        return
    if not path.is_file():
        raise ValueError(f"output path exists and is not a file: {path}")
    if kind == "markdown":
        head = path.read_text(encoding="utf-8", errors="replace")[:64]
        if "Literary Canvas" not in head:
            raise ValueError(
                f"refusing to overwrite unrelated file: {path} "
                "(move it aside or choose another output)")
        return
    try:
        existing = VALIDATE.strict_load_file(path)
    except Exception:
        raise ValueError(
            f"refusing to overwrite unrelated/non-JSON file: {path}") from None
    markers = {"audit": ("plan_hash", "plan"), "queue": ("plan_hash", "jobs")}
    if not isinstance(existing, dict) or not all(
            key in existing for key in markers[kind]):
        raise ValueError(
            f"refusing to overwrite unrelated file: {path} "
            f"(not a previous literary-canvas {kind} output)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="literary-canvas",
        description="Phase A audit and Phase B local-only queue. "
                    "No provider submission is performed.")
    parser.add_argument("--json", action="store_true",
                        help="emit machine-readable JSON (default behaviour)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    audit_parser = sub.add_parser("audit", help="Phase A audit (no dispatch)")
    audit_parser.add_argument("--input", required=True)
    audit_parser.add_argument(
        "--config",
        default=str(SKILL_DIR / "config" / "project.default.json"))
    audit_parser.add_argument("--output-dir", required=True)

    dispatch_parser = sub.add_parser(
        "dispatch", help="Phase B local queue after exact confirmation")
    dispatch_parser.add_argument("--audit", required=True)
    dispatch_parser.add_argument(
        "--confirmation",
        help="exact phrase for Phase B (prefer --confirmation-stdin)")
    dispatch_parser.add_argument(
        "--confirmation-stdin", action="store_true",
        help="read the confirmation phrase from stdin")
    dispatch_parser.add_argument("--plan-hash", required=True)
    dispatch_parser.add_argument(
        "--output", default="runs/literary-canvas/local-queue.json")
    dispatch_parser.add_argument(
        "--force", action="store_true",
        help="replace an existing queue for a different plan_hash")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "audit":
            report = ENGINE.audit(read(args.input), read(args.config))
            output_dir = resolve_path(args.output_dir)
            if output_dir.is_symlink():
                raise ValueError(
                    f"refusing to write into symlinked directory: {output_dir}")
            audit_json = output_dir / "audit.json"
            audit_md = output_dir / "audit.md"
            _guard_overwrite(audit_json, kind="audit")
            _guard_overwrite(audit_md, kind="markdown")
            output_dir.mkdir(parents=True, exist_ok=True)
            VALIDATE.atomic_write_json(audit_json, report)
            VALIDATE.atomic_write_text(audit_md, ENGINE.markdown(report))
            print(json.dumps({
                "plan_hash": report["plan_hash"],
                "nodes": len(report["plan"]["nodes"]),
                "risks": len(report["risk_notice"]),
                "dispatch": False,
            }, ensure_ascii=False))
        else:
            if args.confirmation_stdin:
                phrase = sys.stdin.readline().rstrip("\n").rstrip("\r")
            elif args.confirmation is not None:
                phrase = args.confirmation
            else:
                parser.error(
                    "dispatch requires --confirmation or --confirmation-stdin")
            queue = ENGINE.dispatch(read(args.audit), phrase, args.plan_hash)
            output = resolve_path(args.output)
            _guard_overwrite(output, kind="queue")
            if output.exists() and not args.force:
                existing = VALIDATE.strict_load_file(output)
                if existing.get("plan_hash") == queue["plan_hash"]:
                    print(json.dumps({
                        "queue": str(output),
                        "jobs": len(existing.get("jobs") or []),
                        "provider_submission": False,
                        "idempotent_replay": True,
                    }, ensure_ascii=False))
                    return 0
                raise ValueError(
                    "existing queue belongs to a different plan_hash; "
                    "use --force to replace it")
            output.parent.mkdir(parents=True, exist_ok=True)
            VALIDATE.atomic_write_json(output, queue)
            print(json.dumps({
                "queue": str(output),
                "jobs": len(queue["jobs"]),
                "provider_submission": False,
            }, ensure_ascii=False))
    except PermissionError as exc:
        print(json.dumps({"error": str(exc), "kind": "gate_refusal"},
                         ensure_ascii=False), file=sys.stderr)
        return 3
    except (ValueError, FileNotFoundError, UnicodeDecodeError) as exc:
        print(json.dumps({"error": str(exc), "kind": "input_error"},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
