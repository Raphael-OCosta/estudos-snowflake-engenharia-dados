r"""Configura a conexão [estudos] com a sua conta trial do Snowflake usando par de chaves (sem senha no código).

Uso (na raiz, no terminal do VS Code):
    .venv\Scripts\python.exe ferramentas\configurar_conexao.py

O que ele faz:
  1. pergunta o identificador da conta (ex.: ABCDEFG-XY12345) e o seu usuário do Snowflake;
  2. cria uma chave privada em %USERPROFILE%\.snowflake\keys\estudos_rsa.p8 (fica só no seu computador);
  3. grava a entrada [estudos] em %USERPROFILE%\.snowflake\connections.toml;
  4. mostra um comando ALTER USER que VOCÊ cola numa worksheet do Snowsight para registrar a chave pública.
"""
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

pasta = Path.home() / ".snowflake"
chaves = pasta / "keys"
chaves.mkdir(parents=True, exist_ok=True)
privada = chaves / "estudos_rsa.p8"

conta = input("Identificador da conta (Snowsight > menu do usuário > Connect a tool > Account identifier): ").strip()
usuario = input("Seu usuário do Snowflake: ").strip()

if privada.exists():
    chave = serialization.load_pem_private_key(privada.read_bytes(), password=None)
    print("Chave já existia, reaproveitada:", privada)
else:
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    privada.write_bytes(chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                            serialization.NoEncryption()))
    print("Chave privada criada:", privada)

publica = chave.public_key().public_bytes(serialization.Encoding.PEM,
                                          serialization.PublicFormat.SubjectPublicKeyInfo).decode()
publica = "".join(l for l in publica.splitlines() if "-----" not in l)

toml = pasta / "connections.toml"
texto = toml.read_text(encoding="utf-8") if toml.exists() else ""
if "[estudos]" in texto:
    print("A entrada [estudos] já existe em", toml, "- não mexi nela.")
else:
    texto += f"""
[estudos]
account = "{conta}"
user = "{usuario}"
authenticator = "SNOWFLAKE_JWT"
private_key_file = "{privada.as_posix()}"
role = "ACCOUNTADMIN"
warehouse = "WH_ESTUDOS"
database = "ESTUDOS_SF"
schema = "PUBLIC"
"""
    toml.write_text(texto, encoding="utf-8")
    print("Entrada [estudos] gravada em", toml)

print("\nAgora, no Snowsight (Projects > Worksheets > + SQL Worksheet), cole e rode:\n")
print(f"ALTER USER {usuario} SET RSA_PUBLIC_KEY='{publica}';")
print("\nDepois abra praticar/cap01 e rode a Preparação.")
