"""Reproducible held-out evaluation for StaleMate."""
from __future__ import annotations
import argparse, csv, json, shutil, tempfile
from pathlib import Path
from typing import Any
from stalemate.baseline import identifiers_from_changes, index_markdown_sections, search_sections
from stalemate.change_extractor import compare_snapshots
from stalemate.cli import compare_json_snapshots
from stalemate.hybrid import run_hybrid
from stalemate.report import build_evidence_report
from stalemate.retrieval import retrieve_changes

DEFAULT_THRESHOLD = 0.15

def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read {path}: {exc}") from exc

def load_split(testbed: Path) -> tuple[list[str], list[str]]:
    split = read_json(testbed / "split.json")
    if not isinstance(split, dict):
        raise ValueError("split.json must contain an object")
    dev, held = split.get("development"), split.get("held_out")
    if not isinstance(dev, list) or not isinstance(held, list):
        raise ValueError("split.json must contain development and held_out lists")
    if any(not isinstance(x, str) or not x for x in dev + held):
        raise ValueError("Split entries must be non-empty case IDs")
    if len(set(dev)) != len(dev) or len(set(held)) != len(held) or set(dev) & set(held):
        raise ValueError("Split contains duplicate or overlapping case IDs")
    cases = {p.name for p in (testbed / "cases").iterdir() if p.is_dir()}
    if set(dev) | set(held) != cases:
        raise ValueError("Development and held-out splits must cover every case exactly once")
    if len(dev) != 8 or len(held) != 7:
        raise ValueError(f"Expected 8 development and 7 held-out cases; found {len(dev)} and {len(held)}")
    return dev, held

def rates(c: dict[str, int]) -> dict[str, float]:
    tp, fp, fn, tn = (c[k] for k in ("tp", "fp", "fn", "tn"))
    total = tp + fp + fn + tn
    return {"precision": tp/(tp+fp) if tp+fp else 0.0,
            "recall": tp/(tp+fn) if tp+fn else 0.0,
            "false_positive_rate": fp/(fp+tn) if fp+tn else 0.0,
            "accuracy": (tp+tn)/total if total else 0.0}

def confusion(predicted: set[str], actual: set[str], universe: set[str]) -> dict[str, int]:
    if not predicted <= universe or not actual <= universe:
        raise ValueError("Predictions or labels contain sections outside the fixed universe")
    return {"tp":len(predicted & actual), "fp":len(predicted-actual),
            "fn":len(actual-predicted), "tn":len(universe-(predicted|actual))}

def section_metrics(preds: dict[str,set[str]], truth: dict[str,set[str]], universe: set[str]) -> dict[str,Any]:
    if set(preds) != set(truth):
        raise ValueError("Prediction and truth case IDs differ")
    total = {k:0 for k in ("tp","fp","fn","tn")}
    per = {}
    for case in sorted(truth):
        c = confusion(preds[case], truth[case], universe)
        for k,v in c.items(): total[k] += v
        per[case] = {**c, **rates(c), "actual_positive_sections":len(truth[case]),
                     "predicted_positive_sections":len(preds[case]),
                     "exact_match":preds[case] == truth[case]}
    observations = sum(total.values())
    expected = len(truth)*len(universe)
    if observations != expected:
        raise AssertionError(f"Expected {expected} section observations, got {observations}")
    return {"evaluation_unit":"documentation section per case", "section_universe_size":len(universe),
            "case_count":len(truth), "observations":observations, **total, **rates(total),
            "confusion_matrix":{"actual_positive":{"predicted_positive":total["tp"],"predicted_negative":total["fn"]},
                                "actual_negative":{"predicted_positive":total["fp"],"predicted_negative":total["tn"]}},
            "per_case":per}

def case_metrics(preds: dict[str,bool], truth: dict[str,set[str]]) -> dict[str,Any]:
    if set(preds) != set(truth): raise ValueError("Prediction and truth case IDs differ")
    total = {k:0 for k in ("tp","fp","fn","tn")}
    per = {}
    for case in sorted(truth):
        actual, predicted = bool(truth[case]), bool(preds[case])
        key = "tp" if predicted and actual else "fp" if predicted else "fn" if actual else "tn"
        total[key] += 1
        per[case] = {"actual_positive":actual,"predicted_positive":predicted,"correct":actual==predicted}
    return {"evaluation_unit":"case","case_count":len(truth),**total,**rates(total),
            "confusion_matrix":{"actual_positive":{"predicted_positive":total["tp"],"predicted_negative":total["fn"]},
                                "actual_negative":{"predicted_positive":total["fp"],"predicted_negative":total["tn"]}},
            "per_case":per}

def reconstruct(testbed: Path, case: str, destination: Path) -> Path:
    base, partial = testbed/"base", testbed/"cases"/case/"after"
    if not partial.is_dir(): raise ValueError(f"{case}: missing after directory")
    shutil.copytree(base, destination)
    for src in sorted(p for p in partial.rglob("*") if p.is_file()):
        target = destination/src.relative_to(partial)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src,target)
    return destination

