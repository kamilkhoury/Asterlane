# Security and privacy

## Desktop

The Mac application has a native command bridge. It can inspect jobs, read approved folders, initiate device discovery, manage selected work and maintain private records. Review operating system permissions and policy settings before enabling automation. The desktop does not expose its native commands to the web companion. Use the private self-test for validation on a machine doing active work. See [scope and upgrade safety](docs/delivery.md).

## Browser companion

Run as an ordinary user on a trusted computer. The server binds an ephemeral IPv4 loopback port. Do not forward this port or publish the launch link. The private link contains a random single-session credential. The page removes the fragment from its address and sends the credential in an authorization header. The server rejects foreign hosts and origins and marks responses as non-cacheable.

Browser expansion, terminal scrollback, local process inspection and extensions can expose a launch link or measurements. A local account with control over your browser or process is outside this protection boundary. Use a trusted browser profile. Stop the process immediately if a link is disclosed. Restart to obtain an unrelated credential.

The browser companion reads aggregate local counters by default. Process monitoring requires a launch option. It adds process names, numeric identifiers, resident memory and CPU use. It does not request process arguments, file contents or connection destinations. The dashboard does not issue process-control commands. It does not scan nearby devices.

## Reporting a problem

Sign in to GitHub and [report a vulnerability privately](https://github.com/kamilkhoury/Asterlane/security/advisories/new). If it is unavailable, keep the details offline. You may request a private channel in an issue without including any details of the problem. Include the package version, operating system and expected behavior. Remove launch links, authorization headers, process names and personal data. Do not post sensitive reports in public issues.

## Optional capabilities

Keep the dashboard separate from terminal workers. It has no endpoint for starting work, changing priorities or acknowledging a destructive operation. Run terminal tools as an ordinary user with private directories. Do not choose shared or untrusted paths for reports, downloads, job state or history. Local file checks reduce accidental crossovers but cannot defend against an account that controls this process or replaces its code.

Optional network and printer providers reveal local addresses, names and service metadata. Bonjour advertisements are untrusted claims. Never infer identity or wireless association solely from a name, service or vendor. Do not grant additional privileges just to increase socket coverage.

Only select a local inference endpoint you trust. The monitor does not authenticate the process listening there. The separate advice command transmits a fixed category prompt without system data. A responding endpoint does not prove a model is loaded, available or safe.

Observation of file growth does not prove completion. A session fingerprint cannot establish publisher authenticity. Keep independent backups and trusted publisher checksums. Pausing a job can block other work that depends on it. Killing a job can lose data.

The optional integrity ledger stores absolute paths locally. Its private directory is not an independent trust anchor. A user who controls the directory may also modify its records. For stronger accountability retain an independent protected copy. Never accept an unexplained change just to clear a notice.

The optional downloader contacts the HTTPS host selected on the command line. Choose only trusted, public file URLs without secrets. A correct digest confirms agreement with the supplied value. It cannot establish who supplied it. The transfer and supervision commands are terminal-only tools. No browser request can invoke them.

The desktop launcher checks version, build, signature and identifier. An ad hoc signature does not authenticate the publisher. Build the client from trusted source and protect its parent folder. Never distribute an active session URL. Pairing files grant access to external hardware. Use only a trusted profile and revoke unwanted credentials at the controller. The browser cannot initiate controller writes.

Keep the admission journal and pairing material in separate owner-only local directories. Only trusted participants should have write access to a scheduling pool. Its group key establishes group membership, not individual attribution. Do not authorize interpreters, input files or application bundles writable by untrusted accounts. The terminal controller checks process identity again after confirmation. Name-based protection cannot identify every sensitive job. Review the target and save active work before authorizing any signal.
