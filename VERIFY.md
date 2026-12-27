# Reproducing the 0.5.0 research audit

Use the repository root and Python 3.12 on Linux x86-64. The version file pins direct dependencies for this CPU run. Hardware, thread scheduling and library builds may affect fitted scores.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-audit.txt
python -m unittest -v
python live.py --demo
python monitor.py --count 2 --interval 1
```

Download [the publisher's SILRAD archive](https://github.com/JamilIsp/SILRAD-dataset) and extract fasttext-all-nofamily.csv under private/. The audit checks its SHA-256 against silrad.py. For a new run choose a fresh output path.

```bash
python run_audit.py private/fasttext-all-nofamily.csv private/run01
```

The command rebuilds all 2,925 graphs, checks labels against source, removes repeated hashes and overlapping proxy identifiers, fits boosting and the seed 42 network, exports charts and errors, then replays the compact checkpoint. Compare private/run01/audit with audit/. The released evidence was made by running these stages individually. For an inexpensive replay of the supplied strict checkpoint after creating strict_graphs use

```bash
python replay.py --folder private/run01/strict_graphs --model-dir audit/strict/full42 --out private/check.csv
```

The original Windows launchers and reproduce.py retain the v0.4 protocol. The strict experiment has its own entry point. Do not combine metrics, scalers or checkpoints across protocols.

## Publication

Extract into a clean folder. README.md, .github and the Python files belong directly at the repository root. Review the diff on a branch before merging. Keep private/, .venv/, raw data and model.pt out of Git. The compact weights under study/ and audit/ are intentional. The remote repository has not been edited. See LIVE.md for Windows integration checks. Continuous service operation remains unverified.
