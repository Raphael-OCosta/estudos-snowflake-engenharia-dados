TITULO = "Arquitetura na prática: warehouses e os três caches"
MISSAO = (
    "O diretor financeiro da Vitta quer saber por que um relatório às vezes leva 8 segundos e às vezes sai na hora. "
    "A resposta está na arquitetura de três camadas do Snowflake e nos três caches que ela cria. Você vai medir cada "
    "um, ver o que muda ao trocar o tamanho do warehouse e entender quando escalar para cima (warehouse maior) e "
    "quando escalar para os lados (mais clusters)."
)
ENTREGA = "medições do cache de resultado, do cache local do warehouse e do efeito do tamanho do warehouse, numa tabela de comparação."
LEITURA = [("Definitive Guide, cap. 2 · Creating and Managing the Snowflake Architecture", "PDF p. 48"),
           ("Definitive Guide, cap. 2 · Snowflake Caching", "PDF p. 71")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "| Camada | O que faz | Cache |\n|---|---|---|\n"
     "| **Cloud services** | login, otimizador, metadados, transações | **cache de resultado** (24 h; a mesma consulta "
     "com os mesmos dados devolve o resultado sem ligar warehouse) e **cache de metadados** (`count(*)`, `min`, `max` "
     "saem das estatísticas das micro-partições) |\n"
     "| **Compute** (warehouses) | executa as consultas | **cache local** (SSD do warehouse guarda os arquivos lidos; "
     "some quando ele desliga) |\n"
     "| **Storage** | dados em micro-partições colunares e comprimidas | -- |\n\n"
     "**Escalar para cima** (XS → S → M) ajuda uma consulta pesada. **Escalar para os lados** (multi-cluster, "
     "Enterprise) ajuda muitas consultas ao mesmo tempo, sem fila."),

    ("pronto", "**Medição honesta.** Etiqueta da sessão e warehouse do curso.",
     '''sf("alter session set query_tag = 'cap02'")
sf("use warehouse WH_ESTUDOS")
consulta = """select l_returnflag, l_linestatus, count(*) as linhas, sum(l_extendedprice) as receita
              from snowflake_sample_data.tpch_sf10.lineitem
              where l_shipdate <= date '1998-09-02' group by 1, 2 order by 1, 2"""'''),

    ("tarefa",
     "**Cache de resultado.** Rode `consulta` (60 milhões de linhas do TPC-H) duas vezes seguidas e mostre "
     "`historico(2)`. A segunda volta em milissegundos e com `bytes_scanned = 0`: nem usou warehouse.",
     '''sf(consulta)
sf(consulta)
historico(2)'''),

    ("tarefa",
     "**Cache local do warehouse.** Desligue o cache de resultado da sessão (`alter session set use_cached_result = "
     "false`) e rode a consulta mais duas vezes. Agora as duas leem dados, mas a segunda acha parte deles no SSD: "
     "veja `pct_cache_warehouse`.",
     '''sf("alter session set use_cached_result = false")
sf(consulta)
sf(consulta)
historico(2)'''),

    ("tarefa",
     "**Cache de metadados.** Rode `select count(*), min(l_shipdate), max(l_shipdate)` na mesma tabela e veja no "
     "histórico: `bytes_scanned = 0` mesmo sem cache de resultado. Essas respostas vêm das estatísticas guardadas "
     "para cada micro-partição.",
     '''sf("select count(*), min(l_shipdate), max(l_shipdate) from snowflake_sample_data.tpch_sf10.lineitem")
historico(1)'''),

    ("tarefa",
     "**Escalar para cima.** Suspenda o warehouse (zera o cache local), mude para `SMALL`, rode a consulta e anote o "
     "tempo. Depois suspenda, volte para `XSMALL`, rode e compare. Monte um DataFrame com tamanho, segundos e "
     "créditos estimados (segundos / 3600 × créditos por hora; lembre do mínimo de 60 s).",
     '''resultados = []
for tamanho, cph in [("SMALL", 2), ("XSMALL", 1)]:
    sf("alter warehouse WH_ESTUDOS suspend")
    sf(f"alter warehouse WH_ESTUDOS set warehouse_size = '{tamanho}'")
    sf(consulta)
    seg = float(historico(1).SEGUNDOS[0])
    resultados.append({"tamanho": tamanho, "segundos": seg, "creditos_estimados": round(max(seg, 60) / 3600 * cph, 4)})
pd.DataFrame(resultados)'''),

    ("texto",
     "## Para cima ou para os lados?\n"
     "- O SMALL tem o dobro de máquinas e custa o dobro **por hora**. Se ele terminar na metade do tempo, o custo da "
     "consulta é o mesmo e o usuário espera menos. Se não ganhar tempo (consulta pequena), é desperdício.\n"
     "- Para **concorrência** (50 analistas às 9h da manhã), o recurso é o warehouse **multi-cluster**: "
     "`min_cluster_count = 1`, `max_cluster_count = 3`, `scaling_policy = 'STANDARD'`. Os clusters extras só ligam "
     "quando há fila.\n"
     "- Uma boa prática do livro: **um warehouse por tipo de carga** (cargas, transformações, BI, ciência de dados), "
     "cada um com seu tamanho e seu monitor."),

    ("tarefa",
     "**Multi-cluster e warehouses por carga.** Crie `WH_BI` (XSMALL, `min_cluster_count = 1`, "
     "`max_cluster_count = 2`, `scaling_policy = 'ECONOMY'`, auto suspend 60, nasce desligado) e ligue-o ao "
     "`RM_ESTUDOS`. Mostre os dois warehouses com tamanho, clusters e monitor. (Multi-cluster exige a edição "
     "Enterprise.)",
     '''sf("""create warehouse if not exists WH_BI
        warehouse_size = 'XSMALL' min_cluster_count = 1 max_cluster_count = 2 scaling_policy = 'ECONOMY'
        auto_suspend = 60 auto_resume = true initially_suspended = true""")
sf("alter warehouse WH_BI set resource_monitor = RM_ESTUDOS")
sf("show warehouses like 'WH_%'")[["name", "size", "min_cluster_count", "max_cluster_count", "scaling_policy", "resource_monitor"]]'''),

    ("pronto", "**Arrumar a sessão.** Volta o cache de resultado e a etiqueta padrão.",
     '''sf("alter session set use_cached_result = true")
sf("alter session set query_tag = 'curso-snowflake'")'''),
]
