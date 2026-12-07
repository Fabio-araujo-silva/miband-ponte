"""Atalhos do Windows: área de trabalho e "iniciar com o Windows" (pasta Inicializar)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOME = "Ponte (Mi Band)"
ICONE = RAIZ / "ferramentas" / "ponte.ico"


def _pythonw() -> Path:
    exe = Path(sys.executable)
    candidato = exe.with_name("pythonw.exe")
    return candidato if candidato.exists() else exe


def _ps(texto: str) -> str:
    return "'" + str(texto).replace("'", "''") + "'"


def criar_atalho(lnk: Path, alvo: Path, argumentos: str = "", pasta: Path | None = None,
                 icone: Path | None = None, descricao: str = "") -> None:
    comando = (
        f"$a = (New-Object -ComObject WScript.Shell).CreateShortcut({_ps(lnk)}); "
        f"$a.TargetPath = {_ps(alvo)}; $a.Arguments = {_ps(argumentos)}; "
        f"$a.WorkingDirectory = {_ps(pasta or RAIZ)}; $a.Description = {_ps(descricao)}; "
        + (f"$a.IconLocation = {_ps(icone)}; " if icone and icone.exists() else "")
        + "$a.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
                   check=True, capture_output=True)


def area_de_trabalho() -> Path:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        "[Environment]::GetFolderPath('Desktop')"], check=True, capture_output=True, text=True)
    return Path(r.stdout.strip())


def pasta_inicializar() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def criar_atalho_area_de_trabalho() -> Path:
    lnk = area_de_trabalho() / f"{NOME}.lnk"
    criar_atalho(lnk, _pythonw(), f'"{RAIZ / "ferramentas" / "abrir.py"}"', icone=ICONE,
                 descricao="Liga o serviço da Mi Band e abre a interface")
    return lnk


PROTOCOLO = "miband-ponte"


def registrar_protocolo() -> None:
    """Registra miband-ponte:// para o usuário atual: o botão "Ligar o conector" do site
    abre ferramentas/abrir.py --sem-navegador (liga o serviço sem janela)."""
    import winreg

    comando = f'"{_pythonw()}" "{RAIZ / "ferramentas" / "abrir.py"}" --sem-navegador "%1"'
    base = rf"Software\Classes\{PROTOCOLO}"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:miband-ponte")
        winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\DefaultIcon") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, str(ICONE))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, comando)


def iniciar_com_windows(ligar: bool) -> None:
    """Liga/desliga o serviço no login do Windows (sem janela, sem abrir o navegador)."""
    lnk = pasta_inicializar() / f"{NOME}.lnk"
    if ligar:
        criar_atalho(lnk, _pythonw(), f'"{RAIZ / "ferramentas" / "servico.py"}"', icone=ICONE,
                     descricao="Serviço da Mi Band (miband-ponte)")
    elif lnk.exists():
        lnk.unlink()
