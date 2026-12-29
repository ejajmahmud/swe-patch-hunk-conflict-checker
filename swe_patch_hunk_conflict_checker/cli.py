"""CLI entrypoint for swe-patch-hunk-conflict-checker."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import DiffParseError, check_multi_agent_patches, validate_patch


def _demo_data() -> Dict[str, Any]:
    files = {
        "service.py": (
            "def validate_token(tok):\n"
            "    if not tok:\n"
            "        return False\n"
            "    return len(tok) > 5\n"
            "\n"
            "def format_user(name):\n"
            "    return name.strip().lower()\n"
        )
    }
    agent_a_patch = (
        "--- a/service.py\n"
        "+++ b/service.py\n"
        "@@ -1,4 +1,4 @@\n"
        " def validate_token(tok):\n"
        "     if not tok:\n"
        "         return False\n"
        "-    return len(tok) > 5\n"
        "+    return len(tok) >= 12\n"
    )
    agent_b_patch = (
        "--- a/service.py\n"
        "+++ b/service.py\n"
        "@@ -2,3 +2,3 @@\n"
        "     if not tok:\n"
        "-        return False\n"
        "+        raise ValueError('empty token')\n"
        "     return len(tok) > 5\n"
    )
    return {"files": files, "patches": {"agent-alpha": agent_a_patch, "agent-beta": agent_b_patch}}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="swe-patch-hunk-conflict-checker",
        description="Validate coding-agent unified diffs for drift, mismatches, and multi-agent hunk overlaps.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in multi-agent conflict demo")
    parser.add_argument("--input", type=str, help="Path to JSON file with 'files' and 'patch' or 'patches'")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.demo:
        demo = _demo_data()
        report = check_multi_agent_patches(demo["patches"], demo["files"]).to_dict()
        if args.json:
            print(json.dumps({"demo": True, **report}, indent=2))
        else:
            print(f"demo merge_safe={report['merge_safe']} conflicts={len(report['conflicts'])}")
            for c in report["conflicts"]:
                print(f"  [{c['kind']}] {c['detail']}")
        return 0

    if not args.input:
        parser.error("Provide --input <path> or --demo")

    try:
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        files = payload.get("files", {})
        if "patches" in payload:
            report = check_multi_agent_patches(payload["patches"], files)
            ok = report.merge_safe
            out = report.to_dict()
        elif "patch" in payload:
            report_single = validate_patch(payload["patch"], files)
            ok = report_single.applicable
            out = report_single.to_dict()
        else:
            raise DiffParseError("Input JSON must include 'patch' or 'patches'")
    except (OSError, json.JSONDecodeError, DiffParseError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        if "conflicts" in out:
            print(f"merge_safe={out['merge_safe']} conflicts={len(out['conflicts'])}")
        else:
            print(f"applicable={out['applicable']} exact={out['exact_hunks']} drifted={out['drifted_hunks']} conflicts={out['conflicting_hunks']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
