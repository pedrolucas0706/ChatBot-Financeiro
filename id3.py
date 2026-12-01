"""Árvore ID3 para atributos binários: presença ou ausência de palavras."""
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

IGNORAR = set("a o as os de da do das dos em no na nos nas um uma uns umas e com por para pelo pela reais real r gastei paguei comprei ontem hoje".split())


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in texto if not unicodedata.combining(c))


def palavras(texto):
    return frozenset(re.findall(r"[a-z]+", normalizar(texto))) - IGNORAR


def entropia(rotulos):
    n = len(rotulos)
    return -sum((v/n) * math.log2(v/n) for v in Counter(rotulos).values())


@dataclass
class No:
    contagem: Counter
    termo: str = ""
    sim: object = None
    nao: object = None


def treinar(exemplos):
    dados = [(palavras(frase), categoria) for frase, categoria in exemplos]
    vocabulario = set().union(*(termos for termos, _ in dados))

    def construir(linhas, candidatos):
        rotulos = [c for _, c in linhas]
        no = No(Counter(rotulos))
        if len(no.contagem) <= 1:
            return no
        inicial = entropia(rotulos)
        melhor = 0.0
        for termo in sorted(candidatos):
            sim = [c for termos, c in linhas if termo in termos]
            nao = [c for termos, c in linhas if termo not in termos]
            if not sim or not nao:
                continue
            ganho = inicial - (len(sim)*entropia(sim) + len(nao)*entropia(nao))/len(linhas)
            if ganho > melhor + 1e-12:
                melhor, no.termo = ganho, termo
        if no.termo:
            restantes = candidatos - {no.termo}
            no.sim = construir([x for x in linhas if no.termo in x[0]], restantes)
            no.nao = construir([x for x in linhas if no.termo not in x[0]], restantes)
        return no

    return construir(dados, vocabulario), vocabulario


def prever(modelo, frase):
    no, vocabulario = modelo
    termos = palavras(frase)
    if not no.contagem or not (termos & vocabulario):
        return None
    while no.termo:
        no = no.sim if no.termo in termos else no.nao
    ordem = no.contagem.most_common()
    if len(ordem) > 1 and ordem[0][1] == ordem[1][1]:
        return None
    return ordem[0][0]


def mostrar(no, prefixo=""):
    if no.termo:
        print(prefixo + "Contém '" + no.termo + "'?")
        mostrar(no.sim, prefixo + "  sim → ")
        mostrar(no.nao, prefixo + "  não → ")
    else:
        print(prefixo + ", ".join(f"{c} ({n})" for c, n in no.contagem.items()))
