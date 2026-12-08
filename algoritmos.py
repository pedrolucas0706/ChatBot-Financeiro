"""ID3 classifica descrições de despesas; K-Means compara perfis semanais."""
import math
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import dist
from dataclasses import dataclass

# No modo padrão, ao menos uma palavra testada na árvore precisa estar presente.
EXIGIR_EVIDENCIA = True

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


def caminho(modelo, frase, exigir_evidencia=None):
    """Devolve a categoria sugerida, o motivo e a sequência de decisões da árvore."""
    no, vocabulario = modelo
    termos = palavras(frase)
    if not no.contagem or not (termos & vocabulario):
        return None, "nenhuma palavra da frase aparece na base de treino", []
    trilha = []
    while no.termo:
        presente = no.termo in termos
        trilha.append((no.termo, presente))
        no = no.sim if presente else no.nao
    if exigir_evidencia is None:
        exigir_evidencia = EXIGIR_EVIDENCIA
    if exigir_evidencia and not any(presente for _, presente in trilha):
        return None, "nenhuma palavra aprendida pela árvore aparece na frase", trilha
    ordem = no.contagem.most_common()
    if len(ordem) > 1 and ordem[0][1] == ordem[1][1]:
        return None, "empate na folha", trilha
    return ordem[0][0], f"folha {dict(no.contagem)}", trilha


def prever(modelo, frase, exigir_evidencia=None):
    return caminho(modelo, frase, exigir_evidencia)[0]


def mostrar(no, prefixo=""):
    if no.termo:
        print(prefixo + "Contém '" + no.termo + "'?")
        mostrar(no.sim, prefixo + "  sim → ")
        mostrar(no.nao, prefixo + "  não → ")
    else:
        print(prefixo + ", ".join(f"{c} ({n})" for c, n in no.contagem.items()))


def explicar(modelo, frase):
    previsto, motivo, trilha = caminho(modelo, frase)
    print(f"Atributos da frase: {', '.join(sorted(palavras(frase))) or '(nenhum)'}")
    for termo, presente in trilha:
        print(f"  Contém '{termo}'? {'sim' if presente else 'não'}")
    print(f"Resultado: {previsto or 'sem sugestão'} ({motivo})")


def avaliar(modelo, casos, treino, categorias):
    if not casos:
        print("Cadastre exemplos com o comando teste.")
        return
    acertos = abstencoes = 0
    matriz = Counter()
    for frase, esperado in casos:
        previsto = prever(modelo, frase)
        acertos += previsto == esperado
        abstencoes += previsto is None
        matriz[esperado, previsto] += 1
        print(f"{frase} | esperado: {esperado} | previsto: {previsto or 'sem sugestão'}")
    n = len(casos)
    print(f"\nAcurácia: {acertos}/{n} ({acertos/n:.1%}). Erros: {n - acertos - abstencoes}. Sem sugestão: {abstencoes}.")
    if abstencoes < n:
        print(f"Precisão quando sugere: {acertos}/{n - abstencoes} ({acertos/(n - abstencoes):.1%}).")
    previsoes = [(prever(modelo, frase, False), esperado) for frase, esperado in casos]
    classico = sum(previsto == esperado for previsto, esperado in previsoes)
    erros_c = sum(previsto not in (esperado, None) for previsto, esperado in previsoes)
    print(f"Sem exigir evidência positiva: acurácia {classico}/{n} ({classico/n:.1%}), erros {erros_c}.")
    contagem = Counter(categoria for _, categoria in treino)
    if contagem:
        base = max(contagem, key=contagem.get)
        ref = sum(1 for _, c in casos if c == base)
        print(f"Referência (sempre '{base}'): {ref}/{n} ({ref/n:.1%}).")
    print("Por categoria: acertos/total no teste | previsões certas/previsões feitas")
    for cat in categorias:
        total = sum(v for (e, _), v in matriz.items() if e == cat)
        pred = sum(v for (_, p), v in matriz.items() if p == cat)
        if total or pred:
            print(f"  {cat}: {matriz[cat, cat]}/{total} | {matriz[cat, cat]}/{pred}")
    confusoes = sorted((e, p or "sem sugestão", v) for (e, p), v in matriz.items() if e != p)
    if confusoes:
        print("Confusões (esperado -> previsto: quantidade):")
        for e, p, v in confusoes:
            print(f"  {e} -> {p}: {v}")


def segunda(dia):
    return dia - timedelta(days=dia.weekday())


def perfis_semanais(db, categorias):
    totais = defaultdict(lambda: [0] * len(categorias))
    for data, cat, valor in db.execute(
        "SELECT data,categoria,centavos FROM movimentos WHERE tipo='Despesa' ORDER BY data"
    ):
        semana = segunda(date.fromisoformat(data[:10]))
        totais[semana][categorias.index(cat)] += valor
    return {dia: tuple(v / sum(valores) for v in valores) for dia, valores in totais.items()}


def agrupar(perfis, k=2):
    """O primeiro perfil inicia um grupo. Os demais centros começam pelos perfis mais distantes."""
    pontos = list(perfis.values())
    if not pontos:
        return {}
    centros = [pontos[0]]
    for _ in range(1, min(k, len(set(pontos)))):
        centros.append(max(pontos, key=lambda p: min(dist(p, c) for c in centros)))
    anterior = {}
    for _ in range(100):
        grupos = {dia: min(range(len(centros)), key=lambda i: dist(p, centros[i]))
                  for dia, p in perfis.items()}
        if grupos == anterior:
            break
        anterior = grupos
        for i in range(len(centros)):
            membros = [perfis[d] for d in grupos if grupos[d] == i]
            if membros:
                centros[i] = tuple(sum(coluna) / len(membros) for coluna in zip(*membros))
    return grupos


def comparar(db, categorias, referencia):
    perfis = perfis_semanais(db, categorias)
    ref = segunda(referencia)
    if ref not in perfis:
        print(f"Sem despesas na semana de {ref:%d/%m/%Y}.")
        return
    if len(perfis) < 2:
        print("Cadastre despesas em pelo menos duas semanas para comparar.")
        return
    grupos = agrupar(perfis)
    print(f"K-Means agrupou {len(perfis)} semanas em {len(set(grupos.values()))} grupo(s).")
    proximas = sorted((d for d in perfis if d != ref and grupos[d] == grupos[ref]),
                      key=lambda d: (dist(perfis[d], perfis[ref]), d))
    for dia in [ref] + proximas:
        partes = [f"{cat} {p:.0%}" for cat, p in zip(categorias, perfis[dia]) if p]
        rotulo = "Referência" if dia == ref else "Semana semelhante"
        print(f"{rotulo} | {dia:%d/%m/%Y} | {', '.join(partes)}")
    if not proximas:
        print("A semana de referência ficou sozinha no grupo.")
