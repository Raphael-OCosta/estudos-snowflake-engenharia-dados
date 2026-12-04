TITULO = "Time Travel, UNDROP e clone zero-copy"
MISSAO = (
    "Sexta-feira, 17h: alguém rodou um `UPDATE` sem `WHERE` e zerou o preço de todos os produtos; logo depois, outra "
    "pessoa apagou a tabela de clientes. Em muitos bancos isso seria uma noite restaurando backup. No Snowflake são "
    "três comandos. Você vai provocar os dois acidentes, consultar o passado, desfazer o estrago e usar o **clone "
    "zero-copy** para criar um ambiente de desenvolvimento inteiro em segundos, sem pagar armazenamento em dobro."
)
ENTREGA = "o preço dos produtos e a tabela de clientes recuperados com Time Travel e UNDROP, e o banco `ESTUDOS_SF_DEV` clonado de produção."
LEITURA = [("Definitive Guide, cap. 7 · Data Protection and Recovery (Time Travel, Fail-safe)", "PDF p. 252"),
           ("Definitive Guide, cap. 3 · Creating and Managing Snowflake Databases (clone, retention)", "PDF p. 79")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- As micro-partições são **imutáveis**: um UPDATE grava partições novas e guarda as antigas por um tempo. Isso é "
     "o **Time Travel**: 1 dia por padrão, até 90 dias na Enterprise (`data_retention_time_in_days`).\n"
     "- Consultas no passado: `at(offset => -60)` (segundos atrás), `at(timestamp => ...)` ou "
     "`before(statement => '<query_id>')`, o mais preciso: \"logo antes daquele comando\".\n"
     "- `UNDROP` traz de volta tabela, schema ou banco apagados dentro do período.\n"
     "- Depois do Time Travel vêm 7 dias de **Fail-safe**, que só o suporte da Snowflake acessa.\n"
     "- **Clone zero-copy**: a cópia aponta para as mesmas micro-partições. Só o que mudar depois ocupa espaço novo."),

    ("tarefa",
     "**Retenção.** Use o schema `BRUTO` e mostre a retenção atual de `PRODUTOS` (`show tables like 'PRODUTOS'`, "
     "coluna `retention_time`). Mude para 7 dias e mostre de novo. (Tabelas *transient* e *temporary* têm no máximo 1 "
     "dia e nenhum Fail-safe: são mais baratas para dados que podem ser recriados.)",
     '''sf("use schema ESTUDOS_SF.BRUTO")
print("antes:", sf("show tables like 'PRODUTOS'").retention_time[0])
sf("alter table PRODUTOS set data_retention_time_in_days = 7")
print("depois:", sf("show tables like 'PRODUTOS'").retention_time[0])'''),

    ("tarefa",
     "**O acidente.** Mostre o preço médio dos produtos, rode `update PRODUTOS set preco = 0` (sem WHERE!), guarde o "
     "id dessa consulta com `qid()` numa variável `id_acidente` e mostre o preço médio de novo.",
     '''print("preço médio antes:", sf("select avg(preco) as m from PRODUTOS").M[0])
sf("update PRODUTOS set preco = 0")
id_acidente = qid()
print("id do update:", id_acidente)
print("preço médio depois:", sf("select avg(preco) as m from PRODUTOS").M[0])'''),

    ("tarefa",
     "**Olhar o passado.** Consulte `PRODUTOS before(statement => id_acidente)` e mostre 5 produtos com o preço de "
     "antes. Compare com a mesma consulta usando `at(offset => -30)` (30 segundos atrás).",
     '''display(sf(f"select sku, nome, preco from PRODUTOS before(statement => '{id_acidente}') order by sku limit 5"))
sf("select avg(preco) as media_30s_atras from PRODUTOS at(offset => -30)")'''),

    ("tarefa",
     "**Desfazer.** Duas formas: (1) `update` com join no passado, que mexe só na coluna; (2) recriar a tabela "
     "inteira com um clone do passado e trocar com `swap`. Use a (1): atualize `PRODUTOS.preco` a partir da versão "
     "`before(statement => id_acidente)` e confira que a média voltou.",
     '''sf(f"""update PRODUTOS p set preco = antigo.preco
       from PRODUTOS before(statement => '{id_acidente}') antigo
       where p.sku = antigo.sku""")
sf("select avg(preco) as preco_medio_recuperado from PRODUTOS")'''),

    ("tarefa",
     "**O segundo acidente: DROP.** Apague `CLIENTES`, mostre que `select` dá erro, liste as tabelas apagadas com "
     "`show tables history like 'CLIENTES'` (coluna `dropped_on`) e traga de volta com `undrop table CLIENTES`.",
     '''sf("drop table CLIENTES")
try:
    sf("select count(*) from CLIENTES")
except Exception as e:
    print("erro esperado:", str(e).splitlines()[0][:90])
display(sf("show tables history like 'CLIENTES'")[["name", "dropped_on"]])
sf("undrop table CLIENTES")
sf("select count(*) as clientes_de_volta from CLIENTES")'''),

    ("tarefa",
     "**Clone zero-copy de um banco inteiro.** Crie `ESTUDOS_SF_DEV` como `clone` de `ESTUDOS_SF` e cronometre. "
     "Mostre que as tabelas estão lá com as mesmas contagens. Em empresa, é o ambiente de desenvolvimento ou de testes "
     "com dados reais, criado em segundos.",
     '''inicio = time.time()
sf("create or replace database ESTUDOS_SF_DEV clone ESTUDOS_SF")
print(f"clone em {time.time() - inicio:.1f} s")
sf("""select 'prod' as banco, (select count(*) from ESTUDOS_SF.BRUTO.PEDIDOS) as pedidos,
                              (select count(*) from ESTUDOS_SF.BRUTO.EVENTOS_RAW) as eventos
      union all
      select 'dev', (select count(*) from ESTUDOS_SF_DEV.BRUTO.PEDIDOS), (select count(*) from ESTUDOS_SF_DEV.BRUTO.EVENTOS_RAW)""")'''),

    ("tarefa",
     "**Independência do clone.** Apague no DEV os pedidos do dia 02/03 e mostre que produção não mudou. Depois "
     "compare o armazenamento: `table_storage_metrics` mostra que os dados do clone são compartilhados (o "
     "`active_bytes` próprio do clone só cresce com o que mudou). A métrica pode levar alguns minutos para atualizar.",
     '''sf("delete from ESTUDOS_SF_DEV.BRUTO.PEDIDOS where data_pedido = '2026-03-02'")
display(sf("""select (select count(*) from ESTUDOS_SF.BRUTO.PEDIDOS) as prod,
                     (select count(*) from ESTUDOS_SF_DEV.BRUTO.PEDIDOS) as dev"""))
sf("""select table_catalog, table_name, active_bytes, time_travel_bytes, id, clone_group_id
      from ESTUDOS_SF.information_schema.table_storage_metrics where table_name = 'PEDIDOS' and table_schema = 'BRUTO'
      union all
      select table_catalog, table_name, active_bytes, time_travel_bytes, id, clone_group_id
      from ESTUDOS_SF_DEV.information_schema.table_storage_metrics where table_name = 'PEDIDOS' and table_schema = 'BRUTO'""")'''),

    ("tarefa",
     "**Clone do passado.** Crie `ESTUDOS_SF_DEV.BRUTO.PRODUTOS_ANTES_DO_ACIDENTE` como clone de "
     "`ESTUDOS_SF.BRUTO.PRODUTOS before(statement => id_acidente)` e mostre a média de preço. Depois apague o banco "
     "de DEV com `drop database ESTUDOS_SF_DEV` (ele continua recuperável por `undrop` durante a retenção).",
     '''sf(f"""create or replace table ESTUDOS_SF_DEV.BRUTO.PRODUTOS_ANTES_DO_ACIDENTE
       clone ESTUDOS_SF.BRUTO.PRODUTOS before(statement => '{id_acidente}')""")
display(sf("select avg(preco) as media from ESTUDOS_SF_DEV.BRUTO.PRODUTOS_ANTES_DO_ACIDENTE"))
sf("drop database ESTUDOS_SF_DEV")'''),
]
