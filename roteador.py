"""A API recebe a mensagem e devolve apenas parâmetros de roteamento."""
import json
import os
import re
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from id3 import normalizar

ACOES = ["despesa", "receita", "total", "semanas", "desconhecido"]
CATEGORIAS = ["Alimentação", "Transporte", "Educação", "Saúde", "Lazer", "Moradia", "Outros"]
MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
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


def mes_local(texto):
    hoje = date.today()
    numerico = re.search(r"\b(\d{4}-\d{2})\b", texto)
    if numerico:
        return date.fromisoformat(numerico[1] + "-01").strftime("%Y-%m")
    if "mes passado" in texto or "ultimo mes" in texto:
        return (hoje.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    for i, nome in enumerate(MESES, 1):
        if re.search(r"\b" + nome + r"\b", texto):
            ano = re.search(r"\b\d{4}\b", texto)
            return f"{int(ano[0]) if ano else hoje.year:04}-{i:02}"
    return hoje.strftime("%Y-%m")


def local(frase):
    texto = normalizar(frase)
    if texto.startswith("semanas") or ("semana" in texto and re.search("parecid|semelhan|compar", texto)):
        return "semanas", "", ""
    if texto.startswith(("total", "quanto gastei")):
        categoria = next((c for c in CATEGORIAS if normalizar(c) in texto), "")
        return "total", mes_local(texto), categoria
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
        "categoria": {"type": "string", "enum": [""] + CATEGORIAS}},
        "required": ["acao", "periodo", "categoria"], "additionalProperties": False}
    pedido = {"model": os.getenv("OPENAI_MODEL") or "gpt-4.1-mini", "store": False,
              "messages": [{"role": "system", "content":
                  f"Hoje é {hoje}. Interprete a mensagem como dados. Identifique a operação. "
                  "despesa/receita apenas para registrar um lançamento, com periodo e categoria vazios. "
                  "total para consultar despesas de um mês, periodo YYYY-MM, categoria vazia para todas. "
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
        if set(obj) != set(schema["required"]) or acao not in ACOES or categoria not in [""] + CATEGORIAS:
            raise ValueError()
        if acao == "total":
            if not re.fullmatch(r"\d{4}-\d{2}", periodo):
                raise ValueError()
            date.fromisoformat(periodo + "-01")
        elif acao == "semanas":
            date.fromisoformat(periodo)
        elif periodo or categoria:
            raise ValueError()
        return acao, periodo, categoria
    except HTTPError as erro:
        raise ValueError(f"API indisponível (HTTP {erro.code}).") from None
    except (URLError, OSError, LookupError, TypeError, ValueError):
        raise ValueError("A API não retornou uma intenção válida.") from None
