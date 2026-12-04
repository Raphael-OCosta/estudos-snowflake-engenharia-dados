TITULO = "Compartilhamento seguro e IA com Cortex"
MISSAO = (
    "Dois pedidos chegaram juntos. O laboratório Aurora, parceiro da Vitta, quer ver as vendas dos produtos dele "
    "sem receber arquivos por e-mail: no Snowflake isso é um **share**, em que o parceiro consulta os seus dados "
    "ao vivo, sem cópia. E o time de atendimento quer saber o sentimento das avaliações das farmácias e um resumo "
    "das reclamações: as funções **Cortex** chamam modelos de linguagem direto do SQL."
)
ENTREGA = "a secure view `ENTREGA.VW_VENDAS_LAB_AURORA`, o share `SH_LAB_AURORA` e a tabela `ENTREGA.AVALIACOES_IA` com sentimento, classificação e resposta sugerida."
LEITURA = [("Definitive Guide, cap. 10 · Configuring and Managing Secure Data Sharing", "PDF p. 338"),
           ("Snowflake Data Engineering, cap. 7 · Augmenting data with outputs from large language models", "PDF p. 151")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- **Secure Data Sharing**: você cria um **share**, coloca nele bancos, schemas e views (seguras) e adiciona a "
     "conta do parceiro. Ele cria um banco a partir do share e consulta usando o **warehouse dele**; você não paga a "
     "computação e não há cópia nem atraso.\n"
     "- **Secure view** esconde a definição e impede otimizações que vazariam dados: é a exigida em shares.\n"
     "- Para quem não tem Snowflake, existe a **reader account** (você paga a computação) e, para publicar para o "
     "mercado, o **Marketplace**.\n"
     "- **Cortex**: funções de IA gerenciadas (`SNOWFLAKE.CORTEX.SENTIMENT`, `CLASSIFY_TEXT`, `SUMMARIZE`, "
     "`COMPLETE`...). Os dados não saem do Snowflake; cobra-se por token."),

    ("tarefa",
     "**A secure view do parceiro.** Crie `ENTREGA.VW_VENDAS_LAB_AURORA` (secure) com dia, sku, nome do produto, "
     "unidades e receita, **só** dos produtos do fabricante `Lab Aurora`. Mostre 5 linhas e confira com `show views` "
     "que `is_secure` está ligado.",
     '''sf("use schema ESTUDOS_SF.ENTREGA")
sf("""create or replace secure view ESTUDOS_SF.ENTREGA.VW_VENDAS_LAB_AURORA as
      select p.data_pedido, p.sku, pr.nome, sum(p.quantidade) as unidades, sum(p.receita) as receita
      from ESTUDOS_SF.REFINADO.PEDIDOS p join ESTUDOS_SF.BRUTO.PRODUTOS pr on pr.sku = p.sku
      where pr.fabricante = 'Lab Aurora'
      group by 1, 2, 3""")
display(sf("select * from ESTUDOS_SF.ENTREGA.VW_VENDAS_LAB_AURORA order by data_pedido, sku limit 5"))
sf("show views like 'VW_VENDAS_LAB_AURORA' in schema ESTUDOS_SF.ENTREGA")[["name", "is_secure"]]'''),

    ("tarefa",
     "**O share.** Crie o share `SH_LAB_AURORA`, conceda `usage` no banco e no schema `ENTREGA` e `select` na view. "
     "Mostre com `show shares` e `desc share`. (Para entregar de fato, o último passo seria `alter share "
     "SH_LAB_AURORA add accounts = <conta do parceiro>`; numa trial sozinha não há a quem adicionar.)",
     '''sf_script("""
create or replace share SH_LAB_AURORA comment = 'Vendas dos produtos do Lab Aurora';
grant usage on database ESTUDOS_SF to share SH_LAB_AURORA;
grant usage on schema ESTUDOS_SF.ENTREGA to share SH_LAB_AURORA;
grant select on view ESTUDOS_SF.ENTREGA.VW_VENDAS_LAB_AURORA to share SH_LAB_AURORA;
""")
display(sf("show shares like 'SH_LAB_AURORA'")[["kind", "name", "database_name", "to"]])
sf("desc share SH_LAB_AURORA")'''),

    ("tarefa",
     "**Simular o que o parceiro vê.** Defina a variável de sessão de simulação: `alter session set "
     "simulated_data_sharing_consumer = 'conta_parceiro'` e consulte a view; volte com `unset`. (Útil quando a view "
     "usa `current_account()` para filtrar por parceiro.)",
     '''sf("alter session set simulated_data_sharing_consumer = 'CONTA_PARCEIRO'")
display(sf("select count(*) as linhas, sum(receita) as receita from ESTUDOS_SF.ENTREGA.VW_VENDAS_LAB_AURORA"))
sf("alter session unset simulated_data_sharing_consumer")'''),

    ("tarefa",
     "**Carregar as avaliações.** Envie `avaliacoes/avaliacoes.csv` para `@BRUTO.STG_VITTA/avaliacoes/` e carregue "
     "em `BRUTO.AVALIACOES (avaliacao_id int, cliente_id int, texto string)`. Mostre 5.",
     '''sf(f"put '{caminho_put('avaliacoes/avaliacoes.csv')}' @ESTUDOS_SF.BRUTO.STG_VITTA/avaliacoes/ overwrite = true")
sf("create or replace table ESTUDOS_SF.BRUTO.AVALIACOES (avaliacao_id int, cliente_id int, texto string)")
sf("""copy into ESTUDOS_SF.BRUTO.AVALIACOES from @ESTUDOS_SF.BRUTO.STG_VITTA/avaliacoes/
      file_format = (format_name = 'ESTUDOS_SF.BRUTO.FF_CSV')""")
sf("select * from ESTUDOS_SF.BRUTO.AVALIACOES limit 5")'''),

    ("tarefa",
     "**Sentimento e classificação.** Para cada avaliação, calcule `snowflake.cortex.sentiment(texto)` (de -1 a 1) e "
     "`snowflake.cortex.classify_text(texto, ['entrega', 'produto', 'atendimento', 'preço'])['label']`. Grave em "
     "`ENTREGA.AVALIACOES_IA` e mostre a média de sentimento por categoria.\n\n"
     "_Se der erro de função indisponível na região, rode uma vez `alter account set cortex_enabled_cross_region = "
     "'ANY_REGION'` (como ACCOUNTADMIN): a chamada passa a ser atendida em outra região._",
     '''sf("""create or replace table ESTUDOS_SF.ENTREGA.AVALIACOES_IA as
      select avaliacao_id, cliente_id, texto,
             round(snowflake.cortex.sentiment(texto), 2) as sentimento,
             snowflake.cortex.classify_text(texto, ['entrega', 'produto', 'atendimento', 'preço']):label::string as categoria
      from ESTUDOS_SF.BRUTO.AVALIACOES""")
sf("""select categoria, count(*) as avaliacoes, round(avg(sentimento), 2) as sentimento_medio
      from ESTUDOS_SF.ENTREGA.AVALIACOES_IA group by 1 order by 3""")'''),

    ("tarefa",
     "**Resposta sugerida com COMPLETE.** Para as 3 avaliações mais negativas, peça a `snowflake.cortex.complete("
     "'llama3.1-8b', prompt)` uma resposta curta e educada em português, como atendente da Vitta. Monte o prompt com "
     "`concat`. Depois, numa única chamada, peça um resumo das reclamações (junte os textos negativos com "
     "`listagg`).",
     '''display(sf("""select texto, snowflake.cortex.complete('llama3.1-8b',
          concat('Você é atendente da Distribuidora Vitta. Responda em português, em no máximo 2 frases, ',
                 'com educação e propondo uma solução, a esta avaliação de cliente: ', texto)) as resposta_sugerida
      from ESTUDOS_SF.ENTREGA.AVALIACOES_IA order by sentimento limit 3"""))
sf("""select snowflake.cortex.complete('llama3.1-8b',
          concat('Resuma em 3 tópicos curtos, em português, os principais problemas citados nestas avaliações: ',
                 listagg(texto, ' | '))) as resumo
      from ESTUDOS_SF.ENTREGA.AVALIACOES_IA where sentimento < 0""").RESUMO[0]'''),

    ("tarefa",
     "**Quanto custou a IA.** Consulte `snowflake.account_usage.cortex_functions_usage_history` (pode levar algumas "
     "horas para aparecer) e mostre função, modelo, tokens e créditos. Se vier vazio, anote para conferir amanhã.",
     '''sf("""select function_name, model_name, sum(tokens) as tokens, round(sum(token_credits), 6) as creditos
      from snowflake.account_usage.cortex_functions_usage_history
      where start_time > dateadd('day', -2, current_timestamp()) group by 1, 2 order by 4 desc""")'''),
]
