"""Fórmula da nota da rodada: expressão simples, avaliada com segurança (sem eval).

Aceita números, variáveis, + − × ÷, parênteses, comparações (< <= > >= == !=), "e"/"ou"
e as funções min, max, abs, arred(x, casas) e se(condição, valor_se_sim, valor_se_não).
O mesmo conjunto é implementado em static/js/formula.js para o cálculo ao vivo.
"""
import ast
import keyword
import re
from decimal import Decimal

FUNCOES = {
    "min": lambda *a: min(a),
    "max": lambda *a: max(a),
    "abs": abs,
    "arred": lambda x, casas=0: round(x, int(casas)),
    "se": lambda cond, sim, nao=0: sim if cond else nao,
}
VARIAVEIS_FIXAS = {
    "soma": "soma dos pontos de todos os parâmetros",
    "tempo": "tempo usado, em segundos",
    "tempo_max": "tempo máximo, em segundos",
}
RESERVADOS = set(FUNCOES) | set(VARIAVEIS_FIXAS) | {"e", "ou", "nao", "não"} | set(keyword.kwlist)
CODIGO_VALIDO = re.compile(r"^[a-z_][a-z0-9_]*$")


class ErroFormula(ValueError):
    pass


def _normalizar(texto):
    t = (texto or "").strip()
    t = t.replace("×", "*").replace("÷", "/").replace("&&", " and ").replace("||", " or ").replace("≥", ">=").replace("≤", "<=")
    t = re.sub(r"\bou\b", " or ", t)
    t = re.sub(r"\be\b", " and ", t)
    t = re.sub(r"(?<![<>=!])=(?!=)", "==", t)  # "a = b" vira comparação
    return t


_OPS = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b if b else 0.0,
}
_CMP = {
    ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b, ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b,
}


def _arvore(texto):
    try:
        return ast.parse(_normalizar(texto), mode="eval")
    except SyntaxError:
        raise ErroFormula("A fórmula não está bem escrita. Confira parênteses e operadores.")


def _avaliar(no, valores):
    if isinstance(no, ast.Expression):
        return _avaliar(no.body, valores)
    if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)) and not isinstance(no.value, bool):
        return float(no.value)
    if isinstance(no, ast.Name):
        if no.id not in valores:
            raise ErroFormula(f"“{no.id}” não é um parâmetro desta ficha.")
        return float(valores[no.id])
    if isinstance(no, ast.BinOp) and type(no.op) in _OPS:
        return _OPS[type(no.op)](_avaliar(no.left, valores), _avaliar(no.right, valores))
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, (ast.USub, ast.UAdd, ast.Not)):
        v = _avaliar(no.operand, valores)
        return -v if isinstance(no.op, ast.USub) else (float(not v) if isinstance(no.op, ast.Not) else v)
    if isinstance(no, ast.Compare) and all(type(o) in _CMP for o in no.ops):
        esq = _avaliar(no.left, valores)
        for op, dir_ in zip(no.ops, no.comparators):
            d = _avaliar(dir_, valores)
            if not _CMP[type(op)](esq, d):
                return 0.0
            esq = d
        return 1.0
    if isinstance(no, ast.BoolOp):
        vs = [_avaliar(v, valores) for v in no.values]
        return float(all(vs)) if isinstance(no.op, ast.And) else float(any(vs))
    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and not no.keywords:
        if no.func.id not in FUNCOES:
            raise ErroFormula(f"Função “{no.func.id}” não existe. Use min, max, abs, arred ou se.")
        try:
            return float(FUNCOES[no.func.id](*[_avaliar(a, valores) for a in no.args]))
        except TypeError:
            raise ErroFormula(f"Número de valores errado em “{no.func.id}(…)”.")
    raise ErroFormula("A fórmula usa algo que não é permitido. Use números, parâmetros, + − × ÷ e parênteses.")


def calcular(texto, valores):
    """Resultado da fórmula (Decimal com 2 casas). Fórmula vazia = soma."""
    if not (texto or "").strip():
        return Decimal(str(valores.get("soma", 0))).quantize(Decimal("0.01"))
    return Decimal(str(round(_avaliar(_arvore(texto), valores), 2))).quantize(Decimal("0.01"))


def validar(texto, nomes):
    """Confere a fórmula com valores de teste. Retorna a mensagem de erro ou None."""
    if not (texto or "").strip():
        return None
    try:
        _avaliar(_arvore(texto), {n: 1 for n in nomes})
    except ErroFormula as e:
        return str(e)
    return None


def substituir(texto, valores):
    """Fórmula com os nomes trocados pelos valores, para mostrar como a nota foi calculada."""
    def troca(m):
        nome = m.group(0)
        if nome in valores:
            v = valores[nome]
            return f"{float(v):g}"
        return nome
    return re.sub(r"[A-Za-z_][A-Za-z0-9_]*", troca, texto or "soma")


def gerar_codigo(nome):
    """“Vítima viva” → “vitima_viva”."""
    import unicodedata

    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_") or "parametro"
    if s[0].isdigit():
        s = "p_" + s
    if s in RESERVADOS or s.startswith("n_"):
        s = "p_" + s
    return s[:40]
