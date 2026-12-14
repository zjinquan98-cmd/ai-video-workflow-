"""Create a signed human-review record using a local Ed25519 private key.

The private key is read securely and is never printed, copied, or stored by this tool.
The output is create-only; existing files are never overwritten.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import kling_paid_gate_cli as PAID_GATE


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-record", required=True, help="unsigned review JSON with exact review fields")
    parser.add_argument("--private-key", required=True, help="local Ed25519 private key PEM; never commit this file")
    parser.add_argument("--key-id", required=True, help="key ID already registered in the pinned trust store")
    parser.add_argument("--output", required=True, help="new signed JSON output path; create-only")
    args = parser.parse_args(argv)
    try:
        review_text = PAID_GATE.GATE.CLI.read_text_secure(Path(args.review_record))
        review = PAID_GATE.GATE.VALIDATE.strict_loads(review_text)
        private_key_pem = PAID_GATE.GATE.CLI.read_text_secure(Path(args.private_key))
        signed = PAID_GATE.REVIEW_SIGNATURE.sign_review_record(
            review, private_key_pem, args.key_id)
        output = json.dumps(signed, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        PAID_GATE.GATE.CLI.write_text_secure(Path(args.output), output, replace=False)
        print(json.dumps({
            "status": "SIGNED_NOT_RELEASED",
            "algorithm": "Ed25519",
            "key_id": args.key_id,
            "output": str(Path(args.output).absolute()),
            "warning": "Signing does not establish trust. Release still requires an externally pinned trust store.",
        }, ensure_ascii=False))
        return 0
    except (OSError, ValueError, PAID_GATE.REVIEW_SIGNATURE.ReviewSignatureError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
