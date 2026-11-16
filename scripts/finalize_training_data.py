"""Auditoria final, inventário com URLs e relatório da Etapa 4.1. Sem treinamento."""

import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

import numpy as np
from src.data.acquisition import digest, save_json, utcnow
from src.data.training_inventory import CLASSES
from src.data.selection import approved_segments, validate_manifest

ACQ = ROOT / "data/raw/mmfit_acquisition/stage4_1"
OUT = ROOT / "data/processed/training_preparation/stage4_1"


def hashes(path):
    md5, sha = hashlib.md5(), hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            md5.update(block); sha.update(block)
    return md5.hexdigest(), sha.hexdigest()


def main():
    inventory = json.loads((OUT / "consolidated_inventory.json").read_text(encoding="utf-8"))
    plan = json.loads((ACQ / "download_plan.json").read_text(encoding="utf-8"))
    budget = json.loads((ACQ / "budget.json").read_text(encoding="utf-8"))
    if any(r["status"] == "reserved" for r in budget["requests"]): raise ValueError("Ainda há transferência em andamento.")
    if sum(r["observed_bytes"] for r in budget["requests"]) != budget["observed_body_bytes"]:
        raise ValueError("Contabilidade de bytes inconsistente.")
    if budget["charged_body_bytes"] + budget["protocol_margin_bytes"] > 10_000_000_000:
        raise ValueError("Orçamento excedido.")
    sessions = {s["session"]: s for s in inventory["all_sessions"]}
    catalog = json.loads((ACQ / "remote_zip_catalog.json").read_text(encoding="utf-8"))
    entries = {e["name"]:e for e in catalog["entries"]}
    sources = []
    video_verified = []
    for item in inventory["files"]:
        path=ROOT/item["path"]
        row={**item,"is_new_in_stage":False,"network_body_bytes_attributed":0}
        if item["kind"]=="mp4":
            session=sessions[item["session"]]
            md5,sha=hashes(path)
            if md5!=session["video_checksum"].removeprefix("md5:") or sha!=item["sha256"] or path.stat().st_size!=session["video_size_bytes"]:
                raise ValueError("Vídeo diverge do publicador/inventário.")
            new=item["session"] in plan["selection"]["selected_sessions"]
            row.update(source_url=session["video_url"],publisher_checksum=session["video_checksum"],publisher_checksum_verified=True,
                       license=plan["zenodo_license"],record_id=7672767,is_new_in_stage=new,
                       network_body_bytes_attributed=item["size_bytes"] if new else 0)
            video_verified.append(item["session"])
            print(f'Final checksum verified: {item["session"]}',flush=True)
        else:
            name=path.relative_to(ROOT/"data/raw").as_posix()
            entry=entries[name]
            crc=0
            with path.open("rb") as stream:
                for block in iter(lambda:stream.read(1024*1024),b""):crc=zlib.crc32(block,crc)
            if f"{crc&0xffffffff:08x}"!=entry["crc32"] or path.stat().st_size!=entry["size_bytes"] or digest(path)!=item["sha256"]:
                raise ValueError("CSV/NPY diverge de CRC/tamanho/SHA.")
            row.update(source_url=catalog["source_url"],zip_member=name,publisher_checksum="crc32:"+entry["crc32"],
                       publisher_checksum_verified=True,zip_etag=catalog["etag"],license="specific S3 data terms not confirmed",
                       is_new_in_stage=item["kind"]=="npy",delivery="ZIP member bytes, preserved after decompression")
        sources.append(row)
    compatibility=json.loads((ACQ/"npy_compatibility.json").read_text(encoding="utf-8"))
    for member in compatibility["files"]:
        rec=member["compressed_receipt"];path=ROOT/rec["path"]
        if digest(path)!=rec["sha256"]:raise ValueError("Cache comprimido diverge.")
        sources.append({"path":rec["path"],"size_bytes":rec["size_bytes"],"sha256":rec["sha256"],"kind":"zip_member_compressed",
                        "source_url":rec["url"],"zip_member":member["zip_entry"]["name"],"is_new_in_stage":True,
                        "network_body_bytes_attributed":rec["size_bytes"],"publisher_checksum_verified":False,
                        "note":"Local SHA for compressed bytes; official CRC was verified on decompressed NPY."})
    for path in sorted((ACQ/"official").rglob("*")):
        if not path.is_file():continue
        rel=path.relative_to(ACQ/"official").as_posix()
        url="https://zenodo.org/api/records/7672767" if rel=="zenodo_7672767.json" else f'https://raw.githubusercontent.com/KDMStromback/mm-fit/{plan["official_notebook_commit"]}/{rel}'
        sources.append({"path":path.relative_to(ROOT).as_posix(),"size_bytes":path.stat().st_size,"sha256":digest(path),
                        "kind":"official_metadata_or_reference_code","source_url":url,"is_new_in_stage":True,
                        "network_body_bytes_attributed":path.stat().st_size,"publisher_checksum_verified":False})
    attributed=sum(s["network_body_bytes_attributed"] for s in sources)
    control_bytes=budget["observed_body_bytes"]-attributed
    if control_bytes<0:raise ValueError("Bytes atribuídos contam um arquivo mais de uma vez.")
    existing=json.loads((OUT/"history_before.json").read_text(encoding="utf-8"))
    if any(digest(ROOT/name)!=sha for name,sha in existing.items()):raise ValueError("Arquivo histórico mudou.")
    pending=[]
    for sid in inventory["selected_sessions"]:
        manifest_path=ROOT/("docs/manifests/w16_selection_v2.json" if sid=="w16" else f"docs/manifests/stage4_1/{sid}_selection_pending_v1.json")
        if manifest_path.exists():
            m=json.loads(manifest_path.read_text(encoding="utf-8"));validate_manifest(m)
            if sid!="w16" and approved_segments(m):raise ValueError("Aprovação humana nova não autorizada.")
            rows=[(e["id"],e["exercise"],e["source_csv_record"],e["original_frames"],e["candidate_video_frames"],e["status"]) for e in m["entries"] if e["status"]!="approved_human"]
        else:
            rows=[(f'{sid}-row{r["csv_record"]:03d}',r["activity"],r["csv_record"],{"start":r["start_frame"],"end":r["end_frame"]},None,"pending_alignment_investigation") for r in sessions[sid]["annotations"] if r["activity"] in CLASSES]
        for identity,activity,record,original,candidate,status in rows:
            pending.append({"segment_id":identity,"session":sid,"participant_id":sessions[sid]["participant_id"],"exercise_from_csv":activity,
                            "csv_record":record,"original_start":original["start"],"original_end":original["end"],
                            "candidate_start":None if candidate is None else candidate["start"],"candidate_end":None if candidate is None else candidate["end"],
                            "status":status,"split_proposal":sessions[sid]["proposed_split"],"alignment_status":"unresolved"})
    if len(pending)!=inventory["pending_records_total"]:raise ValueError("Contagem de pendências divergente.")
    approved=inventory["approved_dataset"]
    for key in ("all_approved_windows","complete_case_subset"):
        info=approved[key]
        path=ROOT/info["path"]
        if digest(path)!=info["sha256"]:raise ValueError("Subconjunto aprovado diverge.")
        with np.load(path,allow_pickle=False) as a:
            assert a["values"].dtype.kind=="f" and a["values"].shape[1]==36
            assert (a["split"]=="train").all() and (a["participant_id"]==5).all()
            if key=="complete_case_subset":assert np.isfinite(a["values"]).all() and a["valid"].all()
            else:assert np.isnan(a["values"][~a["valid"]]).all()
    groups=[set(v) for v in inventory["proposed_split"]["participants"].values()]
    if any(groups[i]&groups[j] for i in range(3) for j in range(i+1,3)):raise ValueError("Vazamento de participante.")
    logs=OUT/"checks";logs.mkdir(exist_ok=False)
    test=subprocess.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","--tb=short"],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace")
    pip=subprocess.run([sys.executable,"-m","pip","check"],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace")
    for name,result in (("pytest.txt",test),("pip_check.txt",pip)):
        with (logs/name).open("x",encoding="utf-8") as stream:stream.write(result.stdout+result.stderr)
    match=re.search(r"(\d+) passed in ([\d.]+)s",test.stdout)
    if test.returncode or pip.returncode or not match:raise ValueError("Verificações finais falharam; consultar logs.")
    save_json(OUT/"file_sources_manifest.json",{"created_at_utc":utcnow(),"files":sources,"control_range_body_bytes_not_stored_as_original_files":control_bytes},exclusive=True)
    with (OUT/"file_sources.csv").open("x",encoding="utf-8",newline="") as stream:
        names=["path","kind","size_bytes","sha256","source_url","publisher_checksum","publisher_checksum_verified","is_new_in_stage","network_body_bytes_attributed"]
        writer=csv.DictWriter(stream,fieldnames=names,extrasaction="ignore");writer.writeheader();writer.writerows(sources)
    with (OUT/"pending_segments.csv").open("x",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(pending[0]));writer.writeheader();writer.writerows(pending)
    report={"validated_at_utc":utcnow(),"download_body_bytes_observed":budget["observed_body_bytes"],
            "download_GB_decimal":budget["observed_body_bytes"]/1e9,"charged_conservative_bytes":budget["charged_body_bytes"],
            "protocol_margin_bytes":budget["protocol_margin_bytes"],"limit_bytes":budget["limit_bytes"],
            "within_budget":True,"video_sessions_verified":sorted(video_verified),"new_video_sessions":plan["selection"]["selected_sessions"],
            "npy_members_crc_verified":2,"csvs_crc_verified":21,"file_inventory_count":len(sources),"all_local_hashes_verified":True,
            "historical_files_unchanged":len(existing),"approved_segments":approved["approved_segments"],
            "pending_records":len(pending),"pending_candidate_segments":sum(p["candidate_start"] is not None for p in pending),
            "priority_clips":inventory["priority_review_clips"],"no_pending_segment_in_approved_dataset":True,
            "no_classifier_training":True,"split_has_no_participant_overlap":True,"acquisition_errors":budget["errors"],
            "http_error_count":sum("HTTPError" in e["error"] for e in budget["errors"]),
            "local_checkpoint_error_count":sum("budget.json.checkpoint" in e["error"] for e in budget["errors"]),
            "pytest":{"passed":int(match.group(1)),"elapsed_seconds":float(match.group(2)),"exit_code":test.returncode},
            "pip_check":{"exit_code":pip.returncode,"stdout":pip.stdout.strip()},"free_disk_bytes_after":shutil.disk_usage(ROOT).free,
            "consolidated_inventory_sha256":digest(OUT/"consolidated_inventory.json")}
    save_json(OUT/"validation_report.json",report,exclusive=True)
    docs=ROOT/"docs/reports/stage4_1_dataset_report.md"
    lines=["# MM-Fit — Etapa 4.1: aquisição e preparação supervisionada", "",
           f'Conteúdo HTTP adicional efetivamente recebido: **{report["download_GB_decimal"]:.9f} GB decimais** ({report["download_body_bytes_observed"]:,} bytes). O w16/CSVs já existentes não foram baixados novamente. O contador inclui metadados, índice/cabeçalhos ZIP e NPY comprimidos; não conta novamente o tamanho descomprimido.', "",
           f'Orçamento: 10.000.000.000 bytes. Cobrança conservadora: {budget["charged_body_bytes"]:,} bytes, mais margem de {budget["protocol_margin_bytes"]:,} bytes; dentro do limite. A pausa/retomada para concorrência reteve reserva de bytes não utilizados, registrada no comprovante; isso não é tráfego fictício contabilizado como observado.', "",
           "## Sessões, pessoas e séries anotadas", "", "| Sessão | Participante | Grupo proposto | Agachamento | Rosca | Polichinelo |", "| --- | ---: | --- | ---: | ---: | ---: |"]
    for sid in inventory["selected_sessions"]:
        s=sessions[sid];c=s["series_by_class"]
        lines.append(f'| {sid} | {s["participant_id"]} | {s["proposed_split"]} | {c[CLASSES[0]]} | {c[CLASSES[1]]} | {c[CLASSES[2]]} |')
    lines += ["",f'Total selecionado: **{inventory["selected_mvp_series"]} séries anotadas** das três classes, de {len(inventory["selected_participants"])} participantes. Contagens são rótulos de séries originais, não segmentos aprovados ou repetições medidas. Os 21 CSVs completos contêm {inventory["all_csv_series"]} séries de todas as atividades.',"",
              "A seleção maximiza participantes novos, depois cobertura das três classes por pessoa e então minimiza bytes, usando somente um vídeo por nova pessoa. w19 acrescenta participante com duas classes; não possui polichinelos anotados. Participantes 3/4 ficaram fora da aquisição por relação cobertura/custo. O planejamento foi feito antes de treinar ou avaliar modelos.","",
              "## NPY e integridade", "",
              "Os membros reais w16_pose_2d.npy e w16_pose_3d.npy foram obtidos por HTTP Range do ZIP oficial, com tamanho/CRC conferidos e originais preservados. Formas observadas: **(2,77491,19)** e **(3,77491,18)**: 18 e 17 articulações mais a coluna de frame. O intervalo de referência é 3052–80546; índice de linha zero não significa frame zero. Não foi inferido offset/escala de tempo.","",
              "Essas representações e seus scores não equivalem ao MediaPipe de 33 pontos. Não foram convertidas nem misturadas às features. Os MP4 completos selecionados passaram em tamanho, MD5 publicado no Zenodo e SHA-256 local. A validação de checksum garante os bytes, não a sincronização dos rótulos. O ZIP tem ETag multipart e esse identificador não foi tratado como MD5 integral.","",
              "## Dados aprovados e pendências", "",
              f'Continuam utilizáveis **{approved["approved_segments"]} segmentos / {approved["approved_frames"]} frames**, de w16/participante 5. Reutilizamos o pipeline MediaPipe e as features já executados/validados, evitando inferência redundante. Há 12 janelas aprovadas com máscaras (4 por classe) e um subconjunto explícito de 9 completas (4 agachamentos, 4 roscas, 1 polichinelo), sem imputação.',"",
              f'Existem **{len(pending)} registros pendentes**, incluindo os 7 já pendentes de w16. Há {report["pending_candidate_segments"]} candidatos com intervalo central proposto; os demais precisam de seleção/revisão específica, sem correção automática. Foram gerados {report["priority_clips"]} clipes prioritários e folhas com contexto anterior/interno/posterior às fronteiras. Todos os novos intervalos permanecem pendentes.',"",
              "Não executamos MediaPipe/features nos novos trechos sem alinhamento suficientemente confiável, nem criamos aprovação humana. Esses trechos não entram no conjunto aprovado. As versões existentes de manifesto/política continuam preservadas; os novos manifestos são arquivos separados e estão com mapping.status=unresolved.","",
              "Proposta: treino participantes 0/1/2/5/8; validação 6; teste 7/9. Nenhum participante aparece em mais de um grupo, e todas as sessões da mesma pessoa recebem o mesmo destino no inventário. Validação/teste ainda não têm janelas humanamente aprovadas; a proposta não é uma avaliação executada. Não basta repartir aleatoriamente janelas correlacionadas.","",
              "w16 já orientou a engenharia exploratória de atributos e por isso permanece no treino, não em um teste supostamente intocado. A divisão foi fixada antes das features dos novos participantes e de qualquer avaliação de classificador. A formulação curta do plano original é esclarecida aqui sem reescrever aquele comprovante histórico.","",
              f'Houve {report["local_checkpoint_error_count"]} bloqueio(s) local(is) transitório(s) de checkpoint no Windows e {report["http_error_count"]} erro(s) HTTP. O bloqueio foi registrado e recuperado por retomada do parcial; o código agora também tenta novamente a substituição atômica antes de propagar PermissionError. Todos os checksums finais passaram. O histórico de erro não foi apagado.',"",
              "## Arquivos, verificações e próximos passos", "",
              "- [Inventário consolidado](../../data/processed/training_preparation/stage4_1/consolidated_inventory.json), [sessões CSV](../../data/processed/training_preparation/stage4_1/sessions.csv) e [arquivos com URLs/checksums/SHA](../../data/processed/training_preparation/stage4_1/file_sources_manifest.json).",
              "- [Fila visual de revisão](../../data/processed/training_preparation/stage4_1/review_index.html) e [pendências CSV](../../data/processed/training_preparation/stage4_1/pending_segments.csv).",
              "- [Dataset aprovado/proveniência](../../data/processed/training_preparation/stage4_1/approved/provenance.json) e [validação final](../../data/processed/training_preparation/stage4_1/validation_report.json).",
              "- [Orçamento e requisições](../../data/raw/mmfit_acquisition/stage4_1/budget.json), [plano](../../data/raw/mmfit_acquisition/stage4_1/download_plan.json) e [compatibilidade NPY](../../data/raw/mmfit_acquisition/stage4_1/npy_compatibility.json).", "",
              f'Pytest: **{report["pytest"]["passed"]} testes passaram em {report["pytest"]["elapsed_seconds"]:.2f} s**. `pip check`: {pip.stdout.strip()}. Foram conferidos os hashes de {len(existing)} arquivos históricos e preservados seus bytes. Espaço livre final observado: {report["free_disk_bytes_after"]/1e9:.2f} GB.',"",
              "Para iniciar treino com avaliação por pessoa: revisar clipes/fronteiras dos novos participantes, registrar aprovações em novas versões de manifesto, validar a seleção e então aplicar o mesmo MediaPipe/qualidade/atributos. A orquestração atual desses comandos permanece deliberadamente vinculada aos três trechos w16; uma generalização futura deverá aceitar somente novos manifestos aprovados, preservando a porta de qualidade e as funções geométricas já testadas. Definir tratamento de NaN apenas no treino e manter IDs/classe fora de X. Não houve classificador, contagem, interface ou métrica de desempenho nesta etapa.","",
              "Licenças: o registro Zenodo de vídeos declara CC BY 4.0; preservamos origem e atribuição ao MM-Fit. A licença específica dos NPY/CSVs do ZIP permanece não confirmada; não estendemos automaticamente MIT do código ou CC BY dos vídeos a esses membros. Referências: [MM-Fit](https://mmfit.github.io/), [Zenodo 7672767](https://zenodo.org/records/7672767), [artigo DOI 10.1145/3432701](https://doi.org/10.1145/3432701)."]
    with docs.open("x",encoding="utf-8") as stream:stream.write("\n".join(lines)+"\n")
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()
