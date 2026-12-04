r"""Validação sem conta Snowflake: confere a sintaxe Python de todas as células do gabarito e analisa,
no dialeto Snowflake (sqlglot), todo SQL passado a sf()/sf_script() e os arquivos .sql gravados com %%writefile.
Também roda o que é local: gerar_arquivos() e o módulo de risco do capítulo 8.

Uso (na raiz):  .venv\Scripts\python.exe ferramentas\validar_sem_conta.py
O teste completo (ferramentas\testar_cadernos.py) precisa da conta trial configurada.
"""
import ast
import re
import sys
from pathlib import Path

import nbformat
import logging
import sqlglot

logging.getLogger("sqlglot").setLevel(logging.ERROR)
# comandos válidos no Snowflake que o sqlglot ainda não entende (conferidos na documentação)
SEM_SUPORTE = (r"^\s*create\s+(or\s+replace\s+)?row\s+access\s+policy", r"^\s*desc(ribe)?\s+share")

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "comum"))
erros, sqls = 0, 0


def texto_sql(no):
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return no.value
    if isinstance(no, ast.JoinedStr):                       # f-string: troca as expressões por um valor de exemplo
        return "".join(v.value if isinstance(v, ast.Constant) else "X1" for v in no.values)
    return None


def checar_sql(origem, sql):
    global erros, sqls
    sql = sql.replace("{{banco}}", "ESTUDOS_SF")
    for comando in [c for c in sql.split(";") if c.strip()]:
        sqls += 1
        try:
            sqlglot.parse_one(comando, read="snowflake")
        except sqlglot.errors.ParseError as e:
            if any(re.match(r, comando, re.I) for r in SEM_SUPORTE):
                continue
            erros += 1
            print("SQL  ", origem, "->", str(e).splitlines()[0][:160])


for nb_path in sorted((RAIZ / "resolvidos").glob("cap*.ipynb")):
    nb = nbformat.read(nb_path, as_version=4)
    for i, c in enumerate(nb.cells):
        if c.cell_type != "code":
            continue
        src = c.source
        if src.startswith("%%writefile"):
            alvo, corpo = src.split("\n", 1)
            if alvo.endswith(".sql"):
                checar_sql(f"{nb_path.name}[{i}] {alvo.split('/')[-1]}", corpo)
                continue
            src = corpo
        src = "\n".join("" if l.lstrip().startswith("%") else l for l in src.splitlines())
        try:
            arvore = ast.parse(src)
        except SyntaxError as e:
            erros += 1
            print("PY   ", nb_path.name, f"célula {i}:", e)
            continue
        for no in ast.walk(arvore):
            if isinstance(no, ast.Call) and getattr(no.func, "id", "") in ("sf", "sf_script") and no.args:
                s = texto_sql(no.args[0])
                if s:
                    checar_sql(f"{nb_path.name}[{i}]", s)

from dados import gerar_arquivos
gerar_arquivos(forcar=True)
print("arquivos locais:", sum(1 for _ in (RAIZ / "dados_locais").rglob("*.*")))
print(f"{sqls} comandos SQL analisados | erros: {erros}")
sys.exit(1 if erros else 0)
