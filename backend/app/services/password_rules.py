"""Recusa as senhas que um ataque tenta primeiro. Vale ao criar a conta e ao trocar a senha."""

import re

# Palavras que, sozinhas ou com números e símbolos em volta, aparecem no começo de qualquer lista de tentativas.
COMMON_WORDS = frozenset("""
password passw passwd pass senha senhas minhasenha mudar mudarsenha trocar trocarsenha acesso entrar login admin administrador
administrator root user usuario guest teste testes test testing welcome bemvindo letmein changeme master secret segredo default
qwerty qwertyuiop qwertyui qwertz azerty asdfgh asdfghjkl asdfasdf zxcvbn zxcvbnm qazwsx qazwsxedc abc abcd abcde abcdef abcdefg
abcdefgh abcdefghi iloveyou teamo euteamo amor amorzinho princesa princess sunshine dragon monkey shadow superman batman pokemon
naruto starwars football futebol baseball basketball brasil flamengo corinthians palmeiras saopaulo santos vasco gremio cruzeiro
internacional botafogo fluminense atletico jesus jesuscristo deus deusefiel familia felicidade saudade estrela computer computador
internet google facebook instagram samsung steam valve minecraft fortnite roblox counterstrike leagueoflegends freefire
gamer gamecompass
""".split())
LOOKALIKES = str.maketrans("@4301!5$7", "aaeoiisst")
MESSAGE = "Essa senha é fácil de adivinhar. Evite palavras comuns, só números, repetições e o seu e-mail."


def letters(text: str) -> str:
    return "".join(char for char in text if char.isalpha())


def is_obvious(password: str, email: str) -> bool:
    text = password.casefold()
    if text.isdigit() or len(set(text)) < 4:
        return True
    edges = re.sub(r"^[\W\d_]+|[\W\d_]+$", "", text)  # "flamengo10" e "123senha!" viram a palavra
    local = email.casefold().split("@")[0]
    own = {local, letters(local)} - {""}
    candidates = {text, edges, letters(text), letters(edges.translate(LOOKALIKES)), letters(text.translate(LOOKALIKES))}
    return text == email.casefold() or bool(candidates & (COMMON_WORDS | own))
