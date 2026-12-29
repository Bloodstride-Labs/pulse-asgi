import json

from pulse_asgi.access_report import windows


def main():
    lines = [
        json.dumps(dict(event="access", status=200, duration_ms=ms,
                        outcome="complete", response_bytes=128))
        for ms in (12, 18, 120)
    ]
    reports = list(windows(lines, 2, p95_ms=100))
    assert [r["violations"] for r in reports] == [[], ["p95"]]
    assert reports[-1]["partial"]
    print("Slow window starts at line", reports[-1]["first_line"])


if __name__ == "__main__":
    main()
