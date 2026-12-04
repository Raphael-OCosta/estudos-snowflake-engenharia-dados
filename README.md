# Snowflake para Engenharia de Dados

Trilha prática que junta o melhor de dois livros, sem repetir o que outras trilhas já cobrem:

- **Snowflake: The Definitive Guide**, Joyce Kay Avila (O'Reilly)
- **Snowflake Data Engineering**, Maja Ferle (Manning)

A Distribuidora Vitta, uma distribuidora fictícia de medicamentos, migra o armazém de dados para o Snowflake. Você faz tudo numa **conta trial gratuita**, com o custo sob controle desde o primeiro capítulo.

## Capítulos

| Cap. | Tema | O que é exclusivo do Snowflake |
|---|---|---|
| 1 | Conta, conexão e custo sob controle | warehouses, créditos, resource monitor, conexão por par de chaves |
| 2 | Arquitetura na prática | cache de resultado, cache local, metadados, escalar para cima e para os lados |
| 3 | Stages, COPY INTO e descarga | PUT, file formats, VALIDATION_MODE, ON_ERROR, COPY_HISTORY, unload em Parquet |
| 4 | Dados semiestruturados | VARIANT, FLATTEN, INFER_SCHEMA, evolução de schema |
| 5 | Time Travel, UNDROP e clone | BEFORE(statement), UNDROP, clone zero-copy |
| 6 | Streams e Tasks | CDC com stream + MERGE, grafo de tasks, WHEN SYSTEM$STREAM_HAS_DATA |
| 7 | Dynamic Tables e ingestão contínua | TARGET_LAG, refresh incremental, Snowpipe |
| 8 | Snowpark Python | DataFrames, UDF, UDF vetorizada, stored procedure |
| 9 | Desempenho | micro-partições, poda, clustering, materialized view, search optimization |
| 10 | Governança | RBAC, masking policy, row access policy, tags |
| 11 | Compartilhamento e IA | secure view, share, Cortex (SENTIMENT, CLASSIFY_TEXT, COMPLETE) |
| 12 | Pipeline, testes e CI | implantação idempotente, testes de dados, CI num clone, faxina e custo |

## Como usar

1. Crie a conta trial em signup.snowflake.com (Enterprise, AWS, US West ou US East).
2. Ambiente (Python 3.12):
   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements-estudos.txt
   ```
3. Conexão sem senha no código: `.venv\Scripts\python.exe ferramentas\configurar_conexao.py` cria uma chave em `%USERPROFILE%\.snowflake\keys` e a entrada `[estudos]` em `connections.toml`; cole no Snowsight o `ALTER USER` que ele mostra.
4. Abra `praticar/cap01_...ipynb`, escolha o kernel `.venv` e siga na ordem. Gabarito em `resolvidos/`.

Guia em PDF: [Guia_de_Estudos.pdf](Guia_de_Estudos.pdf).

## Validação

- `ferramentas\validar_sem_conta.py`: sem conta, confere a sintaxe Python de todas as células e analisa todo o SQL no dialeto Snowflake (sqlglot).
- `ferramentas\testar_cadernos.py`: roda o gabarito inteiro na sua conta.

## Direitos

Os livros não estão neste repositório. Dados, exercícios e código são autorais, sob licença MIT. Os números de página citados nos cadernos se referem aos PDFs em inglês.
