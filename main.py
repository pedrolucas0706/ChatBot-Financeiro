"""Interface do chatbot financeiro. Execute com python main.py."""
import argparse
import csv
from contextlib import closing
from getpass import getpass
import sqlite3
from datetime import date, datetime
from pathlib import Path

from algoritmos import avaliar, comparar, explicar, mostrar, normalizar
from configuracao import chave_gemini, salvar_chave_gemini
from financas import (abrir, cadastrar, contagens, definir_limite, desfazer, exemplos,
                      importar, modelo_atual, reais, registrar, resumo, somar_despesas, valor)
from roteador import CATEGORIAS, PREFIXO_TOTAL, data_da_frase, interpretar_api, local


def exportar(db):
    arquivo = Path(__file__).with_name(datetime.now().strftime("historico_%Y%m%d_%H%M%S_%f.csv"))
    with arquivo.open("x", encoding="utf-8-sig", newline="") as saida:
        escritor = csv.writer(saida, delimiter=";")
        escritor.writerow(["Data", "Tipo", "Descrição", "Valor em reais", "Categoria"])
        for data, tipo, descricao, cents, categoria in db.execute("SELECT data,tipo,descricao,centavos,categoria FROM movimentos ORDER BY id"):
            escritor.writerow([data, tipo, descricao, f"{cents//100},{cents%100:02d}", categoria])
    print(f"Histórico salvo em {arquivo}")


AJUDA = """Exemplos rotulados: treino | teste | importar treino ARQ.csv | importar teste ARQ.csv | base | treinar | árvore | avaliar | explicar FRASE
Finanças: gastei 32,50 no almoço | recebi 500 de bolsa | resumo
Histórico: gastei 35 no almoço em 12/11/2026 | semanas 12/11/2026
Consulta: total transporte 2026-11
Outros comandos: limite 800 | exportar | desfazer | sair"""


def interpretar(frase, chave):
    if chave and not PREFIXO_TOTAL.match(normalizar(frase)):
        try:
            interpretacao = interpretar_api(frase, chave)
            if interpretacao[0] != "desconhecido":
                return interpretacao
        except ValueError as erro:
            print(f"{erro} Usando interpretação local para este pedido.")
    return local(frase)


def iniciar(db, usar_api=True):
    modelo = modelo_atual(db)
    try:
        chave = chave_gemini() if usar_api else None
    except ValueError as erro:
        print(erro)
        chave = None
    print("Chave do Gemini configurada para pedidos em linguagem natural." if chave else "Modo local. Use os comandos abaixo.")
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
            elif comando == "treinar":
                modelo = modelo_atual(db)
                if modelo:
                    print(f"ID3 treinado com {len(exemplos(db, 'treino'))} exemplos.")
            elif comando in ("arvore", "avaliar") or comando.startswith("explicar "):
                if not modelo:
                    print("Cadastre a base de treino primeiro.")
                elif comando == "arvore":
                    mostrar(modelo[0])
                elif comando.startswith("explicar "):
                    explicar(modelo, frase.split(maxsplit=1)[1])
                else:
                    avaliar(modelo, exemplos(db, "teste"), exemplos(db, "treino"), CATEGORIAS)
            elif comando == "resumo":
                resumo(db, mes)
            elif comando.startswith("limite "):
                definir_limite(db, mes, frase)
            elif comando == "exportar":
                exportar(db)
            elif comando == "desfazer":
                desfazer(db)
            elif comando in {"", "ajuda", "help"}:
                print(AJUDA)
            else:
                acao, periodo, categoria = interpretar(frase, chave)
                if acao in {"receita", "despesa"}:
                    registrar(db, frase, acao.capitalize(), modelo)
                elif acao == "semanas":
                    referencia = date.fromisoformat(periodo) if periodo else data_da_frase(frase)
                    comparar(db, CATEGORIAS, referencia)
                elif acao == "total":
                    total = somar_despesas(db, periodo, categoria)
                    print(f"{periodo} | {categoria or 'Todas as categorias'} | {reais(total)}")
                else:
                    print("Não reconheci o pedido. Digite ajuda para ver os comandos.")
        except sqlite3.OperationalError as erro:
            if "locked" not in str(erro).lower() and "busy" not in str(erro).lower():
                raise
            print("Banco ocupado. Finalize a transação na outra conexão e repita o comando.")
        except (ValueError, OSError) as erro:
            print(erro)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chatbot financeiro com ID3 e K-Means.")
    modos = parser.add_mutually_exclusive_group()
    modos.add_argument("--demo", action="store_true", help="Ensaio local com dados fictícios e alterações temporárias.")
    modos.add_argument("--configurar-gemini", action="store_true", help="Salva a chave do Gemini na pasta do projeto.")
    args = parser.parse_args()
    if args.configurar_gemini:
        try:
            salvar_chave_gemini(getpass("Cole a chave do Gemini e pressione Enter: "))
        except ValueError as erro:
            parser.exit(1, f"{erro}\n")
        except (EOFError, KeyboardInterrupt):
            parser.exit(1, "\nConfiguração cancelada.\n")
        print("Chave salva na pasta do projeto.")
        parser.exit()
    if args.demo:
        # A cópia em memória permite repetir o ensaio com os mesmos dados iniciais.
        conexao = sqlite3.connect(":memory:")
        arquivo = Path(__file__).parent / "dados" / "demonstracao" / "ensaio.db"
        with closing(sqlite3.connect(arquivo.resolve().as_uri() + "?mode=ro", uri=True)) as origem:
            origem.backup(conexao)
        print("DEMONSTRAÇÃO LOCAL | dados sintéticos | os lançamentos desta sessão são temporários.")
    else:
        conexao = abrir()
    try:
        iniciar(conexao, usar_api=not args.demo)
    except (EOFError, KeyboardInterrupt):
        print("\nAté mais!")
    finally:
        conexao.close()
