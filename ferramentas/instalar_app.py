"""Instala um app (.zab/.zpk/device.zip) na pulseira direto do PC e confere se entrou.

    .venv/Scripts/python ferramentas/instalar_app.py app-pulseira/dist/<app>.zab [-v]

Sem argumento, usa o .zab mais novo de app-pulseira/dist/.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from mibandponte import apps, config, pacote_app
from mibandponte.conexao import ErroAutenticacao, ErroConexao, SessaoZeppOS
from mibandponte.instalador import ErroInstalacao, instalar
from mibandponte.mensagens_app import ENDPOINT_APPS

RAIZ = Path(__file__).resolve().parent.parent


def _mais_novo() -> Path:
    zabs = sorted((RAIZ / "app-pulseira" / "dist").glob("*.zab"), key=lambda p: p.stat().st_mtime)
    if not zabs:
        raise SystemExit("nenhum .zab em app-pulseira/dist (rode npm run build lá)")
    return zabs[-1]


async def _apps_instalados(mb: SessaoZeppOS) -> list[apps.AppInstalado]:
    await mb.enviar(ENDPOINT_APPS, apps.pedir_lista())
    while True:
        resposta = apps.ler_resposta(await mb.receber(ENDPOINT_APPS, timeout=10))
        if resposta and resposta[0] == "lista":
            return resposta[1]


async def principal(arquivo: Path) -> int:
    pacote = pacote_app.ler(arquivo)
    print(f"pacote: {pacote.nome} {pacote.versao} (appId {pacote.app_id}, {len(pacote.device_zip)} bytes)")
    cfg = config.carregar()
    try:
        async with SessaoZeppOS(cfg.endereco, cfg.auth_key) as mb:
            await mb.listar_servicos()

            def mostrar(enviados: int, total: int) -> None:
                print(f"\r  enviando {enviados}/{total} bytes ({100 * enviados // total}%)", end="", flush=True)

            await instalar(mb, pacote, progresso=mostrar)
            print("\n✔ pulseira confirmou a instalação")

            ids = [a.app_id for a in await _apps_instalados(mb)]
            if pacote.app_id in ids:
                print(f"✔ appId {pacote.app_id} aparece na lista de apps da pulseira")
                return 0
            print(f"? appId {pacote.app_id} não apareceu na lista ({len(ids)} apps)")
            return 1
    except (ErroConexao, ErroAutenticacao, ErroInstalacao) as e:
        print(f"\n✘ {e}")
        return 2


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("arquivo", nargs="?", type=Path)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("bleak").setLevel(logging.INFO)
    sys.exit(asyncio.run(principal(args.arquivo or _mais_novo())))
