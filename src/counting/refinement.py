"""Rodada única, preservando v1 e separando desenvolvimento de comparação observada."""
from dataclasses import asdict
from pathlib import Path
import os
import numpy as np

from src.counting.audit import INVENTORY,FROZEN
from src.counting.counter import temporal_feature_mask
from src.counting.counter_v2 import AdaptiveConfig,count_repetitions_v2
from src.data.acquisition import digest,save_json,utcnow
from src.data.processing_run import read_json,read_npz
from src.features.extraction import FEATURE_NAMES

OUT=Path("data/processed/counting/stage5_3_1/v2")
REFERENCES=Path("docs/manifests/counting_human_reference_v1.json")
OLD=Path("data/processed/counting/stage5_3/v1")


def load_group(root, group):
    if group not in ("train","validation"):
        raise ValueError("O teste original não pode ser carregado por este refinamento.")
    if digest(root/FROZEN)!="40079661ac14ff48fca69a3aa8883e06d59f7618fc46042109d65517eb44a899":
        raise ValueError("Experimento congelado alterado.")
    people=set(read_json(root/FROZEN)["splits"][group]["participants"])
    selected=[]
    for item in read_json(root/INVENTORY):
        if item["participant_id"] not in people:
            continue
        p=root/item["source_result_path"];receipt=read_json(p);folder=p.parent
        for relative in ("features/frame_features.npz","quality/masks.npz"):
            if digest(folder/relative)!=receipt["files"][relative]["sha256"]:
                raise ValueError("Fonte científica alterada.")
        data=read_npz(folder/"features/frame_features.npz");masks=read_npz(folder/"quality/masks.npz")
        if (not np.all(data["participant_id"]==item["participant_id"]) or tuple(data["feature_names"])!=FEATURE_NAMES
                or not np.all(data["exercise"]==item["exercise"]) or not np.all(data["segment_id"]==item["segment_id"])):
            raise ValueError("Identidade das features divergente.")
        if not np.array_equal(data["frame_index"],masks["frame_index"]) or not np.array_equal(data["timestamp_ms"],masks["timestamp_ms"]):
            raise ValueError("Máscaras não correspondem às features.")
        selected.append((item,receipt,data,masks,folder))
    return selected


def summary_metrics(rows, key):
    selected=[r for r in rows if r[key] is not None]
    errors=[abs(r[key]-r["human_count"]) for r in selected]
    exact=sum(e==0 for e in errors)
    return {"reference_clips":len(rows),"numeric_outputs":len(selected),"inconclusive_outputs":len(rows)-len(selected),
        "numeric_coverage":len(selected)/len(rows) if rows else None,
        "mae_on_numeric":float(np.mean(errors)) if errors else None,
        "exact_percent_on_numeric":100*exact/len(selected) if selected else None,
        "exact_percent_over_all_references":100*exact/len(rows) if rows else None}


