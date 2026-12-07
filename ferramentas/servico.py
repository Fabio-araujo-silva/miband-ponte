"""Liga o serviço: mantém o PC ligado à pulseira e serve a interface em http://127.0.0.1:4950.

    .venv/Scripts/python ferramentas/servico.py

O atalho "Ponte (Mi Band)" da área de trabalho faz isso sem janela e abre a interface.
Configurações em dados/config.json, registro em dados/servico.log.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from mibandponte import atalhos, config  # noqa: E402
from mibandponte.servico import PORTA_PADRAO, Servico  # noqa: E402

DADOS = RAIZ / "dados"

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--porta", type=int, default=PORTA_PADRAO)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    DADOS.mkdir(exist_ok=True)
    saidas: list[logging.Handler] = [logging.FileHandler(DADOS / "servico.log", encoding="utf-8")]
    if sys.stderr is not None:  # com pythonw não há console
        saidas.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, handlers=saidas,
                        format="%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    logging.getLogger("bleak").setLevel(logging.WARNING)

    cfg = config.carregar(RAIZ / ".env")
    servico = Servico(cfg.endereco, cfg.auth_key, porta=args.porta,
                      arquivo_estado=DADOS / "ultima.json", arquivo_config=DADOS / "config.json",
                      ao_mudar_inicializacao=atalhos.iniciar_com_windows)
    try:
        asyncio.run(servico.rodar())
    except KeyboardInterrupt:
        pass
    except OSError as e:
        logging.error("não deu para abrir a porta %d (o serviço já está rodando?): %s", args.porta, e)
        sys.exit(1)
