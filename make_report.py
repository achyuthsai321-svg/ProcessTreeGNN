"""Build a portable, offline report from the released experiment evidence."""
import base64
import json
from pathlib import Path

root = Path(__file__).resolve().parent
folder = root / "audit/strict"
read = lambda path: json.loads(path.read_text())
metrics = read(folder / "full42/metrics.json")["results"]
gnn, selected, _, base, adjusted, _ = metrics
hist = read(folder / "full42/run.json")
prior = read(root / "audit/retrained/full42/metrics.json")["results"][1]
errors = read(folder / "error_summary.json")
png = base64.b64encode((folder / "results.png").read_bytes()).decode()
table = ""
for r in [gnn, selected, base, adjusted]:
    name = "GNN" if r["model"]=="gnn" else "Boosting"
    table += f'<tr><td>{name}</td><td>{r["threshold"]:.5f}</td>'
    table += ''.join(f'<td>{r[k]}</td>' for k in ["TN","FP","FN","TP"])
    table += ''.join(f'<td>{r[k]:.3f}</td>' for k in ["precision","recall","F1","AUROC","AP"])
    table += '</tr>'
def med(outcome):
    values = next(x["median_process_artifact_edge"] for x in errors
                  if x["model"]=="gnn" and x["rule"]=="Default" and x["outcome"]==outcome)
    return " / ".join(f"{n:g}" for n in values) if values else "unavailable"

html = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ProcessTreeGNN | Research evaluation</title>
<style>
body{{font:17px/1.55 system-ui;color:#153147;max-width:970px;margin:4% auto;padding:0 4%}}
h1{{font-size:clamp(30px,5vw,49px);line-height:1.1;margin:.3em 0}}h2{{margin:1.5em 0 .4em}}
strong,a,small{{color:#026962}}small{{letter-spacing:.08em;font-weight:bold}}
aside{{padding:18px;background:#eaf6f3;border-left:4px solid #087e71}}
div{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}}
td,th{{text-align:right;padding:10px 6px;border-bottom:1px solid #bfd2db}}td:first-child{{text-align:left}}
th{{background:#183950;color:white}}img{{width:100%;display:block;margin-top:1em}}
@media print{{body{{font-size:11pt}}img{{max-height:88vh;object-fit:contain}}table,img,aside{{break-inside:avoid}}h2{{break-after:avoid}}}}
</style>
<small>B.TECH · COMPUTER SCIENCE AND ENGINEERING (CYBER SECURITY) · DECEMBER 2026</small>
<h1>ProcessTreeGNN</h1>
<p>Ransomware-associated activity classification in Windows event graphs · Research evaluation 0.5.0</p>
<aside><strong>Release decision</strong><br>Suitable for a supervised offline demonstration. At its validation-selected threshold the network identified {selected['TP']} of 42 positive windows and flagged {selected['FP']} of 258 negatives. Live deployment remains unvalidated.</aside>
<h2>Research question and method</h2>
<p>Can relationships between processes and system objects distinguish labelled activity when exact encoded process identifiers are separated across partitions? We divided 196,840 SILRAD records in published order into 2,925 windows of 67 or 68 events. One positive event makes a window positive. A score applies to the whole window. It cannot establish which executable caused an incident.</p>
<p>The network has 17,652,434 parameters. Separate process and artifact encoders feed two 128-dimensional layers with forward and reverse relation channels. Mean, maximum and attention pooling feed a 384 → 256 → 64 → 1 classifier. SILRAD supplies three of four supported relation types. Encoded identifiers approximate identity and event positions approximate time. The original manuscript’s 857 REPROD samples and 2,068 OpTC windows lack an available exact selection manifest. Its reported 99.375% accuracy remains unreproduced. Dataset origin also defines candidate class in that experiment.</p>
<h2>Integrity audit</h2>
<p>We verified the CSV checksum and regenerated each graph. Six windows shared a digest with conflicting labels across the group. We excluded all six. We then excluded 456 later windows sharing a nonmissing encoded process, parent or target identifier with any retained earlier partition. Pairwise overlap counts fell from 43, 1 and 20 to zero for train–validation, train–test and validation–test respectively. The rule uses no class information. It accesses graph equality across the dataset, making this a retrospective analysis.</p>
<p>Training retained 179 positives in 1,962 windows. Validation retained 102 in 201 and testing retained 42 in 300. This change in prevalence and the loss of many benign windows limit generalization. Different encoded values can still describe related activity. The source cannot prove host, execution or family independence.</p>
<h2>Held-out performance</h2>
<p>Seed 42 used class-weighted binary cross-entropy, AdamW at 0.0003, batches of up to 128 and a maximum of 20 epochs. Validation average precision selected epoch {hist['selected_epoch']} and {read(folder/'baseline.json')['iterations']} boosting iterations on 981 graph features. Scaling used training data only. Each model is shown at 0.5 and at its own validation F1 maximum. AP means average precision.</p>
<div><table><tr><th>Model</th><th>Cutoff</th><th>TN</th><th>FP</th><th>FN</th><th>TP</th><th>Precision</th><th>Recall</th><th>F1</th><th>AUROC</th><th>AP</th></tr>{table}</table></div>
<p>At the selected cutoff, {selected['FN']} positive windows were missed. Predicting every window negative would achieve 86% accuracy with zero recall. Evaluating recall alongside the false alarm count makes the operational cost visible.</p>
<img alt="Strict test ROC, precision-recall, confusion counts and training history" src="data:image/png;base64,{png}">
<h2>False alarms and robustness</h2>
<p>At 0.5 the GNN produced {gnn['FP']} false alerts. Median counts of processes / artifacts / edges were {med('FP')} in false positives and {med('TN')} in true negatives. These summaries describe graph structure only. Encoded records cannot identify the benign application responsible. The release includes window-level errors for review.</p>
<p>On the earlier 478-window split, fresh training reached {prior['F1']:.3f} F1 at its selected threshold. The archived model had 0.111 F1. The same seed selected different checkpoints across environments. The stricter split changes both the fitted model and the test population, so differences cannot be attributed solely to leakage removal. All experiments reuse a previously studied collection.</p>
<p>The archived checkpoint identified only 40 of 500 positives on RADAR. The stricter checkpoint has no independent transfer result. Before deployment, collect authorized traces with verified host and execution groups, freeze a cutoff and measure false alarms per host-hour, time to alert, event loss, restart recovery and sustained Windows operation on an untouched evaluation set.</p>
<h2>Sources and reproduction</h2>
<p>S. Lakshmi Narayana, V. Achyuth Sai and A. Kaliappan, <i>ProcessTreeGNN for Ransomware-Associated Activity Classification</i>, supplied manuscript, sections III–VI. See also the
<a href="https://doi.org/10.5281/zenodo.17104902">SILRAD data release (J. Ispahany, CC BY 4.0)</a>,
<a href="https://doi.org/10.5281/zenodo.14564541">RADAR</a>,
<a href="https://doi.org/10.5281/zenodo.8123115">REPROD</a> and
<a href="https://github.com/FiveDirections/OpTC-data">OpTC</a>. Derived windows and scores are project outputs. See VERIFY.md in the project for commands and audit/ for manifests, predictions and model weights.</p></html>"""
(root / "ProcessTreeGNN-Report.html").write_text(html, encoding="utf8")
