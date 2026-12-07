"""Lê a configuração local (``.env`` na raiz do projeto, fora do git)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .autenticacao import ler_auth_key

RAIZ = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    endereco: str
    auth_key: bytes


def carregar(arquivo: Path | None = None) -> Config:
    """Variáveis de ambiente têm prioridade sobre o arquivo ``.env``."""
    valores: dict[str, str] = {}
    caminho = arquivo or RAIZ / ".env"
    if caminho.exists():
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                chave, valor = linha.split("=", 1)
                valores[chave.strip()] = valor.strip()
    valores.update({k: v for k, v in os.environ.items() if k.startswith("MIBAND_")})

    faltando = [k for k in ("MIBAND_AUTH_KEY", "MIBAND_ENDERECO") if not valores.get(k)]
    if faltando:
        raise SystemExit(f"faltam {', '.join(faltando)} no .env (veja docs/AUTH-KEY.md)")
    return Config(endereco=valores["MIBAND_ENDERECO"], auth_key=ler_auth_key(valores["MIBAND_AUTH_KEY"]))
