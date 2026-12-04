TITULO = "Stages, COPY INTO e descarga de dados"
MISSAO = (
    "Os sistemas da Vitta exportam um CSV de pedidos por dia, além do cadastro de produtos e clientes. Você vai "
    "montar a entrada de dados do jeito Snowflake: mandar os arquivos para um **stage**, descrever o formato uma vez "
    "(**file format**), validar antes de carregar, carregar com `COPY INTO` aguentando linhas quebradas, ver o "
    "histórico de cargas e, no fim, fazer o caminho de volta: descarregar um resumo em Parquet."
)
ENTREGA = "o stage `BRUTO.STG_VITTA`, os file formats `FF_CSV` e `FF_JSON`, as tabelas `BRUTO.PRODUTOS`, `BRUTO.CLIENTES` e `BRUTO.PEDIDOS` carregadas e um resumo descarregado em `saidas/`."
LEITURA = [("Definitive Guide, cap. 3 · Introduction to Snowflake Stages: File Format Included", "PDF p. 104"),
           ("Definitive Guide, cap. 6 · Data Loading and Unloading", "PDF p. 208"),
           ("Snowflake Data Engineering, cap. 2 · Creating your first data pipeline", "PDF p. 43"),
           ("Snowflake Data Engineering, cap. 3 · Best practices for data staging", "PDF p. 63")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- **Stage** é uma área de arquivos que o Snowflake enxerga. **Interno** (o Snowflake guarda; você envia com "
     "`PUT`) ou **externo** (aponta para um bucket S3, Azure ou GCS, com uma *storage integration*).\n"
     "- **File format**: o jeito de ler o arquivo (tipo, separador, cabeçalho, nulos), declarado uma vez e reusado.\n"
     "- `COPY INTO tabela FROM @stage`: carga em lote, paralela. O Snowflake **lembra quais arquivos já carregou** "
     "(64 dias) e não carrega duas vezes. `ON_ERROR` decide o que fazer com linhas ruins; `VALIDATION_MODE` só "
     "testa, sem carregar.\n"
     "- `COPY INTO @stage FROM (select ...)`: o caminho de volta (descarga)."),

    ("tarefa",
     "**Stage e file formats.** No schema `BRUTO`, crie o stage interno `STG_VITTA` e os file formats `FF_CSV` "
     "(csv, separador `,`, `parse_header = false`, `skip_header = 1`, `field_optionally_enclosed_by = '\"'`, "
     "`null_if = ('', 'NULL')`, `empty_field_as_null = true`) e `FF_JSON` (json). Mostre os file formats.",
     '''sf_script("""
use schema ESTUDOS_SF.BRUTO;
create stage if not exists STG_VITTA comment = 'Arquivos da Distribuidora Vitta';
create or replace file format FF_CSV type = csv field_delimiter = ',' skip_header = 1
    field_optionally_enclosed_by = '"' null_if = ('', 'NULL') empty_field_as_null = true;
create or replace file format FF_JSON type = json;
""")
sf("show file formats in schema ESTUDOS_SF.BRUTO")[["name", "type"]]'''),

    ("tarefa",
     "**PUT: enviar os arquivos.** Envie `cadastro/*.csv` para `@STG_VITTA/cadastro/` e `pedidos/*.csv` para "
     "`@STG_VITTA/pedidos/` com `PUT` (use `caminho_put(\"cadastro/*.csv\")`; o PUT comprime em gzip sozinho). Liste o "
     "stage com `list @STG_VITTA`.",
     '''sf(f"put '{caminho_put('cadastro/*.csv')}' @STG_VITTA/cadastro/ overwrite = true")
sf(f"put '{caminho_put('pedidos/*.csv')}' @STG_VITTA/pedidos/ overwrite = true")
sf("list @STG_VITTA")[["name", "size"]]'''),

    ("tarefa",
     "**Ler o arquivo antes de criar a tabela.** Consulte o stage direto: `select metadata$filename, $1, $2, $3 from "
     "@STG_VITTA/cadastro/produtos.csv.gz (file_format => 'FF_CSV') limit 5`. É o jeito de investigar um arquivo "
     "sem carregar nada.",
     '''sf("""select metadata$filename as arquivo, metadata$file_row_number as linha, $1 as sku, $2 as nome, $5 as preco
        from @STG_VITTA/cadastro/produtos.csv.gz (file_format => 'FF_CSV') limit 5""")'''),

    ("tarefa",
     "**Cadastros.** Crie `PRODUTOS` (sku, nome, categoria, fabricante, preco number(10,2), refrigerado boolean) e "
     "`CLIENTES` (cliente_id int, farmacia, cidade, uf, email, telefone) e carregue cada um com `COPY INTO` a partir "
     "do arquivo certo (`files = ('produtos.csv.gz')`). O Snowflake converte `S`/`N` em boolean sozinho.",
     '''sf_script("""
create or replace table PRODUTOS (sku string, nome string, categoria string, fabricante string,
                                  preco number(10,2), refrigerado boolean);
create or replace table CLIENTES (cliente_id int, farmacia string, cidade string, uf string, email string, telefone string);
copy into PRODUTOS from @STG_VITTA/cadastro/ files = ('produtos.csv.gz') file_format = (format_name = 'FF_CSV');
copy into CLIENTES from @STG_VITTA/cadastro/ files = ('clientes.csv.gz') file_format = (format_name = 'FF_CSV');
""")
sf("select (select count(*) from PRODUTOS) as produtos, (select count(*) from CLIENTES) as clientes")'''),

    ("tarefa",
     "**Validar antes de carregar.** Crie `PEDIDOS` com tipos de verdade (pedido_id int, data_pedido date, "
     "cliente_id int, sku string, quantidade int, preco_unitario number(10,2)) e colunas de controle `arquivo string` "
     "e `carregado_em timestamp_ltz`. Rode o COPY só com `validation_mode = return_errors` (precisa ser o COPY simples, "
     "sem transformação, então valide numa tabela sem as colunas de controle: `PEDIDOS_VALIDACAO`). Duas linhas do "
     "dia 04/03 estão quebradas.",
     '''sf_script("""
create or replace table PEDIDOS (pedido_id int, data_pedido date, cliente_id int, sku string, quantidade int,
                                 preco_unitario number(10,2), arquivo string, carregado_em timestamp_ltz);
create or replace temporary table PEDIDOS_VALIDACAO (pedido_id int, data_pedido date, cliente_id int, sku string,
                                                     quantidade int, preco_unitario number(10,2));
""")
sf("""copy into PEDIDOS_VALIDACAO from @STG_VITTA/pedidos/ file_format = (format_name = 'FF_CSV')
      validation_mode = return_errors""")[["ERROR", "FILE", "LINE", "COLUMN_NAME"]]'''),

    ("tarefa",
     "**Carregar com colunas de controle e ON_ERROR.** Carregue `PEDIDOS` com um COPY que transforma: "
     "`select $1, $2, $3, $4, $5, $6, metadata$filename, current_timestamp() from @STG_VITTA/pedidos/`, com "
     "`on_error = 'continue'` (pula as linhas ruins e carrega o resto). Mostre o resultado do COPY por arquivo.",
     '''sf("""copy into PEDIDOS from (
          select $1, $2, $3, $4, $5, $6, metadata$filename, current_timestamp()
          from @STG_VITTA/pedidos/)
      file_format = (format_name = 'FF_CSV') on_error = 'continue'""")[["file", "status", "rows_parsed", "rows_loaded", "first_error"]]'''),

    ("tarefa",
     "**Idempotência.** Rode o mesmo COPY de novo: o Snowflake responde que os arquivos já foram carregados "
     "(`LOAD_SKIPPED` ou nenhuma linha) e a contagem não muda. Depois mostre o histórico de cargas da tabela com "
     "`table(information_schema.copy_history(table_name => 'PEDIDOS', start_time => dateadd(hour, -2, current_timestamp())))`.",
     '''antes = sf("select count(*) as n from PEDIDOS").N[0]
r = sf("""copy into PEDIDOS from (
          select $1, $2, $3, $4, $5, $6, metadata$filename, current_timestamp() from @STG_VITTA/pedidos/)
      file_format = (format_name = 'FF_CSV') on_error = 'continue'""")
print("resposta do 2º COPY:", r.iloc[0, 0], "| linhas antes:", antes, "| depois:", sf("select count(*) as n from PEDIDOS").N[0])
sf("""select file_name, row_count, row_parsed, error_count, status
      from table(information_schema.copy_history(table_name => 'PEDIDOS', start_time => dateadd(hour, -2, current_timestamp())))
      order by file_name""")'''),

    ("tarefa",
     "**Descarga em Parquet.** Gere um resumo de vendas por dia e categoria e descarregue em "
     "`@STG_VITTA/saida/resumo_` com `file_format = (type = parquet)`, `header = true`, `overwrite = true` e "
     "`single = true`. Depois baixe com `GET` para a pasta `saidas/` e leia com pandas.",
     '''sf("""copy into @STG_VITTA/saida/resumo_vendas.parquet from (
          select p.data_pedido, pr.categoria, count(*) as pedidos, sum(p.quantidade * p.preco_unitario) as receita
          from PEDIDOS p join PRODUTOS pr using (sku) group by 1, 2)
      file_format = (type = parquet) header = true overwrite = true single = true""")
destino = "file://" + str(SAIDAS).replace(chr(92), "/") + "/"
sf(f"get @STG_VITTA/saida/resumo_vendas.parquet '{destino}'")
pd.read_parquet(SAIDAS / "resumo_vendas.parquet").sort_values(["DATA_PEDIDO", "CATEGORIA"]).head(8)'''),

    ("texto",
     "## Boas práticas de carga (os dois livros concordam)\n"
     "- Arquivos de **100 a 250 MB comprimidos**: o COPY carrega vários em paralelo; um arquivo gigante usa uma "
     "linha de execução só.\n"
     "- Organize o stage por **caminho** (`pedidos/2026/03/04/`) para carregar por recorte com `pattern` ou com o "
     "caminho.\n"
     "- Guarde `metadata$filename` e a hora da carga: é o que permite rastrear e reprocessar.\n"
     "- Em produção, stages **externos** com *storage integration* (sem chave no SQL) e, para fluxo contínuo, "
     "**Snowpipe** (capítulo 7)."),
]
