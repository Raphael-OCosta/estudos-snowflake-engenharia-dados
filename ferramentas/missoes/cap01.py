TITULO = "Conta, conexão e custo sob controle"
MISSAO = (
    "A Distribuidora Vitta, que entrega medicamentos para 60 farmácias, vai migrar o armazém de dados para o Snowflake, "
    "e você é a pessoa de engenharia de dados do projeto. Antes de carregar qualquer dado, você faz o que todo "
    "engenheiro experiente faz no primeiro dia numa conta nova: conecta com segurança, cria um warehouse pequeno que "
    "desliga sozinho, põe um limite de gasto e aprende a ver quanto cada coisa custa. Assim a conta trial dura o curso inteiro."
)
ENTREGA = "o warehouse `WH_ESTUDOS` (X-Small, desliga em 60 s), o monitor de recursos `RM_ESTUDOS`, o banco `ESTUDOS_SF` com seus schemas e a primeira leitura de custo."
LEITURA = [("Definitive Guide, cap. 1 · Getting Started (Snowsight, worksheets)", "PDF p. 26"),
           ("Definitive Guide, cap. 8 · Managing Snowflake Account Costs (resource monitors)", "PDF p. 286"),
           ("Snowflake Data Engineering, cap. 1 · Data engineering with Snowflake", "PDF p. 29"),
           ("Snowflake Data Engineering, apêndice A · Configuring your Snowflake environment", "PDF p. 343")]

