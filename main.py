"""Chatbot financeiro local. Execute com python main.py."""
import csv
import os
import re
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from database import abrir, exemplos
from id3 import mostrar, normalizar, palavras, prever, treinar

from kmeans import comparar
from roteador import CATEGORIAS, DATA, data_da_frase, interpretar_api, ler_data, local
DINHEIRO = re.compile(r"(?<![\w.,+-])(?:r\$\s*)?(\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:[.,]\d{1,2})?)(?![\w.,]\d|\w)", re.I)


def valor(texto):
    itens = list(DINHEIRO.finditer(texto))
    if len(itens) != 1:
        raise ValueError("Informe um único valor, por exemplo 32,50.")
    numero = itens[0].group(1)
    if "," in numero or re.fullmatch(r"\d{1,3}(?:\.\d{3})+", numero):
        numero = numero.replace(".", "").replace(",", ".")
    cents = int(Decimal(numero) * 100)
    if not 0 < cents <= 10**12:
        raise ValueError("Informe um valor positivo de até 10 bilhões de reais.")
    return cents


def reais(cents):
    sinal = "-" if cents < 0 else ""
    inteiro, fracao = divmod(abs(cents), 100)
    return f"{sinal}R$ {inteiro:,},{fracao:02d}".replace(",", ".", f"{inteiro:,}".count(","))


def escolher():
    print(" | ".join(f"{i}. {c}" for i, c in enumerate(CATEGORIAS, 1)))
    while True:
        resp = input("Categoria (número, nome ou cancelar)> ").strip()
        if normalizar(resp) == "cancelar":
            return None
        for i, cat in enumerate(CATEGORIAS, 1):
            if resp == str(i) or normalizar(resp) == normalizar(cat):
                return cat
        print("Escolha uma categoria da lista.")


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
        try:
            with db:
                db.execute("INSERT INTO exemplos VALUES (?,?,?,?,?)", (chave, frase, categoria, grupo, autor))
            print(f"Exemplo salvo em {grupo}.")
        except sqlite3.IntegrityError:
            print("Já existe exemplo com os mesmos atributos no treino ou no teste.")


def modelo_atual(db):
    dados = exemplos(db, "treino")
    if len({c for _, c in dados}) < 2:
        print("Cadastre frases de treino de pelo menos duas categorias para gerar sugestões.")
        return None
    return treinar(dados)


def avaliar(db, modelo):
    casos = exemplos(db, "teste")
    if not casos:
        print("Cadastre exemplos com o comando teste.")
        return
    acertos = 0
    for frase, esperado in casos:
        previsto = prever(modelo, frase)
        acertos += previsto == esperado
        print(f"{frase} | esperado: {esperado} | previsto: {previsto or 'sem sugestão'}")
    print(f"Acurácia: {acertos}/{len(casos)} ({acertos/len(casos):.1%}).")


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


def exportar(db):
    arquivo = Path(__file__).with_name(datetime.now().strftime("historico_%Y%m%d_%H%M%S_%f.csv"))
    with arquivo.open("x", encoding="utf-8-sig", newline="") as saida:
        escritor = csv.writer(saida, delimiter=";")
        escritor.writerow(["Data", "Tipo", "Descrição", "Valor em reais", "Categoria"])
        for data, tipo, descricao, cents, categoria in db.execute("SELECT data,tipo,descricao,centavos,categoria FROM movimentos ORDER BY id"):
            escritor.writerow([data, tipo, descricao, f"{cents//100},{cents%100:02d}", categoria])
    print(f"Histórico salvo em {arquivo}")


def registrar(db, frase, tipo, modelo):
    dia = data_da_frase(frase)
    descricao = DATA.sub(" ", frase)
    cents = valor(descricao)
    categoria = "Renda"
    if tipo == "Despesa":
        sugestao = prever(modelo, descricao) if modelo else None
        categoria = None
        if sugestao:
            print(f"Sugestão do ID3: {sugestao}")
            if normalizar(input("Aceitar categoria? [s/n]> ").strip()) in {"s", "sim"}:
                categoria = sugestao
        if not categoria:
            categoria = escolher()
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


