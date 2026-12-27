# Maintaining Pulse ASGI

Use the existing Git identity. Create topic branches under `harshitgupta31415/` and submit changes to this repository’s default branch. Keep the protocol and process policy in `native/`. Extend the CPython bridge only with generic operations, preserving reference lifetimes and GIL ownership.

## Local gates

Use Linux x86-64, GIL-enabled CPython 3.12–3.14, Clang 19, Python development headers and a C toolchain. Use a fresh virtual environment.

```sh
sh scripts/toolchain.sh
export PATH="$PWD/.work/blood:$PATH"
export BLOOD_CC=clang-19
python -m pip install build wheel setuptools twine auditwheel patchelf -r bench/requirements.txt
(cd native && blood check && blood lint)
python setup.py build_ext --inplace
python -m pytest -q
python -m tests.soak --seconds 120 --clients 24
python -m build
python -m twine check dist/*
auditwheel repair dist/*.whl -w wheelhouse
sh scripts/clean.sh wheelhouse/*.whl
sh scripts/clean.sh dist/*.tar.gz
```

Run builds from a clean tree so the globs select one artifact each. The soak test uses FastAPI mixed traffic with exact response validation, memory and open descriptor checks. The weekly workflow runs 30 minutes. For a release candidate, also exercise slow readers, startup failure, disconnects, shutdown during a request and worker loss on the intended deployment kernel.

## Performance checks

Use `python -m bench.joint64_report` to verify the [alpha 5 comparison](bench/joint64/README.md) and regenerate its tables, charts, README and website data. Distinguish the shared-flush release from the direct-write and per-connection experiments. Keep the excluded run separate from the complete local replacement.

Run `python -m bench.mixed64_report` to verify the [alpha 4 raw data](bench/mixed64/README.md) and regenerate its historical tables and figure. Keep the two hosts and the longer local follow-up separate.

See [the scheduling study](bench/scheduling/README.md) for the alpha 3 methods. Run `python -m bench.latency_report` to validate those records and regenerate the historical scheduling tables and chart.

Use [the optimization study](bench/optimization/README.md) to repeat the control, sweep and latency-targeted trials. Keep profiles separate from timing runs. Verify the committed reports with `python -m bench.verify_optimization`. If changing the HTTP input or output path, also run the framing suite with fragmented, pipelined and malformed traffic. Test the installed wheel outside the source directory before attributing any measurement to that wheel.

## Release procedure

1. Review changes to the Blood ABI and runtime notices, the ASGI sub-specs and the httptools, uvloop, h11 and wsproto release notes and advisories. Update compiler checksum, build guard, CI and licenses together. Avoid broadening dependency ranges without a parser regression run.
2. Increment the PEP 440 version in pyproject.toml. Update installation links, site version, platform notes and changelog. Keep old artifact URLs immutable. Review the raw benchmark data and commands whenever performance claims change.
3. Wait for all supported interpreter jobs. Download the wheel artifacts, inspect the platform tags and dependencies and verify the checksums. Publish an annotated version tag and GitHub release with one source archive, repaired wheels, SHA256SUMS and explicit limitations. Mark alpha releases as prereleases.
4. Deploy only the contents of `site/` through the Vercel browser. Check the mobile layout, motion toggle, chart selectors, release download and source links. Keep the service behind your own ASGI-capable process manager. The website is static.
5. Watch issues, private reports and CI. Triage a regression against the pinned version first. Preserve failing samples without user data and record the first affected version. For rollback, reinstall the previous checked artifact and recycle workers. Never replace an existing tag.

See [security reporting](SECURITY.md), [operating notes](docs/operations.md) and [benchmark methodology](bench/README.md).
