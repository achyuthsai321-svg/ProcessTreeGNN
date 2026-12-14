# Earlier source-classification pilot

A research implementation of heterogeneous provenance graph learning for a final-year cybersecurity project. It includes a local process monitor, graph importers, a PyTorch classifier and an evaluation pipeline.

**Research status** — The included experiment learns which dataset a graph came from. It does not establish ransomware detection accuracy. The paper's 99.375% result has not been reproduced. The live dashboard shows activity and does not block processes or issue malware verdicts.

## Start here

| Goal | Windows, Python 3.12 x64 |
|---|---|
| View a completed run | Open [evidence/seed42/report.html](evidence/seed42/report.html) locally in a browser |
| Monitor local processes | Double-click Run_Monitor.bat. Press Ctrl+C in the terminal to stop. |
| Reproduce the source pilot | Double-click Run_Pilot.bat. It installs CPU dependencies, tests the code, downloads verified text samples and trains both models. |

Extract everything first. Both launchers need the Windows Python launcher and internet for installation. Training is optional for the monitor. The monitor samples visible PID and parent PID relationships every three seconds. It keeps the latest 60 samples in private/live. It never reads file contents or command lines. It can miss short-lived processes and inaccessible processes. The last dashboard remains on disk after stopping. Check its timestamp.

## Reproduce from a terminal

Use Python 3.12 in a virtual environment. On Windows PowerShell enter these commands in the project root.

~~~powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest -v
.venv\Scripts\python.exe fetch.py
.venv\Scripts\python.exe data.py private/raw private/graphs
.venv\Scripts\python.exe train.py private/graphs private/run42 --pilot
.venv\Scripts\python.exe validate.py private/graphs evidence/seed42/manifest.csv
~~~

On Linux or macOS create the environment with python3.12 -m venv .venv and substitute .venv/bin/python for the Windows interpreter. On macOS install torch from the standard pip index. The commands below assume the virtual environment is active. Always use fresh output directories.

~~~bash
python train.py private/graphs private/run7 --pilot --seed 7
python train.py private/graphs private/run99 --pilot --seed 99
python evaluate.py evidence/seed42/predictions.csv private/recheck
python monitor.py --interval 3 --browser
~~~

The downloader uses HTTPS range requests for 12 DOT text files inside the 10.9 GB archive. It checks their SHA-256 hashes and the eCAR JSON checksum. It stops on changed content. If a network blocks ranges, use the 12 entries named in sources.json from the original ZIP and the linked sample as private/raw/ecar.jsonl. Do not add extra files to the pilot directory. No executable malware is required.

## Results and interpretation

The pilot used the twelve smallest DOT files by uncompressed size and a 10,000-record public eCAR snippet representing eight host-hour windows. The label means REPROD (1) or OpTC sample (0). The pilot sorts graph IDs per source, holds out the first two for testing and the next two for validation, and trains on the remaining 12. Host and sample groups stay within a single partition.

| Seed | GNN correct | GNN F1 | Boosting correct | Boosting F1 |
|---|---:|---:|---:|---:|
| [7](evidence/seed7/metrics.json) | 3/4 | 0.667 | 4/4 | 1.000 |
| [42](evidence/seed42/metrics.json) | 3/4 | 0.667 | 4/4 | 1.000 |
| [99](evidence/seed99/metrics.json) | 4/4 | 1.000 | 4/4 | 1.000 |

Each model uses its own validation F1 threshold. The same four test graphs appear in all three runs. These are repeated initializations, not twelve independent evaluations. Both models score zero F1 at the paper's 0.9961755276 threshold in all three runs. The JSON files also include 0.5 results, confusion counts, AUROC, AP, Brier score and log loss.

**Size bias** — REPROD has 23–93 nodes per sampled graph. OpTC has 356–720. A decision tree using only node count learns a 224.5 cutoff on the training set and identifies all four test sources. No claim of GNN superiority follows from this experiment.

## Components

- [data.py](data.py) handles a subset of SPADE DOT and eCAR JSON events. It aggregates event counts and timestamps, encodes attributes and exports compressed numeric graphs. See [methodology](METHODS.md) for assumptions.
- [model.py](model.py) implements separate encoders, typed message passing, bounded sampling, attention and graph classification.
- [train.py](train.py) trains a GNN and a histogram gradient boosting baseline. It saves the GNN state, scalers, manifest, history and both sets of probabilities. The baseline can be refitted from the manifest.
- [validate.py](validate.py) verifies graph digests and checks whether graph size predicts source.
- [monitor.py](monitor.py) displays local process activity. [score.py](score.py) handles inference on completed provenance graph windows. A PID snapshot alone lacks the file and event history used by this model.

### Continuous scoring of completed windows

~~~bash
python score.py private/run42 private/incoming private/scored --interval 3
~~~

Create private/incoming first. Place fully written numeric .json.gz graph files from data.py into it using an atomic rename and a unique name per window. The watcher reads each name once and writes a score with its task label. Remove the interval option to score a directory once. Stop polling with Ctrl+C. Use trusted locally trained checkpoints only. A pilot score estimates dataset origin. No live sensor-to-ransomware classifier is validated here.

## Before making a research claim

See [METHODS.md](METHODS.md) for the gap between this implementation and the paper, how to run a reviewed study, and remaining evidence requirements. The pilot excludes raw records, private activity, virtual environments and pilot checkpoints. Reproduce weights locally. Keep personal data and local runs under private/. Review any newly generated manifests before sharing.

## Data credits

- A. Gehani et al., [Ransomware Execution PROvenance Dataset, v1.0](https://doi.org/10.5281/zenodo.8123115), Zenodo, 2023.
- [FiveDirections OpTC public release and eCAR schema](https://github.com/FiveDirections/OpTC-data).
- [Public eCAR format sample](https://github.com/brbickel/ecar-challenge/blob/main/data.json). No ground-truth benign label is assumed for this excerpt.

Source data remain with their respective publishers. This repository includes derived aggregate evidence, public sample identifiers and checksums. No authorship or approval by the dataset publishers is implied.
