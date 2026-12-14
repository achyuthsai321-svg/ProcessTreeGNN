# Sysmon stream scoring · research preview

## Windows launch

Extract the full release. With Python 3.12 and the Windows Python launcher installed, double-click Run_Sysmon.bat. It installs CPU dependencies in .venv if missing. Choose 1 to process two windows of generated XML. Choose 2 only on a computer where you have permission to read an existing Microsoft-Windows-Sysmon/Operational channel. The launcher neither installs Sysmon nor changes audit settings. Press Ctrl+C to end collection. The older Run_Monitor.bat remains a separate PID viewer.

In an activated project environment the equivalent commands are python live.py --demo and python live.py. Live mode listens only for future records. Quiet systems may take a long time to fill a window. The first score appears after 67 events. A partial window is discarded at shutdown. There is no persistent cursor, recovery of missed events or guarantee of lossless capture.

## What the output means

The terminal displays a model score, a comparison with the fixed 0.9427633881568909 SILRAD validation cutoff, and local compute time. A high score is a research observation. A low score does not establish safety. No files or processes are blocked, deleted or quarantined. Keep existing endpoint protection enabled.

The Windows adapter uses the native Windows Event Log pull subscription. It reads event XML in memory, selects process and parent identifiers and object proxies and discards the original XML. It retains only the current event window. It prints aggregate outputs locally and does not persist or upload raw records. Initial Python package installation may require network access.

The model was trained on encoded fields. Raw Sysmon fields cannot reconstruct the publisher's original FastText mapping. Live object feature values are set to zero and entity equality is used within each window. The live adapter and the RADAR adapter can group objects differently. Scores are uncalibrated under this change. No new accuracy claims follow from connecting a sensor.

## Evidence and open validation work

- The included XML demo and 17 automated tests passed on Linux CPU.
- The command python verify_stream.py path-to-RADAR-release.zip reads the same Zenodo archive as transfer.py. It replays 350,604 CSV records through the buffer and scorer with the RADAR field adapter. A final 60-event partial window is flushed for parity with the archived study. All 5,233 decisions matched, with a maximum score difference below 0.000001. See [stream check](study/stream-replay.json). The replay bypasses the Windows subscription and XML parsing.
- The frozen model flagged 40 of 500 positive RADAR windows and 76 of 4,733 negative windows. This is 8% recall on this archived transfer experiment. Do not interpret parity with that experiment as live detection validation.
- Before claiming live validation, independently verify subscription delivery, coverage, missing events, buffering, restarts and end-to-end latency on authorized Windows hosts. Check false alerts per host-hour on ordinary activity and measure recall and time to first alert using separately labelled, authorized recorded traces with independent execution identifiers. Preserve a blind holdout and agree on acceptance criteria before evaluation. No live malware execution is necessary for replay testing. No Windows host or independently labelled live feed was available for this release.

## References

[Microsoft Sysmon documentation](https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon) · [Windows Event Log subscriptions](https://learn.microsoft.com/en-us/windows/win32/wes/subscribing-to-events) · [RADAR data](https://doi.org/10.5281/zenodo.14564541)
