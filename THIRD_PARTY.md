# Dependencies and attribution

Asterlane’s MIT notice covers its original code and documentation. The following inputs retain their own terms.

* The Apple Silicon desktop build embeds the stripped CPython 3.12.16 runtime from python-build-standalone, release 20261215. Preserve the runtime notices, including Python and bundled library notices. The build input and SHA-256 are specified in docs/release.md.
* The optional Python companion uses psutil 7.2.2 under BSD-3-Clause. Build tooling includes setuptools 81.0.0 and wheel 0.45.1. See docs/release.md for project and license links.
* [Desktop notices](mac/MAC-NOTICES.txt) accompany the runtime. The optional IEEE vendor directory is excluded. Network observations can still appear with an unknown vendor.
* Apple SDKs and frameworks are supplied by macOS and the local build environment. They are not included in the source archive.

This source release excludes the standalone runtime, dependency wheels, signing credentials and Mac installers. Retain the applicable notices when building locally.
