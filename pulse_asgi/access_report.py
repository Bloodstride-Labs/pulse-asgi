"""Summarize Pulse JSON access events with bounded memory and an optional failure gate."""
import argparse
import json
import math
import sys


def summarize(lines):
    # Millisecond upper bounds, with one overflow bucket for slow requests.
    bins = [0] * 10001
    statuses = {}
    total = failed = skipped = disconnected = payload = overflow = 0
    for line in lines:
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or row.get("event") != "access":
                raise ValueError
            duration = row["duration_ms"]
            status = row["status"]
            size = row["response_bytes"]
            outcome = row["outcome"]
            if (type(duration) not in (float, int) or not math.isfinite(duration) or duration < 0
                    or status is not None and (type(status) is not int or not 100 <= status <= 599)
                    or size is not None and (type(size) is not int or size < 0)
                    or outcome not in ("error", "rejected", "complete", "disconnect")):
                raise ValueError
        except (KeyError, ValueError, OverflowError, RecursionError):
            skipped += 1
            continue
        total += 1
        payload += size or 0
        failed += int(outcome in ("error", "rejected") or (status or 0) >= 500)
        disconnected += int(outcome == "disconnect")
        key = str(status) if status else "uncommitted"
        statuses[key] = statuses.get(key, 0) + 1
        if duration > 10000:
            overflow += 1
        else:
            bins[math.ceil(duration)] += 1

    def percentile(q):
        rank = (q * total + 99) // 100
        if rank:
            for upper, count in enumerate(bins):
                rank -= count
                if rank <= 0:
                    return upper
        return None

    return dict(requests=total, failures=failed, disconnected=disconnected,
                response_bytes=payload, skipped=skipped, statuses=statuses,
                p50_ms_upper=percentile(50), p95_ms_upper=percentile(95),
                p99_ms_upper=percentile(99), above_10s=overflow)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-failures", type=int)
    parser.add_argument("--p95-ms", type=int)
    parser.add_argument("--strict", action="store_true", help="Fail if any input line was skipped")
    args = parser.parse_args()
    if any(x is not None and x < 0 for x in (args.max_failures, args.p95_ms)):
        parser.error("limits must be nonnegative")
    result = summarize(sys.stdin)
    print(json.dumps(result, sort_keys=True))
    return int(not result["requests"] or (args.strict and result["skipped"] > 0)
               or (args.max_failures is not None and result["failures"] > args.max_failures)
               or (args.p95_ms is not None and (result["p95_ms_upper"] is None
                                               or result["p95_ms_upper"] > args.p95_ms)))


if __name__ == "__main__":
    raise SystemExit(main())
