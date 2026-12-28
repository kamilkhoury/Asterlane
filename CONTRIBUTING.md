# Development

Use an isolated Python environment in a disposable working copy. Keep a separate, clean checkout for the Mac build and inventory checks. Install the project with `python -m pip install .` and run `python -B -m unittest discover -s tests -v` from the source root. Exercise an installed build outside the source directory to confirm that its static resources are present.

Keep sampling, analysis, transport and rendering independent. Each counter needs a unit, scope, freshness rule and unavailable state. Tests must cover valid zero, missing data, resets and recovery. Preserve the default privacy boundary. Additional collection requires an explicit design review.

When changing the interface, check both themes, compact and wide layouts, keyboard operation, reduced motion, time inspection and refresh continuity. Verify rendering in a local browser with the normal content policy enabled. Do not commit session data, browser profiles, captured process lists or machine-specific configuration.

Before a release, match the package version to the runtime version, build from a clean tree, install the wheel into a new environment, run the tests, verify the source inventory and document the systems actually tested.

Run process, file, and terminal tests only on disposable child processes and temporary fixtures. Use loopback for protocol fixtures. Check that the default dashboard starts without extra permissions, that an unavailable optional provider does not break the sampler, and that the dashboard has no job-control endpoint. Verify the resulting package outside the checkout.

## Release candidate checks

Run `python3.12 -IB scripts/check_release.py` before packaging. Review every change to `inventory.sha256` independently. Package only listed, matching bytes from a clean checkout. The [release procedure](docs/release.md) covers checks, evidence, optional providers and distribution decisions.
