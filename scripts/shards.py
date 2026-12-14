"""Split a frame range into balanced render shards (pure Python)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def compute_shards(frame_start: int, frame_end: int, count: int) -> list[dict]:
    if frame_end < frame_start:
        raise ValueError("frame_end must be >= frame_start")
    total = frame_end - frame_start + 1
    count = max(1, min(int(count), total))
    base, extra = divmod(total, count)
    shards: list[dict] = []
    cursor = frame_start
    for index in range(count):
        size = base + (1 if index < extra else 0)
        shards.append({
            "index": index,
            "name": f"shard_{index:02d}",
            "start": cursor,
            "end": cursor + size - 1,
            "frames": size,
        })
        cursor += size
    return shards


def matrix_payload(shards: list[dict]) -> dict:
    """GitHub Actions matrix payload."""
    return {"include": shards}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute render shards for a plan.")
    parser.add_argument("--plan", default="output/plan.json")
    parser.add_argument("--count", type=int, default=None)
    parser.add_argument("--matrix-out", default=None, help="Write matrix JSON for GitHub Actions")
    parser.add_argument("--github-output", default=None, help="Append matrix=... to GITHUB_OUTPUT")
    args = parser.parse_args(argv)

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    count = args.count or plan.get("shard_count", 4)
    shards = compute_shards(int(plan["frame_start"]), int(plan["frame_end"]), int(count))
    payload = matrix_payload(shards)
    if args.matrix_out:
        Path(args.matrix_out).write_text(json.dumps(payload), encoding="utf-8")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            fh.write("matrix=" + json.dumps(payload) + "\n")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
