# miband-ponte

Fazer o **PC (Windows) conversar direto com a Xiaomi Smart Band 7 por Bluetooth LE**, sem o app oficial,
e mandar dados para um **app próprio rodando na pulseira**.

```
[ PC Windows ] ──Bluetooth LE──> [ Mi Band 7 + app próprio ]
 Python (bleak)                   app Zepp OS (JS)
 faz o papel do app Zepp          usa hmBle / messaging normal
```

> Status: **protocolo pronto e conferido no PC; ainda não testado na pulseira.**
> Acompanhe em [docs/PROTOCOLO.md](docs/PROTOCOLO.md).

## Por que isso é possível

Apps Zepp OS têm uma metade na pulseira e uma metade ("side service") que roda dentro do app Zepp do celular.
A Mi Band 7 usa o Zepp Life, que não roda side service. Mas o canal de mensagens existe no firmware, e o formato
dele já foi documentado por gente da comunidade Gadgetbridge. A ideia é o PC fazer o papel do celular.

## Estrutura

- `mibandponte/`: o protocolo em Python, uma camada por módulo
  - `ecdh_b163.py`: troca de chaves (curva B-163)
  - `cripto.py`: AES-128-ECB e CRC32
  - `chunks.py`: divisão em pedaços, ack e criptografia
  - `autenticacao.py`: autenticação com a auth key (endpoint `0x0082`)
  - `mensagens_app.py`: mensagens com apps da pulseira (endpoint `0x00a0`)
- `tests/`: testes, incluindo vetores gerados pelo **Java original do Gadgetbridge**
- `ferramentas/referencia-java/`: compila as classes originais do Gadgetbridge e gera os vetores
- `docs/PROTOCOLO.md`: o que sabemos do protocolo, com fontes
- `scripts/baixar-referencias.sh`: baixa os códigos de terceiros estudados para `referencias/` (fora do git)

## Rodar os testes

```sh
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"     # no Linux/macOS: .venv/bin/pip
.venv/Scripts/python -m pytest
```

## Como garantimos que o porte está certo

Cada camada em Python é comparada **byte a byte** com o código Java original do Gadgetbridge,
rodando de verdade (não é cópia de valores de documentação):

```sh
sh scripts/baixar-referencias.sh
sh ferramentas/referencia-java/gerar-vetores.sh   # precisa de JDK 17+
```

O script compila as classes originais (`ECDH_B163`, `CryptoUtils`, `Huami2021ChunkedEncoder`,
`Huami2021ChunkedDecoder` e o `ZeppOsJsMessage` do PR #7290) sem alterá-las, roda com sementes
fixas e grava `tests/vetores/*.json`. Os testes Python precisam reproduzir todos esses bytes.

## Créditos e licença

Boa parte do conhecimento de protocolo vem do [Gadgetbridge](https://codeberg.org/Freeyourgadget/Gadgetbridge)
(AGPL-3.0), em especial do PR [#7290](https://codeberg.org/Freeyourgadget/Gadgetbridge/pulls/7290) e da
issue [#3266](https://codeberg.org/Freeyourgadget/Gadgetbridge/issues/3266), e do app
[ha-zepp](https://github.com/ga2mer/ha-zepp). Como o código daqui é portado da lógica do Gadgetbridge,
este projeto também é **AGPL-3.0**.

Projeto independente, sem ligação com Xiaomi, Huami ou Zepp Health.
