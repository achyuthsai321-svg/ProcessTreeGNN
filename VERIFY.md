# Release checks

The experiments ran on Linux CPU with Python 3.12.16, torch 2.15.0+cpu, NumPy 2.3.5, scikit-learn 1.8.0, psutil 7.2.2 and Matplotlib 3.10.8. These describe the test environment. The requirements allow compatible versions.

Verified locally

- All five neural fits and the baseline ran on the same retained partitions. The estimator code, reports, transfer evaluation, weight packing, replay and plots ran individually.
- A fresh download of the SILRAD release passed the dataset checksum. The replay using the compact checkpoint matched all 478 retained test scores to within 0.000001.
- RADAR release archive SHA-256 was checked. The raw imbalanced 10 percent CSV was scored using the frozen seed 42 model.
- The CPU unit tests exercise typed relationships, leakage checks, batching, labels and recomputation of metrics. See study/tests.txt.
- The process dashboard was checked locally. No raw logs or activity snapshots belong in the GitHub repository.

Not verified in this environment

- Windows launchers, hosted GitHub Actions, GPU training, long-duration monitoring, the entire reproduction wrapper in one invocation, and real-time threat detection.
- Independent execution identities or exact replication of the unavailable original REPROD and OpTC split.

## GitHub upload

Extract the release into a clean folder. Review study/, README.md and RESEARCH.md. Commit the contents of that folder, including .github/workflows/checks.yml and .gitignore. GitHub Desktop can add the complete folder. Do not commit private/, .venv/, logs or downloaded archives. For an existing repository review the changes before replacing existing files. The weights.npz file under study/full42 is intentional. The workflow runs tests on pushes and pull requests without downloading the datasets. GitHub previews the Markdown and PNG files. Open HTML reports locally.

Suggested release tag is v0.4.0. A suitable repository description is “Heterogeneous GNN research on labelled Sysmon event windows with reproducible baselines, ablations, transfer testing and a read-only process monitor.”
