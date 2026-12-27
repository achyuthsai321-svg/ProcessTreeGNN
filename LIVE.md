# Windows Sysmon monitoring and restart recovery

## Submission demo on Windows 11

Use a machine where you have permission to read the existing [Sysmon Operational log](https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon). The launcher does not install Sysmon or change its policy. Verify the service is recording process creations with PowerShell.

```powershell
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational';Id=1} -MaxEvents 1 | Select-Object Id,RecordId,TimeCreated
```

1. Extract the repository and install 64-bit Python 3.12 with the launcher. Open Run_Sysmon.bat. Option 1 scores generated XML, option 2 starts the persistent live reader, and option 3 runs two Windows checks. The first setup needs internet.
2. For option 2, look for a fresh UTC heartbeat every ten seconds. The numbers show the last committed record, pending events and completed windows. A heartbeat alone shows that polling runs. Confirm the record number increases as applications open.
3. Press Ctrl+C with a partial window. Open an ordinary application while the reader is stopped. Restart option 2 in the same project directory. It reopens the same checkpoint and catches up on retained records. At 67 events it prints process, artifact and edge counts, a score and the last record number. Compute time excludes polling and waiting for events.
4. For option 3, close other demos first. The integration check creates temporary state, reads live events, closes the database, runs harmless whoami.exe processes and resumes. The check creates 152 short-lived processes per pass. It requires Sysmon Event 1 enabled for the process, PID and parent PID. Review local logs in private/windows-check-1.txt and private/windows-check-2.txt. Check the OS build and both OK lines. Generated XML alone does not count as a Windows test.

## What recovery guarantees

On first use the newest retained record becomes the anchor. Existing history is skipped. Subsequent polls request the anchor and up to 256 newer records in ascending order through the native Windows Event Log API. Each committed event advances the SQLite cursor and stores the partial window atomically. The last 1,000 complete scores are retained in the scores table. A crash after commit may suppress a console line. Inspect the stored result by last_record. Run only one reader per state file.

A changed anchor, missing record, access failure or log clearance stops collection. Records already overwritten by Windows cannot be reconstructed. Preserve the old database and check channel retention before choosing a new state path. A new file starts at the current end and leaves the gap unresolved.

```powershell
.venv\Scripts\python.exe live.py --once
.venv\Scripts\python.exe live.py --state private/new-session.sqlite3
```

Keep the database and any journal files private. The default is private/sysmon.sqlite3. Selected fields are pseudonymized with a keyed digest for within-window equality. The key is stored locally alongside state, so this is not encryption. Keep the directory access restricted. Raw XML, executable names and command lines are not written by the reader. The checkpoint is bound to the host name, adapter version and archived model files.

## Interpretation

The stream uses study/full42 and its fixed validation cutoff. Raw object values cannot recreate SILRAD's encoded numerical features. Scores are experimental. No blocking or quarantine occurs. The controlled check groups only verified child process creation records for the known benign workload. Its flags measure false alerts on that narrow workload only. Mixed background events are unlabelled and excluded from that estimate. Do not infer a general false positive rate, ransomware recall or continuous availability. The earlier RADAR replay in study/stream-replay.json concerns archived events only.

GitHub's windows-2025 runner uses Windows Server. The workflow downloads Microsoft's signed Sysmon package on the temporary machine and repeats the integration check. A Windows 11 client still needs its own run.

### Initial Windows Server observation

The [first instrumented run](https://github.com/achyuthsai321-svg/ProcessTreeGNN/actions/runs/52114825385/job/161145892903) recovered 302 records and scored four full windows before a temporary database cleanup failure. Both isolated 67-event process-creation windows exceeded the archived cutoff. Repeated launches by a single parent produce an unusual graph and expose a serious false-alarm risk. The cleanup fix keeps the database open only until the reader closes. Subsequent CI logs record each repeat separately. No threshold was changed based on these results.
