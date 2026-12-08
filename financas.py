"""Valores monetários, lançamentos e resumo financeiro."""
import csv
import re
import sqlite3
from pathlib import Path
from datetime import datetime
from decimal import Decimal

from algoritmos import caminho, normalizar, palavras, treinar
from roteador import CATEGORIAS, DATA, data_da_frase, ler_data


ARQUIVO = Path(__file__).with_name("financas.db")


def abrir(caminho=ARQUIVO):
    db = sqlite3.connect(caminho)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS exemplos (
            chave TEXT PRIMARY KEY, frase TEXT NOT NULL, categoria TEXT NOT NULL,
            grupo TEXT NOT NULL CHECK (grupo IN ('treino','teste')), autor TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS movimentos (
            id INTEGER PRIMARY KEY, data TEXT NOT NULL, tipo TEXT NOT NULL,
            descricao TEXT NOT NULL, centavos INTEGER NOT NULL, categoria TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS limites (mes TEXT PRIMARY KEY, centavos INTEGER NOT NULL);
    """)
    return db


def exemplos(db, grupo):
    return db.execute("SELECT frase,categoria FROM exemplos WHERE grupo=? ORDER BY chave", (grupo,)).fetchall()


def salvar_exemplo(db, chave, frase, categoria, grupo, autor):
    try:
        with db:
            db.execute("INSERT INTO exemplos VALUES (?,?,?,?,?)", (chave, frase, categoria, grupo, autor))
        return True
    except sqlite3.IntegrityError:
        return False


def cadastrar(db, grupo):
    autor = input("Autor ou apelido da equipe> ").strip()
    if not autor:
        print("Informe o autor para registrar a origem.")
        return
    print("Digite uma frase própria por vez. Enter em branco encerra o cadastro.")
    while frase := input("Frase> ").strip():
        chave = " ".join(sorted(palavras(frase)))
        if not chave:
            print("Inclua pelo menos uma palavra que descreva a despesa.")
            continue
        categoria = escolher()
        if not categoria:
            continue
        if salvar_exemplo(db, chave, frase, categoria, grupo, autor):
            print(f"Exemplo salvo em {grupo}.")
        else:
            print("Já existe exemplo com os mesmos atributos no treino ou no teste.")


def modelo_atual(db):
    dados = exemplos(db, "treino")
    if len({c for _, c in dados}) < 2:
        print("Cadastre frases de treino de pelo menos duas categorias para gerar sugestões.")
        return None
    return treinar(dados)


def importar(db, arquivo, grupo):
    """Lê um CSV (frase;categoria;autor) em UTF-8 e cadastra no grupo indicado."""
    ok = rejeitadas = 0
    with open(arquivo, encoding="utf-8-sig", newline="") as arq:
        for n, linha in enumerate(csv.reader(arq, delimiter=";"), 1):
            if not linha or linha[0].strip().casefold() == "frase":
                continue
            if len(linha) < 3 or not all(x.strip() for x in linha[:3]):
                print(f"Linha {n}: use frase;categoria;autor.")
                rejeitadas += 1
                continue
            frase, cat, autor = (x.strip() for x in linha[:3])
            cat = next((c for c in CATEGORIAS if normalizar(c) == normalizar(cat)), None)
            chave = " ".join(sorted(palavras(frase)))
            if not cat or not chave:
                print(f"Linha {n}: categoria inválida ou frase sem palavra informativa.")
                rejeitadas += 1
                continue
            if salvar_exemplo(db, chave, frase, cat, grupo, autor):
                ok += 1
            else:
                print(f"Linha {n}: já existe exemplo com os mesmos atributos.")
                rejeitadas += 1
    print(f"{ok} exemplos importados em {grupo}; {rejeitadas} rejeitados.")


def contagens(db):
    for grupo in ("treino", "teste"):
        por = dict(db.execute("SELECT categoria,COUNT(*) FROM exemplos WHERE grupo=? GROUP BY categoria", (grupo,)))
        print(f"{grupo}: {sum(por.values())} exemplos | " + ", ".join(f"{c} {por.get(c, 0)}" for c in CATEGORIAS))


DINHEIRO = re.compile(r"(?<![\w.,+-])(?:r\$\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:[.,]\d{1,2})?)(?![\w.,]\d|\w)", re.I)
ESCALAS = {"mil": 1000, "milhao": 10**6, "milhoes": 10**6, "bilhao": 10**9, "bilhoes": 10**9,
           "centavo": Decimal("0.01"), "centavos": Decimal("0.01")}


def valor(texto):
    mensagem = "Informe um único valor em algarismos, por exemplo 2.000,50."
    texto = normalizar(texto)
    itens = list(DINHEIRO.finditer(texto))
    if len(itens) != 1:
        raise ValueError(mensagem)
    item = itens[0]
    numero = item.group(1)
    if "," in numero or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", numero):
        numero = numero.replace(".", "").replace(",", ".")
    quantia = Decimal(numero)
    sufixo = texto[item.end():]
    unidade = re.match(r"\s+(mil|milhao|milhoes|bilhao|bilhoes|centavos?)\b", sufixo)
    if unidade:
        quantia *= ESCALAS[unidade[1]]
        sufixo = sufixo[unidade.end():]
    # Em “2 mil e quinhentos”, aceitar apenas a primeira parcela registraria o valor errado.
    prefixo = texto[:item.start()]
    if re.search(r"\b(mil|milhao|milhoes|bilhao|bilhoes|centavos?)\b|\breais? e\s*$", prefixo):
        raise ValueError(mensagem)
    if unidade and re.match(r"\s+(?:reais?\s+)?(?:e|mil|milhoes|bilhoes)\b", sufixo):
        raise ValueError(mensagem)
    if re.match(r"\s+(?:real|reais) e\b", sufixo):
        raise ValueError(mensagem)
    centavos = quantia * 100
    if centavos != centavos.to_integral_value() or not 0 < centavos <= 10**12:
        raise ValueError("Informe um valor positivo de até 10 bilhões de reais, com precisão de centavos.")
    return int(centavos)


def reais(cents):
    sinal = "-" if cents < 0 else ""
    inteiro, fracao = divmod(abs(cents), 100)
    milhares = f"{inteiro:,}".replace(",", ".")
    return f"{sinal}R$ {milhares},{fracao:02d}"


def escolher():
    print(" | ".join(f"{i}. {c}" for i, c in enumerate(CATEGORIAS, 1)))
    while True:
        resp = normalizar(input("Categoria (número, nome ou cancelar)> ").strip())
        if resp == "cancelar":
            return None
        for i, cat in enumerate(CATEGORIAS, 1):
            if resp in (str(i), normalizar(cat)):
                return cat
        print("Escolha uma categoria da lista.")


def totais(db, mes):
    linhas = db.execute("SELECT tipo,SUM(centavos) FROM movimentos WHERE data LIKE ? GROUP BY tipo", (mes+"%",))
    return dict(linhas)


def alerta(db, mes, despesas):
    linha = db.execute("SELECT centavos FROM limites WHERE mes=?", (mes,)).fetchone()
    if linha:
        limite = linha[0]
        print(f"Limite mensal: {reais(limite)} | usado: {despesas/limite:.0%}")
        if despesas >= limite:
            print("Limite atingido ou ultrapassado.")
        elif despesas * 5 >= limite * 4:
            print("Você já usou pelo menos 80% do limite.")


def resumo(db, mes):
    t = totais(db, mes)
    entrada, saida = t.get("Receita", 0), t.get("Despesa", 0)
    print(f"{mes} | Receitas {reais(entrada)} | Despesas {reais(saida)} | Saldo do mês {reais(entrada-saida)}")
    for c, n in db.execute("SELECT categoria,SUM(centavos) FROM movimentos WHERE tipo='Despesa' AND data LIKE ? GROUP BY categoria ORDER BY SUM(centavos) DESC", (mes+"%",)):
        print(f"  {c}: {reais(n)} ({n/saida:.1%})")
    alerta(db, mes, saida)


def categoria_da_despesa(modelo, descricao):
    sugestao, motivo, _ = caminho(modelo, descricao) if modelo else (None, "treino insuficiente", [])
    if sugestao:
        print(f"Sugestão do ID3: {sugestao}")
        if normalizar(input("Aceitar categoria? [s/n]> ").strip()) in {"s", "sim"}:
            return sugestao
    else:
        print(f"ID3 sem sugestão: {motivo}. Escolha a categoria da despesa.")
    return escolher()


def registrar(db, frase, tipo, modelo):
    dia = data_da_frase(frase)
    descricao = DATA.sub(" ", frase)
    cents = valor(descricao)
    categoria = categoria_da_despesa(modelo, descricao) if tipo == "Despesa" else "Renda"
    if not categoria:
        return
    while True:
        print(f"{tipo} | {reais(cents)} | {categoria} | {dia:%d/%m/%Y}")
        decisao = input("Salvar? [s/n] ou digite a data correta (DD/MM/AAAA)> ").strip()
        if normalizar(decisao) in {"s", "sim"}:
            break
        if DATA.fullmatch(decisao):
            dia = ler_data(decisao)
        else:
            print("Lançamento cancelado.")
            return
    agora = datetime.combine(dia, datetime.now().time()).isoformat(timespec="seconds")
    with db:
        db.execute("INSERT INTO movimentos(data,tipo,descricao,centavos,categoria) VALUES (?,?,?,?,?)", (agora, tipo, frase, cents, categoria))
    print(f"{tipo} registrada: {reais(cents)} em {categoria}.")
    if tipo == "Despesa":
        mes = agora[:7]
        alerta(db, mes, totais(db, mes)["Despesa"])


def definir_limite(db, mes, frase):
    cents = valor(frase)
    with db:
        db.execute("INSERT OR REPLACE INTO limites VALUES (?,?)", (mes, cents))
    alerta(db, mes, totais(db, mes).get("Despesa", 0))


def desfazer(db):
    ultimo = db.execute("SELECT id,descricao FROM movimentos ORDER BY id DESC LIMIT 1").fetchone()
    if not ultimo:
        print("Nenhum lançamento para desfazer.")
    elif normalizar(input(f"Remover '{ultimo[1]}'? [s/n]> ").strip()) in {"s", "sim"}:
        with db:
            db.execute("DELETE FROM movimentos WHERE id=?", (ultimo[0],))
        print("Lançamento removido.")


def somar_despesas(db, periodo, filtro):
    sql = "SELECT COALESCE(SUM(centavos), 0) FROM movimentos WHERE tipo='Despesa' AND data LIKE ?"
    parametros = [periodo + "%"]
    if filtro in CATEGORIAS:
        sql += " AND categoria = ?"
        parametros.append(filtro)
    elif filtro:
        # Compara palavras inteiras, inclusive em registros antigos com acentos.
        padrao = re.compile(r"(?<!\w)" + re.escape(normalizar(filtro)) + r"(?!\w)")
        db.create_function("contem_descricao", 1, lambda frase: bool(padrao.search(normalizar(frase))))
        sql += " AND contem_descricao(descricao)"
    return db.execute(sql, parametros).fetchone()[0]