def extract_changes(base: Path, after: Path) -> list[dict[str,Any]]:
    result = compare_snapshots(base/"src", after/"src")
    if result.get("errors"):
        raise ValueError("Source extraction errors: " + "; ".join(
            f"{e.get('file_path')}: {e.get('message')}" for e in result["errors"]))
    changes = list(result["changes"]) + compare_json_snapshots(base,after)
    return sorted(changes,key=lambda x:(x.get("file_path",""),x.get("symbol",""),x.get("change_type","")))

def errors_for(system: str, preds: dict[str,set[str]], truth: dict[str,set[str]],
               reports: dict[str,dict[str,Any]]) -> list[dict[str,Any]]:
    out=[]
    for case in sorted(truth):
        decisions={x["section_id"]:x for x in reports[case].get("decisions",[])}
        for section in sorted(preds[case]-truth[case]):
            out.append({"system":system,"case_id":case,"section_id":section,"error":"false_positive",
                        "actual":False,"predicted":True,"evidence":decisions.get(section)})
        for section in sorted(truth[case]-preds[case]):
            out.append({"system":system,"case_id":case,"section_id":section,"error":"false_negative",
                        "actual":True,"predicted":False,"evidence":decisions.get(section)})
    return out

def write_csv(path: Path, systems: dict[str,dict[str,Any]]) -> None:
    fields=["system","scope","case_id","tp","fp","fn","tn","precision","recall","false_positive_rate","accuracy","exact_match","actual_positive_sections","predicted_positive_sections"]
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for name,m in systems.items():
            w.writerow({"system":name,"scope":"aggregate",**{k:m[k] for k in fields if k in m}})
            for case,values in m.get("per_case",{}).items():
                w.writerow({"system":name,"scope":"case","case_id":case,**values})

