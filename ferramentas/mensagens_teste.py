"""Roteiro de mensagens de teste para o app Ponte: texto curto, acentos, texto longo e LaTeX.

    .venv/Scripts/python ferramentas/mensagens_teste.py [--pausa 8]

Usa o serviço (ferramentas/servico.py) se ele estiver rodando; senão conecta direto.
Abra o app Ponte na pulseira (o roteiro espera). Cada mensagem fica --pausa segundos na tela;
a última (20 linhas de LaTeX convertidas para Unicode) fica para você rolar.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path

from mibandponte import config, servico
from mibandponte.conexao import ErroAutenticacao, ErroConexao, SessaoZeppOS
from mibandponte.latex import converter
from mibandponte.ponte import Ponte

RAIZ = Path(__file__).resolve().parent.parent
LATEX = (RAIZ / "exemplos" / "latex-20-linhas.tex").read_text(encoding="utf-8").strip()

ROTEIRO = [
    ("Teste 1/5", "Mensagem curta do PC."),
    ("Teste 2/5 · acentos", "ação, coração, pão\nñ ü ç ß\n中文 · 日本語\n🔥 ✅ 🎉"),
    ("Teste 3/5 · linhas longas",
     "Esta linha é bem comprida para ver se a quebra automática funciona na tela estreita da Mi Band 7.\n"
     "Curta.\n"
     "Outra linha longa: o protocolo Zepp OS divide a mensagem em pedaços e a pulseira junta tudo de novo."),
    ("Teste 4/5 · LaTeX cru", LATEX),
    ("Teste 5/5 · LaTeX → Unicode", converter(LATEX)),
]


def pelo_servico(pausa: float, espera: float) -> int:
    inicio = time.monotonic()
    while not (servico.chamar("/estado") or {}).get("app_aberto"):
        if time.monotonic() - inicio > espera:
            print("✘ o app não abriu a tempo")
            return 1
        print("esperando o app Ponte abrir na pulseira...", flush=True)
        time.sleep(3)
    falhas = 0
    for i, (titulo, texto) in enumerate(ROTEIRO):
        r = servico.chamar("/mensagem", {"texto": texto, "titulo": titulo})
        bytes_ = len(texto.encode())
        if r.get("entregue"):
            print(f"✔ {titulo}: {bytes_} bytes, {r['resposta']!r}, {r['ms']} ms", flush=True)
        else:
            falhas += 1
            print(f"✘ {titulo}: {r.get('motivo')}", flush=True)
        if i < len(ROTEIRO) - 1:
            time.sleep(pausa)
    return 1 if falhas else 0


async def principal(pausa: float, espera: float) -> int:
    cfg = config.carregar()
    try:
        async with SessaoZeppOS(cfg.endereco, cfg.auth_key) as mb:
            await mb.listar_servicos()
            ponte = Ponte(mb)
            await ponte.anunciar()
            print(f"conectado. Abra o app Ponte na pulseira (esperando até {espera:.0f} s)...", flush=True)
            if not await ponte.esperar_app(espera):
                # o app pode já estar aberto: ele só se manifesta quando recebe algo
                await ponte.enviar_texto("PC chegou", titulo="Ponte")
                if await ponte.esperar_resposta(5) is None:
                    print("✘ o app não abriu a tempo")
                    return 1
            falhas = 0
            for i, (titulo, texto) in enumerate(ROTEIRO):
                inicio = time.perf_counter()
                await ponte.enviar_texto(texto, titulo)
                resposta = await ponte.esperar_resposta(10)
                ms = (time.perf_counter() - inicio) * 1000
                bytes_ = len(texto.encode())
                if resposta is None:
                    falhas += 1
                    print(f"✘ {titulo}: sem confirmação ({bytes_} bytes)", flush=True)
                else:
                    print(f"✔ {titulo}: {bytes_} bytes, {resposta.decode()!r}, {ms:.0f} ms", flush=True)
                if i < len(ROTEIRO) - 1:
                    await asyncio.sleep(pausa)
            return 1 if falhas else 0
    except (ErroConexao, ErroAutenticacao) as e:
        print(f"✘ {e}")
        return 2


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--pausa", type=float, default=8)
    p.add_argument("--espera", type=float, default=600)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING, format="%(asctime)s %(message)s")
    if servico.chamar("/estado") is not None:
        sys.exit(pelo_servico(args.pausa, args.espera))
    sys.exit(asyncio.run(principal(args.pausa, args.espera)))
