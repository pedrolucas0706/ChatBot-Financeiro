import sqlite3
from pathlib import Path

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