def plot_comparison(root,out,item,data,old,result,human):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    d=result.diagnostics;t=(d["timestamp_msec"]-d["timestamp_msec"][0])/1000
    cols=d["summary"]["required_feature_indices"]
    fig,axes=plt.subplots(4,1,figsize=(12,10),sharex=True,layout="constrained")
    for j in cols:
        axes[0].plot(t,data["values"][:,j],label=FEATURE_NAMES[j])
    signals=np.asarray(d["activation"])
    if signals.ndim==1:signals=signals[:,None]
    for j in range(signals.shape[1]):
        axes[1].plot(t,signals[:,j],label=("left" if j==0 else "right") if item["exercise"]=="bicep_curls" else "ativação combinada")
    for threshold in (result.config["target_fraction"],result.config["baseline_fraction"]):
        axes[1].axhline(threshold,color="gray",ls="--")
    if item["exercise"]=="bicep_curls":
        for side,color in (("left","tab:blue"),("right","tab:orange")):
            for event in result.per_arm[side]["events"]:
                x=(event["completion_timestamp_msec"]-data["timestamp_msec"][0])/1000
                axes[2].axvline(x,color=color,label=side)
        axes[2].set_ylabel("Eventos por braço")
    else:
        mapping={"unarmed":0,"baseline":1,"outbound":2,"target":3,"returning":4}
        axes[2].step(t,[mapping[s] for s in d["state"]],where="post",label="FSM v2")
        axes[2].set_yticks(list(mapping.values()),list(mapping),fontsize=7)
    axes[3].step(t,d["observed_count"],where="post",label="eventos consolidados v2 (não é gabarito)")
    axes[3].axhline(human["complete_cycles"],ls="--",color="black",label="total humano relatado")
    for event in result.events:
        x=(event["completion_timestamp_msec"]-data["timestamp_msec"][0])/1000
        axes[3].axvline(x,color="green",alpha=.5)
    for i in np.flatnonzero(d["reset"]):
        for ax in axes:ax.axvspan(t[i],t[i]+1/30,color="red",alpha=.15)
    for ax in axes:
        ax.grid(alpha=.2)
        handles,labels=ax.get_legend_handles_labels()
        unique=dict(zip(labels,handles));ax.legend(unique.values(),unique.keys(),fontsize=7)
    axes[0].set_ylabel("Graus / troncos")
    axes[1].set_ylabel("Ativação normalizada")
    axes[3].set_ylabel("Ciclos")
    axes[-1].set_xlabel("Segundos no recorte; nenhum extremo virtual nas bordas")
    fig.suptitle(f"{item['segment_id']} | {human['split']} | humano={human['complete_cycles']} | v1={old['repetitions']} | v2={result.repetitions}\nModalidade v2={result.motion_mode}; validação já observada, não teste externo")
    fig.savefig(out/item["segment_id"]/"comparison.png",dpi=120);plt.close(fig)


