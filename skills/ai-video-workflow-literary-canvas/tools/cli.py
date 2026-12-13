import argparse
import importlib.util
import json
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]


def load_engine():
    engine_path = SKILL_DIR / "tools" / "engine.py"
    spec = importlib.util.spec_from_file_location("literary_canvas_cli_engine", engine_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load engine from {engine_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = load_engine()


def resolve_path(value):
    path = Path(value)
    return path if path.is_absolute() else REPO_ROOT / path


def read(path):
    return json.loads(resolve_path(path).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(prog="literary-canvas")
    sub = parser.add_subparsers(dest="cmd", required=True)

    audit_parser = sub.add_parser("audit")
    audit_parser.add_argument("--input", required=True)
    audit_parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "skills/ai-video-workflow-literary-canvas/config/project.default.json"),
    )
    audit_parser.add_argument("--output-dir", required=True)

    dispatch_parser = sub.add_parser("dispatch")
    dispatch_parser.add_argument("--audit", required=True)
    dispatch_parser.add_argument("--confirmation", required=True)
    dispatch_parser.add_argument("--plan-hash", required=True)
    dispatch_parser.add_argument("--output", default="runs/literary-canvas/local-queue.json")

    args = parser.parse_args()
    if args.cmd == "audit":
        routing_path = SKILL_DIR / "config" / "model-routing.json"
        routing = json.loads(routing_path.read_text(encoding="utf-8"))
        ENGINE.validate_model_routing(routing)
        report = ENGINE.audit(read(args.input), read(args.config))
        output_dir = resolve_path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (output_dir / "audit.md").write_text(
            ENGINE.markdown(report), encoding="utf-8"
        )
        print(json.dumps({
            "plan_hash": report["plan_hash"],
            "nodes": len(report["plan"]["nodes"]),
            "risks": len(report["risk_notice"]),
            "dispatch": False,
        }, ensure_ascii=False))
    else:
        queue = ENGINE.dispatch(
            read(args.audit), args.confirmation, args.plan_hash
        )
        output = resolve_path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps({
            "queue": str(output),
            "jobs": len(queue["jobs"]),
            "provider_submission": False,
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
