import argparse
import importlib.util
import json
import os
import secrets
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
MAX_INPUT_BYTES = 16 * 1024 * 1024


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


def _reject_json_constant(value):
    raise ValueError(f"non-standard JSON numeric constant: {value}")


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def read_text_secure(path):
    """Read a regular file without following symlinked parent or final paths."""
    path = Path(os.path.abspath(os.fspath(resolve_path(path))))
    if not path.name or path.name in {".", ".."}:
        raise ValueError("input path must name a file")
    required = (
        hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
    )
    if not required:
        raise OSError("secure input requires POSIX dir_fd and no-follow support")

    directory_fd = os.open(
        path.anchor,
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
    )
    try:
        for component in path.parent.parts[1:]:
            if component in {"", ".", ".."}:
                raise ValueError("input path contains an invalid directory component")
            next_fd = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=directory_fd,
            )
            os.close(directory_fd)
            directory_fd = next_fd

        file_fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
            dir_fd=directory_fd,
        )
        try:
            import stat
            if not stat.S_ISREG(os.fstat(file_fd).st_mode):
                raise ValueError("input target must be a regular file")
            chunks = []
            total = 0
            while True:
                chunk = os.read(file_fd, 1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_INPUT_BYTES:
                    raise ValueError(
                        f"input file exceeds {MAX_INPUT_BYTES} bytes"
                    )
                chunks.append(chunk)
            return b"".join(chunks).decode("utf-8")
        finally:
            os.close(file_fd)
    finally:
        os.close(directory_fd)


def read(path):
    return json.loads(
        read_text_secure(path),
        parse_constant=_reject_json_constant,
        object_pairs_hook=_unique_json_object,
    )


def write_text_secure(path, content, *, replace=True):
    """Atomically write without following symlinked parent or destination paths."""
    path = Path(os.path.abspath(os.fspath(path)))
    if not path.name or path.name in {".", ".."}:
        raise ValueError("output path must name a file")
    required = (
        hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
        and os.mkdir in os.supports_dir_fd
        and os.rename in os.supports_dir_fd
        and os.unlink in os.supports_dir_fd
    )
    if not required:
        raise OSError("secure output requires POSIX dir_fd and no-follow support")
    if not replace and os.link not in os.supports_dir_fd:
        raise OSError("exclusive secure output requires dir_fd hard-link support")

    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory_fd = os.open(path.anchor, directory_flags)
    temporary_name = None
    try:
        for component in path.parent.parts[1:]:
            if component in {"", ".", ".."}:
                raise ValueError("output path contains an invalid directory component")
            try:
                os.mkdir(component, mode=0o700, dir_fd=directory_fd)
            except FileExistsError:
                pass
            next_fd = os.open(component, directory_flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd

        temporary_name = f".{path.name}.{secrets.token_hex(12)}.tmp"
        file_fd = os.open(
            temporary_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory_fd,
        )
        try:
            with os.fdopen(file_fd, "w", encoding="utf-8") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if replace:
                os.replace(
                    temporary_name,
                    path.name,
                    src_dir_fd=directory_fd,
                    dst_dir_fd=directory_fd,
                )
            else:
                # link() creates the destination atomically and fails if it exists.
                os.link(
                    temporary_name,
                    path.name,
                    src_dir_fd=directory_fd,
                    dst_dir_fd=directory_fd,
                    follow_symlinks=False,
                )
                os.unlink(temporary_name, dir_fd=directory_fd)
            temporary_name = None
            os.fsync(directory_fd)
        except Exception:
            try:
                os.close(file_fd)
            except OSError:
                pass
            raise
    finally:
        if temporary_name is not None:
            try:
                os.unlink(temporary_name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
        os.close(directory_fd)



def dispatch_to_local_queue(audit_path, phrase, plan_hash, routing_path, output_path):
    """Revalidate route state before publishing an exclusive local queue.

    This narrows, but cannot eliminate, a hostile cross-process route replacement
    window. A future provider executor must independently re-read and validate
    routing immediately before submission and bind the approval to that digest.
    """
    routing = read(routing_path)
    ENGINE.validate_model_routing(routing)
    report = read(audit_path)
    queue = ENGINE.dispatch(report, phrase, plan_hash, current_routing=routing)

    latest_routing = read(routing_path)
    ENGINE.validate_model_routing(latest_routing)
    if ENGINE.digest(latest_routing) != ENGINE.digest(routing):
        raise ValueError("model routing config changed during Phase B; rerun audit")

    output_path = resolve_path(output_path)
    queue_text = json.dumps(queue, ensure_ascii=False, indent=2)
    idempotent = False
    try:
        write_text_secure(output_path, queue_text, replace=False)
    except FileExistsError:
        existing = read(output_path)
        if ENGINE.digest(existing) != ENGINE.digest(queue):
            raise ValueError(
                "queue output already exists with different content; refusing to overwrite"
            )
        idempotent = True
    return queue, idempotent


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
    confirmation = dispatch_parser.add_mutually_exclusive_group(required=True)
    confirmation.add_argument("--confirmation")
    confirmation.add_argument(
        "--confirmation-stdin", action="store_true",
        help="read the exact approval phrase from stdin instead of argv",
    )
    dispatch_parser.add_argument("--plan-hash", required=True)
    dispatch_parser.add_argument("--output", default="runs/literary-canvas/local-queue.json")

    args = parser.parse_args()
    if args.cmd == "audit":
        routing_path = SKILL_DIR / "config" / "model-routing.json"
        routing = read(routing_path)
        ENGINE.validate_model_routing(routing)
        report = ENGINE.audit(read(args.input), read(args.config), routing)
        output_dir = resolve_path(args.output_dir)
        write_text_secure(
            output_dir / "audit.json",
            json.dumps(report, ensure_ascii=False, indent=2),
        )
        write_text_secure(output_dir / "audit.md", ENGINE.markdown(report))
        print(json.dumps({
            "plan_hash": report["plan_hash"],
            "nodes": len(report["plan"]["nodes"]),
            "risks": len(report["risk_notice"]),
            "dispatch": False,
        }, ensure_ascii=False))
    else:
        routing_path = SKILL_DIR / "config" / "model-routing.json"
        routing = read(routing_path)
        ENGINE.validate_model_routing(routing)
        phrase = (
            sys.stdin.readline().rstrip("\r\n")
            if args.confirmation_stdin else args.confirmation
        )
        queue = ENGINE.dispatch(
            read(args.audit), phrase, args.plan_hash,
            current_routing=routing,
        )
        output = resolve_path(args.output)
        queue_text = json.dumps(queue, ensure_ascii=False, indent=2)
        idempotent = False
        try:
            write_text_secure(output, queue_text, replace=False)
        except FileExistsError:
            existing = read(output)
            if ENGINE.digest(existing) != ENGINE.digest(queue):
                raise ValueError(
                    "queue output already exists with different content; "
                    "refusing to overwrite"
                )
            idempotent = True
        print(json.dumps({
            "queue": str(output),
            "jobs": len(queue["jobs"]),
            "provider_submission": False,
            "idempotent": idempotent,
        }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except PermissionError as exc:
        print(f"Phase B refused: {exc}", file=sys.stderr)
        raise SystemExit(3)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"Input or I/O error: {exc}", file=sys.stderr)
        raise SystemExit(2)