def run_refinement(root):
    root=Path(root).resolve();out=root/OUT
    policy=read_json(out/"policy_frozen.json")
    if (out/"comparison.json").exists():
        raise FileExistsError("Rodada já concluída; não iniciar nova busca na mesma versão.")
    if policy["config"]!=asdict(AdaptiveConfig()) or policy["v2_counter_code_sha256"]!=digest(root/"src/counting/counter_v2.py"):
        raise ValueError("Código/configuração divergem do candidato pré-declarado.")
    os.environ.setdefault("MPLCONFIGDIR",str(out/"matplotlib_cache"))
    references=read_json(root/REFERENCES)
    if digest(root/REFERENCES)!=policy["reference_manifest_sha256"]:
        raise ValueError("Referência humana alterada.")
    by_ref={e["segment_id"]:e for e in references["entries"]}
    v1={e["segment_id"]:e for e in read_json(root/OLD/"counts_development.json")}
    template={e["segment_id"]:e for e in read_json(root/OLD/"review_template.json")["segments"]}
    results,rows,inputs,diagnoses=[],[],{},[]
    for group in ("train","validation"):
        if group=="validation" and not (out/"train_completed.json").is_file():
            raise ValueError("Treino precisa ser registrado antes da comparação na validação.")
        for item,receipt,data,masks,folder in load_group(root,group):
            result=count_repetitions_v2(item["exercise"],data["values"],data["timestamp_msec"],data["valid"],
                feature_names=data["feature_names"],frame_index=data["frame_index"],temporal_valid=temporal_feature_mask(masks["valid_temporal_pair_xy"]))
            sid=item["segment_id"]
            results.append({"segment_id":sid,"participant_id":item["participant_id"],"split":group,**result.to_dict()})
            for relative in ("features/frame_features.npz","quality/masks.npz"):
                inputs[(folder/relative).relative_to(root).as_posix()]=digest(folder/relative)
            if sid not in by_ref:
                continue
            human=by_ref[sid]
            if human["split"]!=group or human["participant_id"]!=item["participant_id"]:
                raise ValueError("Referência em grupo incompatível.")
            interval=template[sid]["video_frames"]
            if (int(data["frame_index"][0]),int(data["frame_index"][-1]))!=(interval["start"],interval["end"]):
                raise ValueError("Referência não corresponde ao recorte exato.")
            row={"segment_id":sid,"split":group,"exercise":item["exercise"],"human_count":human["complete_cycles"],
                "v1_count":v1[sid]["repetitions"],"v1_status":v1[sid]["status"],"v2_count":result.repetitions,"v2_status":result.status,
                "v1_absolute_error":None if v1[sid]["repetitions"] is None else abs(v1[sid]["repetitions"]-human["complete_cycles"]),
                "v2_absolute_error":None if result.repetitions is None else abs(result.repetitions-human["complete_cycles"]),
                "human_mode":human.get("motion_mode"),"v2_mode":result.motion_mode,
                "human_left":human.get("left_complete_cycles"),"human_right":human.get("right_complete_cycles"),
                "v2_left":result.per_arm.get("left",{}).get("repetitions"),"v2_right":result.per_arm.get("right",{}).get("repetitions")}
            rows.append(row)
            dest=out/sid;dest.mkdir()
            save_json(dest/"count_v2.json",result.to_dict(),exclusive=True)
            with (dest/"diagnostics_v2.npz").open("xb") as stream:
                np.savez_compressed(stream,**{k:v for k,v in result.diagnostics.items() if k!="summary"})
            plot_comparison(root,out,item,data,v1[sid],result,human)
            cols=result.diagnostics["summary"]["required_feature_indices"]
            old_diag=read_npz(root/OLD/sid/"diagnostics.npz")
            diagnoses.append({"segment_id":sid,"human_count_preserved":human["complete_cycles"],
                "v1_inconclusive_reasons":v1[sid]["diagnostics"]["inconclusive_reasons"],
                "v1_target_state_frames":int((old_diag["state"]=="target").sum()),
                "invalid_required_frames_v2":int((~result.diagnostics["required_valid"]).sum()),
                "reset_frames_v2":int(result.diagnostics["reset"].sum()),
                "v2_adaptive_ranges":result.diagnostics["summary"]["adaptive_ranges"],
                "v2_final_state":str(result.diagnostics["state"][-1]),
                "v2_first_activation":np.asarray(result.diagnostics["activation"])[0].tolist(),
                "v2_last_activation":np.asarray(result.diagnostics["activation"])[-1].tolist(),
                "reference_signal_disagreement_remains":result.repetitions!=human["complete_cycles"],
                "boundaries_not_completed_artificially":True,
                "raw_feature_ranges":[{"feature":FEATURE_NAMES[j],"min":float(np.nanmin(data['values'][:,j])),"max":float(np.nanmax(data['values'][:,j]))} for j in cols]})
        save_json(out/f"{group}_completed.json",{"at_utc":utcnow(),"policy_sha256":digest(out/"policy_frozen.json"),
            "results":[r for r in results if r["split"]==group],"no_parameter_changes":True},exclusive=True)
    save_json(out/"counts_development_v2.json",results,exclusive=True)
    save_json(out/"individual_diagnoses.json",diagnoses,exclusive=True)
    metrics={}
    for label,selected in (("train",[r for r in rows if r["split"]=="train"]),("validation_observed",[r for r in rows if r["split"]=="validation"]),("all_descriptive",rows)):
        common=[r for r in selected if r["v1_count"] is not None and r["v2_count"] is not None]
        metrics[label]={"v1":summary_metrics(selected,"v1_count"),"v2":summary_metrics(selected,"v2_count"),
            "same_numeric_clips_v1":summary_metrics(common,"v1_count"),"same_numeric_clips_v2":summary_metrics(common,"v2_count")}
    report={"created_at_utc":utcnow(),"rows":rows,"metrics":metrics,"candidate_count":1,
        "comparison_only_validation_not_blind":True,"test_participants_loaded":[],"original_model_changed":False,
        "v1_preserved":True,"sources_sha256":inputs,
        "review_queue":[{**template[r["segment_id"]],"human_reference":by_ref[r["segment_id"]]} for r in rows]}
    save_json(out/"comparison.json",report,exclusive=True)
    from src.counting.refinement_report import render
    render(root,out,report)
    return report
