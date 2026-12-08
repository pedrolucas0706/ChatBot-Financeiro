"""Interpreta pedidos por regras locais ou pela API e valida os filtros de consulta."""
import json
import re
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from algoritmos import normalizar
from configuracao import modelo_gemini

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
    if "?" not in texto and re.match(
        r"^(?:(?:hoje|ontem),? )?(?:fui|passei|entrei|parei|voltei|cheguei)\b", texto
    ):
        verbo = re.search(
            r"(?:\be +|, *)(gastei|paguei|comprei|recebi|ganhei)\b(?=[^.!?]*\d)", texto
        )
        if verbo:
            acao = "receita" if verbo[1] in {"recebi", "ganhei"} else "despesa"
            return acao, "", ""
    if "?" not in texto and re.match(
        r"^(?:(?:hoje|ontem),? )?(?:meu|minha) [a-z]+ "
        r"(?:passou|usou) (?:o )?meu cartao\b[^.!?]*"
        r"\be (?:gastou|pagou|comprou)\b(?=[^.!?]*\d)",
        texto,
    ):
        return "despesa", "", ""
    return "desconhecido", "", ""


def ler_intencao_gemini(envelope):
    if not isinstance(envelope, dict):
        raise ValueError("O Gemini retornou uma resposta em formato inesperado.")
    candidatos = envelope.get("candidates")
    if not isinstance(candidatos, list) or not candidatos:
        feedback = envelope.get("promptFeedback")
        if isinstance(feedback, dict) and feedback.get("blockReason"):
            raise ValueError("O Gemini bloqueou o pedido e não retornou uma resposta.")
        raise ValueError("O Gemini retornou uma resposta sem candidatos.")
    try:
        candidato = candidatos[0]
        motivo = candidato.get("finishReason", "STOP")
        if motivo != "STOP":
            codigo = motivo if isinstance(motivo, str) and re.fullmatch(r"[A-Z_0-9]{1,40}", motivo) else "DESCONHECIDO"
            raise ValueError(f"O Gemini interrompeu a resposta ({codigo}).")
        partes = candidato["content"]["parts"]
        texto = "".join(parte.get("text", "") for parte in partes if not parte.get("thought")).strip()
    except (AttributeError, LookupError, TypeError):
        raise ValueError("O Gemini retornou uma resposta sem o texto esperado.") from None
    if not texto:
        raise ValueError("O Gemini retornou uma resposta vazia.")
    bloco = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", texto, re.DOTALL | re.IGNORECASE)
    try:
        return json.loads(bloco[1] if bloco else texto)
    except json.JSONDecodeError:
        raise ValueError("O texto retornado pelo Gemini não é um JSON válido.") from None


def interpretar_api(frase, chave):
    hoje = date.today().isoformat()
    schema = {"type": "object", "properties": {
        "acao": {"type": "string", "enum": ACOES},
        "periodo": {"type": "string"},
        "categoria": {"type": "string"}},
        "required": ["acao", "periodo", "categoria"], "additionalProperties": False}
    instrucao = (
        f"Hoje é {hoje}. Identifique a intenção da mensagem do usuário. "
        "Uma afirmação de gasto ou recebimento é um pedido de lançamento, mesmo com contexto antes do verbo. "
        "Uma compra feita por outra pessoa com o cartão do usuário também é despesa. "
        "Exemplo: passei na farmácia e gastei 30 reais em remédio. A ação é despesa. "
        "Use despesa ou receita para lançamentos com periodo e categoria vazios. "
        "Use total para consultar despesas de um dia (YYYY-MM-DD) ou mês (YYYY-MM). "
        "Em total, use a categoria oficial se solicitada explicitamente. Para um filtro por descrição, "
        "copie o termo literalmente em categoria. Deixe categoria vazia para o total geral. "
        "Use semanas para comparar semanas, com periodo YYYY-MM-DD e categoria vazia. "
        "Em consultas sem data, use a data atual como referência. Se o pedido for ambíguo, "
        "fora de escopo ou pedir um período incompatível, use desconhecido com os demais campos vazios."
    )
    modelo = modelo_gemini()
    pedido = {
        "systemInstruction": {"parts": [{"text": instrucao}]},
        "contents": [{"role": "user", "parts": [{"text": frase}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(modelo, safe='')}:generateContent"
    req = Request(url, data=json.dumps(pedido).encode("utf-8"),
                  headers={"Content-Type": "application/json", "x-goog-api-key": chave})
    try:
        with urlopen(req, timeout=12) as resposta:
            envelope = json.load(resposta)
    except HTTPError as erro:
        raise ValueError(f"API indisponível (HTTP {erro.code}).") from None
    except (URLError, OSError):
        raise ValueError("Não foi possível conectar ao Gemini.") from None
    except (json.JSONDecodeError, UnicodeError):
        raise ValueError("A resposta HTTP do Gemini não contém um JSON válido.") from None

    obj = ler_intencao_gemini(envelope)
    if not isinstance(obj, dict) or set(obj) != set(schema["required"]):
        raise ValueError("Faltam campos esperados ou há campos extras na resposta do Gemini.")
    acao, periodo, categoria = obj["acao"], obj["periodo"], obj["categoria"]
    if acao not in ACOES:
        raise ValueError("O Gemini retornou uma ação desconhecida.")
    if acao in {"despesa", "receita", "desconhecido"}:
        return acao, "", ""
    if not isinstance(periodo, str) or not isinstance(categoria, str):
        raise ValueError("O Gemini retornou um período ou filtro em formato inválido.")
    if acao == "total":
        if not re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", periodo):
            raise ValueError("O Gemini retornou um período inválido para o total.")
        data = periodo + "-01" if len(periodo) == 7 else periodo
        if categoria and categoria not in CATEGORIAS:
            filtro = normalizar(categoria).strip()
            if not filtro or not re.search(r"(?<!\w)" + re.escape(filtro) + r"(?!\w)", normalizar(frase)):
                raise ValueError("O filtro retornado pelo Gemini não está no pedido.")
            categoria = filtro
    else:
        if categoria or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", periodo):
            raise ValueError("O Gemini retornou um período ou filtro inválido para comparar semanas.")
        data = periodo
    try:
        date.fromisoformat(data)
    except ValueError:
        raise ValueError("O Gemini retornou uma data que não existe.") from None
    return acao, periodo, categoria
