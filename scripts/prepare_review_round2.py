"""Segunda fila de revisão: apenas vídeos locais, sem poses, treino ou aprovação."""

import argparse
from collections import Counter
from html import escape
import json
import math
from pathlib import Path
import sys
from urllib.parse import quote

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.inspect_video import open_video
from scripts.review_alignment import validate_sources
from src.data.acquisition import digest, save_json, utcnow
from src.data.review_queue import pending_review_items, validate_response_item
from src.pose.extraction import segment_frames
from src.reporting.review_media import browser_writer, inspect_preview

BASE = Path("data/processed/training_preparation/stage4_1")


def extract_preview(root, item, folder):
    target = folder / f"{item['segment_id']}.webm"
    poster = target.with_suffix(".jpg")
    writer = browser_writer(target, item["fps"], (640, 408))
    timestamps = []
    try:
        with open_video(root / item["video_path"]) as capture:
            interval = item["display_video_frames"]
            for index, frame, pts in segment_frames(capture, interval["start"], interval["end"]):
                image = np.zeros((408, 640, 3), dtype=np.uint8)
                image[48:] = cv2.resize(frame, (640, 360))
                kind = "CONTEXT ONLY" if item["requires_manual_frame_selection"] else "CANDIDATE"
                cv2.putText(image, f"PENDING {kind} {item['segment_id']} | CSV: {item['exercise']}",
                            (6, 18), cv2.FONT_HERSHEY_SIMPLEX, .43, (255, 255, 255), 1)
                cv2.putText(image, f"Frame {index} | video PTS {pts:.3f} ms | partial, repetitions unknown",
                            (6, 36), cv2.FONT_HERSHEY_SIMPLEX, .4, (255, 255, 255), 1)
                writer.write(image)
                if not timestamps:
                    ok, encoded = cv2.imencode(".jpg", image)
                    if not ok:
                        raise ValueError("Falha na imagem inicial.")
                    with poster.open("xb") as stream:
                        stream.write(encoded.tobytes())
                timestamps.append({"video_frame": index, "opencv_pos_msec": float(pts) if math.isfinite(pts) else None})
    finally:
        writer.release()
    metadata = inspect_preview(target)
    expected = item["display_video_frames"]["end"] - item["display_video_frames"]["start"] + 1
    if (len(timestamps) != expected or metadata["frames_decoded"] != expected or metadata["codec"] != "VP80"
            or not math.isclose(metadata["fps"], item["fps"], rel_tol=1e-4)
            or (metadata["width"], metadata["height"]) != (640, 408)):
        raise ValueError(f"Prévia falhou na conferência: {item['segment_id']}")
    return {"path": target.relative_to(root).as_posix(), "sha256": digest(target),
            "poster_path": poster.relative_to(root).as_posix(), "poster_sha256": digest(poster),
            **metadata, "source_frame_timestamps": timestamps}


