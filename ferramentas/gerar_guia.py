"""Gera o guia da trilha prática (guia_pdf/guia_trilha.html -> Guia_de_Estudos.pdf) a partir das missões.

Uso (na raiz):  .venv\\Scripts\\python.exe ferramentas\\gerar_guia.py   (precisa do Microsoft Edge)
"""
import html
import json
import importlib.util
import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
C = json.loads((RAIZ / "ferramentas" / "curso.json").read_text(encoding="utf-8"))
E = html.escape


def carregar(arq):
    spec = importlib.util.spec_from_file_location(arq.stem, arq)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


linhas, total = [], 0
for arq in sorted((RAIZ / "ferramentas" / "missoes").glob("cap*.py")):
    m = carregar(arq)
    n = int(re.search(r"\d+", arq.stem).group())
    passos = sum(1 for p in m.PASSOS if p[0] in ("tarefa", "arquivo"))
    modulos = [p[2] for p in m.PASSOS if p[0] == "arquivo"]
    total += passos
    linhas.append(f"<tr><td>{n}</td><td><b>{E(m.TITULO)}</b><br><span class='p'>{re.sub(r'`([^`]+)`', r'<code>\1</code>', E(m.ENTREGA.replace('PKG/', C['pkg_praticar'] + '/')))}</span></td>"
                  f"<td>{passos}</td><td><code>{'<br>'.join(E(x) for x in modulos) or '-'}</code></td></tr>")

CSS = """
@page{size:A4;margin:16mm 15mm 18mm 15mm}html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font-family:"Segoe UI",Calibri,Arial,sans-serif;color:#1f2933;font-size:11pt;line-height:1.55;margin:0}
.pg{break-after:page}.capa{height:250mm;display:flex;flex-direction:column;justify-content:center;
background:linear-gradient(160deg,#2f2a6b,#2f7d6d);color:#fff;border-radius:10px;padding:0 16mm}
.capa .tag{letter-spacing:.2em;text-transform:uppercase;font-size:10pt;opacity:.85}
.capa h1{font-size:30pt;margin:4mm 0 2mm;line-height:1.15}.capa h2{font-weight:400;font-size:15pt;color:#fff;border:0;margin:0 0 10mm}
.capa .lema{font-size:13pt;border-left:4px solid #9fe0c9;padding-left:5mm;max-width:145mm}
h2{color:#2f2a6b;font-size:18pt;margin:0 0 4mm;padding-bottom:2mm;border-bottom:2px solid #e6eef6}
h3{color:#2f2a6b;font-size:13pt;margin:6mm 0 2mm}code{font-family:Consolas,monospace;font-size:9.3pt;background:#f2f5f8;padding:0 4px;border-radius:3px}
kbd{border:1px solid #c9d2db;border-bottom-width:2px;border-radius:4px;padding:0 5px;font-size:9.5pt}
.passo{display:flex;gap:4mm;margin:0 0 3.5mm;break-inside:avoid}.n{flex:0 0 9mm;height:9mm;border-radius:50%;background:#2f2a6b;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700}
.box{border-radius:7px;padding:3mm 5mm;margin:3mm 0;break-inside:avoid}.dica{background:#e8f5ee;border-left:4px solid #2e7d5b}.aviso{background:#fff5df;border-left:4px solid #a86b00}
table{border-collapse:collapse;width:100%;font-size:9.8pt;margin:2mm 0}th{background:#2f2a6b;color:#fff;text-align:left;padding:2mm}
td{padding:1.6mm 2mm;border-bottom:1px solid #e3e8ee;vertical-align:top}tr:nth-child(even) td{background:#f7f9fb}.p{color:#5b6b7a;font-size:9pt}
.linha{display:flex;gap:3mm;margin:2mm 0}.min{flex:0 0 22mm;font-weight:700;color:#2f7d6d}
"""

