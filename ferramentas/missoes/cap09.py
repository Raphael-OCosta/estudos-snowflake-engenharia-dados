TITULO = "Desempenho: micro-partições, poda e clustering"
MISSAO = (
    "O relatório de vendas de um trimestre ficou lento quando o histórico passou de milhões de linhas. Em vez de "
    "aumentar o warehouse (e a conta), você vai entender como o Snowflake guarda os dados em **micro-partições**, por "
    "que a ordem em que os dados chegam muda quantas delas uma consulta lê (**poda**, ou *pruning*), como medir isso "
    "no perfil da consulta e quando vale pagar por **clustering**, **search optimization** ou **materialized view**."
)
ENTREGA = "duas cópias de 6 milhões de linhas (embaralhada e ordenada) com a poda medida, o perfil de uma consulta e a materialized view `ENTREGA.MV_RECEITA_MES`."
LEITURA = [("Definitive Guide, cap. 9 · Analyzing and Improving Snowflake Query Performance", "PDF p. 312"),
           ("Definitive Guide, cap. 9 · Understanding Snowflake Micro-Partitions and Data Clustering", "PDF p. 316"),
           ("Snowflake Data Engineering, cap. 8 · Optimizing query performance", "PDF p. 170")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- Toda tabela é dividida em **micro-partições** de 50 a 500 MB (antes de comprimir), em formato colunar. Para "
     "cada uma, o Snowflake guarda o **mínimo e o máximo** de cada coluna.\n"
     "- Numa consulta com `WHERE data BETWEEN ...`, ele pula as partições cujo intervalo não bate: é a **poda**. "
     "Quanto mais ordenados pela coluna filtrada os dados estiverem, menos partições são lidas.\n"
     "- **Clustering key** (`CLUSTER BY`) mantém a ordem automaticamente, com custo de créditos em segundo plano: "
     "vale para tabelas grandes (terabytes), muito filtradas pela mesma coluna e pouco alteradas.\n"
     "- O **Query Profile** (no Snowsight ou via `GET_QUERY_OPERATOR_STATS`) mostra onde o tempo foi gasto, "
     "partições lidas e se houve *spill* para disco (memória insuficiente)."),

    ("tarefa",
     "**Duas cópias da mesma tabela.** No schema `REFINADO`, crie `LINHAS_EMBARALHADAS` com as 6 milhões de linhas de "
     "`SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.LINEITEM` em ordem aleatória (`order by random()`) e `LINHAS_ORDENADAS` "
     "ordenada por `l_shipdate`. Use só as colunas `l_orderkey, l_partkey, l_quantity, l_extendedprice, l_discount, "
     "l_shipdate, l_shipmode`.",
     '''sf("use schema ESTUDOS_SF.REFINADO")
colunas = "l_orderkey, l_partkey, l_quantity, l_extendedprice, l_discount, l_shipdate, l_shipmode"
sf(f"create or replace table LINHAS_EMBARALHADAS as select {colunas} from snowflake_sample_data.tpch_sf1.lineitem order by random()")
sf(f"create or replace table LINHAS_ORDENADAS as select {colunas} from snowflake_sample_data.tpch_sf1.lineitem order by l_shipdate")
sf("show tables like 'LINHAS_%' in schema ESTUDOS_SF.REFINADO")[["name", "rows", "bytes"]]'''),

    ("tarefa",
     "**Medir a poda.** Desligue o cache de resultado e rode, nas duas tabelas, a receita de um trimestre "
     "(`l_shipdate between '1995-01-01' and '1995-03-31'`). Mostre o `historico(2)`: compare `partitions_scanned` "
     "com `partitions_total`.",
     '''sf("alter session set use_cached_result = false")
filtro = "where l_shipdate between '1995-01-01' and '1995-03-31'"
for t in ["LINHAS_EMBARALHADAS", "LINHAS_ORDENADAS"]:
    sf(f"select sum(l_extendedprice * (1 - l_discount)) as receita from {t} {filtro}")
historico(2)[["CONSULTA", "SEGUNDOS", "BYTES_SCANNED", "PARTITIONS_SCANNED", "PARTITIONS_TOTAL"]]'''),

    ("tarefa",
     "**Profundidade de clustering.** Compare `system$clustering_information('TABELA', '(l_shipdate)')` das duas: "
     "`average_depth` perto de 1 significa dados bem agrupados por aquela coluna (cada valor em poucas partições).",
     '''for t in ["LINHAS_EMBARALHADAS", "LINHAS_ORDENADAS"]:
    info = json.loads(sf(f"select system$clustering_information('{t}', '(l_shipdate)') as i").I[0])
    print(f"{t:20s} partições={info['total_partition_count']:4d}  profundidade média={info['average_depth']:.1f}")'''),

    ("tarefa",
     "**O perfil da consulta.** Rode uma consulta com junção e agregação (receita por modo de envio juntando "
     "`LINHAS_ORDENADAS` com `snowflake_sample_data.tpch_sf1.orders`), guarde o `qid()` e mostre `perfil(id)`. "
     "Identifique o operador que levou mais tempo.",
     '''sf("""select l.l_shipmode, o.o_orderpriority, sum(l.l_extendedprice) as receita
      from LINHAS_ORDENADAS l join snowflake_sample_data.tpch_sf1.orders o on o.o_orderkey = l.l_orderkey
      where l.l_shipdate >= '1997-01-01' group by 1, 2""")
id_consulta = qid()
p = perfil(id_consulta)
display(p)
print("mais demorado:", p.sort_values("PCT_TEMPO", ascending=False).OPERATOR_TYPE.iloc[0])'''),

    ("tarefa",
     "**Clustering key: declarar sem ligar.** Defina `cluster by (l_shipdate)` na tabela embaralhada e suspenda "
     "logo o reclustering automático (`alter table ... suspend recluster`) para não gastar créditos no curso. Mostre "
     "a coluna `cluster_by` e `automatic_clustering` no `show tables`.",
     '''sf("alter table LINHAS_EMBARALHADAS cluster by (l_shipdate)")
sf("alter table LINHAS_EMBARALHADAS suspend recluster")
sf("show tables like 'LINHAS_EMBARALHADAS'")[["name", "cluster_by", "automatic_clustering"]]'''),

    ("tarefa",
     "**Materialized view.** Crie `ENTREGA.MV_RECEITA_MES` com a receita por mês de `REFINADO.LINHAS_ORDENADAS`. "
     "Ela é mantida pelo Snowflake (serverless) e o otimizador pode usá-la até em consultas na tabela base. Consulte a "
     "MV e mostre `show materialized views`. (Exige Enterprise; só uma tabela na consulta, sem joins.)",
     '''sf("""create or replace materialized view ESTUDOS_SF.ENTREGA.MV_RECEITA_MES as
      select date_trunc('month', l_shipdate) as mes, sum(l_extendedprice * (1 - l_discount)) as receita, count(*) as linhas
      from ESTUDOS_SF.REFINADO.LINHAS_ORDENADAS group by 1""")
display(sf("select * from ESTUDOS_SF.ENTREGA.MV_RECEITA_MES order by mes desc limit 5"))
sf("show materialized views in schema ESTUDOS_SF.ENTREGA")[["name", "rows", "is_secure", "behind_by"]]'''),

    ("tarefa",
     "**Search optimization para busca pontual.** Para filtros de igualdade muito seletivos (achar um pedido entre "
     "milhões), a *search optimization* cria uma estrutura de busca. Rode a busca por `l_orderkey = 4000001` na tabela "
     "embaralhada e anote partições lidas; ative com `alter table ... add search optimization on equality(l_orderkey)` "
     "e veja `show tables` (coluna `search_optimization_progress`). A construção leva minutos e é cobrada; depois "
     "desligue com `drop search optimization`.",
     '''sf("select * from LINHAS_EMBARALHADAS where l_orderkey = 4000001")
display(historico(1)[["SEGUNDOS", "PARTITIONS_SCANNED", "PARTITIONS_TOTAL"]])
sf("alter table LINHAS_EMBARALHADAS add search optimization on equality(l_orderkey)")
display(sf("show tables like 'LINHAS_EMBARALHADAS'")[["name", "search_optimization", "search_optimization_progress"]])
sf("alter table LINHAS_EMBARALHADAS drop search optimization")
sf("alter session set use_cached_result = true")'''),

    ("texto",
     "## Ordem de ataque para consulta lenta\n"
     "1. **Perfil primeiro**: qual operador domina? Há *spill* para disco? Junção explodindo linhas?\n"
     "2. **Poda**: o filtro bate com a ordem de carga? Às vezes basta carregar ordenado (como `LINHAS_ORDENADAS`).\n"
     "3. **Reescrever**: filtrar antes de juntar, evitar `select *`, trocar `distinct` por agregação.\n"
     "4. **Recursos pagos**, nesta ordem de custo-benefício: materialized view (agregações repetidas), search "
     "optimization (buscas pontuais), clustering (tabelas enormes).\n"
     "5. **Warehouse maior** só quando há *spill* ou a consulta paraleliza bem; o *query acceleration service* "
     "ajuda em varreduras grandes e esporádicas."),
]