AJUDA = """Base da equipe: treino | teste | treinar | árvore | avaliar
Finanças: gastei 32,50 no almoço | recebi 500 de bolsa | resumo
Histórico: gastei 35 no almoço em 12/11/2026 | semanas 12/11/2026
Consulta: total transporte 2026-11
Outros comandos: limite 800 | exportar | desfazer | sair"""


def iniciar(db):
    modelo = modelo_atual(db)
    chave = os.getenv("OPENAI_API_KEY")
    print("Interpretação pela API OpenAI ativa." if chave else "Modo local. Use os comandos abaixo.")
    print(AJUDA)
    while True:
        frase = input("\nVocê> ").strip()
        comando = normalizar(frase)
        mes = datetime.now().strftime("%Y-%m")
        try:
            if comando == "sair":
                return
            elif comando in ("treino", "teste"):
                cadastrar(db, comando)
                if comando == "treino":
                    modelo = modelo_atual(db)
            elif comando == "treinar":
                modelo = modelo_atual(db)
                if modelo:
                    print(f"ID3 treinado com {len(exemplos(db, 'treino'))} exemplos.")
            elif comando in ("arvore", "avaliar"):
                if not modelo:
                    print("Cadastre a base de treino primeiro.")
                elif comando == "arvore":
                    mostrar(modelo[0])
                else:
                    avaliar(db, modelo)
            elif comando == "resumo":
                resumo(db, mes)
            elif comando.startswith("limite "):
                cents = valor(frase)
                with db:
                    db.execute("INSERT OR REPLACE INTO limites VALUES (?,?)", (mes, cents))
                alerta(db, mes, totais(db, mes).get("Despesa", 0))
            elif comando == "exportar":
                exportar(db)
            elif comando == "desfazer":
                ultimo = db.execute("SELECT id,descricao FROM movimentos ORDER BY id DESC LIMIT 1").fetchone()
                if not ultimo:
                    print("Nenhum lançamento para desfazer.")
                elif normalizar(input(f"Remover '{ultimo[1]}'? [s/n]> ").strip()) in {"s", "sim"}:
                    with db:
                        db.execute("DELETE FROM movimentos WHERE id=?", (ultimo[0],))
                    print("Lançamento removido.")
            elif comando in {"", "ajuda", "help"}:
                print(AJUDA)
            else:
                if chave:
                    try:
                        acao, periodo, categoria = interpretar_api(frase, chave)
                    except ValueError as erro:
                        print(f"{erro} Usando interpretação local para este pedido.")
                        acao, periodo, categoria = local(frase)
                else:
                    acao, periodo, categoria = local(frase)
                if acao in {"receita", "despesa"}:
                    registrar(db, frase, acao.capitalize(), modelo)
                elif acao == "semanas":
                    referencia = date.fromisoformat(periodo) if periodo else data_da_frase(frase)
                    comparar(db, CATEGORIAS, referencia)
                elif acao == "total":
                    total, = db.execute(
                        "SELECT COALESCE(SUM(centavos),0) FROM movimentos "
                        "WHERE tipo='Despesa' AND data LIKE ? AND (?='' OR categoria=?)",
                        (periodo+"%", categoria, categoria)).fetchone()
                    print(f"{periodo} | {categoria or 'Todas as categorias'} | {reais(total)}")
                else:
                    print("Não reconheci o pedido. Digite ajuda para ver os comandos.")
        except (ValueError, OSError) as erro:
            print(erro)


if __name__ == "__main__":
    conexao = abrir()
    try:
        iniciar(conexao)
    except (EOFError, KeyboardInterrupt):
        print("\nAté mais!")
    finally:
        conexao.close()
