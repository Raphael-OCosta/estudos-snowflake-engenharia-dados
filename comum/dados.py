"""Dados fictícios da Distribuidora Vitta (medicamentos) e atalhos para estudar Snowflake numa conta trial.

Use nos cadernos com `from dados import *` (a Preparação já faz isso).

  conectar()                  conexão com o Snowflake pela entrada [estudos] do connections.toml
  sf(sql)                     roda UM comando e devolve um DataFrame do pandas (ou None)
  sf_script(texto)            roda vários comandos separados por ';' (um script) e devolve o último resultado
  qid()                       id da última consulta (para Time Travel e perfil)
  historico(n)                últimas n consultas desta sessão: tempo, bytes lidos, partições, cache
  perfil(query_id)            operadores da consulta (GET_QUERY_OPERATOR_STATS)
  esperar_task(nome)          espera a última execução de uma task terminar e mostra o resultado
  snowpark()                  sessão Snowpark (Python que roda dentro do Snowflake)
  gerar_arquivos()            cria os arquivos locais da Distribuidora em dados_locais/
  checar(nome, sql)           teste de dados: a consulta deve devolver zero linhas
  creditos()                  créditos gastos pelo warehouse do curso nos últimos 7 dias

Nada aqui guarda senha. A conexão usa par de chaves: rode ferramentas/configurar_conexao.py uma vez.
"""
import json
import random
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
LOCAIS = RAIZ / "dados_locais"
SAIDAS = RAIZ / "saidas"
CONEXAO = "estudos"
BANCO = "ESTUDOS_SF"
WAREHOUSE = "WH_ESTUDOS"

_con = None


def conectar(mostrar=True):
    """Abre (uma vez) a conexão [estudos] do arquivo ~/.snowflake/connections.toml."""
    global _con
    import snowflake.connector
    if _con is None or _con.is_closed():
        _con = snowflake.connector.connect(connection_name=CONEXAO, session_parameters={"QUERY_TAG": "curso-snowflake"})
    if mostrar:
        c = _con.cursor().execute("select current_account(), current_user(), current_role(), current_region()").fetchone()
        print(f"Conectado: conta {c[0]} | usuário {c[1]} | papel {c[2]} | região {c[3]}")
    return _con


def _df(cur):
    if cur.description is None:
        return None
    try:
        return cur.fetch_pandas_all()
    except Exception:                       # comandos SHOW/DESCRIBE e tipos que o Arrow não converte
        return pd.DataFrame(cur.fetchall(), columns=[d[0] for d in cur.description])


def sf(sql, params=None):
    """Roda um comando SQL no Snowflake e devolve um DataFrame (ou None para comandos sem resultado)."""
    cur = conectar(False).cursor()
    cur.execute(sql, params)
    return _df(cur)


def sf_script(texto):
    """Roda um script com vários comandos separados por ';'. Devolve o resultado do último comando."""
    cursores = conectar(False).execute_string(texto)
    return _df(cursores[-1]) if cursores else None


def qid():
    """Id da última consulta desta sessão."""
    return sf("select last_query_id() as id").iloc[0, 0]


def historico(n=5):
    """Últimas n consultas da sessão, com o que importa para custo e desempenho."""
    return sf(f"""
        select query_id, left(query_text, 60) as consulta, warehouse_size,
               total_elapsed_time / 1000 as segundos, bytes_scanned,
               percentage_scanned_from_cache as pct_cache_warehouse,
               partitions_scanned, partitions_total
        from table(information_schema.query_history_by_session(result_limit => 100))
        where query_text not ilike '%query_history_by_session%'
        order by start_time desc limit {int(n)}""")


def perfil(query_id):
    """Operadores da consulta com tempo e linhas (a versão em tabela do Query Profile do Snowsight)."""
    return sf(f"""
        select operator_id, operator_type,
               operator_statistics:output_rows::int as linhas_saida,
               execution_time_breakdown:overall_percentage::float as pct_tempo,
               operator_statistics:pruning:partitions_scanned::int as part_lidas,
               operator_statistics:pruning:partitions_total::int as part_total
        from table(get_query_operator_stats('{query_id}')) order by operator_id""")


def esperar_task(nome, limite=180):
    """Espera a execução mais recente da task terminar (SUCCEEDED, FAILED ou SKIPPED)."""
    nome = nome.upper()
    fim = time.time() + limite
    while time.time() < fim:
        h = sf(f"""select name, state, scheduled_time, completed_time, error_message
                   from table(information_schema.task_history(task_name => '{nome}', result_limit => 5))
                   order by scheduled_time desc limit 1""")
        if h is not None and len(h) and h.STATE[0] in ("SUCCEEDED", "FAILED", "SKIPPED", "CANCELLED"):
            return h
        time.sleep(5)
    raise TimeoutError(f"A task {nome} não terminou em {limite} s.")


def snowpark():
    """Sessão Snowpark com a mesma conexão [estudos]."""
    from snowflake.snowpark import Session
    s = Session.builder.config("connection_name", CONEXAO).create()
    s.sql(f"use warehouse {WAREHOUSE}").collect()
    s.sql(f"use database {BANCO}").collect()
    return s


def checar(nome, sql):
    """Teste de dados no estilo dbt: a consulta procura problemas e deve devolver zero linhas."""
    r = sf(sql)
    n = 0 if r is None else len(r)
    print(f"{'ok  ' if n == 0 else 'FALHOU'} {nome}" + ("" if n == 0 else f": {n} linha(s) com problema"))
    return n == 0


