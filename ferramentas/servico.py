"""Deixa o PC ligado à pulseira o tempo todo (reconecta sozinho) e aceita mensagens em 127.0.0.1:4950.

    .venv/Scripts/python ferramentas/servico.py

Com ele rodando, ferramentas/enviar.py e ferramentas/mensagens_teste.py mandam pela API
em vez de abrir outra conexão (a pulseira só aceita um PC/celular por vez).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from mibandponte import config
from mibandponte.servico import PORTA_PADRAO, Servico

RAIZ = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--porta", type=int, default=PORTA_PADRAO)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("bleak").setLevel(logging.WARNING)
    cfg = config.carregar()
    servico = Servico(cfg.endereco, cfg.auth_key, porta=args.porta, arquivo_estado=RAIZ / "dados" / "ultima.json")
    try:
        asyncio.run(servico.rodar())
    except KeyboardInterrupt:
        pass