def render(metrics: dict[str,Any], errors: list[dict[str,Any]]) -> str:
    lines=["# Held-out Evaluation Results","","## Protocol","",
           f"- Development cases: {metrics['development_case_count']} (not scored)",
           f"- Held-out cases: {metrics['held_out_case_count']}",
           f"- Section universe: {metrics['section_universe_size']} level-two Markdown sections",
           f"- Hybrid retrieval threshold: {metrics['retrieval_threshold']:.2f}",
           "- Baseline positives are exact-identifier candidates; hybrid positives are stale classifications.",
           "- Review-only classifications are excluded from primary hybrid metrics and reported separately.",
           "","## Section-level results","","| System | TP | FP | FN | TN | Precision | Recall | FPR | Accuracy |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name,m in metrics["section_level"].items():
        lines.append(f"| {name} | {m['tp']} | {m['fp']} | {m['fn']} | {m['tn']} | {m['precision']:.3f} | {m['recall']:.3f} | {m['false_positive_rate']:.3f} | {m['accuracy']:.3f} |")
    lines += ["","## Case-level results","","| System | TP | FP | FN | TN | Precision | Recall | FPR | Accuracy |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name,m in metrics["case_level"].items():
        lines.append(f"| {name} | {m['tp']} | {m['fp']} | {m['fn']} | {m['tn']} | {m['precision']:.3f} | {m['recall']:.3f} | {m['false_positive_rate']:.3f} | {m['accuracy']:.3f} |")
    lines += ["","## Hybrid review candidates","",f"- Review-only sections: {metrics['review_candidate_count']}",
              "- The review-inclusive metric treats stale and review as candidates; it is supplementary, not confirmed staleness.",
              "","## Error analysis",""]
    if errors:
        for e in errors: lines.append(f"- **{e['system']} {e['error']}**: {e['case_id']} / {e['section_id']}")
    else: lines.append("No false-positive or false-negative section predictions.")
    lines += ["","## Limitations","",
              "This evaluation uses seven held-out cases from a small controlled synthetic testbed and a fixed documentation-section universe. "
              "Results do not establish generalization to arbitrary repositories, languages, or documentation styles. "
              "Section-level labels simplify indirect and prose-level references; review candidates are not confirmed stale documentation.",""]
    return "\n".join(lines)

def run_evaluation(testbed: str|Path="testbed", output: str|Path="results/evaluation",
                   threshold: float=DEFAULT_THRESHOLD) -> dict[str,Any]:
    testbed,output=Path(testbed),Path(output)
    if not 0 <= threshold <= 1: raise ValueError("threshold must be between 0.0 and 1.0")
    dev,held=load_split(testbed)
    sections=index_markdown_sections(testbed/"base"/"docs")
    if not sections: raise ValueError("No level-two Markdown sections found")
    universe={s["section_id"] for s in sections}
    if len(universe)!=len(sections): raise ValueError("Documentation section IDs must be unique")
    truth={}; base_preds={}; hybrid_preds={}; inclusive_preds={}; details={}; reports={}
    with tempfile.TemporaryDirectory(prefix="stalemate-eval-") as tmp:
        for case in held:
            labels=read_json(testbed/"cases"/case/"labels.json")
            if labels.get("case_id")!=case or not isinstance(labels.get("stale_sections"),list):
                raise ValueError(f"{case}: invalid labels")
            actual=set(labels["stale_sections"])
            if not actual<=universe: raise ValueError(f"{case}: labels outside documentation section universe")
            truth[case]=actual
            after=reconstruct(testbed,case,Path(tmp)/case)
            changes=extract_changes(testbed/"base",after)
            candidates=search_sections(sections,identifiers_from_changes(changes))
            baseline={x["section_id"] for x in candidates}
            retrieval=retrieve_changes(sections,changes)
            hybrid=run_hybrid(sections,changes,candidates,retrieval,threshold)
            decisions=hybrid["decisions"]
            stale={x["section_id"] for x in decisions if x["classification"]=="stale"}
            review={x["section_id"] for x in decisions if x["classification"]=="review"}
            base_preds[case]=baseline; hybrid_preds[case]=stale; inclusive_preds[case]=stale|review
            report=build_evidence_report(sections,changes,decisions); reports[case]=report
            details[case]={"ground_truth_stale_sections":sorted(actual),"changes":changes,
                           "baseline":{"predicted_section_ids":sorted(baseline),"candidates":candidates},
                           "hybrid":{"predicted_stale_section_ids":sorted(stale),"review_section_ids":sorted(review),
                                     "decisions":decisions,"evidence_report":report}}
    sec={"baseline":section_metrics(base_preds,truth,universe),
         "hybrid":section_metrics(hybrid_preds,truth,universe),
         "hybrid_review_inclusive":section_metrics(inclusive_preds,truth,universe)}
    case={"baseline":case_metrics({k:bool(v) for k,v in base_preds.items()},truth),
          "hybrid":case_metrics({k:bool(v) for k,v in hybrid_preds.items()},truth),
          "hybrid_review_inclusive":case_metrics({k:bool(v) for k,v in inclusive_preds.items()},truth)}
    error_list=errors_for("baseline",base_preds,truth,reports)+errors_for("hybrid",hybrid_preds,truth,reports)
    review_count=sum(len(inclusive_preds[k]-hybrid_preds[k]) for k in held)
    metrics={"schema_version":1,"evaluation_protocol":"fixed held-out evaluation; no held-out tuning",
             "development_case_count":len(dev),"held_out_case_count":len(held),"held_out_case_ids":held,
             "section_universe_size":len(universe),"section_universe":sorted(universe),
             "retrieval_threshold":threshold,"review_candidate_count":review_count,
             "prediction_definitions":{"baseline":"section returned by exact identifier search",
                 "hybrid":"section classified stale; review-only is not a positive",
                 "review_inclusive":"hybrid stale or review; supplementary candidate metric"},
             "section_level":sec,"case_level":case}
    expected=len(held)*len(universe)
    if sec["baseline"]["observations"]!=expected or sec["hybrid"]["observations"]!=expected:
        raise AssertionError("Section-level confusion counts do not cover the complete evaluation universe")
    output.mkdir(parents=True,exist_ok=True)
    (output/"predictions.json").write_text(json.dumps({"schema_version":1,"evaluation_cases":details},indent=2,sort_keys=True)+"\n",encoding="utf-8")
    (output/"metrics.json").write_text(json.dumps(metrics,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    (output/"error_analysis.json").write_text(json.dumps(error_list,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    write_csv(output/"metrics.csv",{"baseline":sec["baseline"],"hybrid":sec["hybrid"],"hybrid_review_inclusive":sec["hybrid_review_inclusive"]})
    (output/"results.md").write_text(render(metrics,error_list),encoding="utf-8")
    return metrics

def main() -> int:
    parser=argparse.ArgumentParser(description="Evaluate StaleMate on the fixed held-out testbed cases.")
    parser.add_argument("--testbed",type=Path,default=Path("testbed"))
    parser.add_argument("--output",type=Path,default=Path("results/evaluation"))
    parser.add_argument("--threshold",type=float,default=DEFAULT_THRESHOLD)
    args=parser.parse_args()
    m=run_evaluation(args.testbed,args.output,args.threshold)
    for name in ("baseline","hybrid"):
        x=m["section_level"][name]
        print(f"{name}: TP={x['tp']} FP={x['fp']} FN={x['fn']} TN={x['tn']} precision={x['precision']:.3f} recall={x['recall']:.3f} FPR={x['false_positive_rate']:.3f}")
    print(f"Held-out evaluation complete: {m['held_out_case_count']} cases; artifacts: {args.output}")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
