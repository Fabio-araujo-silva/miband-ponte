"""Lançador do atalho: liga o serviço (se ainda não estiver de pé) e abre a interface no navegador.

Roda com pythonw (sem janela). O registro do serviço fica em dados/servico.log.
Com --sem-navegador (usado pelo botão "Ligar o conector" do site, via miband-ponte://) só liga o serviço.
"""

from __future__ import annotations

import subprocess
import sys
import time
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from mibandponte.servico import PORTA_PADRAO, chamar  # noqa: E402

if chamar("/estado", timeout=2) is None:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen(
        [str(pythonw if pythonw.exists() else sys.executable), str(RAIZ / "ferramentas" / "servico.py")],
        cwd=RAIZ, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0),
        close_fds=True,
    )
    for _ in range(40):
        time.sleep(0.25)
        if chamar("/estado", timeout=1) is not None:
            break

if "--sem-navegador" not in sys.argv:
    webbrowser.open(f"http://127.0.0.1:{PORTA_PADRAO}/")
