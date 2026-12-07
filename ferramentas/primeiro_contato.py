"""Primeiro contato com a pulseira: conecta, autentica e só LÊ informações.

Não muda nenhuma configuração da pulseira. Uso:

    .venv/Scripts/python ferramentas/primeiro_contato.py [-v]

Antes, desligue o Bluetooth do celular (a pulseira some enquanto está conectada nele).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from mibandponte import apps, config
from mibandponte.conexao import ErroAutenticacao, ErroConexao, SessaoZeppOS
from mibandponte.mensagens_app import ENDPOINT_APPS


async def principal() -> int:
    cfg = config.carregar()
    try:
        async with SessaoZeppOS(cfg.endereco, cfg.auth_key) as mb:
            print("✔ conectado e autenticado")

            lista = await mb.listar_servicos()
            print(f"✔ {len(lista)} endpoints:")
            for ep, cripto in sorted(lista.items()):
                print(f"   0x{ep:04x}  {'AES' if cripto else '   '}")

            if ENDPOINT_APPS not in lista:
                print("✘ a pulseira não anunciou o endpoint de apps 0x00a0")
                return 1

            await mb.enviar(ENDPOINT_APPS, apps.pedir_nivel_api())
            await mb.enviar(ENDPOINT_APPS, apps.pedir_lista())
            for _ in range(2):
                try:
                    resposta = apps.ler_resposta(await mb.receber(ENDPOINT_APPS, timeout=8))
                except asyncio.TimeoutError:
                    print("… sem resposta do endpoint de apps")
                    break
                if resposta and resposta[0] == "nivel_api":
                    print(f"✔ nível de API dos apps: {resposta[1]}")
                elif resposta and resposta[0] == "lista":
                    print(f"✔ {len(resposta[1])} apps instalados:")
                    for app in resposta[1]:
                        print(f"   id {app.app_id} (0x{app.app_id:x})  versão {app.versao}")
                else:
                    print(f"? resposta de apps: {resposta}")
    except ErroConexao as e:
        print(f"✘ {e}")
        return 2
    except ErroAutenticacao as e:
        print(f"✘ autenticação: {e}")
        return 3
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("-v", "--verbose", action="store_true", help="mostra os bytes trocados")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("bleak").setLevel(logging.INFO)
    sys.exit(asyncio.run(principal()))
