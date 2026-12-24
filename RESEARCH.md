> Historical 0.4 experiment. See [the current release](README.md) for the stricter split and retraining.

# ProcessTreeGNN for ransomware-associated event-window classification

**Revised experiment and results · December 2026**

This report documents a separate reconstruction. It supersedes the numerical claims from the original manuscript for this code release. The supplied PDF remains unchanged. The original 857 REPROD identifiers, 2,068 OpTC windows, trained weights and split manifest were unavailable. Matching the number of graphs cannot establish that two experiments are equivalent.

## Abstract

We evaluated a heterogeneous graph neural network on 196,840 labelled Sysmon events from SILRAD. We constructed 2,925 consecutive event windows and excluded four repeated graphs from later partitions. Across three initializations, test AUROC ranged from 0.867 to 0.917. F1 at each model's validation-selected threshold ranged from 0.111 to 0.580. A histogram gradient boosting classifier achieved 0.795 AUROC and 0.358 F1. When the seed 42 graph model was transferred to the RADAR dataset with its cutoff unchanged, it detected 40 of 500 positive windows. These findings indicate that ranking performance alone does not establish a reliable operating threshold.

## Research question

Can graph message passing improve the ranking of ransomware-associated windows, and how well do decisions transfer across data collections? The earlier pilot could separate the smallest REPROD samples from OpTC windows using node count alone. To reduce that confound, the main study uses both labels from a single collection.

## Data and split

SILRAD v1 contains 20,710 events labelled ransomware and 176,130 labelled goodware. We preserved the published row order. For zero-based window i we used the half-open interval from floor(i × 196840 / 2925) to floor((i+1) × 196840 / 2925). This yields windows of 67 or 68 events, chosen to retain the paper's total graph count. These boundaries do not represent elapsed seconds or separate executions. At least one positive event makes a window positive. Labels and identities of the partitions are excluded from the graph features.

| Partition | Planned | Removed | Negative | Positive | Evaluated or trained |
|---|---:|---:|---:|---:|---:|
| Training | 1,964 | 0 | 1,784 | 180 | 1,964 |
| Validation | 481 | 2 | 368 | 111 | 479 |
| Test | 480 | 2 | 430 | 48 | 478 |

The [manifest](study/windows.csv) gives original offsets and graph digests. SHA-256 over the ordered numeric graph representation found four exact matches to earlier partitions. These were removed before model selection or testing. There were 2,920 distinct graph hashes overall. One further within-partition repeat was retained. A repeated graph carried different labels in different windows, illustrating lost information. This check does not detect all isomorphic graphs or prevent an execution spanning adjacent windows. Partition-local group IDs are bookkeeping blocks, not verified host identifiers. The dataset is stitched, so an execution-disjoint or host-disjoint evaluation cannot be inferred.

## Graph representation

The release contains FastText-encoded fields rather than raw identifiers. The adapter uses equality of encoded process GUID values within each window as a proxy for identity. The value -0.025142908 is treated as missing. Missing process keys receive event-local identities. Code 1 links to a parent where present. Codes 8 and 10 link to target processes where available. Other events create typed object proxies from the event code and the first available TargetObject, ImageLoaded or TargetImage field. A missing target yields an event-type proxy. Codes 11, 12, 13, 15, 17 and 23 use the object-to-process direction. Other proxy events use process-to-object edges. Neither proxy direction proves causality. Position within the window substitutes for unavailable timestamps.

Inputs include in/out degree and sums of log-transformed multiplicities. Object nodes also carry an encoded field value. Token bags use a process placeholder or an event-derived token. Event code 255 maps to category 127 in the artifact class table and retains its distinct event token. The fourth artifact-to-artifact relation is supported by the network but unavailable in these windows. The release cannot recover an exact process tree. Numeric embeddings supplied by the dataset publisher may incorporate corpus-wide information. Our node standardization uses training rows only.

## Training protocol

The reconstructed [network](model.py) has 17,652,434 trainable parameters, separate process and artifact encoders, two 128-dimensional relation-aware layers, reverse messages and mean, max and attention pooling. See [architecture choices](METHODS.md) for inferred vocabulary sizes. Equal parameter counts do not imply identical models. We batched disjoint graphs with separate per-graph readout, using batches of up to 128 on CPU. AdamW used a constant 0.0003 learning rate, weight decay 0.0001 and gradient clipping at 1.0. Training used class-balanced binary cross entropy, a maximum of 20 epochs and early stopping after four epochs without improved validation average precision. This differs from the original GPU schedule.

Boosting used 981 graph statistics, class weighting, 15 leaves, at least 15 observations per leaf and learning rate 0.05. Validation average precision selected 50 iterations from 50 through 300 in steps of 50. The validation decision rule maximizes F1 with ties resolved toward the smallest candidate threshold. Test labels played no role in fitting or cutoff selection. All runs share the same test set.

