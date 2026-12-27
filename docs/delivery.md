# Delivery and access

The Python package serves the dashboard on a temporary IPv4 loopback port. Its browser session can read the measurements the user selected at startup. Keep the private link on this machine. Stopping the collector ends the session. Only the standalone app bundles a collector. None of these packages requires a NAS, a cloud account or a machine profile.

| Capability | Standalone Apple Silicon app | Browser with wheel | Lightweight Mac launcher with wheel | Required access |
|---|---|---|---|---|
| Overview, resource history in this session and compact layout | Default | Default | Default | Aggregate local counters |
| Pin to a display and Mac notifications | Menu | Unavailable | Menu | Pin changes the saved display. Notifications require an explicit system request. |
| Process detail, listeners and network adapters | Unavailable by default | Explicit flags | Explicit flags | Local process visibility and socket permissions vary by system. |
| Printer, sensor, inference and model report providers | Unavailable by default | Explicit flags | Explicit flags | Selected network services, profiles or report files only |
| Download observation, history and ledger reports | Unavailable by default | Explicit flags | Explicit flags | Read or write access to selected directories |
| Copy, download, supervision and ledger decisions | Separate terminal worker | Separate terminal worker | Separate terminal worker | Only an explicitly started worker can act on its selected job or files. |

The standalone bundle can also accept an external Python collector through the documented desktop launcher. That requires the wheel and follows the lightweight column. The dashboard never gains terminal job-control privileges. Selecting a panel with a missing provider shows setup guidance. Omit a flag when restarting to stop that collection. A trusted operator should review an explicit path, profile or port before enabling a provider.

The portable ledger records observations and acceptance history in a private local directory. It offers no independently signed NAS verification, background power-sensitive rereading or automated host-wide remediation. A successful checksum confirms the bytes checked against a specific reference only. No fleet or cross-device guarantees apply.

## Platform matrix

| Target | Qualification required |
|---|---|
| Apple Silicon macOS 13 or later | Test installed wheel, standalone client and lightweight launcher separately on the actual host. Repeat on a clean machine before public distribution. |
| Python 3.10 and later | The declared language floor does not certify every interpreter. Each private build record lists the tested pairs. |
| Intel Mac, Linux, Windows | Untested for this candidate. Mac sources and POSIX workers have platform-specific requirements. |
| Optional hardware | Test each provider with permission denied, unavailable and confirmed data before advertising support. |

Installation from a private wheelhouse can run entirely offline. Serving the dashboard requires loopback. External queries, integrations, network downloads and package retrieval require their own access. Installation and test outcomes belong with the exact artifact digest and runtime.