def render_page(queue, root, folder):
    def url(path):
        import os
        return escape(quote(Path(os.path.relpath(root / path, folder)).as_posix(), safe="/."), quote=True)

    names = {"squats": "Agachamento", "bicep_curls": "Rosca bíceps", "jumping_jacks": "Polichinelo"}
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'>",
             "<meta name='viewport' content='width=device-width, initial-scale=1'>",
             f"<title>{escape(queue.get('page_title', 'MM-Fit — segunda rodada de revisão'))}</title>",
             "<style>body{font:16px system-ui;max-width:1000px;margin:28px auto;padding:18px;color:#19232d}"
             "video{display:block;width:640px;max-width:100%;height:auto;background:#222}"
             "section{border-top:1px solid #ccc;margin:25px 0;padding-top:12px}"
             ".notice{background:#fff2cc;padding:16px}.context{border-left:5px solid #b45309;padding:10px}"
             "textarea{display:block;width:95%;min-height:60px;margin:8px 0}input{width:110px}"
             "button,select{font:inherit;padding:8px;margin:5px 5px 5px 0}nav a{margin-right:15px}"
             "#summary{min-height:160px}.actions{position:sticky;bottom:0;background:#f5f5f5;padding:10px;border:1px solid #ccc}</style>",
             f"<h1>{escape(queue.get('heading', 'Segunda rodada'))} — {len(queue['entries'])} registros pendentes</h1>",
             "<p class='notice'>As aprovações anteriores foram preservadas e não precisam ser repetidas. "
             "Esta fila contém somente novos materiais pendentes. Nenhum clique nesta página altera os manifestos.</p>",
             "<p>Confira se o exercício indicado realmente aparece, se há execução ao longo do trecho e se o corpo está visível. "
             "Use as observações para indicar cortes, pausas ou divergências. Você pode revisar uma sessão por vez.</p>",
             "<p><strong>Vídeos de contexto:</strong> os casos identificados como contexto podem incluir repouso ou outras ações. "
             "Para aprovar um recorte deles, informe os frames absolutos de início e fim exibidos na faixa do vídeo. "
             "Se não conseguir definir um trecho útil, deixe pendente ou reprove com uma observação.</p>",
             "<p>Os outros clipes mostram o intervalo candidato indicado. A aprovação vale apenas para esse intervalo. "
             "Os três candidatos de 3 segundos são sugestões novas, ainda pendentes. "
             "Não há validação global do relógio do CSV nem contagem de repetições desses trechos.</p>",
             "<p><strong>Antes de fechar:</strong> gere e copie o resumo ou baixe o JSON. Os campos não são salvos automaticamente. "
             "Nenhuma informação é enviada pela página.</p>",
             "<nav>" + " ".join(f"<a href='#{s}'>{s}</a>" for s in sorted({e['session'] for e in queue['entries']})) + "</nav>"]
    session = None
    if queue.get("intro_text"):
        parts.append(f"<p>{escape(queue['intro_text'])}</p>")
    for item in queue["entries"]:
        if item["session"] != session:
            session = item["session"]
            count = sum(e["session"] == session for e in queue["entries"])
            parts.append(f"<h2 id='{session}'>{session} — participante {item['participant_id']} · {count} registros</h2>")
            if queue.get("session_reports", {}).get(session):
                parts.append(f"<p><a href='{url(queue['session_reports'][session])}'>Ver fronteiras e contexto das séries</a></p>")
        identity = escape(item["segment_id"])
        shown = item["display_video_frames"]
        proposed = item["proposed_video_frames"]
        interval_text = (f"Candidato: frames {proposed['start']}–{proposed['end']}."
                         if proposed else f"Contexto exibido: frames {shown['start']}–{shown['end']}; exige seleção manual.")
        duration = (shown["end"] - shown["start"] + 1) / item["fps"]
        parts.append(f"<section data-segment='{identity}'><h3>{identity} — {names[item['exercise']]}</h3>"
                     f"<p>{interval_text} Duração: {duration:.2f} s.</p>"
                     f"<p class='{'context' if proposed is None else ''}'>{escape(item['reason'])}</p>"
                     f"<video controls playsinline preload='none' poster='{url(item['preview']['poster_path'])}'>"
                     f"<source src='{url(item['preview']['path'])}' type='video/webm; codecs=&quot;vp8&quot;'>"
                     "Use o link para abrir o clipe.</video>"
                     f"<p><a href='{url(item['preview']['path'])}'>Abrir clipe separadamente</a></p>"
                     "<label>Decisão: <select class='decision'><option value='pendente'>Pendente</option>"
                     "<option value='aprovado'>Aprovado</option><option value='aprovado_com_ressalvas'>"
                     "Aprovado com ressalvas</option><option value='reprovado'>Reprovado</option></select></label>"
                     f"<label>Observações <textarea class='notes' aria-label='Observações de {identity}'></textarea></label>")
        if item.get("temporal_sheet"):
            parts.append(f"<details><summary>Amostras distribuídas no clipe</summary>"
                         f"<img loading='lazy' style='max-width:100%' src='{url(item['temporal_sheet'])}' alt='Amostras de {identity}'></details>")
        if proposed is None:
            parts.append(f"<p>Recorte manual, em frames absolutos: <label>Início <input class='start' type='number' min='{shown['start']}' max='{shown['end']}' step='1'></label> "
                         f"<label>Fim <input class='end' type='number' min='{shown['start']}' max='{shown['end']}' step='1'></label></p>")
        parts.append("</section>")
    embedded = json.dumps({"round_id": queue["round_id"], "queue_manifest_sha256": queue["queue_manifest_sha256"],
                           "export_filename": queue.get("export_filename", "mmfit_review_round2_decisions.json"),
                           "entries": [{k: e[k] for k in ("segment_id", "display_video_frames", "proposed_video_frames", "original_frames", "requires_manual_frame_selection")}
                                       for e in queue["entries"]]}, ensure_ascii=True).replace("<", "\\u003c")
    parts.extend(["<div class='actions'><button id='make-summary'>Gerar resumo da revisão</button>"
                  "<button id='download'>Baixar revisão (JSON)</button><span id='progress'></span></div>"
                  "<label>Resumo para copiar e enviar na conversa:<textarea id='summary' readonly></textarea></label>",
                  f"<script id='queue-data' type='application/json'>{embedded}</script>",
                  """<script>
const queue=JSON.parse(document.getElementById('queue-data').textContent);
function collect(){
 const decisions=queue.entries.map(item=>{
  const section=document.querySelector('[data-segment="'+item.segment_id+'"]');
  const status=section.querySelector('.decision').value, notes=section.querySelector('.notes').value.trim();
  let selected=item.proposed_video_frames;
  if(item.requires_manual_frame_selection){
   const a=section.querySelector('.start').value,b=section.querySelector('.end').value;
   selected=a!==''&&b!==''?{start:Number(a),end:Number(b)}:null;
  }
  if((status==='reprovado'||status==='aprovado_com_ressalvas')&&!notes)
   throw Error(item.segment_id+': descreva o motivo/ressalva nas observações.');
  if(status==='aprovado'||status==='aprovado_com_ressalvas'){
   if(!selected||!Number.isInteger(selected.start)||!Number.isInteger(selected.end)
      ||selected.start<item.display_video_frames.start||selected.end>item.display_video_frames.end
      ||selected.start>selected.end||selected.end-selected.start+1>=item.original_frames.end-item.original_frames.start+1)
    throw Error(item.segment_id+': informe um recorte parcial válido dentro dos frames exibidos.');
  }
  return {segment_id:item.segment_id,status,notes,selected_video_frames:selected};
 });
 return {schema_version:1,round_id:queue.round_id,queue_manifest_sha256:queue.queue_manifest_sha256,
         exported_at_utc:new Date().toISOString(),actual_viewing_time:null,decisions};
}
function summary(data){
 document.getElementById('summary').value=data.decisions.filter(d=>d.status!=='pendente'||d.notes).map(d=>
  d.segment_id+': '+d.status+(d.selected_video_frames?' | frames '+d.selected_video_frames.start+'–'+d.selected_video_frames.end:'')
  +(d.notes?' | '+d.notes:'')).join('\\n')||'Nenhuma decisão preenchida; todos os registros permanecem pendentes.';
 document.getElementById('progress').textContent=data.decisions.filter(d=>d.status!=='pendente').length+' de '+data.decisions.length+' com decisão';
}
document.getElementById('make-summary').onclick=()=>{try{summary(collect());}catch(e){alert(e.message);}};
document.getElementById('download').onclick=()=>{try{
 const data=collect();summary(data);
 const link=document.createElement('a'),url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
 link.href=url;link.download=queue.export_filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}catch(e){alert(e.message);}};
</script></html>"""])
    return "\n".join(parts)


