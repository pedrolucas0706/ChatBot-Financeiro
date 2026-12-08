"""Configuração opcional do Gemini por terminal ou pelo arquivo .env do projeto."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

ARQUIVO_GEMINI = Path(__file__).resolve().with_name(".env")
MODELO_PADRAO = "gemini-3.5-flash-lite"
VARIAVEIS_GEMINI = {"GEMINI_API_KEY", "GEMINI_MODEL"}


def ler_configuracao_gemini():
    try:
        linhas = ARQUIVO_GEMINI.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError):
        raise ValueError("Não foi possível ler o arquivo .env do projeto.") from None

    valores = {}
    for linha in linhas:
        nome, separador, valor = linha.partition("=")
        nome = nome.strip()
        if separador and nome in VARIAVEIS_GEMINI:
            valores[nome] = valor.strip().strip("'\"")
    return valores


def chave_gemini():
    chave = os.getenv("GEMINI_API_KEY")
    if chave is None:
        chave = ler_configuracao_gemini().get("GEMINI_API_KEY", "")
    return chave.strip()


def modelo_gemini():
    modelo = os.getenv("GEMINI_MODEL")
    if modelo is None:
        modelo = ler_configuracao_gemini().get("GEMINI_MODEL", "")
    return modelo.strip() or MODELO_PADRAO


def salvar_chave_gemini(chave):
    chave = chave.strip()
    if not chave or any(caractere.isspace() for caractere in chave):
        raise ValueError("Informe uma chave do Gemini válida, sem espaços.")
    configuracao = ler_configuracao_gemini()
    configuracao["GEMINI_API_KEY"] = chave
    temporario = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=ARQUIVO_GEMINI.parent, prefix=".env.", delete=False
        ) as saida:
            temporario = Path(saida.name)
            for nome, valor in configuracao.items():
                saida.write(f"{nome}={valor}\n")
        temporario.replace(ARQUIVO_GEMINI)
    except OSError:
        raise ValueError("Não foi possível salvar o arquivo .env na pasta do projeto.") from None
    finally:
        if temporario is not None:
            temporario.unlink(missing_ok=True)
