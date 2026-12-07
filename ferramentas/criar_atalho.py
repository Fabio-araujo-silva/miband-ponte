"""Cria o atalho "Ponte (Mi Band)" na área de trabalho.

    .venv/Scripts/python ferramentas/criar_atalho.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mibandponte.atalhos import criar_atalho_area_de_trabalho  # noqa: E402

print(f"atalho criado: {criar_atalho_area_de_trabalho()}")