PASSOS = [
    ("texto",
     "## Antes do caderno: a conta trial (uma vez só, feito por você)\n"
     "1. Crie a conta gratuita em **signup.snowflake.com**: 30 dias e US$ 400 de créditos, sem cartão. Escolha a "
     "edição **Enterprise** (máscaras de dados, row access e materialized views só existem a partir dela), a nuvem "
     "**AWS** e a região **US West (Oregon)** ou **US East (N. Virginia)**, onde as funções de IA do capítulo 11 "
     "estão disponíveis.\n"
     "2. Ative a conta pelo e-mail e entre no **Snowsight**, a interface web.\n"
     "3. No terminal do VS Code, na pasta do curso, rode `.venv\\Scripts\\python.exe ferramentas\\configurar_conexao.py`. "
     "Ele cria uma **chave** no seu computador e mostra um `ALTER USER ... SET RSA_PUBLIC_KEY=...` para você colar "
     "numa worksheet do Snowsight.\n"
     "4. Rode a Preparação deste caderno. Ela deve mostrar a sua conta e o papel `ACCOUNTADMIN`.\n\n"
     "Por que par de chaves? Contas novas exigem MFA para login com senha, o que não funciona em scripts. A chave fica "
     "em `%USERPROFILE%\\.snowflake\\keys` e **nunca** vai para o Git."),

    ("texto",
     "## Ideia em 30 segundos\n"
     "- No Snowflake, **armazenamento** e **processamento** são separados. Os dados ficam guardados uma vez só; quem "
     "processa é um **virtual warehouse**, um grupo de máquinas que você liga, desliga e redimensiona.\n"
     "- Você paga **créditos** enquanto o warehouse está ligado, por segundo (mínimo de 60 s a cada vez que liga). "
     "X-Small = 1 crédito/hora, Small = 2, Medium = 4: cada tamanho dobra.\n"
     "- `AUTO_SUSPEND = 60` desliga após 60 s parado; `AUTO_RESUME` liga sozinho na próxima consulta. Com isso, o "
     "curso inteiro gasta poucos créditos.\n"
     "- Um **resource monitor** é a trava de segurança: avisa e suspende o warehouse ao atingir uma cota."),

    ("tarefa",
     "**Quem sou eu.** Mostre a versão do Snowflake, a conta, o papel, o warehouse e o banco atuais numa consulta só "
     "(`current_version()`, `current_account()`, `current_role()`, `current_warehouse()`, `current_database()`). O "
     "warehouse e o banco ainda vêm vazios: vamos criá-los.",
     '''sf("""select current_version() as versao, current_account() as conta, current_role() as papel,
             current_warehouse() as warehouse, current_database() as banco""")'''),

    ("tarefa",
     "**O warehouse do curso.** Crie `WH_ESTUDOS`: `warehouse_size = 'XSMALL'`, `auto_suspend = 60`, "
     "`auto_resume = true` e `initially_suspended = true` (nasce desligado). Depois `use warehouse` e mostre-o com "
     "`show warehouses like 'WH_ESTUDOS'`.",
     '''sf("""create warehouse if not exists WH_ESTUDOS
        warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true
        comment = 'Warehouse do curso: X-Small, desliga em 60 s'""")
sf("use warehouse WH_ESTUDOS")
sf("show warehouses like 'WH_ESTUDOS'")[["name", "state", "size", "auto_suspend", "auto_resume"]]'''),

    ("tarefa",
     "**A trava de gasto.** Crie o resource monitor `RM_ESTUDOS` com cota de 20 créditos por mês: avisa em 75%, "
     "suspende em 100% (deixa terminar o que está rodando) e suspende na hora em 110%. Ligue-o ao `WH_ESTUDOS` e "
     "mostre com `show resource monitors`.",
     '''sf("""create or replace resource monitor RM_ESTUDOS
        with credit_quota = 20 frequency = monthly start_timestamp = immediately
        triggers on 75 percent do notify
                 on 100 percent do suspend
                 on 110 percent do suspend_immediate""")
sf("alter warehouse WH_ESTUDOS set resource_monitor = RM_ESTUDOS")
sf("show resource monitors like 'RM_ESTUDOS'")[["name", "credit_quota", "used_credits", "remaining_credits", "frequency"]]'''),

    ("tarefa",
     "**Banco e schemas em camadas.** Crie o banco `ESTUDOS_SF` e os schemas `BRUTO` (o que chega), `REFINADO` "
     "(limpo) e `ENTREGA` (o que os usuários consultam). Use `use database` e liste os schemas.",
     '''sf_script("""
create database if not exists ESTUDOS_SF comment = 'Curso Snowflake - Distribuidora Vitta';
use database ESTUDOS_SF;
create schema if not exists BRUTO;
create schema if not exists REFINADO;
create schema if not exists ENTREGA;
""")
sf("show schemas in database ESTUDOS_SF")[["name", "created_on"]]'''),

    ("tarefa",
     "**Primeira consulta de verdade.** Toda conta trial tem o banco de exemplo `SNOWFLAKE_SAMPLE_DATA`. Conte os "
     "pedidos por prioridade em `SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.ORDERS` (1,5 milhão de linhas). O warehouse liga "
     "sozinho (auto resume).",
     '''sf("""select o_orderpriority as prioridade, count(*) as pedidos, round(avg(o_totalprice), 2) as ticket_medio
        from snowflake_sample_data.tpch_sf1.orders group by 1 order by 1""")'''),

    ("tarefa",
     "**Quanto custou.** Mostre o `historico(3)` da sessão (tempo, bytes lidos, partições) e o estado do warehouse. "
     "Espere 70 segundos com `time.sleep(70)` e mostre o estado de novo: ele se desligou sozinho.",
     '''import time
display(historico(3))
print("agora:", sf("show warehouses like 'WH_ESTUDOS'").state[0])
time.sleep(70)
print("70 s depois:", sf("show warehouses like 'WH_ESTUDOS'").state[0])'''),

    ("tarefa",
     "**Créditos gastos.** Mostre `creditos()`. A medição pode levar alguns minutos para aparecer; se vier vazia, "
     "rode de novo no fim da sessão. Faça a conta: quanto custaria deixar o X-Small ligado 24 horas por 30 dias?",
     '''display(creditos())
print("X-Small ligado o mês inteiro:", 1 * 24 * 30, "créditos (a cota do curso é 20)")'''),

    ("tarefa",
     "**Etiqueta de consulta.** A conexão marca toda consulta com `QUERY_TAG = 'curso-snowflake'`. Mude a etiqueta "
     "da sessão para `cap01`, rode uma consulta qualquer e mostre as últimas consultas com a coluna `query_tag` em "
     "`information_schema.query_history_by_session`. Em empresa, a etiqueta diz qual projeto ou time gastou.",
     '''sf("alter session set query_tag = 'cap01'")
sf("select count(*) from snowflake_sample_data.tpch_sf1.customer")
display(sf("""select left(query_text, 50) as consulta, query_tag
              from table(information_schema.query_history_by_session(result_limit => 10))
              order by start_time desc limit 4"""))
sf("alter session set query_tag = 'curso-snowflake'")'''),
]
