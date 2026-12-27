# Security and operations

Run the offline workflow in an isolated Python environment as a standard user. Use approved recorded telemetry. Never upload credentials, raw logs, process paths, memory dumps or private host identifiers to public issues. Share a minimal synthetic example and the version when reporting defects. For sensitive disclosures, contact the maintainers privately.

The strict workflow checks the published CSV digest, regenerates graph digests from source, checks IDs before opening graphs and limits decompressed graph reads. Numeric checkpoints use NumPy with pickle disabled. Use only trusted releases. Checksums stored alongside the code help detect corruption but do not authenticate a publisher.

## Release decision

Keep the classifier in offline research use. Do not use scores to isolate machines or terminate processes. The local PID viewer has no threat classifier. The experimental Sysmon reader uses the older study checkpoint and cannot recreate the training representation from raw events.

## Before a company pilot

- Agree with the SOC on tolerable false alerts per host-hour, required recall per execution and time to first alert. Freeze thresholds before blind evaluation.
- Obtain approved traces with independent host, session and family IDs. Separate groups before feature fitting. Include routine backups, updates and software installs. Measure benign workload false alerts and review individual cases.
- Test event loss, cursor persistence, restarts, backpressure, permissions and clock skew on Windows. Measure collector health, resource use and end-to-end latency during a multi-day soak.
- Document access controls, retention, incident ownership and rollback. For a failed pilot stop the collector, retain approved aggregate diagnostics and revert to the previous approved monitoring configuration.
- Confirm redistribution rights with project coauthors before assigning a software license. No new license is granted here.

Keep checkpoint databases, SQLite sidecars and local test logs under private/. See [the live guide](LIVE.md) for data handling and gap recovery.
