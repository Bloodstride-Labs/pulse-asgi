"""Summarize Pulse JSON access events with bounded memory and an optional failure gate."""
import argparse
import json
import math
import sys


def _observation(line):
    """Retain only the measurements needed for a reversible update."""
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
        return None
    return (math.ceil(duration) if duration <= 10000 else None,
            str(status) if status else "uncommitted", size or 0,
            outcome in ("error", "rejected") or (status or 0) >= 500,
            outcome == "disconnect")


class _Counts:
    def __init__(self):
        self.bins = [0] * 10002
        self.statuses = {}
        self.requests = self.failed = self.skipped = 0
        self.disconnected = self.payload = self.overflow = 0

    def update(self, sample, delta):
        if sample is None:
            self.skipped += delta
            return
        ms, key, size, failure, disconnect = sample
        self.requests += delta
        self.payload += delta * size
        self.failed += delta * failure
        self.disconnected += delta * disconnect
        count = self.statuses.get(key, 0) + delta
        if count:
            self.statuses[key] = count
        else:
            del self.statuses[key]
        if ms is None:
            self.overflow += delta
            return
        # One-based Fenwick tree. Both insertion and expiry cost O(log 10001).
        i = ms + 1
        while i < len(self.bins):
            self.bins[i] += delta
            i += i & -i

    def percentile(self, q):
        rank = (q * self.requests + 99) // 100
        if not rank or rank > self.requests - self.overflow:
            return None
        # Find the largest prefix containing fewer observations than rank.
        i = 0
        bit = 8192
        while bit:
            pos = i + bit
            if pos < len(self.bins) and self.bins[pos] < rank:
                rank -= self.bins[pos]
                i = pos
            bit >>= 1
        return i

    def report(self):
        return dict(requests=self.requests, failures=self.failed, disconnected=self.disconnected,
                    response_bytes=self.payload, skipped=self.skipped, statuses=self.statuses.copy(),
                    p50_ms_upper=self.percentile(50), p95_ms_upper=self.percentile(95),
                    p99_ms_upper=self.percentile(99), above_10s=self.overflow)


def summarize(lines):
    counts = _Counts()
    for line in lines:
        counts.update(_observation(line), 1)
    return counts.report()


def _blocks(lines, size, step):
    from collections import deque
    from itertools import islice
    source = iter(lines)
    if step == size:
        while True:
            report = summarize(islice(source, size))
            n = report["requests"] + report["skipped"]
            if not n:
                return
            yield report
            if n < size:
                return
    recent = deque()
    counts = _Counts()
    fresh = 0
    for line in source:
        sample = _observation(line)
        recent.append(sample)
        counts.update(sample, 1)
        fresh += 1
        if len(recent) == size:
            yield counts.report()
            fresh = 0
            for _ in range(step):
                counts.update(recent.popleft(), -1)
    if fresh:
        yield counts.report()


def windows(lines, size, *, max_failure_ppm=1000000, p95_ms=None, strict=False, step=None):
    """Evaluate consecutive input windows without retaining request bodies or paths."""
    if type(size) is not int or size < 1:
        raise ValueError("Expected a positive window size")
    if type(max_failure_ppm) is not int or not 0 <= max_failure_ppm <= 1000000:
        raise ValueError("Expected integer parts per million")
    if p95_ms is not None and (type(p95_ms) is not int or p95_ms < 0):
        raise ValueError("Expected nonnegative milliseconds")
    step = size if step is None else step
    if type(step) is not int or not 1 <= step <= size or (step < size and size > 1_000_000):
        raise ValueError("Step must fit the window. Overlapping windows allow up to one million lines.")
    start = 1
    for report in _blocks(lines, size, step):
        valid = report["requests"]
        consumed = valid + report["skipped"]
        if not consumed:
            break
        reasons = []
        if not valid:
            reasons.append("empty")
        if strict and report["skipped"]:
            reasons.append("malformed")
        if report["failures"] * 1000000 > valid * max_failure_ppm:
            reasons.append("failure_rate")
        upper = report["p95_ms_upper"]
        if p95_ms is not None and (upper is None or upper > p95_ms):
            reasons.append("p95")
        yield dict(report, first_line=start, last_line=start + consumed - 1,
                   partial=consumed < size, violations=reasons)
        if consumed < size:
            break
        start += step


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-failures", type=int)
    parser.add_argument("--p95-ms", type=int)
    parser.add_argument("--strict", action="store_true", help="Fail if any input line was skipped")
    parser.add_argument("--window-lines", type=int, help="Emit one report per input block, including a short tail")
    parser.add_argument("--max-failure-ppm", type=int, help="Maximum failures per million valid requests")
    parser.add_argument("--step-lines", type=int, help="Advance a rolling window by this many input lines")
    args = parser.parse_args()
    if args.step_lines is not None:
        if args.window_lines is None or not 1 <= args.step_lines <= args.window_lines:
            parser.error("--step-lines requires --window-lines and a step from 1 to the window size")
        if args.step_lines < args.window_lines and args.window_lines > 1_000_000:
            parser.error("overlapping windows allow at most one million lines")
    if any(x is not None and x < 0 for x in (args.max_failures, args.p95_ms)):
        parser.error("limits must be nonnegative")
    if args.max_failure_ppm is not None and not 0 <= args.max_failure_ppm <= 1000000:
        parser.error("failure rate must be between 0 and 1000000")
    if args.window_lines is not None:
        if args.window_lines < 1 or args.max_failures is not None:
            parser.error("use a positive window size and --max-failure-ppm instead of --max-failures")
        seen = failed = False
        limit = 1000000 if args.max_failure_ppm is None else args.max_failure_ppm
        for report in windows(sys.stdin, args.window_lines, max_failure_ppm=limit,
                              p95_ms=args.p95_ms, strict=args.strict, step=args.step_lines):
            seen = True
            failed |= bool(report["violations"])
            print(json.dumps(report, sort_keys=True), flush=True)
        return int(not seen or failed)
    if args.max_failure_ppm is not None:
        parser.error("--max-failure-ppm requires --window-lines")
    result = summarize(sys.stdin)
    print(json.dumps(result, sort_keys=True))
    return int(not result["requests"] or (args.strict and result["skipped"] > 0)
               or (args.max_failures is not None and result["failures"] > args.max_failures)
               or (args.p95_ms is not None and (result["p95_ms_upper"] is None
                                               or result["p95_ms_upper"] > args.p95_ms)))


if __name__ == "__main__":
    raise SystemExit(main())
