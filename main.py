"""Chatbot financeiro local. Execute com python main.py."""
import argparse
import csv
import os
import re
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from database import abrir, exemplos
from id3 import caminho, mostrar, normalizar, palavras, prever, treinar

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
    acertos = abstencoes = 0
    matriz = {}
    for frase, esperado in casos:
        previsto = prever(modelo, frase)
        acertos += previsto == esperado
        abstencoes += previsto is None
        matriz[(esperado, previsto)] = matriz.get((esperado, previsto), 0) + 1
        print(f"{frase} | esperado: {esperado} | previsto: {previsto or 'sem sugestão'}")
    n = len(casos)
    print(f"\nAcurácia: {acertos}/{n} ({acertos/n:.1%}). Erros: {n - acertos - abstencoes}. Sem sugestão: {abstencoes}.")
    if abstencoes < n:
        print(f"Precisão quando sugere: {acertos}/{n - abstencoes} ({acertos/(n - abstencoes):.1%}).")
    classico = sum(prever(modelo, f, False) == e for f, e in casos)
    erros_c = sum(prever(modelo, f, False) not in (e, None) for f, e in casos)
    print(f"Sem exigir evidência positiva: acurácia {classico}/{n} ({classico/n:.1%}), erros {erros_c}.")
    contagem = {}
    for _, c in exemplos(db, "treino"):
        contagem[c] = contagem.get(c, 0) + 1
    if contagem:
        base = max(contagem, key=contagem.get)
        ref = sum(1 for _, c in casos if c == base)
        print(f"Referência (sempre '{base}'): {ref}/{n} ({ref/n:.1%}).")
    print("Por categoria: acertos/total no teste | previsões certas/previsões feitas")
    for cat in CATEGORIAS:
        total = sum(v for (e, _), v in matriz.items() if e == cat)
        pred = sum(v for (_, p), v in matriz.items() if p == cat)
        if total or pred:
            print(f"  {cat}: {matriz.get((cat, cat), 0)}/{total} | {matriz.get((cat, cat), 0)}/{pred}")
    confusoes = sorted((e, p or "sem sugestão", v) for (e, p), v in matriz.items() if e != p)
    if confusoes:
        print("Confusões (esperado -> previsto: quantidade):")
        for e, p, v in confusoes:
            print(f"  {e} -> {p}: {v}")


def explicar(modelo, frase):
    previsto, motivo, trilha = caminho(modelo, frase)
    print(f"Atributos da frase: {', '.join(sorted(palavras(frase))) or '(nenhum)'}")
    for termo, presente in trilha:
        print(f"  Contém '{termo}'? {'sim' if presente else 'não'}")
    print(f"Resultado: {previsto or 'sem sugestão'} ({motivo})")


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
            try:
                with db:
                    db.execute("INSERT INTO exemplos VALUES (?,?,?,?,?)", (chave, frase, cat, grupo, autor))
                ok += 1
            except sqlite3.IntegrityError:
                print(f"Linha {n}: já existe exemplo com os mesmos atributos.")
                rejeitadas += 1
    print(f"{ok} exemplos importados em {grupo}; {rejeitadas} rejeitados.")


def contagens(db):
    for grupo in ("treino", "teste"):
        por = dict(db.execute("SELECT categoria,COUNT(*) FROM exemplos WHERE grupo=? GROUP BY categoria", (grupo,)))
        print(f"{grupo}: {sum(por.values())} exemplos | " + ", ".join(f"{c} {por.get(c, 0)}" for c in CATEGORIAS))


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
        sugestao, motivo, _ = caminho(modelo, descricao) if modelo else (None, "treino insuficiente", [])
        categoria = None
        if sugestao:
            print(f"Sugestão do ID3: {sugestao}")
            if normalizar(input("Aceitar categoria? [s/n]> ").strip()) in {"s", "sim"}:
                categoria = sugestao
        else:
            print(f"ID3 sem sugestão: {motivo}. Escolha a categoria da despesa.")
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


AJUDA = """Exemplos rotulados: treino | teste | importar treino ARQ.csv | importar teste ARQ.csv | base | treinar | árvore | avaliar | explicar FRASE
Finanças: gastei 32,50 no almoço | recebi 500 de bolsa | resumo
Histórico: gastei 35 no almoço em 12/11/2026 | semanas 12/11/2026
Consulta: total transporte 2026-11
Outros comandos: limite 800 | exportar | desfazer | sair"""


def iniciar(db, usar_api=True):
    modelo = modelo_atual(db)
    chave = os.getenv("OPENAI_API_KEY") if usar_api else None
    print("Chave da OpenAI configurada para pedidos em linguagem natural." if chave else "Modo local. Use os comandos abaixo.")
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
            elif comando.startswith("importar "):
                partes = frase.split(maxsplit=2)
                if len(partes) != 3 or normalizar(partes[1]) not in ("treino", "teste"):
                    print("Use: importar treino ARQUIVO.csv  ou  importar teste ARQUIVO.csv")
                else:
                    importar(db, partes[2].strip('"'), normalizar(partes[1]))
                    modelo = modelo_atual(db)
            elif comando == "base":
                contagens(db)
            elif comando.startswith("explicar "):
                if not modelo:
                    print("Cadastre a base de treino primeiro.")
                else:
                    explicar(modelo, frase.split(maxsplit=1)[1])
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
    parser = argparse.ArgumentParser(description="Chatbot financeiro com ID3 e K-Means.")
    parser.add_argument("--demo", action="store_true", help="Ensaio local com dados fictícios e alterações temporárias.")
    args = parser.parse_args()
    if args.demo:
        conexao = sqlite3.connect(":memory:")
        arquivo = Path(__file__).parent / "dados" / "demonstracao" / "ensaio.db"
        origem = sqlite3.connect(arquivo.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            origem.backup(conexao)
        finally:
            origem.close()
        print("DEMONSTRAÇÃO LOCAL | dados sintéticos | os lançamentos desta sessão são temporários.")
    else:
        conexao = abrir()
    try:
        iniciar(conexao, usar_api=not args.demo)
    except (EOFError, KeyboardInterrupt):
        print("\nAté mais!")
    finally:
        conexao.close()
