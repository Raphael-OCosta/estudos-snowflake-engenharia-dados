TITULO = "Dados semiestruturados e evolução de schema"
MISSAO = (
    "O aplicativo das transportadoras manda eventos de entrega em JSON, com uma lista de pontos de rastreio dentro "
    "de cada evento. No dia 05/03 o app ganhou uma versão nova que passou a mandar a temperatura da carga (cadeia "
    "fria das vacinas). Você vai guardar o JSON como chegou numa coluna `VARIANT`, consultar com a notação de "
    "caminho, desaninhar a lista com `FLATTEN`, deixar o Snowflake descobrir o schema sozinho e criar uma tabela "
    "que aceita colunas novas sem quebrar a carga."
)
ENTREGA = "`BRUTO.EVENTOS_RAW` (VARIANT), a view `REFINADO.RASTREIO` com o JSON desaninhado e `BRUTO.EVENTOS_TIPADOS` com evolução de schema ligada."
LEITURA = [("Snowflake Data Engineering, cap. 4 · Transforming data (semi-structured, FLATTEN)", "PDF p. 84"),
           ("Definitive Guide, cap. 4 · Introduction to Data Types Supported by Snowflake (VARIANT)", "PDF p. 151")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- `VARIANT` guarda JSON, Avro, Parquet ou XML de até 128 MB por valor. Por baixo, o Snowflake separa os campos "
     "frequentes em colunas internas: consultar um campo do VARIANT é quase tão rápido quanto uma coluna normal.\n"
     "- Caminho: `v:entrega:status`, `v:entrega.rastreio[0].local`. O resultado ainda é VARIANT: converta com "
     "`::string`, `::int`, `::timestamp`.\n"
     "- `LATERAL FLATTEN(input => v:lista)` gera uma linha por item da lista, com `value`, `index` e `path`.\n"
     "- `INFER_SCHEMA` lê os arquivos e propõe colunas; `ENABLE_SCHEMA_EVOLUTION` deixa o COPY acrescentar colunas "
     "novas sozinho."),

    ("tarefa",
     "**Enviar e espiar.** Use o schema `BRUTO`, envie `eventos/*.json` para `@STG_VITTA/eventos/` e consulte o stage "
     "direto mostrando `$1` de 3 linhas do primeiro arquivo (`file_format => 'FF_JSON'`).",
     '''sf("use schema ESTUDOS_SF.BRUTO")
sf(f"put '{caminho_put('eventos/*.json')}' @STG_VITTA/eventos/ overwrite = true")
sf("select metadata$filename as arquivo, $1 as evento from @STG_VITTA/eventos/ (file_format => 'FF_JSON') limit 3")'''),

    ("tarefa",
     "**Pouso em VARIANT.** Crie `EVENTOS_RAW (v variant, arquivo string, carregado_em timestamp_ltz)` e carregue "
     "os 5 arquivos com COPY transformando (`$1`, `metadata$filename`, `current_timestamp()`). Conte as linhas por "
     "arquivo.",
     '''sf("create or replace table EVENTOS_RAW (v variant, arquivo string, carregado_em timestamp_ltz)")
sf("""copy into EVENTOS_RAW from (select $1, metadata$filename, current_timestamp() from @STG_VITTA/eventos/)
      file_format = (format_name = 'FF_JSON')""")
sf("select arquivo, count(*) as eventos from EVENTOS_RAW group by 1 order by 1")'''),

    ("tarefa",
     "**Notação de caminho.** Mostre, para 5 eventos: `evento_id`, `pedido_id` (int), `ts` (timestamp), "
     "transportadora, status, a versão do app, a temperatura (nula nos dias antigos) e o tamanho da lista de "
     "rastreio (`array_size`).",
     '''sf("""select v:evento_id::string as evento_id, v:pedido_id::int as pedido_id, v:ts::timestamp_ntz as ts,
             v:entrega.transportadora::string as transportadora, v:entrega.status::string as status,
             v:dispositivo.versao::string as versao_app, v:temperatura_c::float as temperatura_c,
             array_size(v:entrega.rastreio) as pontos
      from EVENTOS_RAW order by v:ts desc limit 5""")'''),

    ("tarefa",
     "**FLATTEN.** Crie a view `REFINADO.RASTREIO` com uma linha por ponto de rastreio: evento, pedido, "
     "transportadora, a posição do ponto (`r.index + 1`), a hora e o local. Depois mostre quantos eventos passaram "
     "por cada local.",
     '''sf("""create or replace view ESTUDOS_SF.REFINADO.RASTREIO as
      select e.v:evento_id::string as evento_id, e.v:pedido_id::int as pedido_id,
             e.v:entrega.transportadora::string as transportadora,
             r.index + 1 as ordem, r.value:ts::timestamp_ntz as hora, r.value:local::string as local
      from ESTUDOS_SF.BRUTO.EVENTOS_RAW e, lateral flatten(input => e.v:entrega.rastreio) r""")
sf("select local, count(distinct evento_id) as eventos from ESTUDOS_SF.REFINADO.RASTREIO group by 1 order by 2 desc")'''),

    ("tarefa",
     "**Descobrir as chaves.** Com `FLATTEN(input => v, recursive => true)`, liste todos os caminhos que existem nos "
     "JSONs e em quantos eventos cada um aparece. É como você descobre o que mudou quando ninguém avisou: "
     "`temperatura_c` só aparece em parte dos eventos.",
     '''sf("""select f.path, typeof(f.value) as tipo, count(*) as ocorrencias
      from EVENTOS_RAW e, lateral flatten(input => e.v, recursive => true) f
      where f.path not like '%[%'
      group by 1, 2 order by 1""")'''),

    ("tarefa",
     "**INFER_SCHEMA.** Peça ao Snowflake as colunas dos arquivos JSON: `select * from table(infer_schema(location => "
     "'@STG_VITTA/eventos/', file_format => 'FF_JSON'))`. Depois crie `EVENTOS_TIPADOS` com `using template` a "
     "partir desse resultado, mas lendo só os 3 primeiros arquivos (`files => ...`), para simular uma tabela criada "
     "antes da versão nova do app.",
     '''display(sf("""select column_name, type, nullable from table(infer_schema(
                   location => '@STG_VITTA/eventos/', file_format => 'FF_JSON'))"""))
sf("""create or replace table EVENTOS_TIPADOS using template (
        select array_agg(object_construct(*)) from table(infer_schema(
            location => '@STG_VITTA/eventos/', file_format => 'FF_JSON',
            files => ('eventos_20260302.json.gz', 'eventos_20260303.json.gz', 'eventos_20260304.json.gz'))))""")
sf("describe table EVENTOS_TIPADOS")[["name", "type"]]'''),

    ("tarefa",
     "**Evolução de schema.** Ligue `enable_schema_evolution = true` na tabela e carregue **todos** os arquivos com "
     "`match_by_column_name = case_insensitive`. A coluna `temperatura_c` aparece sozinha. Mostre o `describe` e a "
     "temperatura média por dia.",
     '''sf("alter table EVENTOS_TIPADOS set enable_schema_evolution = true")
sf("""copy into EVENTOS_TIPADOS from @STG_VITTA/eventos/
      file_format = (format_name = 'FF_JSON') match_by_column_name = case_insensitive""")
display(sf("describe table EVENTOS_TIPADOS")[["name", "type"]])
sf("""select to_date("ts") as dia, count(*) as eventos, round(avg("temperatura_c"), 2) as temp_media
      from EVENTOS_TIPADOS group by 1 order by 1""")'''),

    ("texto",
     "## VARIANT ou colunas?\n"
     "- **Pouse em VARIANT** (`EVENTOS_RAW`): nada quebra quando o JSON muda e você guarda o original para "
     "reprocessar.\n"
     "- **Exponha em colunas** (views ou tabelas refinadas): quem consulta não precisa saber JSON, e os tipos ficam "
     "garantidos.\n"
     "- A evolução de schema é ótima para colunas **novas**; mudança de **tipo** (texto que vira número) ainda "
     "precisa de você.\n"
     "- Repare nas aspas em `\"ts\"`: o `INFER_SCHEMA` cria colunas com o nome exato do JSON, em minúsculas. No "
     "Snowflake, nome sem aspas vira MAIÚSCULO; com aspas, respeita o que você escreveu."),
]
