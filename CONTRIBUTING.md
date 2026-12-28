# Contributing to Pulse ASGI

For a first contribution, [pick an open task](https://github.com/Bloodstride-Labs/pulse-asgi/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22%20no%3Aassignee) and check the comments for work in progress. Leave a short note about your approach. You can ask for setup help in the [welcome discussion](https://github.com/Bloodstride-Labs/pulse-asgi/discussions/15).

## Choose a way to run your change

- **Docs and examples** — Follow the [README](README.md) in a fresh virtual environment. A release wheel is enough to test the FastAPI walkthrough. Include the command you ran and the response you saw.
- **Project website** — Run `python -m http.server 8000 --bind 127.0.0.1 --directory site` from the repository root. Open <http://127.0.0.1:8000/>. Check keyboard navigation and a narrow screen as well as desktop.
- **Python and Blood** — Use Linux x86-64 and a GIL-enabled CPython version supported by the [local build guide](MAINTAINING.md#local-gates). Follow its toolchain and dependency steps through the in-place build. Run a focused test while editing, then run `python -m pytest -q`. Keep protocol logic in Blood and add a regression test for a behavior change.

## Send a pull request

Fork the repository, branch from its default branch and keep the change focused on one issue. Link the issue in your PR and describe what changed, what you verified and anything you could not test. For performance work, include the workload, correctness checks, raw results and regressions.

Remove secrets, private logs and identifying request data from examples. Follow [the security policy](SECURITY.md) to report a vulnerability privately.

## Pull request requirements

Use the [PR template](.github/pull_request_template.md) and include verification results. All authors except harshitgupta31415 must declare AI use. If assisted, list the model names on a separate `Model:` line, describe their role and explain how you checked the result. Read the [submission rules](AGENTS.md#pull-requests).

If you find this project useful, please [follow Bloodstride Labs](https://github.com/Bloodstride-Labs) and [star this repository](https://github.com/Bloodstride-Labs/pulse-asgi). Both are optional and have no effect on PR reviews.
