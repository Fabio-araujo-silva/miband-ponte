from mibandponte import apps


def test_pedidos_tem_16_bytes_como_no_original():
    assert apps.pedir_lista() == bytes([0x02, 0x01, 0x01, 0x00]) + bytes(12)
    assert apps.pedir_nivel_api() == bytes([0x02, 0x01, 0x05]) + bytes(13)


def test_le_lista_de_apps():
    payload = bytes([0x02, 0x00, 0x01]) + bytes(13) + b"5f859-1.0.2;3d1d2-2.0;\x00lixo"
    tipo, lista = apps.ler_resposta(payload)
    assert tipo == "lista"
    assert lista == [apps.AppInstalado(0x5F859, "1.0.2"), apps.AppInstalado(0x3D1D2, "2.0")]


def test_le_nivel_api():
    payload = bytes([0x02, 0x00, 0x05]) + bytes(14) + bytes([100])
    assert apps.ler_resposta(payload) == ("nivel_api", 100)


def test_ignora_mensagens_js_e_saidas():
    assert apps.ler_resposta(bytes([0x01, 0x01, 0x01, 0x00])) is None
    assert apps.ler_resposta(apps.pedir_lista()) is None
