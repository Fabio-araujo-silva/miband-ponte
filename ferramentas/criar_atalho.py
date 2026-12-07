"""Cria o atalho "Ponte (Mi Band)" na área de trabalho e registra o endereço miband-ponte://
(o botão "Ligar o conector" de https://miband-fabio-araujo.vercel.app usa ele).

    .venv/Scripts/python ferramentas/criar_atalho.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mibandponte.atalhos import criar_atalho_area_de_trabalho, registrar_protocolo  # noqa: E402

print(f"atalho criado: {criar_atalho_area_de_trabalho()}")
registrar_protocolo()
print("endereço miband-ponte:// registrado (botão 'Ligar o conector' do site)")
