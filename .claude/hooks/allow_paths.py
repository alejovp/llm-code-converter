import json
import os
import sys
from pathlib import Path


def is_allowed(target: Path, root: Path, allowed: list[str]) -> bool:
    for entry in allowed:
        resolved = (root / entry).resolve()
        if entry.endswith("/"):
            if target.is_relative_to(resolved) and target != resolved:
                return True
        elif target == resolved:
            return True
    return False


def main() -> int:
    allowed = sys.argv[1:]
    try:
        file_path = (json.load(sys.stdin).get("tool_input") or {}).get("file_path")
    except (json.JSONDecodeError, AttributeError):
        print("allow-paths hook: could not parse tool input", file=sys.stderr)
        return 2

    if not file_path:
        return 0

    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    target = (root / file_path).resolve()
    if is_allowed(target, root, allowed):
        return 0

    print(
        f"Blocked: this agent can only write to {', '.join(allowed)} (tried {file_path}).",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
