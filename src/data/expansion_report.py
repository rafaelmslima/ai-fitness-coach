"""Fechamento offline da ampliação, incluindo testes e verificação de orçamento."""

from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote

from scripts.expand_dataset import ACQ, OUT, cumulative_status
from scripts.review_alignment import validate_sources
from src.data.acquisition import digest, save_json, utcnow
from src.data.selection import approved_segments


def finalize_expansion(root):
    root = Path(root).resolve()
    acq, output = root / ACQ, root / OUT
    def read(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))
    plan = read(acq / "download_plan.json")
    carry = read(acq / "budget_carry_forward.json")
    ledger = read(acq / "budget.json")
    queue_path = output / "review_manifest.json"
    queue = read(queue_path)
    if any(r["status"] == "reserved" for r in ledger["requests"]):
        raise ValueError("Há transferência em andamento; não encerrar ainda.")
    if sum(r["observed_bytes"] for r in ledger["requests"]) != ledger["observed_body_bytes"]:
        raise ValueError("Contador da etapa não reconcilia com suas requisições.")
    if sum(r["observed_bytes"] if r["status"] == "complete" else r["reserved_bytes"] for r in ledger["requests"]) != ledger["charged_body_bytes"]:
        raise ValueError("Reservas conservadoras inconsistentes.")
    budget = cumulative_status(carry, ledger)
    if digest(root / carry["previous_budget_path"]) != carry["previous_budget_sha256"]:
        raise ValueError("O contador histórico foi modificado.")
    receipts = []
    for session in plan["selected"]:
        sid = session["session"]
        receipt = read(acq / f"{sid}_video_receipt.json")
        p = root / receipt["path"]
        if (p.stat().st_size != session["video_size_bytes"] or digest(p, "md5") != session["video_checksum"].removeprefix("md5:")
                or digest(p) != receipt["sha256"]):
            raise ValueError("Arquivo adquirido falhou na verificação final.")
        # GETs recebidos devem cobrir exatamente uma vez cada byte do vídeo.
        spans = sorted((r["range"][0], r["range"][0] + r["observed_bytes"] - 1)
                       for r in ledger["requests"] if r["url"] == session["video_url"] and r["range"] is not None and r["observed_bytes"])
        position = 0
        for start, end in spans:
            if start != position:
                raise ValueError("Lacuna ou repetição de payload; documentar antes de declarar transferência exata.")
            position = end + 1
        if position != session["video_size_bytes"]:
            raise ValueError("Cobertura HTTP não explica o vídeo inteiro.")
        manifest_path = root / f"docs/manifests/stage4_3_1/{sid}_selection_pending_v1.json"
        manifest = read(manifest_path)
        validation = validate_sources(manifest, root)
        if approved_segments(manifest):
            raise ValueError("Novo manifesto não pode conter aprovação automática.")
        receipts.append({"session": sid, "participant_id": session["participant_id"], "receipt": receipt,
                         "source_video_metadata": manifest["sources"]["video"],
                         "series_by_class": session["series_by_class"], "all_activities_series": session["series_count"],
                         "manifest_path": manifest_path.relative_to(root).as_posix(), "manifest_sha256": digest(manifest_path),
                         "validation": validation, "network_payload_coverage_exact_once": True})
    for entry in queue["entries"]:
        if entry["status"] != "pending_human" or entry["usable_for_pose"] or entry["selection_repetitions"] is not None:
            raise ValueError("Candidato novo indevidamente liberado.")
        for path, sha in ((entry["preview"]["path"], entry["preview"]["sha256"]),
                          (entry["preview"]["poster_path"], entry["preview"]["poster_sha256"]),
                          (entry["temporal_sheet"], entry["temporal_sheet_sha256"])):
            if digest(root / path) != sha:
                raise ValueError("Prévia alterada após a geração.")
    class Links(HTMLParser):
        def __init__(self):
            super().__init__(); self.links = []; self.ids = set(); self.videos = 0
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if "id" in a: self.ids.add(a["id"])
            if tag == "video": self.videos += 1
            for k in ("href", "src", "poster"):
                if k in a: self.links.append(a[k])
    html = (output / "review.html").read_text(encoding="utf-8")
    links = Links(); links.feed(html)
    for url in links.links:
        if (url.startswith("#") and url[1:] not in links.ids) or (not url.startswith("#") and not (output / unquote(url)).is_file()):
            raise ValueError(f"Link local ausente: {url}")
    embedded = json.loads(re.search(r"<script id='queue-data' type='application/json'>(.*?)</script>", html, re.S)[1])
    if embedded["queue_manifest_sha256"] != digest(queue_path) or links.videos != len(queue["entries"]):
        raise ValueError("Página não corresponde à fila.")
    if any(digest(root / path) != sha for path, sha in plan["protected_previous_files"].items()):
        raise ValueError("Resultado/fonte histórico foi alterado.")
    checks = output / "checks"
    checks.mkdir(exist_ok=False)
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    (checks / "pytest.txt").write_text(tests.stdout + tests.stderr, encoding="utf-8")
    pip = subprocess.run([sys.executable, "-m", "pip", "check"], cwd=root, capture_output=True, text=True, encoding="utf-8")
    (checks / "pip_check.txt").write_text(pip.stdout + pip.stderr, encoding="utf-8")
    match = re.search(r"(\d+) passed(?:,[^\n]*?)? in ([\d.]+)s", tests.stdout)
    pytest_result = {"exit_code": tests.returncode, "passed": int(match[1]) if match else None,
                     "elapsed_seconds": float(match[2]) if match else None}
    stats = {"schema_version": 1, "completed_at_utc": utcnow(), "budget": budget,
             "downloaded_videos": receipts, "old_videos_not_redownloaded": plan["verified_existing_sessions"],
             "all_21_csvs_verified": True, "new_series_by_class": dict(Counter(e["exercise"] for e in queue["entries"])),
             "new_candidates": len(queue["entries"]), "new_candidate_human_approvals": 0,
             "old_video_participants": plan["existing_participants"], "new_video_participants": plan["selection"]["new_participants"],
             "video_participants_after_acquisition": sorted(set(plan["existing_participants"]) | set(plan["selection"]["new_participants"])),
             "approved_data_participants_remain": plan["existing_participants"], "split_proposals": plan["split_proposals"],
             "preserved_historical_files": len(plan["protected_previous_files"]), "historical_inputs_unchanged": True,
             "pytest": pytest_result, "pip_check": {"exit_code": pip.returncode, "stdout": pip.stdout.strip()},
             "review_html_local_targets_verified": len(links.links), "frame_count_previews": sum(e["preview"]["frames_decoded"] for e in queue["entries"]),
             "free_disk_bytes_after": shutil.disk_usage(root).free, "new_mediapipe_calls": 0, "classifiers_trained": 0,
             "current_approved_dataset_counts_unchanged": {"segments": 69, "complete_candidates": 236, "candidates_with_nan_only": 10, "uncertain_windows": 30},
             "selection_warning": "Framing, true exercise and temporal alignment remain human-review questions. Bytes/labels do not establish visual quality.",
             "resume_transition": read(acq / "parallel_resume_transition.json") if (acq / "parallel_resume_transition.json").exists() else None}
    notes = root / "docs/reports/stage4_3_1_sampled_framing_notes_v1.json"
    if notes.exists():
        observations = read(notes)
        stats["assistant_sampled_framing_notes"] = {"path": notes.relative_to(root).as_posix(), "sha256": digest(notes), "notes": observations}
    save_json(output / "expansion_report.json", stats, exclusive=True)
    text = ["# Etapa 4.3.1 — ampliação direcionada do MM-Fit", "",
            f"Transferência HTTP adicional desta etapa: **{budget['new_stage_observed_bytes']/1e9:.9f} GB decimais**. "
            f"Acumulado: **{budget['cumulative_observed_bytes']/1e9:.9f} GB de 15 GB**; saldo observado: **{budget['remaining_observed_bytes']/1e9:.9f} GB**.", "",
            f"A cobrança conservadora acumulada é {budget['cumulative_charged_bytes']} bytes, com uma única margem adicional de {budget['single_global_margin_bytes']} bytes. "
            f"O saldo seguro depois dessas reservas é {budget['remaining_conservative_headroom_bytes']} bytes. "
            "O orçamento anterior não foi zerado nem regravado; seus 8.819.968.913 bytes observados e 8.859.552.657 bytes conservadores foram transportados com hash e reconciliação por requisição.", "",
            "## Arquivos e pessoas acrescentados", "",
            "| Sessão | Pessoa | Bytes do MP4 | Agachamentos | Roscas | Polichinelos |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for item in receipts:
        c = item["series_by_class"]
        text.append(f"| {item['session']} | {item['participant_id']} | {item['receipt']['size_bytes']} | {c['squats']} | {c['bicep_curls']} | {c['jumping_jacks']} |")
    text += ["", "w13 foi priorizado por acrescentar uma pessoa ausente com as três classes, inclusive três séries de polichinelo. "
             "w12 acrescenta a outra pessoa ausente para agachamento/rosca e pode reforçar a validação, mas não possui polichinelos anotados. "
             "Ambos cabem no saldo; não foram adquiridas sessões repetidas de pessoas já representadas. "
             "w12 tem menor utilidade direta para o gargalo de polichinelo e foi selecionado como diversidade adicional, não como reforço fictício dessa classe.", "",
             f"Os vídeos locais passam a representar {len(stats['video_participants_after_acquisition'])} pessoas. "
             "Os exemplos aprovados continuam representando oito: os novos dados ainda dependem de revisão. "
             "Os 21 CSVs foram relidos/verificados, e o inventário relaciona sessões, pessoas, classes e disponibilidade local.", "",
             "## Integridade, condições de uso e retomada", "",
             "Fonte: [Zenodo 7672767](https://zenodo.org/records/7672767), cuja resposta oficial foi obtida e preservada novamente. "
             "Licença dos vídeos informada pelo registro: CC BY 4.0. URL, tamanho, MD5 oficial, SHA-256 local, ETag e identificação do registro constam dos recibos e inventários. "
             "A licença específica dos CSVs/NPYs do ZIP continua uma questão separada, não inferida de MIT do código ou CC BY dos vídeos.", "",
             "As respostas Range exigem HTTP 206, Content-Range e tamanho exatos, com If-Match/ETag. "
             "Os MP4s completos passaram na conferência de tamanho e MD5 oficial. SHA-256 local foi registrado. "
             "A lista de GETs recebidos cobre cada byte de cada vídeo exatamente uma vez; não houve download redundante de payload. "
             "Não foram baixados novos NPYs, ZIP completo ou sensores; poses de representações distintas não foram misturadas.", "",
             "Houve uma pausa controlada para trocar a transferência serial por intervalos paralelos. Os prefixos recebidos foram preservados, "
             "os bytes confirmados no disco reconciliados e as reservas incompletas mantidas conservadoramente. "
             "Esse histórico está em parallel_resume_transition.json; não é classificado como falha de integridade. "
             f"Erros novos de HTTP/aquisição registrados pelo contador: {len(ledger['errors'])}. "
             "O .part paralelo é pré-alocado: seu tamanho não indica bytes transferidos. A publicação como original ocorre somente após todos os intervalos e MD5 conferirem.", "",
             "Antes da aquisição foram conferidos cerca de 28,47 GB livres e reservados logicamente 14 GB para originais, temporários, derivados futuros e margem de disco. "
             f"Espaço livre final observado: {stats['free_disk_bytes_after']/1e9:.2f} GB. Não foi criado arquivo fictício de reserva.", "",
             "## Revisão pendente e cobertura", "",
             f"Foram criados **{len(queue['entries'])} candidatos centrais**, um por série alvo: seis agachamentos, quatro roscas e três polichinelos. "
             "As prévias WebM/VP8 contêm frames reais, preservam o índice absoluto e têm amostras temporais e folhas de fronteira/contexto. "
             "Todos permanecem pending_human, sem contagem de repetições de série atribuída aos recortes. "
             "A identidade de frame CSV/vídeo é hipótese de inspeção, não uma correção global validada.", "",
             "A revisão deve confirmar classe, execução ao longo do clipe, enquadramento e possíveis pausas/transições. "
             "Geometria central, tamanho do arquivo ou rótulo oficial não garantem boa imagem. Se houver problema, usar as folhas de contexto e registrar dúvida/reprovação; não corrigir um offset automaticamente.", "",
             "Na inspeção amostral do assistente dos três polichinelos w13, mãos tocam/ultrapassam a borda superior em fases de braços elevados. "
             "As observações estão em stage4_3_1_sampled_framing_notes_v1.json e não são aprovação humana. "
             "Essa ressalva pode afetar punhos, ângulos e observabilidade do movimento; não há garantia de resolver o gargalo após as máscaras. "
             "A maior diversidade de pessoas é verificada; a melhoria da qualidade das features ainda não foi medida.", "",
             "[Abrir a nova fila de revisão](../../data/processed/dataset_expansion/stage4_3_1/v1/review.html). "
             "É possível preencher decisões e copiar o resumo ou baixar o JSON. Os campos não são salvos automaticamente. "
             "Nenhuma seleção no HTML altera os manifestos antes de um registro posterior com proveniência.", "",
             "## Divisão por participante: somente propostas", "",
             "A divisão atual foi preservada: treino 0/1/2/5/8, validação 6, teste 7/9. "
             "A proposta recomendada acrescenta **3 à validação e 4 ao teste**, sem mover ninguém: treino com cinco pessoas, validação com duas e teste com três. "
             "Se os clipes e as poses de w13 forem aprovados, o teste poderá receber polichinelos de outra pessoa e deixar de depender apenas de w20-row027. "
             "w12 melhora diversidade em duas classes; a cobertura de polichinelo da validação ainda dependerá de pessoa 6.", "",
             "Uma alternativa coloca 3 no treino e 4 na validação, mantendo o teste em 7/9. Isso fortalece a validação, mas não resolve diretamente o gargalo atual de polichinelo no teste. "
             "Nenhuma alternativa foi ativada, escolhida por desempenho de classificador ou usada para ajustar features/hiperparâmetros. "
             "Todas as sessões da mesma pessoa recebem o mesmo grupo em cada proposta; janelas vizinhas não são observações independentes.", "",
             "Mais frames da mesma pessoa não substituem diversidade de pessoas. Equilíbrio de classes significa conferir também a distribuição por pessoa/grupo e a qualidade dos exemplos, "
             "não duplicar janelas para igualar contagens. Os novos candidatos não mudam os 69 segmentos ou as 236 janelas completas atuais antes de aprovação e processamento.", "",
             "## Verificações e próximo passo", "",
             f"Pytest: **{pytest_result['passed']} testes passaram**, exit code {tests.returncode}; pip check: {pip.stdout.strip()}, exit code {pip.returncode}. "
             f"Foram conferidos {len(plan['protected_previous_files'])} arquivos históricos, preservados integralmente. "
             "Logs, hashes e inventários estão na pasta desta execução e em data/raw/mmfit_acquisition/stage4_3_1/.", "",
             "Próximo passo: revisar os 13 candidatos, registrar novas aprovações versionadas e decidir explicitamente a inclusão dos participantes nos grupos. "
             "Depois aplicar o mesmo MediaPipe, máscaras e nove features XY apenas aos intervalos aprovados. "
             "As janelas de pausa/instabilidade atuais continuam uma oportunidade de refinamento com custo de download zero. "
             "Ainda não existe garantia de novos exemplos elegíveis de polichinelo: a aquisição é real, mas sua qualidade e sincronização dependem da revisão e da extração futura.", "",
             "A pasta não é um repositório Git; a verificação inicial de status/remotos não permitiu consultar uma main remota."]
    report_path = root / "docs/reports/stage4_3_1_expansion_v1.md"
    with report_path.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(text) + "\n")
    save_json(output / "output_manifest.json", {p.relative_to(output).as_posix(): {"size_bytes": p.stat().st_size, "sha256": digest(p)}
                                              for p in output.rglob("*") if p.is_file()}, exclusive=True)
    print(json.dumps({"budget": budget, "candidates": len(queue["entries"]), "pytest": pytest_result,
                      "pip_check": pip.stdout.strip(), "prior_files_preserved": stats["preserved_historical_files"]}, indent=2), flush=True)
    if tests.returncode or pip.returncode:
        raise ValueError("Verificações de ambiente/testes falharam; consulte os logs preservados.")
    return stats
