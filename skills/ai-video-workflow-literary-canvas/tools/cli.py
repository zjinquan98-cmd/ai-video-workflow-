import argparse, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from tools.engine import audit, markdown, dispatch

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def main():
    parser = argparse.ArgumentParser(prog="literary-canvas")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit")
    a.add_argument("--input", required=True)
    a.add_argument("--config", default="skills/ai-video-workflow-literary-canvas/config/project.default.json")
    a.add_argument("--output-dir", required=True)
    b = sub.add_parser("dispatch")
    b.add_argument("--audit", required=True)
    b.add_argument("--confirmation", required=True)
    b.add_argument("--plan-hash", required=True)
    b.add_argument("--output", default="runs/literary-canvas/local-queue.json")
    args = parser.parse_args()
    if args.cmd == "audit":
        report = audit(read(args.input), read(args.config))
        out = Path(args.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (out / "audit.md").write_text(markdown(report), encoding="utf-8")
        print(json.dumps({"plan_hash": report["plan_hash"], "nodes": len(report["plan"]["nodes"]), "risks": len(report["risk_notice"]), "dispatch": False}, ensure_ascii=False))
    else:
        queue = dispatch(read(args.audit), args.confirmation, args.plan_hash)
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"queue": str(out), "jobs": len(queue["jobs"]), "provider_submission": False}, ensure_ascii=False))

if __name__ == "__main__":
    main()
