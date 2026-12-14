# ProcessTreeGNN

## Experimental Sysmon stream scoring

Open Run_Sysmon.bat on Windows. Choose 1 for simulated event XML or 2 for the read-only local Sysmon subscription. [Setup, evidence and limitations](LIVE.md). The Windows subscription is unverified. Recorded replay matches offline decisions, including the missed positives. This is not endpoint protection.

A PyTorch research project for classifying ransomware-associated activity in labelled Windows event windows. It includes a local process dashboard, a replayable trained model and a reproducible comparison with gradient boosting.

**Status · research release 0.4.0**  
This is a new experiment on SILRAD with a transfer test on RADAR. The original paper's REPROD/OpTC split and 99.375% accuracy have not been reproduced. The supplied model misses many positive windows and is unsuitable for endpoint protection.

[Research report](RESEARCH.md) · [Results](study/full42/metrics.json) · [Window manifest](study/windows.csv) · [Transfer test](study/full42/transfer.json) · [Tests](study/tests.txt)

![ROC, precision-recall, confusion counts and model selection](study/results.png)

## What ran

- All 196,840 SILRAD records became 2,925 consecutive event windows. Four repeated graphs were excluded from later splits, leaving 1,964 training, 479 validation and 478 test windows.
- Three full model initializations, two component ablations and a 981-feature boosting baseline were evaluated. Every run used the same test windows.
- The default seed 42 GNN caught 40 of 48 positive windows at 0.5, with 80 false positives. At the validation-selected cutoff it caught 4 of 48 with 20 false positives. The model is sensitive to threshold choice.
- The same validation cutoff detected only 40 of 500 positive RADAR windows. These are window-level results on archived logs. A positive label means at least one event in the window was labelled ransomware-associated.

## Windows quick start

Extract the entire ZIP. Install 64-bit Python 3.12 with the Python launcher. Only the first setup and dataset downloads require a connection if the required files are already cached locally.

| Action | File |
|---|---|
| Inspect results without installing Python | Open study/full42/report.html or study/results.png |
| Replay the included checkpoint | Double-click Run_Study.bat and select 1 |
| Retrain the complete labelled study | Double-click Run_Study.bat and select 2 |
| View live PID and parent PID activity | Double-click Run_Monitor.bat. Press Ctrl+C to stop. |
| Reproduce the earlier 20-graph dataset-origin experiment | Run_Pilot.bat |

The monitor refreshes every three seconds. It tracks visible processes and their parents, starts and exits. It can miss short-lived processes. It stores the latest 60 snapshots under private/live. No command lines, file contents, network listener or automatic response. PID snapshots lack the Sysmon features required for the classifier. The replay and the dashboard are separate demonstrations.

## Terminal setup

From the repository root on Windows PowerShell

~~~powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest -v
.venv\Scripts\python.exe replay.py
~~~

On Linux, run python3.12 -m venv .venv and source .venv/bin/activate. Then use python in place of the Windows interpreter above. From an activated environment run any of the following independently.

~~~bash
python monitor.py --browser
python replay.py --delay 0.1
python reproduce.py private/study01
python figures.py study
~~~

Use a fresh destination for every training run. The reproduction command downloads the published SILRAD and RADAR archives, builds graphs, fits five GNN variants and a baseline, produces reports and evaluates transfer. To run offline with local copies use

~~~bash
python reproduce.py private/study02 --csv fasttext-all-nofamily.csv --radar RADAR-release.zip
~~~

The CSV must match the original SILRAD file bytes. The RADAR ZIP must be the Zenodo 14564541 release. Use --skip-transfer to omit RADAR. A first replay downloads SILRAD and later runs reuse private/silrad. If a download is interrupted use a fresh --folder path. Reproduction scores may vary by CPU and PyTorch version.

## Code and evidence

| Path | Purpose |
|---|---|
| silrad.py, model.py, benchmark.py | Window adapter, GNN and training |
| report.py, evaluate.py, figures.py | Metrics, plots, resampling and timing |
| transfer.py | Cross-dataset check with fixed seed 42 weights |
| weights.py, replay.py | Compact numeric weights and held-out replay |
| study/full42 | Checkpoint, scale values, test scores and transfer evidence |
| study/full7, study/full99 | Repeat runs |
| study/no_attention, study/no_messages | Ablation evidence |
| monitor.py | Read-only host activity |
| [PILOT.md](PILOT.md), [METHODS.md](METHODS.md), evidence/ | Original source pilot, reconstruction notes and separate pilot results |

Keep the two data adapters separate. The SILRAD weights accept the SILRAD schema only. The original train.py and score.py are for the earlier provenance schema. The two schemas use different feature meanings.

## Publication and data

No raw logs, local monitoring output or credentials are included. The compact checkpoint is a numeric NumPy archive. Generated data should stay under private/. See [the report](RESEARCH.md) for dataset attribution, study limitations and the exact protocol. Confirm authorship, permissions and the software license with your project team before assigning a license.
See [release checks and GitHub upload notes](VERIFY.md).
