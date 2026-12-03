"""Agrupamento de semanas por participação de cada categoria nas despesas."""
from collections import defaultdict
from datetime import date, timedelta
from math import dist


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
    """Lloyd com centros iniciais distintos e determinísticos."""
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
