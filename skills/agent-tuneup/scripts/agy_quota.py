"""Read the default AGY account's quota for one model before T3 dispatch.

Exit 0: quota remains. Exit 75: exhausted, with the reset time. Exit 2: unknown.
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

POOLS = {"gemini": "gemini", "claude": "3p", "gpt": "3p"}


def check(report, model, now):
    pool = POOLS.get(model.split("-", 1)[0])
    if not pool or report["status"] != "SUCCESS":
        return 2, "Unknown AGY model or usage status"
    resets = []
    remaining = []
    stale = False
    for group in report["command"]["data"]["groups"]:
        for bucket in group.get("buckets", []):
            if not bucket["id"].startswith(pool + "-"):
                continue
            fraction = bucket.get("remaining_fraction")
            if fraction is None:
                continue  # Disabled windows have no fraction.
            if type(fraction) not in (int, float) or not 0 <= fraction <= 1:
                return 2, "Invalid AGY quota"
            if round(fraction, 3) == 0:  # Shown as 0.0%, too little to run a task.
                reset = datetime.fromisoformat(bucket["reset_time"].replace("Z", "+00:00"))
                if reset <= now:
                    stale = True
                else:
                    resets.append(reset)
            remaining.append(fraction)
    if resets:
        return 75, f"AGY {pool} quota exhausted. Retry after {max(resets).isoformat()}"
    if stale:
        return 2, "AGY reset needs a fresh reading"
    if remaining:
        return 0, f"AGY {pool} quota remaining: {min(remaining):.1%} in the tightest window"
    return 2, "No active AGY quota window"


def main():
    if len(sys.argv) != 2 or os.getenv("AGY_LLM_GATEWAY_URL"):
        return 2, "Provide one model ID for the default AGY account"
    try:
        result = subprocess.run(
            ["agy", "usage", "--json"], capture_output=True, timeout=20, check=True,
            stdin=subprocess.DEVNULL,
        )
        return check(json.loads(result.stdout), sys.argv[1], datetime.now(timezone.utc))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        # Never print the tool's own output. It can hold account details.
        return 2, "AGY quota unavailable"


if __name__ == "__main__":
    code, message = main()
    print(message)
    sys.exit(code)
