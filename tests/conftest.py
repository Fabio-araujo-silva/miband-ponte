import json
from pathlib import Path

import pytest

VETORES = Path(__file__).parent / "vetores"


def carregar_vetores(nome: str):
    """Lê tests/vetores/<nome>.json, gerado pelo Java original do Gadgetbridge."""
    return json.loads((VETORES / f"{nome}.json").read_text(encoding="utf-8"))


def b(valor):
    """hex -> bytes, preservando None."""
    return None if valor is None else bytes.fromhex(valor)


@pytest.fixture
def vetores():
    return carregar_vetores