## Results

| Model | Epoch | AUROC | Average precision | F1 at 0.5 | Selected cutoff | F1 at selected cutoff |
|---|---:|---:|---:|---:|---:|---:|
| GNN, seed 42 | 4 | 0.8675 | 0.2853 | 0.4762 | 0.9428 | 0.1111 |
| GNN, seed 7 | 18 | 0.9165 | 0.4328 | 0.5455 | 0.6334 | 0.5802 |
| GNN, seed 99 | 13 | 0.9093 | 0.4150 | 0.4211 | 0.4042 | 0.4715 |
| No attention, seed 42 | 10 | 0.8823 | 0.3312 | 0.4727 | 0.8372 | 0.3333 |
| No message passing, seed 42 | 2 | 0.5847 | 0.1131 | 0.2341 | 0.5890 | 0.2546 |
| Boosting | — | 0.7954 | 0.2899 | 0.2800 | 0.6127 | 0.3576 |

![Held-out ranking curves, counts and training history](study/results.png)

Seed 42 was retained for replay and transfer rather than selecting an initialization by test performance. At 0.5 it produced 40 true positives, 80 false positives, 350 true negatives and 8 false negatives. At the validation-selected cutoff these counts were 4, 20, 410 and 44. The positive fraction changed from 111/479 in validation to 48/478 in testing. A classifier predicting only negatives would reach 89.96% accuracy with zero recall. Accuracy alone is misleading here.

The no-attention experiment replaces attention with mean pooling. It modestly increased AUROC for seed 42. Removing propagation lowered AUROC considerably. The latter variant has very limited information since process features are primarily structural. Each ablation used one seed, so the differences do not establish a universal benefit. Three initializations are not three independent datasets. The full threshold comparisons, including the paper cutoff, are in each run's metrics.json.

## Sensitivity and timing

A descriptive block bootstrap resampled consecutive retained test blocks 2,000 times. For blocks of 32 windows the 2.5th and 97.5th percentiles of F1 were 0 and 0.231 at the seed 42 validation cutoff. This is a sensitivity check, not a population confidence guarantee. See [block sizes 16, 32 and 64](study/full42/sensitivity.json).

After ten warm-up windows, median CPU tensor conversion plus inference took 1.55 ms per window and the 95th percentile was 2.18 ms across 478 windows. Timing excludes collection, waiting for 67–68 events, graph building, disk access and alert delivery. Live detection latency remains unmeasured.

## Transfer to RADAR

The frozen seed 42 model scored all 350,604 rows of RADAR's raw Dataset-imbalanced-10.csv, in order, in 5,233 windows of up to 67 events including the final short window. Labels again use any positive event. The adapter substitutes process executable equality for unavailable GUIDs and maps registry and file fields to object proxies. The unavailable numeric FastText object value is set to zero. No model fit, standardization fit or threshold optimization used RADAR.

At cutoff 0.942763 the model produced 40 true positives, 460 false negatives, 76 false positives and 4,657 true negatives. AUROC was 0.7574, average precision 0.2171, recall 0.0800 and F1 0.1299. This is a stress test under a changed schema. The two releases share researchers and potentially related collection procedures. Independent hosts, families and executions cannot be guaranteed. These results do not support autonomous detection or response.

## Reproduction and references

The [README](README.md) contains reproduction commands. Predictions, selection histories, plots and the compact seed 42 checkpoint are under study/. The numeric checkpoint retains supported embedding rows and initializes unused rows to zero. It is specific to the labelled adapter and intended for inference. The maximum difference in replay across all 478 scores was below 0.000001.

1. J. Ispahany, M. R. Islam, M. A. Khan and M. Z. Islam, [A Sysmon Incremental Learning System for Ransomware Analysis and Detection](https://arxiv.org/abs/2501.01089), 2025. [SILRAD v1, Zenodo](https://doi.org/10.5281/zenodo.17104902), CC BY 4.0. Derived window labels, numeric features and results were produced for this study.
2. J. Ispahany et al., [RADAR data release](https://doi.org/10.5281/zenodo.14564541), 2024. The present study transforms raw logs into window graphs for transfer evaluation.
3. A. Gehani et al., [Ransomware Execution PROvenance Dataset](https://doi.org/10.5281/zenodo.8123115), 2023. Earlier pilot only.
4. FiveDirections, [DARPA OpTC public data and schema](https://github.com/FiveDirections/OpTC-data). Earlier pilot used the [eCAR excerpt](https://github.com/brbickel/ecar-challenge/blob/main/data.json).
5. W. L. Hamilton, R. Ying and J. Leskovec, [Inductive Representation Learning on Large Graphs](https://arxiv.org/abs/1706.02216), 2017.
