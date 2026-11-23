"""HTML de inspeção de contagem; nunca atribui gabarito humano."""
from html import escape
from pathlib import Path
from urllib.parse import quote
import os


def render_review(root, output, template, records):
    by_id = {r["segment_id"]: r for r in records}
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>RA-04 — revisão de ciclos completos</title><style>body{font:16px system-ui;max-width:1100px;margin:30px auto;padding:20px}video{width:640px;max-width:100%}img{max-width:100%}section{border-top:1px solid #bbb;margin-top:25px;padding-top:12px}.notice{padding:16px;background:#fff1cd}</style>",
        "<h1>Contador preliminar: referências humanas pendentes</h1>",
        "<p class='notice'>Não use a quantidade da série do CSV. Conte somente ciclos completos que começam e terminam dentro do recorte: base → extremo → base. Um ciclo bilateral de rosca vale uma repetição, não duas. Um movimento iniciado antes ou sem retorno no fim não entra.</p>",
        "<p>Primeiro conte no vídeo, depois compare com o gráfico. Linhas verdes são conclusões do algoritmo, não gabarito. Vermelho indica perda de observação/reset. Informe ID, quantidade humana de ciclos completos e ressalvas; se não puder decidir, registre inconclusivo. Nas roscas, a revisão padrão é bilateral: se os braços alternam ou não há visão suficiente, registre a modalidade observada e deixe a referência inconclusiva para esse modo. Não alteramos aprovações anteriores dos overlays.</p>",
        "<p>Arquivos: <a href='review_template.json'>template de referência</a>, <a href='parameters_frozen.json'>parâmetros/evidências</a>, <a href='audit_report.json'>relatório sem métricas inventadas</a>.</p>"]
    for item in template["segments"]:
        sid = item["segment_id"]
        preview = quote(Path(os.path.relpath(root / item["preview_path"], output)).as_posix(), safe="/.")
        result = by_id[sid]
        parts.append(f"<section><h2>{escape(sid)} — {escape(item['exercise'])}</h2><p>Pessoa {item['participant_id']}, {item['split']}; frames {item['video_frames']['start']}–{item['video_frames']['end']}.</p>")
        parts.append(f"<video controls preload='metadata' src='{escape(preview, quote=True)}'></video>")
        parts.append(f"<details><summary>Ver resultado algorítmico e gráfico após contar</summary><p>Status: {result['status']}; contagem: {result['repetitions']}; ciclos observados: {result['observed_complete_cycles']}.</p><img src='{sid}/diagnostic.png' alt='Estados e ciclos'><p>Referência humana permanece pendente.</p></details></section>")
    parts.append("</html>")
    with (output / "review.html").open("x", encoding="utf8") as stream:
        stream.write("\n".join(parts))
