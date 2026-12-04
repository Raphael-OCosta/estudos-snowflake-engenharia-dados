TITULO = "Pipeline completo com testes, CI num clone e limpeza"
MISSAO = (
    "Hora de juntar tudo como se faz em produção. O código do pipeline sai do caderno e vira arquivos versionados no "
    "seu pacote: um script de implantação idempotente e um de testes de dados. A integração contínua usa o truque "
    "mais elegante do Snowflake: cada mudança é testada num **clone zero-copy** de produção, criado e apagado em "
    "segundos. No fim, você desliga tudo o que roda sozinho e confere quanto o curso custou."
)
ENTREGA = "`PKG/sql/01_objetos.sql`, `PKG/sql/02_pipeline.sql`, `PKG/testes.py` e `PKG/implantar.py`; o pipeline testado num clone; a conta limpa e o custo total medido."
LEITURA = [("Snowflake Data Engineering, cap. 14 · Testing for data integrity and completeness", "PDF p. 298"),
           ("Snowflake Data Engineering, cap. 15 · Data pipeline continuous integration", "PDF p. 323"),
           ("Definitive Guide, cap. 8 · Snowflake Agile Software Delivery (zero-copy cloning para DevOps)", "PDF p. 303")]

PASSOS = [
    ("texto",
     "## O desenho final\n"
     "```\n"
     "@STG_VITTA/pedidos  --COPY-->  BRUTO.PEDIDOS  --stream + task (MERGE)-->  REFINADO.PEDIDOS\n"
     "                                                                         |\n"
     "BRUTO.PRODUTOS ------------------------------------------------>  ENTREGA.DT_RECEITA_FABRICANTE (dynamic table)\n"
     "```\n"
     "- **Idempotente**: rodar a implantação duas vezes dá o mesmo resultado (`create or replace`, `if not exists`).\n"
     "- **Parametrizado pelo banco**: o mesmo SQL implanta em `ESTUDOS_SF` (produção) ou num clone, trocando "
     "`{{banco}}`.\n"
     "- **Testes de dados** depois de cada implantação: chave única, sem nulos, integridade referencial, valores "
     "aceitos e uma regra de negócio. Cada teste é uma consulta que deve voltar vazia (o mesmo padrão do dbt)."),

    ("arquivo",
     "**Objetos.** `PKG/sql/01_objetos.sql`: stream `BRUTO.ST_PEDIDOS_PIPE` e a dynamic table "
     "`ENTREGA.DT_RECEITA_FABRICANTE` (receita e unidades por fabricante e dia, `target_lag = '1 hour'`). Use "
     "`{{banco}}` no lugar do nome do banco.",
     "sql/01_objetos.sql",
     '''create stream if not exists {{banco}}.BRUTO.ST_PEDIDOS_PIPE on table {{banco}}.BRUTO.PEDIDOS;

create or replace dynamic table {{banco}}.ENTREGA.DT_RECEITA_FABRICANTE
    target_lag = '1 hour' warehouse = WH_ESTUDOS
as
select pr.fabricante, p.data_pedido, sum(p.quantidade) as unidades, sum(p.receita) as receita
from {{banco}}.REFINADO.PEDIDOS p
join {{banco}}.BRUTO.PRODUTOS pr on pr.sku = p.sku
group by 1, 2;
'''),

    ("arquivo",
     "**A task do pipeline.** `PKG/sql/02_pipeline.sql`: a task `REFINADO.TK_PIPE_PEDIDOS` (suspensa) com o MERGE do "
     "capítulo 6 lendo `ST_PEDIDOS_PIPE`, mais o filtro de qualidade: só entram pedidos com quantidade positiva e "
     "preço não nulo.",
     "sql/02_pipeline.sql",
     '''create or replace task {{banco}}.REFINADO.TK_PIPE_PEDIDOS
    warehouse = WH_ESTUDOS schedule = '60 minute'
    when system$stream_has_data('{{banco}}.BRUTO.ST_PEDIDOS_PIPE')
as
merge into {{banco}}.REFINADO.PEDIDOS d
using (select * from {{banco}}.BRUTO.ST_PEDIDOS_PIPE
       where not (metadata$action = 'DELETE' and metadata$isupdate)
         and (metadata$action = 'DELETE' or (quantidade > 0 and preco_unitario is not null))) s
on d.pedido_id = s.pedido_id
when matched and s.metadata$action = 'DELETE' then delete
when matched then update set quantidade = s.quantidade, preco_unitario = s.preco_unitario,
     receita = s.quantidade * s.preco_unitario, atualizado_em = current_timestamp()
when not matched and s.metadata$action = 'INSERT' then insert
     (pedido_id, data_pedido, cliente_id, sku, quantidade, preco_unitario, receita, atualizado_em)
     values (s.pedido_id, s.data_pedido, s.cliente_id, s.sku, s.quantidade, s.preco_unitario,
             s.quantidade * s.preco_unitario, current_timestamp());
'''),

    ("arquivo",
     "**Os testes.** `PKG/testes.py`: a função `testar_banco(sf, banco)` roda 6 testes (pedido único, sem nulos nas "
     "chaves, todo sku existe em produtos, todo cliente existe, quantidade positiva, receita = quantidade × preço) e "
     "devolve quantos falharam.",
     "testes.py",
     '''TESTES = {
    "pedido_id único": "select pedido_id from {b}.REFINADO.PEDIDOS group by 1 having count(*) > 1",
    "chaves sem nulos": "select * from {b}.REFINADO.PEDIDOS where pedido_id is null or sku is null or cliente_id is null",
    "sku existe em produtos": """select p.sku from {b}.REFINADO.PEDIDOS p
                                 left join {b}.BRUTO.PRODUTOS pr on pr.sku = p.sku where pr.sku is null""",
    "cliente existe": """select p.cliente_id from {b}.REFINADO.PEDIDOS p
                         left join {b}.BRUTO.CLIENTES c on c.cliente_id = p.cliente_id where c.cliente_id is null""",
    "quantidade positiva": "select * from {b}.REFINADO.PEDIDOS where quantidade <= 0",
    "receita confere": "select * from {b}.REFINADO.PEDIDOS where abs(receita - quantidade * preco_unitario) > 0.01",
}


def testar_banco(sf, banco):
    falhas = 0
    for nome, consulta in TESTES.items():
        r = sf(consulta.format(b=banco))
        n = 0 if r is None else len(r)
        print(f"{'ok    ' if n == 0 else 'FALHOU'} {nome}" + ("" if n == 0 else f" ({n} linhas)"))
        falhas += n > 0
    return falhas
'''),

    ("arquivo",
     "**A implantação.** `PKG/implantar.py`: `implantar(sf_script, banco)` lê os arquivos de `sql/` em ordem, troca "
     "`{{banco}}` e roda cada um como script.",
     "implantar.py",
     '''from pathlib import Path

PASTA_SQL = Path(__file__).resolve().parent / "sql"


def implantar(sf_script, banco):
    for arquivo in sorted(PASTA_SQL.glob("*.sql")):
        texto = arquivo.read_text(encoding="utf-8").replace("{{banco}}", banco)
        sf_script(texto)
        print("implantado:", arquivo.name, "em", banco)
'''),

    ("tarefa",
     "**CI num clone.** Crie `ESTUDOS_SF_CI` como clone de `ESTUDOS_SF`, implante nele, insira um pedido válido e um "
     "inválido (quantidade 0) em `BRUTO.PEDIDOS` do clone, dispare a task do clone, espere e rode os testes. O "
     "pedido inválido não pode ter entrado. Só se tudo passar, o mesmo código pode ir para produção.",
     '''from PKG.implantar import implantar
from PKG.testes import testar_banco
sf("create or replace database ESTUDOS_SF_CI clone ESTUDOS_SF")
sf("use database ESTUDOS_SF_CI")
implantar(sf_script, "ESTUDOS_SF_CI")
sf_script("""
insert into ESTUDOS_SF_CI.BRUTO.PEDIDOS values (95001, '2026-03-10', 1010, 'VT-0010', 4, 25.00, 'ci', current_timestamp());
insert into ESTUDOS_SF_CI.BRUTO.PEDIDOS values (95002, '2026-03-10', 1011, 'VT-0011', 0, 25.00, 'ci', current_timestamp());
""")
sf("execute task ESTUDOS_SF_CI.REFINADO.TK_PIPE_PEDIDOS")
display(esperar_task("TK_PIPE_PEDIDOS"))
display(sf("select pedido_id, quantidade from ESTUDOS_SF_CI.REFINADO.PEDIDOS where pedido_id in (95001, 95002)"))
falhas_ci = testar_banco(sf, "ESTUDOS_SF_CI")
print("CI:", "aprovado" if falhas_ci == 0 else f"{falhas_ci} teste(s) falharam")'''),

    ("tarefa",
     "**Promover para produção.** Se o CI passou, apague o clone, volte para `ESTUDOS_SF`, implante lá e rode os "
     "testes em produção. Deixe a task de produção **suspensa** (não damos `resume`).",
     '''assert falhas_ci == 0, "não promova: o CI falhou"
sf("drop database ESTUDOS_SF_CI")
sf("use database ESTUDOS_SF")
implantar(sf_script, "ESTUDOS_SF")
print("falhas em produção:", testar_banco(sf, "ESTUDOS_SF"))'''),

    ("tarefa",
     "**Faxina.** Liste o que pode gastar sozinho e desligue: todas as tasks (`show tasks in account`) suspensas, "
     "dynamic tables suspensas, pipe pausado e os warehouses suspensos. Mostre os estados no fim.",
     '''for _, t in sf("show tasks in database ESTUDOS_SF").iterrows():
    sf(f'alter task {t["database_name"]}.{t["schema_name"]}.{t["name"]} suspend')
for _, d in sf("show dynamic tables in database ESTUDOS_SF").iterrows():
    sf(f'alter dynamic table {d["database_name"]}.{d["schema_name"]}.{d["name"]} suspend')
sf("alter pipe if exists ESTUDOS_SF.BRUTO.PIPE_PEDIDOS set pipe_execution_paused = true")
display(sf("show tasks in database ESTUDOS_SF")[["name", "state"]])
display(sf("show dynamic tables in database ESTUDOS_SF")[["name", "scheduling_state"]])
for wh in ["WH_BI", "WH_ESTUDOS"]:
    try:
        sf(f"alter warehouse {wh} suspend")
    except Exception:
        pass                                   # já estava suspenso
sf("show warehouses like 'WH_%'")[["name", "state"]]'''),

    ("tarefa",
     "**Quanto custou o curso.** Mostre `creditos()` e, para ter a visão completa (inclui serverless: tasks, dynamic "
     "tables, Snowpipe, clustering, Cortex), consulte `snowflake.account_usage.metering_daily_history` dos últimos 30 "
     "dias por tipo de serviço (atraso de até 3 horas).",
     '''display(creditos())
sf("""select service_type, round(sum(credits_used), 4) as creditos
      from snowflake.account_usage.metering_daily_history
      where usage_date >= dateadd('day', -30, current_date()) group by 1 order by 2 desc""")'''),

    ("texto",
     "## Fechamento da trilha\n"
     "Você montou, numa conta real, o que diferencia o Snowflake: computação separada do armazenamento, caches, "
     "stages e COPY, VARIANT e evolução de schema, Time Travel e clone, streams e tasks, dynamic tables, Snowpark, "
     "poda e clustering, governança, compartilhamento, Cortex e CI em clone.\n\n"
     "**Antes de a trial acabar:** se quiser guardar o trabalho, o código está todo no seu pacote e nos cadernos. "
     "Para apagar tudo da conta: `drop database ESTUDOS_SF; drop warehouse WH_BI; drop warehouse WH_ESTUDOS; drop "
     "share SH_LAB_AURORA; drop resource monitor RM_ESTUDOS; drop role ANALISTA_SUL; drop role ANALISTA;`.\n\n"
     "**Próximo passo natural:** a certificação **SnowPro Core** (o *Definitive Guide* tem perguntas de revisão no fim "
     "de cada capítulo, com respostas no apêndice A) e rodar a trilha dbt desta pasta apontando para o Snowflake."),
]
