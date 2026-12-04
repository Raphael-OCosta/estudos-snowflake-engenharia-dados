TITULO = "Snowpark Python: DataFrames, UDFs e procedures"
MISSAO = (
    "A equipe de dados da Vitta prefere Python a SQL para regras mais complexas, como a pontuação de risco de cada "
    "farmácia. Com o **Snowpark**, o código Python é escrito no seu computador, mas roda **dentro** do Snowflake: o "
    "DataFrame vira SQL, a função vira uma UDF e a rotina vira uma stored procedure, sem baixar os dados. Você vai "
    "escrever as três coisas e a regra de risco num módulo do seu pacote."
)
ENTREGA = "o módulo `PKG/risco.py`, a UDF `REFINADO.FAIXA_RISCO`, a procedure `REFINADO.ATUALIZAR_RISCO` e a tabela `ENTREGA.RISCO_FARMACIAS` gravada pelo Snowpark."
LEITURA = [("Snowflake Data Engineering, cap. 6 · Executing code natively with Snowpark", "PDF p. 128"),
           ("Definitive Guide, cap. 3 · Extending SQL with Stored Procedures and UDFs", "PDF p. 107")]

PASSOS = [
    ("texto",
     "## Ideia em 30 segundos\n"
     "- `Session` é a conexão do Snowpark. `session.table(\"X\")` devolve um **DataFrame preguiçoso**: `filter`, "
     "`group_by`, `join` só montam o SQL; nada roda até `collect()`, `show()`, `to_pandas()` ou `save_as_table()`.\n"
     "- **UDF**: uma função Python que o Snowflake chama linha a linha dentro do SQL. **Vetorizada** (`pandas_udf`) "
     "recebe lotes como Series do pandas e é bem mais rápida.\n"
     "- **Stored procedure**: um programa Python que roda no Snowflake com uma sessão própria, para orquestrar "
     "várias etapas.\n"
     "- Os pacotes vêm do canal Anaconda da Snowflake (`packages=[...]`): não precisa instalar nada no servidor."),

    ("tarefa",
     "**Sessão e DataFrame preguiçoso.** Abra `sessao = snowpark()`, pegue `REFINADO.PEDIDOS` e monte a receita por "
     "cliente (`group_by` + `sum` + `count`). Antes de rodar, mostre o SQL gerado com `df.queries`; depois mostre os 5 "
     "maiores com `sort(...).limit(5).to_pandas()`.",
     '''from snowflake.snowpark import functions as F
sessao = snowpark()
pedidos = sessao.table("ESTUDOS_SF.REFINADO.PEDIDOS")
por_cliente = (pedidos.group_by("CLIENTE_ID")
               .agg(F.sum("RECEITA").alias("RECEITA"), F.count("PEDIDO_ID").alias("PEDIDOS")))
print(por_cliente.queries["queries"][-1][:300])
por_cliente.sort(F.col("RECEITA").desc()).limit(5).to_pandas()'''),

    ("arquivo",
     "**A regra de negócio num módulo.** Escreva `faixa_risco(atrasos, reclamacoes, receita)` em `PKG/risco.py`: "
     "pontos = 2 por atraso + 3 por reclamação, menos 1 a cada 5 mil de receita (mínimo 0). Até 3 pontos é "
     "\"baixo\", até 7 \"médio\", acima \"alto\". Uma regra em Python puro pode ser testada no seu computador antes de "
     "subir.",
     "risco.py",
     '''def pontos_risco(atrasos: int, reclamacoes: int, receita: float) -> int:
    pontos = 2 * (atrasos or 0) + 3 * (reclamacoes or 0) - int((receita or 0) // 5000)
    return max(pontos, 0)


def faixa_risco(atrasos: int, reclamacoes: int, receita: float) -> str:
    p = pontos_risco(atrasos, reclamacoes, receita)
    if p <= 3:
        return "baixo"
    if p <= 7:
        return "médio"
    return "alto"
'''),

    ("tarefa",
     "**Testar local primeiro.** Importe `faixa_risco` do seu pacote e confira 4 casos com `assert`: (0, 0, 0) → "
     "baixo; (2, 0, 0) → médio; (1, 2, 0) → alto; (1, 2, 40000) → baixo.",
     '''from PKG.risco import faixa_risco
assert faixa_risco(0, 0, 0) == "baixo"
assert faixa_risco(2, 0, 0) == "médio"
assert faixa_risco(1, 2, 0) == "alto"
assert faixa_risco(1, 2, 40000) == "baixo"
print("regra ok no computador")'''),

    ("tarefa",
     "**UDF permanente.** Registre a regra como a UDF `ESTUDOS_SF.REFINADO.FAIXA_RISCO` com "
     "`sessao.udf.register(...)`: tipos de entrada `IntegerType(), IntegerType(), FloatType()`, saída `StringType()`, "
     "`is_permanent=True`, `stage_location='@ESTUDOS_SF.BRUTO.STG_VITTA/udfs'` e `replace=True`. O detalhe: o servidor "
     "precisa do arquivo do módulo. Importe-o como módulo de topo (`import risco`, com `../PKG` no `sys.path`) e "
     "passe `imports=[(\"../PKG/risco.py\", \"risco\")]`. Depois chame a UDF em SQL puro com `sf(...)`.",
     '''import sys
sys.path.insert(0, "../PKG")
import risco
from snowflake.snowpark.types import IntegerType, FloatType, StringType
sessao.udf.register(risco.faixa_risco, name="ESTUDOS_SF.REFINADO.FAIXA_RISCO",
                    input_types=[IntegerType(), IntegerType(), FloatType()], return_type=StringType(),
                    imports=[("../PKG/risco.py", "risco")],
                    is_permanent=True, stage_location="@ESTUDOS_SF.BRUTO.STG_VITTA/udfs", replace=True)
sf("select ESTUDOS_SF.REFINADO.FAIXA_RISCO(1, 2, 0) as faixa1, ESTUDOS_SF.REFINADO.FAIXA_RISCO(0, 0, 0) as faixa2")'''),

    ("tarefa",
     "**Juntar as fontes no Snowpark.** Monte `base` por cliente: receita (de `REFINADO.PEDIDOS`), atrasos (eventos "
     "com status `atrasado` em `ENTREGA.DT_ENTREGAS`, ligando pedido a cliente) e reclamações (por enquanto 0). "
     "Aplique a UDF com `F.call_udf` e grave em `ENTREGA.RISCO_FARMACIAS` com `save_as_table(mode=\"overwrite\")`. "
     "Mostre a contagem por faixa.",
     '''entregas = sessao.table("ESTUDOS_SF.ENTREGA.DT_ENTREGAS").filter(F.col("STATUS") == "atrasado")
atrasos = (entregas.join(pedidos.select("PEDIDO_ID", "CLIENTE_ID"), "PEDIDO_ID")
           .group_by("CLIENTE_ID").agg(F.count("*").alias("ATRASOS")))
base = (por_cliente.join(atrasos, "CLIENTE_ID", how="left")
        .with_column("ATRASOS", F.coalesce(F.col("ATRASOS"), F.lit(0)))
        .with_column("RECLAMACOES", F.lit(0)))
risco = base.with_column("FAIXA", F.call_udf("ESTUDOS_SF.REFINADO.FAIXA_RISCO",
                                             F.col("ATRASOS"), F.col("RECLAMACOES"), F.col("RECEITA").cast("float")))
risco.write.save_as_table("ESTUDOS_SF.ENTREGA.RISCO_FARMACIAS", mode="overwrite")
sessao.table("ESTUDOS_SF.ENTREGA.RISCO_FARMACIAS").group_by("FAIXA").count().to_pandas()'''),

    ("tarefa",
     "**UDF vetorizada.** Escreva com `@F.pandas_udf` uma função `margem_estimada(preco: Series) -> Series` que "
     "devolve 35% do preço para itens até 50 e 22% acima disso, registre-a como temporária e aplique em "
     "`BRUTO.PRODUTOS`. O Snowflake manda lotes de linhas de uma vez, não uma por uma.",
     '''import pandas as pd
from snowflake.snowpark.types import PandasSeriesType, PandasSeries

@F.pandas_udf(name="margem_estimada", input_types=[PandasSeriesType(FloatType())],
              return_type=PandasSeriesType(FloatType()), replace=True, session=sessao)
def margem_estimada(preco: PandasSeries[float]) -> PandasSeries[float]:
    return (preco * preco.le(50).map({True: 0.35, False: 0.22})).round(2)

(sessao.table("ESTUDOS_SF.BRUTO.PRODUTOS")
 .select("SKU", "PRECO", margem_estimada(F.col("PRECO").cast("float")).alias("MARGEM"))
 .limit(5).to_pandas())'''),

    ("tarefa",
     "**Stored procedure.** Escreva `atualizar_risco(session, minimo_pedidos: int) -> str` que refaz a tabela de "
     "risco só com clientes com pelo menos `minimo_pedidos` e devolve uma frase com a quantidade gravada. Registre "
     "como `ESTUDOS_SF.REFINADO.ATUALIZAR_RISCO` (permanente, `packages=[\"snowflake-snowpark-python\"]`) e chame "
     "em SQL com `call`.",
     '''from snowflake.snowpark import Session

def atualizar_risco(session: Session, minimo_pedidos: int) -> str:
    from snowflake.snowpark import functions as F
    t = session.table("ESTUDOS_SF.ENTREGA.RISCO_FARMACIAS").filter(F.col("PEDIDOS") >= minimo_pedidos)
    t.write.save_as_table("ESTUDOS_SF.ENTREGA.RISCO_FARMACIAS_ATIVAS", mode="overwrite")
    return f"{t.count()} farmácias com pelo menos {minimo_pedidos} pedidos"

sessao.sproc.register(atualizar_risco, name="ESTUDOS_SF.REFINADO.ATUALIZAR_RISCO", is_permanent=True,
                      stage_location="@ESTUDOS_SF.BRUTO.STG_VITTA/sprocs", packages=["snowflake-snowpark-python"],
                      replace=True)
sf("call ESTUDOS_SF.REFINADO.ATUALIZAR_RISCO(30)")'''),

    ("pronto", "**Fechar a sessão Snowpark.**",
     '''sessao.close()'''),
]