def creditos():
    """Créditos do warehouse do curso nos últimos 7 dias (a visão do INFORMATION_SCHEMA tem pouco atraso)."""
    return sf(f"""
        select start_time::date as dia, round(sum(credits_used), 4) as creditos
        from table(information_schema.warehouse_metering_history(
            date_range_start => dateadd('day', -7, current_date()), warehouse_name => '{WAREHOUSE}'))
        group by 1 order by 1""")


# ---------------------------------------------------------------- arquivos da Distribuidora Vitta
DIAS = [date(2026, 3, 2) + timedelta(days=i) for i in range(5)]
CATEGORIAS = ["analgésico", "antibiótico", "anti-hipertensivo", "vitamina", "dermocosmético", "vacina"]
UFS = ["SP", "SP", "SP", "RJ", "MG", "PR", "RS", "BA"]


def gerar_arquivos(forcar=False):
    """Cria dados_locais/ com cadastro, pedidos diários (CSV), eventos de entrega (JSON) e avaliações."""
    marca = LOCAIS / "pronto.txt"
    if marca.exists() and not forcar:
        return LOCAIS
    r = random.Random(42)
    for sub in ("cadastro", "pedidos", "eventos", "avaliacoes"):
        (LOCAIS / sub).mkdir(parents=True, exist_ok=True)
    SAIDAS.mkdir(exist_ok=True)

    produtos = []
    for i in range(1, 41):
        cat = CATEGORIAS[i % len(CATEGORIAS)]
        produtos.append({"sku": f"VT-{i:04d}", "nome": f"{cat.capitalize()} {i:02d}", "categoria": cat,
                         "fabricante": r.choice(["Lab Aurora", "Farmanova", "BioSul", "Medic Uno"]),
                         "preco": round(r.uniform(8, 220), 2), "refrigerado": "S" if cat == "vacina" else "N"})
    pd.DataFrame(produtos).to_csv(LOCAIS / "cadastro" / "produtos.csv", index=False)

    clientes = []
    for i in range(1, 61):
        uf = UFS[i % len(UFS)]
        clientes.append({"cliente_id": 1000 + i, "farmacia": f"Farmácia {i:02d}", "cidade": f"Cidade {uf}-{i % 7}",
                         "uf": uf, "email": f"compras{i:02d}@farmacia{i:02d}.exemplo",
                         "telefone": f"(11) 9{r.randint(1000, 9999)}-{r.randint(1000, 9999)}"})
    pd.DataFrame(clientes).to_csv(LOCAIS / "cadastro" / "clientes.csv", index=False)

    pid = 50000
    for n, d in enumerate(DIAS):
        linhas = []
        for _ in range(400):
            pid += 1
            p = r.choice(produtos)
            linhas.append({"pedido_id": pid, "data_pedido": d.isoformat(), "cliente_id": r.choice(clientes)["cliente_id"],
                           "sku": p["sku"], "quantidade": str(r.randint(1, 60)), "preco_unitario": p["preco"]})
        if n == 2:                                  # dia 3: duas linhas quebradas, para o ON_ERROR
            linhas[10]["quantidade"] = "dez"
            linhas[20]["preco_unitario"] = "R$ 12,00"
        pd.DataFrame(linhas).to_csv(LOCAIS / "pedidos" / f"pedidos_{d:%Y%m%d}.csv", index=False)

        eventos = []
        for k in range(150):
            status = r.choice(["coletado", "em_transito", "entregue", "entregue", "atrasado"])
            ev = {"evento_id": f"E{d:%m%d}{k:04d}", "tipo": "entrega", "pedido_id": 50001 + r.randint(0, 399) + 400 * n,
                  "ts": f"{d}T{r.randint(7, 19):02d}:{r.randint(0, 59):02d}:00",
                  "entrega": {"transportadora": r.choice(["RotaSul", "ExpressoVitta", "FrioLog"]), "status": status,
                              "rastreio": [{"ts": f"{d}T0{h}:00:00", "local": loc}
                                           for h, loc in zip(range(6, 6 + r.randint(1, 4)),
                                                             ["CD Guarulhos", "Hub Campinas", "Base local", "Cliente"])]},
                  "dispositivo": {"app": "vitta-entregas", "versao": "2.3" if n < 3 else "2.4"}}
            if n >= 3:                                   # a partir do dia 4 o app manda a temperatura (cadeia fria)
                ev["temperatura_c"] = round(r.uniform(2, 9), 1)
            eventos.append(ev)
        with open(LOCAIS / "eventos" / f"eventos_{d:%Y%m%d}.json", "w", encoding="utf-8") as f:
            for ev in eventos:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    frases_boas = ["Entrega rápida e tudo bem embalado.", "Atendimento excelente, recomendo.",
                   "As vacinas chegaram na temperatura certa.", "Preço bom e prazo cumprido."]
    frases_ruins = ["O pedido chegou com dois dias de atraso.", "Caixa amassada e faltando itens.",
                    "Ninguém respondeu minhas mensagens sobre a entrega.", "A vacina chegou quente, tive que descartar."]
    av = [{"avaliacao_id": i, "cliente_id": r.choice(clientes)["cliente_id"],
           "texto": r.choice(frases_boas if r.random() < 0.6 else frases_ruins)} for i in range(1, 41)]
    pd.DataFrame(av).to_csv(LOCAIS / "avaliacoes" / "avaliacoes.csv", index=False)
    marca.write_text("ok", encoding="utf-8")
    return LOCAIS


def caminho_put(padrao):
    """Converte um caminho local para o formato do comando PUT (file://C:/...)."""
    return "file://" + str((LOCAIS / padrao)).replace("\\", "/")