desafios = "".join(f"<li>{d}</li>" for d in C["desafios"])
corpo = f"""
<section class="pg capa"><div class="tag">Guia de estudos · trilha prática</div>
<h1>{C['livro']}</h1><h2>{C['subtitulo']}</h2>
<p class="lema">{C['lema']}</p></section>

<section class="pg"><h2>1. Como a trilha funciona</h2>
<div class="passo"><div class="n">1</div><div><b>Missão</b>: o topo de cada caderno diz o que você vai construir para a Distribuidora Vitta e por quê.</div></div>
<div class="passo"><div class="n">2</div><div><b>Leitura essencial (opcional)</b>: capítulo e página do PDF de cada livro. Leia quando um passo gerar dúvida, não antes.</div></div>
<div class="passo"><div class="n">3</div><div><b>Passos</b>: uma explicação curta e uma célula vazia. Digite, rode com <kbd>Shift</kbd>+<kbd>Enter</kbd>. O atalho <code>sf("...")</code> manda o SQL para o Snowflake e devolve uma tabela.</div></div>
<div class="passo"><div class="n">4</div><div><b>Arquivos do projeto</b>: os passos com <code>%%writefile</code> gravam o módulo Python do capítulo 8 e o pipeline do capítulo 12 em <code>{C['pkg_praticar']}/</code>.</div></div>
<div class="passo"><div class="n">5</div><div><b>Gabarito</b> em <code>resolvidos/</code>. Os capítulos continuam o mesmo banco <code>ESTUDOS_SF</code>: faça na ordem.</div></div>
<h3>Primeira vez: a conta trial</h3>
<div class="passo"><div class="n">1</div><div>Crie a conta em <b>signup.snowflake.com</b> (30 dias, US$ 400 de créditos, sem cartão). Escolha <b>Enterprise</b>, <b>AWS</b> e região <b>US West (Oregon)</b> ou <b>US East (N. Virginia)</b>.</div></div>
<div class="passo"><div class="n">2</div><div>No terminal do VS Code, na pasta <code>{C['pasta']}</code>, rode <code>.venv\Scripts\python.exe ferramentas\configurar_conexao.py</code>. Ele cria uma chave no seu computador e mostra um <code>ALTER USER ... SET RSA_PUBLIC_KEY</code> para colar numa worksheet do Snowsight.</div></div>
<div class="passo"><div class="n">3</div><div>Abra <code>praticar/cap01_…ipynb</code>, escolha o kernel <b>.venv</b> e rode a Preparação. Deve aparecer a sua conta e o papel <i>ACCOUNTADMIN</i>.</div></div>
<div class="box aviso"><b>Custo:</b> o capítulo 1 cria um warehouse X-Small que desliga após 60 s parado e um monitor que suspende tudo em 20 créditos. A trilha inteira deve gastar poucos créditos da cota gratuita. Tasks, dynamic tables e o pipe ficam suspensos no fim de cada capítulo.</div>
</section>

<section class="pg"><h2>2. O que veio de cada livro</h2>
<p>Os dois livros se sobrepõem bastante. A trilha pega o melhor de cada um e deixa de fora o que outras trilhas desta pasta já cobrem (SQL genérico, janelas, modelagem com dbt, análise estilo BigQuery).</p>
<table><tr><th>Tema</th><th>Definitive Guide (Avila)</th><th>Data Engineering (Ferle)</th><th>Cap.</th></tr>
<tr><td>Custo, warehouses, caches</td><td>base (caps. 2 e 8)</td><td>complemento (cap. 9)</td><td>1, 2</td></tr>
<tr><td>Stages, COPY, descarga</td><td>base (cap. 6)</td><td>boas práticas (caps. 2 e 3)</td><td>3</td></tr>
<tr><td>JSON e evolução de schema</td><td>tipos (cap. 4)</td><td>base (cap. 4)</td><td>4</td></tr>
<tr><td>Time Travel e clone</td><td>base (caps. 3 e 7)</td><td>-</td><td>5</td></tr>
<tr><td>Streams e tasks</td><td>base (cap. 3)</td><td>incremental e orquestração (caps. 12 e 13)</td><td>6</td></tr>
<tr><td>Dynamic tables e Snowpipe</td><td>Snowpipe (cap. 6)</td><td>base (caps. 5 e 11)</td><td>7</td></tr>
<tr><td>Snowpark Python</td><td>UDFs (cap. 3)</td><td>base (cap. 6)</td><td>8</td></tr>
<tr><td>Desempenho e clustering</td><td>base (cap. 9)</td><td>complemento (cap. 8)</td><td>9</td></tr>
<tr><td>Governança</td><td>base (caps. 5 e 7)</td><td>complemento (cap. 10)</td><td>10</td></tr>
<tr><td>Compartilhamento e IA</td><td>sharing (cap. 10)</td><td>Cortex (cap. 7)</td><td>11</td></tr>
<tr><td>Testes e CI</td><td>clone para DevOps (cap. 8)</td><td>base (caps. 14 e 15)</td><td>12</td></tr>
</table>
<p class="p">Deixados de fora de propósito: tour do Snowsight e dashboards (cap. 11 do Guide, é interface), cargas de trabalho em geral (cap. 12 do Guide, é panorama) e a parte de SQL básico dos dois.</p>
</section>

<section class="pg"><h2>3. Mapa da trilha ({total} passos)</h2>
<table><tr><th>Cap.</th><th>Missão e entrega</th><th>Passos</th><th>Arquivos</th></tr>{''.join(linhas)}</table>
<h3>Rotina de 60 minutos</h3>
<div class="linha"><div class="min">0–5 min</div><div>Rode a Preparação e releia o Fechamento da última sessão.</div></div>
<div class="linha"><div class="min">5–45 min</div><div>Faça 2 a 4 passos. Antes de rodar, escreva o que espera ver; depois confira no Snowsight (Query History, Query Profile).</div></div>
<div class="linha"><div class="min">45–55 min</div><div>Rode <code>creditos()</code> e confira que nada ficou ligado (tasks, dynamic tables).</div></div>
<div class="linha"><div class="min">55–60 min</div><div>Preencha o Fechamento e faça commit + Sync no VS Code.</div></div>
<div class="box dica">Livros: <code>{C['pdf']}</code>. Os dados, os exercícios e o código são autorais.</div>
</section>
"""

saida = RAIZ / "guia_pdf" / "guia_trilha.html"
saida.parent.mkdir(exist_ok=True)
saida.write_text(f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Guia {C['livro']}</title>'
                 f"<style>{CSS}</style></head><body>{corpo}</body></html>", encoding="utf-8")
pdf = RAIZ / "Guia_de_Estudos.pdf"
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
import tempfile
perfil = tempfile.mkdtemp(prefix="edge_guia_")      # perfil separado: funciona mesmo com o Edge aberto
subprocess.run([edge, "--headless=new", "--disable-gpu", f"--user-data-dir={perfil}", "--no-pdf-header-footer",
                f"--print-to-pdf={pdf}", saida.as_uri()], check=True, capture_output=True, timeout=120)
import time
for _ in range(60):                                  # o Edge às vezes termina de gravar depois de sair
    if pdf.exists():
        break
    time.sleep(0.5)
print("Guia gerado:", pdf, pdf.exists())
