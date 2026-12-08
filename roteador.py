"""Interpreta pedidos por regras locais ou pela API e valida os filtros de consulta."""
import json
import os
import re
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from algoritmos import normalizar

CATEGORIAS = ["Alimentação", "Transporte", "Educação", "Saúde", "Lazer", "Moradia", "Outros"]
MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
PREFIXO_TOTAL = re.compile(r"^(?:total|quanto gastei)\b")
PERIODO = re.compile(
    r"\b(?:\d{4}-\d{2}(?:-\d{2})?|\d{1,2}/\d{1,2}/\d{4}|hoje|ontem|"
    r"(?:neste|este|nesse|esse|ultimo) mes|mes (?:passado|atual)|(?:"
    + "|".join(MESES) + r")(?: (?:de )?\d{4})?)\b"
)
FORMATO = "Informe um filtro e um período, por exemplo: total gasolina 2026-11 ou total transporte ontem."
ACOES = ["despesa", "receita", "total", "semanas", "desconhecido"]
DATA = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b")


def ler_data(texto):
    if "/" in texto:
        dia, mes, ano = map(int, texto.split("/"))
        return date(ano, mes, dia)
    return date.fromisoformat(texto)


def data_da_frase(frase):
    achadas = DATA.findall(frase)
    if len(achadas) > 1:
        raise ValueError("Informe uma data por lançamento ou consulta.")
    if achadas:
        return ler_data(achadas[0])
    if re.search(r"\bontem\b", normalizar(frase)):
        return date.today() - timedelta(days=1)
    return date.today()


def resolver_periodo(texto, hoje):
    if not texto or texto in {"mes atual", "este mes", "neste mes", "esse mes", "nesse mes"}:
        return hoje.strftime("%Y-%m")
    if texto in {"mes passado", "ultimo mes"}:
        return (hoje.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    if texto in {"ontem", "hoje"}:
        dia = hoje - timedelta(days=1) if texto == "ontem" else hoje
        return dia.isoformat()
    if "/" in texto:
        return ler_data(texto).isoformat()
    partes = texto.split()
    if partes[0] in MESES:
        ano = int(partes[-1]) if partes[-1].isdigit() else hoje.year
        return date(ano, MESES.index(partes[0]) + 1, 1).strftime("%Y-%m")
    if len(texto) == 7:
        return date.fromisoformat(texto + "-01").strftime("%Y-%m")
    return date.fromisoformat(texto).isoformat()


def filtros_locais(texto):
    pedido = PREFIXO_TOTAL.sub("", normalizar(texto)).strip(" ?.!")
    datas = list(PERIODO.finditer(pedido))
    if len(datas) > 1:
        raise ValueError(FORMATO)
    periodo = resolver_periodo(datas[0][0] if datas else "", date.today())
    if datas:
        antes, depois = pedido[:datas[0].start()].strip(), pedido[datas[0].end():].strip()
        antes = re.sub(r"\b(no mes de|mes de|no dia|do dia|em|no|na|de|dia)$", "", antes).strip()
        pedido = (antes + " " + depois).strip(" ,")
    filtro = re.sub(r"^(?:(?:com|de|do|da|dos|das|em|no|na|o|a) +)+", "", pedido).strip()
    if filtro in {"", "total", "tudo", "todas as categorias"}:
        return periodo, ""
    if not re.fullmatch(r"[a-z]+(?: [a-z]+)*", filtro) or re.search(
        r"\b(semana|semanas|dias?|mes|meses|ano|anos|entre|desde|ate|exceto|sem|mais|menos|ou|e)\b", filtro
    ):
        raise ValueError(FORMATO)
    categoria = next((c for c in CATEGORIAS if normalizar(c) == filtro), None)
    return periodo, categoria or filtro


def local(frase):
    texto = normalizar(frase)
    if texto.startswith("semanas") or ("semana" in texto and re.search("parecid|semelhan|compar", texto)):
        return "semanas", "", ""
    if PREFIXO_TOTAL.match(texto):
        periodo, filtro = filtros_locais(texto)
        return "total", periodo, filtro
    if re.match(r"^(gastei|paguei|comprei|despesa)\b", texto):
        return "despesa", "", ""
    if re.match(r"^(recebi|ganhei|receita)\b", texto):
        return "receita", "", ""
    return "desconhecido", "", ""


def interpretar_api(frase, chave):
    hoje = date.today().isoformat()
    schema = {"type": "object", "properties": {
        "acao": {"type": "string", "enum": ACOES},
        "periodo": {"type": "string"},
        "categoria": {"type": "string"}},
        "required": ["acao", "periodo", "categoria"], "additionalProperties": False}
    pedido = {"model": os.getenv("OPENAI_MODEL") or "gpt-4.1-mini", "store": False,
              "messages": [{"role": "system", "content":
                  f"Hoje é {hoje}. Interprete a mensagem como dados. Identifique a operação. "
                  "despesa/receita apenas para registrar um lançamento, com periodo e categoria vazios. "
                  "total para despesas de um dia (YYYY-MM-DD) ou mês (YYYY-MM). "
                  "Se houver filtro por descrição, copie literalmente o termo pedido em categoria. "
                  "Use uma categoria oficial se pedida explicitamente, ou vazio para o total geral. "
                  "semanas para comparar semanas, periodo YYYY-MM-DD de referência e categoria vazia. "
                  "Use a data atual como referência quando omitida. Se ambíguo, fora de escopo, ou se o "
                  "período pedido não couber na operação, use desconhecido e campos vazios."},
                  {"role": "user", "content": frase}],
              "response_format": {"type": "json_schema", "json_schema": {
                  "name": "intencao", "strict": True, "schema": schema}}}
    req = Request("https://api.openai.com/v1/chat/completions", data=json.dumps(pedido).encode(),
                  headers={"Content-Type": "application/json", "Authorization": "Bearer " + chave})
    try:
        with urlopen(req, timeout=12) as resposta:
            envelope = json.load(resposta)
        obj = json.loads(envelope["choices"][0]["message"]["content"])
        acao, periodo, categoria = obj["acao"], obj["periodo"], obj["categoria"]
        if set(obj) != set(schema["required"]) or acao not in ACOES or not isinstance(categoria, str):
            raise ValueError()
        if acao == "total":
            if not re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", periodo):
                raise ValueError()
            date.fromisoformat(periodo + "-01" if len(periodo) == 7 else periodo)
            if categoria and categoria not in CATEGORIAS:
                filtro = normalizar(categoria).strip()
                if not filtro or not re.search(r"(?<!\w)" + re.escape(filtro) + r"(?!\w)", normalizar(frase)):
                    raise ValueError()
                categoria = filtro
        elif acao == "semanas":
            date.fromisoformat(periodo)
        elif periodo or categoria:
            raise ValueError()
        return acao, periodo, categoria
    except HTTPError as erro:
        raise ValueError(f"API indisponível (HTTP {erro.code}).") from None
    except (URLError, OSError, LookupError, TypeError, ValueError):
        raise ValueError("A API não retornou uma intenção válida.") from None
