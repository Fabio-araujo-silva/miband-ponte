"""Lê pacotes de app Zepp OS (.zab / .zpk / device.zip) e separa o que vai para a pulseira.

Porte da parte de apps do ``ZeppOsFwHelper.java`` do Gadgetbridge (AGPL-3.0):

- ``.zab``: zip com ``manifest.json`` e um ou mais ``.zpk``
- ``.zpk``: zip com ``device.zip`` (vai para a pulseira) e ``app-side.zip`` (celular)
- ``device.zip``: zip com ``app.json`` + bytecode; **é este arquivo que é enviado**
"""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .cripto import crc32

TELA_MI_BAND_7 = "192x490"


@dataclass(frozen=True)
class PacoteApp:
    device_zip: bytes
    app_id: int
    nome: str
    versao: str
    tipo: str  # "app" ou "watchface"

    @property
    def crc32(self) -> int:
        return crc32(self.device_zip)


def _zip(dados: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(dados))


def _escolher_zpk(zab: zipfile.ZipFile, tela: str) -> bytes:
    manifesto = json.loads(zab.read("manifest.json").decode("utf-8-sig"))
    zpks = manifesto.get("zpks", [])
    if not zpks:
        raise ValueError("manifest.json sem zpks")
    # A zeus nova descreve a plataforma pela tela; a antiga (e o Gadgetbridge) pelo deviceSource.
    for zpk in zpks:
        for plataforma in zpk.get("platforms", []):
            if plataforma.get("screenResolution") == tela or plataforma.get("deviceSource") in range(260, 267):
                return zab.read(zpk["name"])
    if len(zpks) == 1:
        return zab.read(zpks[0]["name"])
    raise ValueError(f"nenhum zpk do .zab serve para a tela {tela}")


def ler(caminho: str | Path, tela: str = TELA_MI_BAND_7) -> PacoteApp:
    dados = Path(caminho).read_bytes()
    pacote = _zip(dados)
    nomes = set(pacote.namelist())

    if "manifest.json" in nomes:
        device_zip = _zip(_escolher_zpk(pacote, tela)).read("device.zip")
    elif "device.zip" in nomes:
        device_zip = pacote.read("device.zip")
    elif "app.json" in nomes:
        device_zip = dados
    else:
        raise ValueError("não parece um pacote de app Zepp OS (.zab, .zpk ou device.zip)")

    app = json.loads(_zip(device_zip).read("app.json").decode("utf-8-sig"))["app"]
    return PacoteApp(
        device_zip=device_zip,
        app_id=int(app["appId"]),
        nome=app.get("appName", "?"),
        versao=app.get("version", {}).get("name", "?"),
        tipo=app.get("appType", "app"),
    )
