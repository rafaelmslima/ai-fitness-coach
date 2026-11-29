"""Comparação transparente: referências humanas preservadas inclusive quando divergem."""
from html import escape
from pathlib import Path
from urllib.parse import quote
import os


def render(root,out,report):
    parts=["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>RA-04 — comparação v1 e v2</title><style>body{font:16px system-ui;max-width:1150px;margin:30px auto;padding:18px}video{width:640px;max-width:100%}img{max-width:100%}table{border-collapse:collapse}th,td{border:1px solid #aaa;padding:6px}section{margin-top:30px;border-top:1px solid #aaa}.notice{background:#fff1c9;padding:16px}</style>",
        "<h1>Rodada única de refinamento — v1 preservada</h1>",
        "<p class='notice'>Referências confirmadas pelo usuário. Treino: seis recortes; validação: três recortes já observados no feedback, portanto não é teste cego ou avaliação externa. Nenhum ciclo foi completado artificialmente nas bordas para forçar igualdade.</p>",
        "<p>A v2 adapta amplitudes por trecho contínuo sem rótulos e conserva a FSM. Na rosca, cada braço tem FSM própria; eventos simultâneos são pareados uma vez, os alternados contam por braço. Referência e erro não alteram a política durante inferência.</p>",
        "<p><a href='comparison.json'>Comparação e métricas completas</a> · <a href='individual_diagnoses.json'>Diagnóstico individual</a> · <a href='policy_frozen.json'>Candidato pré-declarado</a></p>",
        "<table><tr><th>Recorte</th><th>Grupo</th><th>Humano</th><th>v1</th><th>v2</th><th>Erro absoluto v2</th><th>Modalidade v2</th></tr>"]
    for row in report["rows"]:
        parts.append("<tr>"+"".join(f"<td>{escape(str(row[k]))}</td>" for k in ("segment_id","split","human_count","v1_count","v2_count","v2_absolute_error","v2_mode"))+"</tr>")
    parts.append("</table>")
    for row in report["review_queue"]:
        sid=row["segment_id"]
        path=quote(Path(os.path.relpath(root/row["preview_path"],out)).as_posix(),safe="/.")
        parts.append(f"<section><h2>{sid}</h2><p>Frames {row['video_frames']['start']}–{row['video_frames']['end']}. Referência: {row['human_reference']['complete_cycles']}.</p><video controls preload='metadata' src='{escape(path,quote=True)}'></video><img src='{sid}/comparison.png' alt='Comparação dos sinais e eventos'><p>Diferenças persistentes precisam de análise, não significam autorização para alterar a referência humana ou inventar fase fora da imagem.</p></section>")
    parts.append("</html>")
    with (out/"review.html").open("x",encoding="utf8") as f:f.write("\n".join(parts))
