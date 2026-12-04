TITULO = "Governança: papéis, máscaras, row access e tags"
MISSAO = (
    "A Vitta vai liberar o Snowflake para os analistas comerciais. Eles podem ver vendas, mas não o e-mail e o telefone "
    "das farmácias, e cada analista regional só pode ver os clientes do seu estado. Você vai montar o controle de "
    "acesso por **papéis** (RBAC), criar uma **política de máscara** para os dados pessoais, uma **política de acesso "
    "por linha** por estado e **tags** que classificam as colunas sensíveis. Depois vai testar trocando de papel."
)
ENTREGA = "os papéis `ANALISTA` e `ANALISTA_SUL`, a máscara `MP_CONTATO`, a política de linha `RAP_UF`, a tag `DADO_PESSOAL` e um teste com cada papel."
LEITURA = [("Definitive Guide, cap. 5 · Leveraging Snowflake Access Controls", "PDF p. 172"),
           ("Definitive Guide, cap. 7 · Democratizing Data with Data Governance Controls", "PDF p. 269"),
           ("Snowflake Data Engineering, cap. 10 · Data governance and access control", "PDF p. 215")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- **RBAC**: privilégios são dados a **papéis**, e papéis são dados a usuários (ou a outros papéis, formando uma "
     "hierarquia). Ninguém recebe privilégio direto.\n"
     "- Papéis de sistema: `ACCOUNTADMIN` (tudo; use pouco), `SECURITYADMIN` (usuários e grants), `SYSADMIN` (objetos), "
     "`USERADMIN`, `PUBLIC`. Boa prática: papéis personalizados pendurados em `SYSADMIN`.\n"
     "- **Masking policy**: uma função ligada à coluna que decide, na hora da consulta, o que cada papel vê.\n"
     "- **Row access policy**: uma função que decide quais linhas cada papel vê.\n"
     "- **Tags**: rótulos em objetos e colunas (ex.: dado pessoal), consultáveis e usáveis por políticas.\n"
     "Máscara e row access exigem a edição Enterprise."),

    ("tarefa",
     "**Papéis e hierarquia.** Crie os papéis `ANALISTA` e `ANALISTA_SUL`, faça `ANALISTA_SUL` herdar de `ANALISTA` "
     "e pendure `ANALISTA` em `SYSADMIN`. Dê ao seu usuário os dois papéis (`grant role ... to user "
     "identifier(current_user())` não funciona; use o nome: pegue com `current_user()` antes).",
     '''usuario = sf("select current_user() as u").U[0]
sf_script(f"""
use role SECURITYADMIN;
create role if not exists ANALISTA comment = 'Analistas comerciais: leitura da camada de entrega';
create role if not exists ANALISTA_SUL comment = 'Analista regional: só PR e RS';
grant role ANALISTA to role ANALISTA_SUL;
grant role ANALISTA to role SYSADMIN;
grant role ANALISTA to user "{usuario}";
grant role ANALISTA_SUL to user "{usuario}";
use role ACCOUNTADMIN;
""")
sf("show grants to role ANALISTA_SUL")[["privilege", "granted_on", "name"]]'''),

    ("tarefa",
     "**Privilégios mínimos.** Para `ANALISTA`: `usage` no warehouse `WH_BI`, no banco e nos schemas `BRUTO` e "
     "`ENTREGA`, e `select` em `BRUTO.CLIENTES`, em todas as tabelas de `ENTREGA` e nas **futuras** tabelas de "
     "`ENTREGA` (`future grants`). Mostre os grants do papel.",
     '''sf_script("""
grant usage on warehouse WH_BI to role ANALISTA;
grant usage on database ESTUDOS_SF to role ANALISTA;
grant usage on schema ESTUDOS_SF.ENTREGA to role ANALISTA;
grant usage on schema ESTUDOS_SF.BRUTO to role ANALISTA;
grant select on table ESTUDOS_SF.BRUTO.CLIENTES to role ANALISTA;
grant select on all tables in schema ESTUDOS_SF.ENTREGA to role ANALISTA;
grant select on future tables in schema ESTUDOS_SF.ENTREGA to role ANALISTA;
""")
sf("show grants to role ANALISTA")[["privilege", "granted_on", "name"]]'''),

    ("tarefa",
     "**Testar o acesso.** Usuários novos têm os papéis secundários ligados (`default_secondary_roles = ALL`), o que "
     "somaria os privilégios do `ACCOUNTADMIN` ao teste. Desligue com `use secondary roles none`. Troque para o papel "
     "`ANALISTA` (e o warehouse `WH_BI`), consulte 3 clientes e tente ler `BRUTO.PEDIDOS` (deve dar erro: não houve "
     "grant). Volte para `ACCOUNTADMIN` e `WH_ESTUDOS`.",
     '''sf("use secondary roles none")
sf("use role ANALISTA")
sf("use warehouse WH_BI")
display(sf("select cliente_id, farmacia, uf, email from ESTUDOS_SF.BRUTO.CLIENTES limit 3"))
try:
    sf("select count(*) from ESTUDOS_SF.BRUTO.PEDIDOS")
except Exception as e:
    print("erro esperado:", str(e).splitlines()[0][:100])
sf("use role ACCOUNTADMIN")
sf("use warehouse WH_ESTUDOS")'''),

    ("tarefa",
     "**Máscara.** Num schema `GOVERNANCA` (crie), crie a masking policy `MP_CONTATO (val string) returns string`: "
     "`ACCOUNTADMIN` vê tudo; os outros veem só o domínio do e-mail (`regexp_replace(val, '^[^@]+', '*****')`) ou, "
     "se não for e-mail, `'*** oculto ***'`. Aplique nas colunas `email` e `telefone` de `BRUTO.CLIENTES`.",
     '''sf_script("""
create schema if not exists ESTUDOS_SF.GOVERNANCA;
create or replace masking policy ESTUDOS_SF.GOVERNANCA.MP_CONTATO as (val string) returns string ->
    case when current_role() = 'ACCOUNTADMIN' then val
         when contains(val, '@') then regexp_replace(val, '^[^@]+', '*****')
         else '*** oculto ***' end;
alter table ESTUDOS_SF.BRUTO.CLIENTES modify column email set masking policy ESTUDOS_SF.GOVERNANCA.MP_CONTATO;
alter table ESTUDOS_SF.BRUTO.CLIENTES modify column telefone set masking policy ESTUDOS_SF.GOVERNANCA.MP_CONTATO;
""")
for papel, wh in [("ACCOUNTADMIN", "WH_ESTUDOS"), ("ANALISTA", "WH_BI")]:
    sf(f"use role {papel}"); sf(f"use warehouse {wh}")
    print(papel); display(sf("select cliente_id, email, telefone from ESTUDOS_SF.BRUTO.CLIENTES order by 1 limit 2"))
sf("use role ACCOUNTADMIN"); sf("use warehouse WH_ESTUDOS")'''),

    ("tarefa",
     "**Acesso por linha.** Crie a tabela de mapeamento `GOVERNANCA.ACESSO_UF (papel, uf)` com `ANALISTA_SUL` → PR e "
     "RS, e a row access policy `RAP_UF (uf_linha string) returns boolean` (com outro nome de parâmetro: `uf` dentro do `exists` seria confundido com a coluna da tabela de mapeamento): `ACCOUNTADMIN` e `ANALISTA` veem tudo; os "
     "outros só as UFs do mapeamento (`exists` na tabela, com `current_role()`). Aplique em `BRUTO.CLIENTES(uf)` e "
     "conte os clientes por UF com cada papel.",
     '''sf_script("""
create or replace table ESTUDOS_SF.GOVERNANCA.ACESSO_UF (papel string, uf string);
insert into ESTUDOS_SF.GOVERNANCA.ACESSO_UF values ('ANALISTA_SUL', 'PR'), ('ANALISTA_SUL', 'RS');
create or replace row access policy ESTUDOS_SF.GOVERNANCA.RAP_UF as (uf_linha string) returns boolean ->
    current_role() in ('ACCOUNTADMIN', 'ANALISTA')
    or exists (select 1 from ESTUDOS_SF.GOVERNANCA.ACESSO_UF a where a.papel = current_role() and a.uf = uf_linha);
alter table ESTUDOS_SF.BRUTO.CLIENTES add row access policy ESTUDOS_SF.GOVERNANCA.RAP_UF on (uf);
""")
for papel, wh in [("ACCOUNTADMIN", "WH_ESTUDOS"), ("ANALISTA_SUL", "WH_BI")]:
    sf(f"use role {papel}"); sf(f"use warehouse {wh}")
    print(papel, sf("select uf, count(*) as n from ESTUDOS_SF.BRUTO.CLIENTES group by 1 order by 1").to_dict("records"))
sf("use role ACCOUNTADMIN"); sf("use warehouse WH_ESTUDOS")'''),

    ("tarefa",
     "**Tags.** Crie a tag `GOVERNANCA.DADO_PESSOAL` com valores permitidos `'contato'` e `'identificacao'`, marque "
     "`email` e `telefone` com `'contato'` e liste onde a tag está com `information_schema.tag_references_all_columns`.",
     '''sf_script("""
create or replace tag ESTUDOS_SF.GOVERNANCA.DADO_PESSOAL allowed_values 'contato', 'identificacao';
alter table ESTUDOS_SF.BRUTO.CLIENTES modify column email set tag ESTUDOS_SF.GOVERNANCA.DADO_PESSOAL = 'contato';
alter table ESTUDOS_SF.BRUTO.CLIENTES modify column telefone set tag ESTUDOS_SF.GOVERNANCA.DADO_PESSOAL = 'contato';
""")
sf("""select column_name, tag_name, tag_value
      from table(ESTUDOS_SF.information_schema.tag_references_all_columns('ESTUDOS_SF.BRUTO.CLIENTES', 'table'))""")'''),

    ("tarefa",
     "**Onde estão as políticas.** Liste as políticas aplicadas em `BRUTO.CLIENTES` com "
     "`information_schema.policy_references(ref_entity_name => 'ESTUDOS_SF.BRUTO.CLIENTES', ref_entity_domain => "
     "'table')`. É o que uma auditoria pede primeiro.",
     '''sf("""select policy_name, policy_kind, ref_column_name, policy_status
      from table(ESTUDOS_SF.information_schema.policy_references(
           ref_entity_name => 'ESTUDOS_SF.BRUTO.CLIENTES', ref_entity_domain => 'table'))""")'''),
]
