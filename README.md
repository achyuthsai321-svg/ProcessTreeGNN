# ProcessTreeGNN

**Windows monitoring update** · [Run the live check twice](LIVE.md) · [View CI](https://github.com/achyuthsai321-svg/ProcessTreeGNN/actions)

The experimental reader now saves partial 67-event windows and resumes from retained Sysmon records. Choose option 2 in Run_Sysmon.bat for live monitoring or option 3 for two controlled integration checks. Windows Server tests and Windows 11 client validation are tracked separately.

**Research release 0.5.0 · Windows event graph classification**

[Research report](ProcessTreeGNN-Report.html) · [Reproduction guide](VERIFY.md) · [Integrity audit](audit/integrity.json) · [Error analysis](audit/strict/errors.csv) · [Tests](audit/tests.txt) · [Deployment limits](SECURITY.md)

Open the downloaded HTML report locally. It contains the figures and evidence for the current release.

## Current results

The audit rebuilt 2,925 SILRAD graphs from 196,840 labelled events. Six windows had identical graphs with inconsistent labels across the group. We removed all six and excluded 456 later windows containing identifiers shared with earlier retained partitions. The retained 1,962 training, 201 validation and 300 test windows have no exact overlap in the three checked encoded GUID fields. Host and execution independence remain unknown.

| Classifier | Cutoff | Detected / 42 | False alarms / 258 | F1 | AUROC |
|---|---:|---:|---:|---:|---:|
| GNN | 0.5 | 29 | 51 | 0.475 | 0.858 |
| Boosting | 0.5 | 33 | 100 | 0.377 | 0.789 |
| GNN | Validation F1 | 20 | 37 | 0.404 | 0.858 |
| Boosting | Validation F1 | 42 | 227 | 0.270 | 0.789 |

The GNN's validation cutoff reduced false alarms by 14 and missed nine additional positives compared with 0.5. This trade-off and the limited evidence for generalization rule out autonomous use.

![Strict study curves and test confusion matrix](audit/strict/results.png)

Run `python -m unittest -v` after installing dependencies. See [VERIFY.md](VERIFY.md) for the strict training command. The [fresh earlier-protocol fit](audit/retrained/full42/metrics.json) and [strict fit](audit/strict/full42/metrics.json) use different test sets. The supplied manuscript used different source datasets. Its claimed accuracy remains unreproduced.

## Original 0.4 study and demos

The sections below describe the archived 478-window study. The Windows demo launchers still use the archived model. The strict checkpoint lives in audit/strict/full42.

**Can the relationships between Windows processes, files and modules help identify ransomware-associated activity?** ProcessTreeGNN turns groups of Sysmon events into graphs, then uses a graph neural network (GNN) to score each group. This cybersecurity research project compares that approach with gradient boosting and tests how well the same model works on a second dataset.

[Run the demos](#run-the-demos) · [Explore the results](#what-the-experiments-show) · [Read the research report](RESEARCH.md) · [Check the tests](study/tests.txt)

![A SILRAD window contains 67 or 68 events. The graph links a child process to a parent, a file and a module. Two rounds of message passing produce a window score.](docs/architecture.png)

> **Research release 0.4.0** · The model scores a window of events. It cannot identify which file or process is malicious. On the RADAR transfer test it missed 460 of 500 positive windows at the selected cutoff. Keep existing endpoint protection enabled.

## How a process tree becomes a graph

Imagine a parent process starts a child. The child loads a module and creates a file. A process tree shows who started whom. Adding the file and module lets the model also see which resources the child interacted with.

1. **Group the events.** The [SILRAD adapter](silrad.py) preserves the order of 196,840 records and divides them into 2,925 non-overlapping windows. A window is positive if it contains at least one event labelled ransomware-associated.
2. **Connect related activity.** The diagram shows three example edges. The child points to its parent and the module it used. The file points to the process that generated it. These arrows describe relationships, not the order of events. SILRAD provides encoded fields, so the adapter can only approximate the original identities.
3. **Learn from neighbours.** The [PyTorch model](model.py) encodes processes and artifacts separately. Across two layers it exchanges information in both directions, using different weights for different relationships.
4. **Score the window.** The model combines the mean, maximum and attention-weighted process representations. A classifier converts the combined representation into one score. Changing the decision threshold changes how many windows get flagged.

The network has **17,652,434 trainable parameters**. The [baseline](train.py) summarizes each graph with 981 statistical features. Both approaches use the same held-out windows.

## Run the demos

Download the [project ZIP](https://github.com/achyuthsai321-svg/ProcessTreeGNN/archive/refs/heads/main.zip) and extract it. On Windows, install 64-bit Python 3.12 with the Python launcher. The launchers create a local environment. Initial dependency installation and dataset downloads require internet access.

| What you want to see | How to start | What to expect |
|---|---|---|
| Saved results | Open `study/full42/report.html` locally | Compare three thresholds without installing Python |
| Trained model replay | `Run_Study.bat` → **1** | Recompute 478 scores and check them against the saved predictions |
| Local process activity | `Run_Monitor.bat` | Watch process counts and parent IDs refresh every three seconds |
| Simulated Sysmon stream | `Run_Sysmon.bat` → **1** | Score two windows of generated XML events |
| Persistent Windows reader | `Run_Sysmon.bat` → **2** | Read new events from an existing, readable Sysmon Operational channel |
| Complete study | `Run_Study.bat` → **2** | Train three initializations and two model variants, fit the baseline and evaluate transfer |

### Local process dashboard

![Process dashboard preview with simulated data showing 142 visible processes, 136 parent links, five starts and two exits.](docs/dashboard.png)

*The project’s HTML dashboard rendered with simulated process IDs and counts.* Each sample compares visible processes with the previous snapshot. The monitor keeps the latest 60 samples in `private/live`. It can miss short-lived processes. Press **Ctrl+C** in the terminal to stop it.

The **dashboard** shows operating system activity. The separate **Sysmon reader** builds a graph after every 67 new events and prints an experimental score. It takes no automatic action. [Recorded replay](study/stream-replay.json) matched all 5,233 offline decisions, including the mistakes. Windows 11 validation requires a local run. See [live setup and limitations](LIVE.md).

## What the experiments show

After removing four graphs that matched earlier partitions, the study retained **1,964 training, 479 validation and 478 test windows**. The [window manifest](study/windows.csv) records the boundaries, class labels and exclusions. The same host or execution may appear in several windows.

### The cutoff changes which events get flagged

![Raising the cutoff from 0.5 to 0.9428 reduced true positives from 40 to 4 and false positives from 80 to 20.](docs/thresholds.png)

For the included seed 42 checkpoint, raising the cutoff avoided **60 false alarms** while missing **36 additional positive windows**. The higher cutoff maximized F1 on validation data. It performed poorly when applied to the held-out data.

### Do graph connections help?

| Experiment | AUROC | Average precision | F1 at 0.5 |
|---|---:|---:|---:|
| [GNN · seed 42, included weights](study/full42/metrics.json) | 0.8675 | 0.2853 | 0.4762 |
| [GNN · seed 7](study/full7/metrics.json) | 0.9165 | 0.4328 | 0.5455 |
| [GNN · seed 99](study/full99/metrics.json) | 0.9093 | 0.4150 | 0.4211 |
| [Mean pooling in place of attention](study/no_attention/metrics.json) | 0.8823 | 0.3312 | 0.4727 |
| [No message passing](study/no_messages/metrics.json) | 0.5847 | 0.1131 | 0.2341 |
| [Gradient boosting](study/full42/metrics.json) | 0.7954 | 0.2899 | 0.2800 |

AUROC measures how well scores rank positive windows above negatives. F1 combines precision and recall at a chosen cutoff. With seed 42, removing message passing reduced AUROC from 0.8675 to 0.5847. Replacing attention with mean pooling slightly improved AUROC. Each component comparison used one seed, so the evidence for attention is inconclusive.

![Held-out ROC and precision-recall curves, confusion matrix at 0.5, training loss and validation model selection](study/results.png)

### Does the model transfer to another dataset?

The [RADAR experiment](study/full42/transfer.json) kept the seed 42 model and its validation cutoff fixed. On 350,604 archived events grouped into 5,233 windows, it flagged 40 of 500 positives and 76 of 4,733 negatives. **Recall fell to 8%.** RADAR uses different object fields and process identifiers, which limits the comparison.

This release uses [SILRAD](https://doi.org/10.5281/zenodo.17104902) and [RADAR](https://doi.org/10.5281/zenodo.14564541). The original manuscript’s REPROD/OpTC split and reported 99.375% accuracy have not been reproduced. The [earlier pilot](PILOT.md) shows how graph size alone could reveal which dataset a sample came from.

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

Use a fresh destination for every training run. The reproduction command downloads the published SILRAD and RADAR archives, builds graphs, runs five GNN training experiments and a baseline, produces reports and evaluates transfer. To run offline with local copies use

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
| [monitor.py](monitor.py), [live.py](live.py) | Process dashboard and experimental Sysmon reader |
| [PILOT.md](PILOT.md), [METHODS.md](METHODS.md), evidence/ | Original source pilot, reconstruction notes and separate pilot results |

Keep the two data adapters separate. The SILRAD weights accept the SILRAD schema only. The original train.py and score.py are for the earlier provenance schema. The two schemas use different feature meanings.

## Data and verification

The repository excludes raw logs, private monitoring output and credentials. The compact checkpoint is a numeric NumPy archive. Generated data should stay under private/. See [the report](RESEARCH.md) for dataset attribution, study limitations and the exact protocol. 
See [release checks](VERIFY.md) and [the 17 recorded test results](study/tests.txt).
