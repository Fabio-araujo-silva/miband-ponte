import io
import json
import zipfile

import pytest

from mibandponte import pacote_app


def _zip(arquivos: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, dados in arquivos.items():
            z.writestr(nome, dados)
    return buf.getvalue()


APP_JSON = json.dumps({"app": {"appId": 1207262, "appName": "Ponte", "appType": "app", "version": {"name": "0.1.0"}}}).encode()
DEVICE_ZIP = _zip({"app.json": APP_JSON, "app.bin": b"\x00bytecode"})
ZPK = _zip({"device.zip": DEVICE_ZIP, "app-side.zip": b"PK"})


def _zab(plataformas):
    manifesto = {"zpks": [{"name": "x.zpk", "platforms": plataformas}]}
    return _zip({"manifest.json": json.dumps(manifesto).encode(), "x.zpk": ZPK})


@pytest.mark.parametrize("plataformas", [
    [{"screenType": "bar", "screenResolution": "192x490"}],   # formato da zeus atual
    [{"name": "l66_1", "deviceSource": 262}],                  # formato antigo / Gadgetbridge
])
def test_le_zab(tmp_path, plataformas):
    arquivo = tmp_path / "app.zab"
    arquivo.write_bytes(_zab(plataformas))
    pacote = pacote_app.ler(arquivo)
    assert pacote.device_zip == DEVICE_ZIP
    assert (pacote.app_id, pacote.nome, pacote.versao, pacote.tipo) == (1207262, "Ponte", "0.1.0", "app")


def test_le_zpk_e_device_zip(tmp_path):
    (tmp_path / "a.zpk").write_bytes(ZPK)
    (tmp_path / "device.zip").write_bytes(DEVICE_ZIP)
    assert pacote_app.ler(tmp_path / "a.zpk").device_zip == DEVICE_ZIP
    assert pacote_app.ler(tmp_path / "device.zip").device_zip == DEVICE_ZIP


def test_recusa_zab_de_outro_aparelho(tmp_path):
    arquivo = tmp_path / "app.zab"
    manifesto = {"zpks": [{"name": "a.zpk", "platforms": [{"screenResolution": "480x480"}]},
                          {"name": "b.zpk", "platforms": [{"screenResolution": "390x450"}]}]}
    arquivo.write_bytes(_zip({"manifest.json": json.dumps(manifesto).encode(), "a.zpk": ZPK, "b.zpk": ZPK}))
    with pytest.raises(ValueError):
        pacote_app.ler(arquivo)
