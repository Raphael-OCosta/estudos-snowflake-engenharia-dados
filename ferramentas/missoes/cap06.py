TITULO = "Streams e Tasks: captura de mudanças e agendamento"
MISSAO = (
    "Hoje a camada refinada é recalculada inteira a cada carga. Com o volume crescendo, a Vitta quer processar só o "
    "que mudou. Você vai usar um **stream**, que registra as inserções, alterações e exclusões de uma tabela desde a "
    "última leitura, para alimentar com `MERGE` a tabela refinada de pedidos. Depois vai automatizar com **tasks** "
    "encadeadas, que só ligam o warehouse quando há dado novo."
)
ENTREGA = "o stream `BRUTO.ST_PEDIDOS`, a tabela `REFINADO.PEDIDOS` mantida por MERGE e o grafo de tasks `TK_PEDIDOS` → `TK_RESUMO_DIA`, testado e suspenso no fim."
LEITURA = [("Definitive Guide, cap. 3 · Snowflake Streams (Deep Dive)", "PDF p. 121"),
           ("Definitive Guide, cap. 3 · Snowflake Tasks (Deep Dive)", "PDF p. 127"),
           ("Snowflake Data Engineering, cap. 12 · Ingesting data incrementally", "PDF p. 250"),
           ("Snowflake Data Engineering, cap. 13 · Orchestrating data pipelines", "PDF p. 274")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- Um **stream** é um marcador (offset) sobre a tabela. Consultá-lo devolve as linhas que mudaram desde o offset, "
     "com as colunas `METADATA$ACTION` (INSERT/DELETE), `METADATA$ISUPDATE` e `METADATA$ROW_ID`. Um UPDATE aparece "
     "como um DELETE e um INSERT com `ISUPDATE = TRUE`.\n"
     "- Ler o stream com `SELECT` **não** avança o offset. Usá-lo num **DML** (INSERT, MERGE) avança, dentro da "
     "transação: se o MERGE falhar, nada se perde.\n"
     "- Uma **task** roda um comando SQL (ou procedure) num horário (`SCHEDULE = '5 minute'` ou CRON) ou depois de "
     "outra task (`AFTER`), formando um grafo (DAG).\n"
     "- `WHEN SYSTEM$STREAM_HAS_DATA('stream')` é checado sem ligar o warehouse: se não houver mudança, a execução é "
     "pulada e não custa crédito de warehouse."),

    ("tarefa",
     "**A tabela refinada.** Crie `REFINADO.PEDIDOS` com os pedidos válidos de `BRUTO.PEDIDOS`, a receita "
     "(`quantidade * preco_unitario`) e `atualizado_em`. Use `create table ... as select` e conte.",
     '''sf("use schema ESTUDOS_SF.REFINADO")
sf("""create or replace table PEDIDOS as
      select pedido_id, data_pedido, cliente_id, sku, quantidade, preco_unitario,
             quantidade * preco_unitario as receita, current_timestamp() as atualizado_em
      from ESTUDOS_SF.BRUTO.PEDIDOS""")
sf("select count(*) as pedidos, sum(receita) as receita from PEDIDOS")'''),

    ("tarefa",
     "**O stream.** Crie `BRUTO.ST_PEDIDOS` sobre `BRUTO.PEDIDOS` e mostre que ele começa vazio. Depois, na tabela "
     "bruta: insira um pedido novo, mude a quantidade de outro e apague um terceiro. Consulte o stream e veja as 4 "
     "linhas (o UPDATE vira DELETE + INSERT).",
     '''sf("create or replace stream ESTUDOS_SF.BRUTO.ST_PEDIDOS on table ESTUDOS_SF.BRUTO.PEDIDOS")
print("linhas no stream:", sf("select count(*) as n from ESTUDOS_SF.BRUTO.ST_PEDIDOS").N[0])
sf_script("""
insert into ESTUDOS_SF.BRUTO.PEDIDOS values (90001, '2026-03-07', 1001, 'VT-0001', 5, 19.90, 'manual', current_timestamp());
update ESTUDOS_SF.BRUTO.PEDIDOS set quantidade = 99 where pedido_id = 50001;
delete from ESTUDOS_SF.BRUTO.PEDIDOS where pedido_id = 50002;
""")
sf("""select pedido_id, quantidade, metadata$action as acao, metadata$isupdate as eh_update
      from ESTUDOS_SF.BRUTO.ST_PEDIDOS order by pedido_id, acao""")'''),

    ("tarefa",
     "**MERGE a partir do stream.** Escreva o MERGE que aplica as mudanças em `REFINADO.PEDIDOS`: use só as linhas "
     "`INSERT` do stream (a versão nova) para inserir ou atualizar, e as `DELETE` que **não** são update para "
     "apagar. Depois mostre que o stream ficou vazio (o offset andou) e confira os 3 pedidos.",
     '''sf("""merge into ESTUDOS_SF.REFINADO.PEDIDOS d
      using (select * from ESTUDOS_SF.BRUTO.ST_PEDIDOS
             where not (metadata$action = 'DELETE' and metadata$isupdate)) s
      on d.pedido_id = s.pedido_id
      when matched and s.metadata$action = 'DELETE' then delete
      when matched then update set quantidade = s.quantidade, preco_unitario = s.preco_unitario,
           receita = s.quantidade * s.preco_unitario, atualizado_em = current_timestamp()
      when not matched and s.metadata$action = 'INSERT' then insert
           (pedido_id, data_pedido, cliente_id, sku, quantidade, preco_unitario, receita, atualizado_em)
           values (s.pedido_id, s.data_pedido, s.cliente_id, s.sku, s.quantidade, s.preco_unitario,
                   s.quantidade * s.preco_unitario, current_timestamp())""")
print("linhas no stream depois do MERGE:", sf("select count(*) as n from ESTUDOS_SF.BRUTO.ST_PEDIDOS").N[0])
sf("select pedido_id, quantidade, receita from ESTUDOS_SF.REFINADO.PEDIDOS where pedido_id in (90001, 50001, 50002)")'''),

    ("tarefa",
     "**A task.** Crie `REFINADO.TK_PEDIDOS` com `warehouse = WH_ESTUDOS`, `schedule = '60 minute'` e "
     "`when system$stream_has_data('ESTUDOS_SF.BRUTO.ST_PEDIDOS')`, rodando o mesmo MERGE. (O agendamento é longo de "
     "propósito: nos testes você dispara na mão com `execute task`.)",
     '''sf("""create or replace task ESTUDOS_SF.REFINADO.TK_PEDIDOS
        warehouse = WH_ESTUDOS schedule = '60 minute'
        when system$stream_has_data('ESTUDOS_SF.BRUTO.ST_PEDIDOS')
      as
      merge into ESTUDOS_SF.REFINADO.PEDIDOS d
      using (select * from ESTUDOS_SF.BRUTO.ST_PEDIDOS
             where not (metadata$action = 'DELETE' and metadata$isupdate)) s
      on d.pedido_id = s.pedido_id
      when matched and s.metadata$action = 'DELETE' then delete
      when matched then update set quantidade = s.quantidade, preco_unitario = s.preco_unitario,
           receita = s.quantidade * s.preco_unitario, atualizado_em = current_timestamp()
      when not matched and s.metadata$action = 'INSERT' then insert
           (pedido_id, data_pedido, cliente_id, sku, quantidade, preco_unitario, receita, atualizado_em)
           values (s.pedido_id, s.data_pedido, s.cliente_id, s.sku, s.quantidade, s.preco_unitario,
                   s.quantidade * s.preco_unitario, current_timestamp())""")
sf("show tasks like 'TK_PEDIDOS' in schema ESTUDOS_SF.REFINADO")[["name", "state", "schedule", "condition"]]'''),

    ("tarefa",
     "**A task filha.** Crie `ENTREGA.RESUMO_DIA` (data, pedidos, receita) e a task `REFINADO.TK_RESUMO_DIA` com "
     "`after ESTUDOS_SF.REFINADO.TK_PEDIDOS`, que recria o resumo com `insert overwrite`. Tasks nascem suspensas: "
     "retome primeiro a filha e depois a raiz (`alter task ... resume`).",
     '''sf("create or replace table ESTUDOS_SF.ENTREGA.RESUMO_DIA (data_pedido date, pedidos int, receita number(14,2))")
sf("""create or replace task ESTUDOS_SF.REFINADO.TK_RESUMO_DIA
        warehouse = WH_ESTUDOS after ESTUDOS_SF.REFINADO.TK_PEDIDOS
      as
      insert overwrite into ESTUDOS_SF.ENTREGA.RESUMO_DIA
      select data_pedido, count(*), sum(receita) from ESTUDOS_SF.REFINADO.PEDIDOS group by 1""")
sf("alter task ESTUDOS_SF.REFINADO.TK_RESUMO_DIA resume")
sf("alter task ESTUDOS_SF.REFINADO.TK_PEDIDOS resume")
sf("show tasks in schema ESTUDOS_SF.REFINADO")[["name", "state", "predecessors"]]'''),

    ("tarefa",
     "**Rodar o grafo.** Insira um pedido novo na tabela bruta, dispare a raiz com `execute task`, espere com "
     "`esperar_task('TK_PEDIDOS')` e depois `esperar_task('TK_RESUMO_DIA')`. Mostre o resumo do dia 07/03.",
     '''sf("insert into ESTUDOS_SF.BRUTO.PEDIDOS values (90002, '2026-03-07', 1002, 'VT-0002', 3, 45.00, 'manual', current_timestamp())")
sf("execute task ESTUDOS_SF.REFINADO.TK_PEDIDOS")
display(esperar_task("TK_PEDIDOS"))
time.sleep(10)
display(esperar_task("TK_RESUMO_DIA"))
sf("select * from ESTUDOS_SF.ENTREGA.RESUMO_DIA where data_pedido = '2026-03-07'")'''),

    ("tarefa",
     "**Sem dado novo, sem custo.** Dispare a raiz de novo sem mudar nada e veja o estado `SKIPPED` no histórico "
     "(a condição `WHEN` foi falsa). Por fim, **suspenda** a raiz (isso para o grafo todo) e confira o estado. "
     "Nunca deixe task agendada esquecida numa conta trial.",
     '''sf("execute task ESTUDOS_SF.REFINADO.TK_PEDIDOS")
time.sleep(15)
display(sf("""select name, state, scheduled_time from table(ESTUDOS_SF.information_schema.task_history(
              task_name => 'TK_PEDIDOS', result_limit => 3)) order by scheduled_time desc"""))
sf("alter task ESTUDOS_SF.REFINADO.TK_PEDIDOS suspend")
sf("show tasks in schema ESTUDOS_SF.REFINADO")[["name", "state"]]'''),

    ("texto",
     "## Para levar\n"
     "- Stream + MERGE + task com `WHEN` é o padrão clássico de **CDC** (captura de mudanças) no Snowflake.\n"
     "- Tasks **serverless** (sem `warehouse`, com `user_task_managed_initial_warehouse_size`) deixam a Snowflake "
     "escolher o tamanho; boas para tarefas curtas e frequentes.\n"
     "- Um stream fica **obsoleto** (*stale*) se não for consumido dentro da retenção da tabela: monitore "
     "`stale_after` no `show streams`.\n"
     "- O próximo capítulo mostra as **Dynamic Tables**, que fazem quase tudo isso sozinhas com uma linha de SQL."),
]