def generate(root=ROOT):
    root = Path(root)
    output = root / BASE / "review_round2_v1"
    if output.exists():
        raise FileExistsError("A segunda fila já existe; preservar os arquivos dessa execução.")
    report_path = root / "docs/reports/stage4_1_human_review_v1.json"
    inventory_path = root / BASE / "consolidated_inventory.json"
    review = json.loads(report_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    participants = {s["session"]: s["participant_id"] for s in inventory["all_sessions"]}
    versions = [(v["path"], v["sha256"]) for v in review["manifest_versions"]]
    old_w16 = root / "docs/manifests/w16_selection_v2.json"
    versions.append((old_w16.relative_to(root).as_posix(), digest(old_w16)))
    protected = {p.relative_to(root).as_posix(): digest(p) for folder in (root / "docs/manifests", root / "docs/reports")
                 for p in folder.rglob("*") if p.is_file()}
    for path in (inventory_path, root / BASE / "review_index.html", root / "data/raw/mmfit_acquisition/stage4_1/budget.json"):
        protected[path.relative_to(root).as_posix()] = digest(path)
    entries, validations = [], []
    for path, sha in sorted(versions):
        if digest(root / path) != sha:
            raise ValueError("Manifesto difere da revisão humana registrada.")
        manifest = json.loads((root / path).read_text(encoding="utf-8"))
        print(f"Validating original sources: {manifest['session']}", flush=True)
        validations.append({"manifest": path, "sha256": sha, "result": validate_sources(manifest, root)})
        entries.extend(pending_review_items(manifest, participant_id=participants[manifest["session"]],
                                            source_manifest=path, source_sha256=sha))
    if len({e["segment_id"] for e in entries}) != len(entries):
        raise ValueError("IDs duplicados na fila.")
    output.mkdir()
    clips = output / "clips"
    clips.mkdir()
    plan = {"schema_version": 1, "round_id": "mmfit-stage4_1-review-round2-v1", "created_at_utc": utcnow(),
            "generation_status": "in_progress", "human_feedback_source": report_path.relative_to(root).as_posix(),
            "human_feedback_sha256": digest(report_path), "source_validations": validations,
            "protected_prior_files": protected, "entries": entries,
            "no_new_human_approvals": True, "no_new_downloads": True,
            "no_pose_or_feature_extraction": True, "global_alignment_calibrated": False}
    save_json(output / "queue_plan.json", plan, exclusive=True)
    for i, entry in enumerate(entries, 1):
        entry["preview"] = extract_preview(root, entry, clips)
        print(f"{i}/{len(entries)} verified: {entry['segment_id']} ({entry['mode']})", flush=True)
        save_json(output / "generation_progress.json", {"completed": i, "total": len(entries), "last_segment": entry["segment_id"]})
    if any(digest(root / path) != sha for path, sha in protected.items()):
        raise ValueError("Arquivo histórico alterado durante a geração.")
    plan.update(generation_status="ready_for_human_review", completed_at_utc=utcnow(),
                counts={"entries": len(entries), "by_class": dict(Counter(e["exercise"] for e in entries)),
                        "by_mode": dict(Counter(e["mode"] for e in entries)),
                        "frames_decoded": sum(e["preview"]["frames_decoded"] for e in entries)})
    save_json(output / "queue_manifest.json", plan, exclusive=True)
    page_data = {**plan, "queue_manifest_sha256": digest(output / "queue_manifest.json")}
    with (output / "review.html").open("x", encoding="utf-8") as stream:
        stream.write(render_page(page_data, root, output))
    print(f"Ready: {output / 'review.html'}", flush=True)
    return plan


def validate_response(root, response):
    output = root / BASE / "review_round2_v1"
    manifest_path = output / "queue_manifest.json"
    queue = json.loads(manifest_path.read_text(encoding="utf-8"))
    if response.get("round_id") != queue["round_id"] or response.get("queue_manifest_sha256") != digest(manifest_path):
        raise ValueError("Resposta não corresponde à versão desta fila.")
    expected = {e["segment_id"]: e for e in queue["entries"]}
    decisions = response.get("decisions", [])
    if len(decisions) != len(expected) or len({d["segment_id"] for d in decisions}) != len(expected):
        raise ValueError("A resposta deve cobrir a fila sem duplicar registros.")
    for decision in decisions:
        if decision["segment_id"] not in expected:
            raise ValueError("Resposta inclui segmento não exibido.")
        validate_response_item(expected[decision["segment_id"]], decision)
    return {"response_valid": True, "statuses": dict(Counter(d["status"] for d in decisions)),
            "manifests_modified": False, "human_approvals_written": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-response", type=Path, help="Validar JSON exportado; não altera manifestos.")
    args = parser.parse_args()
    if args.validate_response:
        print(json.dumps(validate_response(ROOT, json.loads(args.validate_response.read_text(encoding="utf-8"))), indent=2))
    else:
        generate()


if __name__ == "__main__":
    main()
