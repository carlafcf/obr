"""Estados e municípios do Brasil (dados do IBGE, arquivo eventos/dados/municipios.json)."""
import json
import unicodedata
from functools import lru_cache
from pathlib import Path

UFS = [
    ("AC", "Acre"), ("AL", "Alagoas"), ("AP", "Amapá"), ("AM", "Amazonas"), ("BA", "Bahia"),
    ("CE", "Ceará"), ("DF", "Distrito Federal"), ("ES", "Espírito Santo"), ("GO", "Goiás"),
    ("MA", "Maranhão"), ("MT", "Mato Grosso"), ("MS", "Mato Grosso do Sul"), ("MG", "Minas Gerais"),
    ("PA", "Pará"), ("PB", "Paraíba"), ("PR", "Paraná"), ("PE", "Pernambuco"), ("PI", "Piauí"),
    ("RJ", "Rio de Janeiro"), ("RN", "Rio Grande do Norte"), ("RS", "Rio Grande do Sul"),
    ("RO", "Rondônia"), ("RR", "Roraima"), ("SC", "Santa Catarina"), ("SP", "São Paulo"),
    ("SE", "Sergipe"), ("TO", "Tocantins"),
]
UF_CHOICES = [(sigla, f"{sigla} – {nome}") for sigla, nome in UFS]


@lru_cache(maxsize=1)
def _todos():
    with open(Path(__file__).parent / "dados" / "municipios.json", encoding="utf-8") as f:
        return json.load(f)


def cidades(uf):
    return _todos().get(uf, [])


def _chave(texto):
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower().strip()


def cidade_oficial(uf, nome):
    """Retorna o nome oficial da cidade (com acentos corretos) ou None se não pertencer à UF."""
    alvo = _chave(nome or "")
    return next((c for c in cidades(uf) if _chave(c) == alvo), None)
