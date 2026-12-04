TITULO = "Dynamic Tables e ingestão contínua"
MISSAO = (
    "O stream e as tasks do capítulo 6 funcionam, mas são muito código para manter. Para a camada de entrega, a Vitta "
    "quer o jeito declarativo: você diz **o que** a tabela deve conter e **quão atualizada** ela precisa estar, e o "
    "Snowflake decide como e quando atualizar, de forma incremental quando possível. Você também vai simular o "
    "Snowpipe: arquivos novos chegando no stage e entrando sozinhos."
)
ENTREGA = "as dynamic tables `ENTREGA.DT_VENDAS_CATEGORIA` e `ENTREGA.DT_ENTREGAS_ATRASADAS`, o histórico de refresh e o pipe `BRUTO.PIPE_PEDIDOS` explicado."
LEITURA = [("Snowflake Data Engineering, cap. 5 · Continuous data ingestion (Snowpipe, dynamic tables)", "PDF p. 109"),
           ("Snowflake Data Engineering, cap. 11 · Designing data pipelines", "PDF p. 233"),
           ("Definitive Guide, cap. 6 · Data Loading Tools (Snowpipe)", "PDF p. 217")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- `CREATE DYNAMIC TABLE ... TARGET_LAG = '1 hour' WAREHOUSE = ... AS SELECT ...`: a tabela é o resultado da "
     "consulta, mantido pelo Snowflake com no máximo aquele atraso.\n"
     "- O refresh é **incremental** quando a consulta permite (filtros, joins, agregações comuns) e **completo** "
     "quando não.\n"
     "- `TARGET_LAG = DOWNSTREAM`: atualiza só quando uma dynamic table que depende dela precisar. Assim um "
     "encadeamento inteiro segue o atraso da ponta.\n"
     "- Comparando: **dynamic table** para transformações declarativas; **stream + task** quando você precisa de "
     "controle fino (procedures, chamadas externas, lógica de exclusão própria)."),

    ("tarefa",
     "**A primeira dynamic table.** Crie `ENTREGA.DT_VENDAS_CATEGORIA` com `target_lag = '1 hour'` e "
     "`warehouse = WH_ESTUDOS`: receita, pedidos e quantidade por dia e categoria, juntando `REFINADO.PEDIDOS` e "
     "`BRUTO.PRODUTOS`. Mostre o `show dynamic tables` com `refresh_mode` e `target_lag`.",
     '''sf("use schema ESTUDOS_SF.ENTREGA")
sf("""create or replace dynamic table ESTUDOS_SF.ENTREGA.DT_VENDAS_CATEGORIA
        target_lag = '1 hour' warehouse = WH_ESTUDOS
      as
      select p.data_pedido, pr.categoria, count(*) as pedidos, sum(p.quantidade) as unidades, sum(p.receita) as receita
      from ESTUDOS_SF.REFINADO.PEDIDOS p
      join ESTUDOS_SF.BRUTO.PRODUTOS pr on pr.sku = p.sku
      group by 1, 2""")
sf("show dynamic tables like 'DT_%' in schema ESTUDOS_SF.ENTREGA")[["name", "target_lag", "refresh_mode", "scheduling_state"]]'''),

    ("tarefa",
     "**Mudar a origem e atualizar.** Insira em `REFINADO.PEDIDOS` um pedido de vacina (`VT-0006`) do dia 08/03, "
     "force o refresh com `alter dynamic table ... refresh` e mostre o dia 08/03 na dynamic table.",
     '''sf("""insert into ESTUDOS_SF.REFINADO.PEDIDOS
      values (90003, '2026-03-08', 1003, 'VT-0006', 10, 80.00, 800.00, current_timestamp())""")
sf("alter dynamic table ESTUDOS_SF.ENTREGA.DT_VENDAS_CATEGORIA refresh")
sf("select * from ESTUDOS_SF.ENTREGA.DT_VENDAS_CATEGORIA where data_pedido = '2026-03-08'")'''),

    ("tarefa",
     "**Histórico de refresh.** Consulte `table(information_schema.dynamic_table_refresh_history(name => "
     "'ESTUDOS_SF.ENTREGA.DT_VENDAS_CATEGORIA'))` e mostre o tipo de cada refresh (`refresh_action`: INITIAL, "
     "INCREMENTAL, FULL ou NO_DATA), o gatilho e a duração.",
     '''sf("""select refresh_action, refresh_trigger, state,
             datediff('millisecond', refresh_start_time, refresh_end_time) as ms
      from table(ESTUDOS_SF.information_schema.dynamic_table_refresh_history(
           name => 'ESTUDOS_SF.ENTREGA.DT_VENDAS_CATEGORIA'))
      order by refresh_start_time desc limit 5""")'''),

    ("tarefa",
     "**Encadear.** Crie `ENTREGA.DT_ENTREGAS` (target lag `downstream`) com um evento por linha a partir de "
     "`BRUTO.EVENTOS_RAW` (pedido, transportadora, status, ts) e, em cima dela, `ENTREGA.DT_ENTREGAS_ATRASADAS` "
     "(target lag `1 hour`) com quantos atrasos cada transportadora teve por dia. Mostre o resultado.",
     '''sf("""create or replace dynamic table ESTUDOS_SF.ENTREGA.DT_ENTREGAS
        target_lag = downstream warehouse = WH_ESTUDOS
      as
      select v:pedido_id::int as pedido_id, v:entrega.transportadora::string as transportadora,
             v:entrega.status::string as status, v:ts::timestamp_ntz as ts
      from ESTUDOS_SF.BRUTO.EVENTOS_RAW""")
sf("""create or replace dynamic table ESTUDOS_SF.ENTREGA.DT_ENTREGAS_ATRASADAS
        target_lag = '1 hour' warehouse = WH_ESTUDOS
      as
      select to_date(ts) as dia, transportadora, count(*) as atrasos
      from ESTUDOS_SF.ENTREGA.DT_ENTREGAS where status = 'atrasado' group by 1, 2""")
sf("select * from ESTUDOS_SF.ENTREGA.DT_ENTREGAS_ATRASADAS order by dia, atrasos desc")'''),

    ("tarefa",
     "**O grafo.** Mostre as dependências com `information_schema.dynamic_table_graph_history()`: nome, "
     "`inputs` e `target_lag_sec`. No Snowsight, o menu Data > Databases > ENTREGA > Dynamic Tables desenha o mesmo "
     "grafo.",
     '''sf("""select name, inputs, target_lag_type, target_lag_sec
      from table(ESTUDOS_SF.information_schema.dynamic_table_graph_history())
      where schema_name = 'ENTREGA' qualify row_number() over (partition by name order by valid_from desc) = 1""")'''),

    ("texto",
     "## Snowpipe em 1 minuto\n"
     "- O **Snowpipe** é um `COPY INTO` que roda sozinho quando chega arquivo novo, em computação serverless (você "
     "paga por arquivo e por segundo de processamento, sem warehouse).\n"
     "- Com stage **externo**, o bucket avisa o Snowflake (evento do S3, Event Grid do Azure, Pub/Sub do GCP) e o "
     "pipe usa `AUTO_INGEST = TRUE`.\n"
     "- Com stage **interno**, não há evento: quem chama é a API REST (`insertFiles`) ou o comando "
     "`ALTER PIPE ... REFRESH`, que procura arquivos dos últimos 7 dias ainda não carregados.\n"
     "- Para eventos linha a linha (milissegundos), existe o **Snowpipe Streaming**, com SDK em Java ou Python."),

    ("tarefa",
     "**Um pipe no stage interno.** Crie `BRUTO.PIPE_PEDIDOS` com o COPY de pedidos para `BRUTO.PEDIDOS` (mesmo SELECT "
     "do capítulo 3, `on_error = 'continue'`). Gere um arquivo novo `pedidos/extra/pedidos_20260309.csv` com 3 "
     "pedidos, envie com PUT para `@STG_VITTA/pipe_pedidos/` (fora da pasta `pedidos/`, para o COPY do capítulo 3 não pegá-lo) e chame `alter pipe ... refresh`. Depois de uns 30 s, "
     "mostre o `system$pipe_status` e as linhas novas.",
     '''sf("""create or replace pipe ESTUDOS_SF.BRUTO.PIPE_PEDIDOS as
      copy into ESTUDOS_SF.BRUTO.PEDIDOS from (
          select $1, $2, $3, $4, $5, $6, metadata$filename, current_timestamp() from @ESTUDOS_SF.BRUTO.STG_VITTA/pipe_pedidos/)
      file_format = (format_name = 'ESTUDOS_SF.BRUTO.FF_CSV') on_error = 'continue'""")
extra = LOCAIS / "pedidos" / "extra"
extra.mkdir(exist_ok=True)
pd.DataFrame({"pedido_id": [91001, 91002, 91003], "data_pedido": ["2026-03-09"] * 3, "cliente_id": [1004, 1005, 1006],
              "sku": ["VT-0003", "VT-0004", "VT-0005"], "quantidade": [2, 4, 6], "preco_unitario": [10.5, 20.0, 30.25]}
             ).to_csv(extra / "pedidos_20260309.csv", index=False)
sf(f"put '{caminho_put('pedidos/extra/*.csv')}' @ESTUDOS_SF.BRUTO.STG_VITTA/pipe_pedidos/ overwrite = true")
sf("alter pipe ESTUDOS_SF.BRUTO.PIPE_PEDIDOS refresh")
time.sleep(30)
print(json.loads(sf("select system$pipe_status('ESTUDOS_SF.BRUTO.PIPE_PEDIDOS') as s").S[0]).get("executionState"))
sf("select pedido_id, data_pedido, arquivo from ESTUDOS_SF.BRUTO.PEDIDOS where data_pedido = '2026-03-09'")'''),

    ("tarefa",
     "**Parar o que roda sozinho.** Suspenda as três dynamic tables (`alter dynamic table ... suspend`) e pause o "
     "pipe (`alter pipe ... set pipe_execution_paused = true`). Mostre o estado das dynamic tables.",
     '''for dt in ["DT_ENTREGAS_ATRASADAS", "DT_ENTREGAS", "DT_VENDAS_CATEGORIA"]:
    sf(f"alter dynamic table ESTUDOS_SF.ENTREGA.{dt} suspend")
sf("alter pipe ESTUDOS_SF.BRUTO.PIPE_PEDIDOS set pipe_execution_paused = true")
sf("show dynamic tables in schema ESTUDOS_SF.ENTREGA")[["name", "scheduling_state"]]'''),
]
