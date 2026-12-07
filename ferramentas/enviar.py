"""Manda texto do PC para o app "Ponte" na pulseira e confere que ele recebeu.

    .venv/Scripts/python ferramentas/enviar.py "Olá, pulso!"
    .venv/Scripts/python ferramentas/enviar.py "12 dias seguidos" --titulo "Ofensiva 🔥"
    .venv/Scripts/python ferramentas/enviar.py --ficar          # cada linha digitada vira uma mensagem
    .venv/Scripts/python ferramentas/enviar.py --arquivo exemplos/latex-20-linhas.tex --latex

Se o serviço (ferramentas/servico.py) estiver rodando, manda por ele: é instantâneo e, com o
app fechado, a mensagem fica guardada e aparece quando você abrir o app. Sem o serviço, conecta
direto e espera até --espera segundos você abrir o app.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from mibandponte import config, servico
from mibandponte.conexao import ErroAutenticacao, ErroConexao, SessaoZeppOS
from mibandponte.latex import converter
from mibandponte.ponte import APP_ID_PONTE, Ponte


async def entregar(ponte: Ponte, texto: str, titulo: str | None) -> bool:
    await ponte.enviar_texto(texto, titulo)
    resposta = await ponte.esperar_resposta(timeout=6)
    if resposta is None:
        return False
    print(f"✔ entregue (a pulseira respondeu {resposta.decode('utf-8', 'replace')!r})")
    return True


async def principal(args) -> int:
    cfg = config.carregar()
    try:
        async with SessaoZeppOS(cfg.endereco, cfg.auth_key) as mb:
            await mb.listar_servicos()
            ponte = Ponte(mb, args.app_id)
            await ponte.anunciar()

            if args.ficar:
                print("conectado. Abra o app Ponte na pulseira; digite mensagens (Ctrl+Z/Ctrl+D sai).")
                loop = asyncio.get_running_loop()
                while True:
                    linha = await loop.run_in_executor(None, sys.stdin.readline)
                    if not linha:
                        return 0
                    texto = converter(linha.strip()) if args.latex else linha.strip()
                    if texto and not await entregar(ponte, texto, args.titulo):
                        print("… sem confirmação: o app Ponte está aberto na pulseira?")

            if await entregar(ponte, args.texto, args.titulo):
                return 0
            print(f"… o app Ponte não está aberto. Abra ele na pulseira (esperando até {args.espera:.0f} s)")
            if not await ponte.esperar_app(args.espera):
                print("✘ o app não abriu a tempo")
                return 1
            print("✔ app aberto")
            return 0 if await entregar(ponte, args.texto, args.titulo) else 1
    except (ErroConexao, ErroAutenticacao) as e:
        print(f"✘ {e}")
        return 2


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("texto", nargs="?", default="Olá do PC!")
    p.add_argument("--titulo")
    p.add_argument("--arquivo", help="manda o conteúdo deste arquivo de texto")
    p.add_argument("--latex", action="store_true", help="converte LaTeX para símbolos Unicode antes de mandar")
    p.add_argument("--ficar", action="store_true", help="fica conectado mandando cada linha digitada")
    p.add_argument("--espera", type=float, default=120, help="segundos esperando o app abrir")
    p.add_argument("--app-id", type=int, default=APP_ID_PONTE)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    if args.arquivo:
        args.texto = open(args.arquivo, encoding="utf-8").read().strip()
    if args.latex:
        args.texto = converter(args.texto)
    if not args.ficar:
        r = servico.chamar("/mensagem", {"texto": args.texto, "titulo": args.titulo})
        if r is not None:
            if r.get("entregue"):
                print(f"✔ entregue pelo serviço ({r['resposta']!r}, {r['ms']} ms)")
            else:
                print(f"… {r.get('motivo') or r.get('erro')}")
            sys.exit(0 if r.get("entregue") else 1)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("bleak").setLevel(logging.INFO)
    sys.exit(asyncio.run(principal(args)))
