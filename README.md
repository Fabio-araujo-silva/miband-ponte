# miband-ponte

Fazer o **PC (Windows) conversar direto com a Xiaomi Smart Band 7 por Bluetooth LE**, sem o app oficial,
e mandar dados para um **app próprio rodando na pulseira**.

```
[ PC Windows ] ──Bluetooth LE──> [ Mi Band 7 + app próprio ]
 Python (bleak)                   app Zepp OS (JS)
 faz o papel do app Zepp          usa hmBle / messaging normal
```

> Status (07/12/2026), testado numa Mi Band 7 real (firmware 2.2.0.1), **sem celular**:
> ✅ conectar e autenticar pelo Windows · ✅ listar endpoints e apps · ✅ **instalar um app próprio direto do PC**
> · ✅ **mensagens PC ↔ app**: o app abriu o canal, o PC respondeu, o texto apareceu e o app devolveu `ok:1:92`.
> Detalhes em [docs/PROTOCOLO.md](docs/PROTOCOLO.md).

## Usar

**Pelo site:** <https://miband-fabio-araujo.vercel.app> é o mesmo painel, publicado. Ele comanda o
conector do seu PC (`127.0.0.1:4950`), que só aceita ordens desse site e do próprio PC; se o conector
estiver desligado, o botão **Ligar o conector** abre ele (endereço `miband-ponte://`, registrado pelo
`criar_atalho.py`). Na primeira vez o navegador pergunta se o site pode acessar a rede local: permita.

**Jeito fácil:** rode uma vez `.venv/Scripts/python ferramentas/criar_atalho.py` e depois use o atalho
**Ponte (Mi Band)** da área de trabalho. Ele liga o serviço (sem janela) e abre a interface em
<http://127.0.0.1:4950>: procurar/conectar a pulseira, mandar texto ou LaTeX com prévia da tela,
configurações (tela sempre acesa, brilho, vibração, letra, iniciar com o Windows), histórico e registro.

Pela linha de comando:

```sh
# 1. auth key e endereço da pulseira no .env (veja docs/AUTH-KEY.md)
# 2. desligue o Bluetooth do celular (a pulseira some enquanto está conectada nele)

.venv/Scripts/python ferramentas/primeiro_contato.py         # conecta, autentica e lista endpoints/apps
(cd app-pulseira && npm install && npm run build)            # compila o app "Ponte"
.venv/Scripts/python ferramentas/instalar_app.py             # instala o .zab mais novo na pulseira
.venv/Scripts/python ferramentas/servico.py                 # fica ligado à pulseira (reconecta sozinho)
.venv/Scripts/python ferramentas/enviar.py "oi" --titulo "PC" # manda texto (pelo serviço, se ele estiver de pé)
.venv/Scripts/python ferramentas/enviar.py --arquivo exemplos/latex-20-linhas.tex --latex --titulo "Cálculo"
.venv/Scripts/python ferramentas/mensagens_teste.py          # roteiro de teste: acentos, linhas longas, LaTeX
```

Para usar todo dia sem a conexão cair nem a chave mudar, veja [docs/ESTABILIDADE.md](docs/ESTABILIDADE.md).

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
  - `servicos.py`: lista de endpoints e quais são criptografados (`0x0000`)
  - `mensagens_app.py`: mensagens com apps da pulseira (endpoint `0x00a0`)
  - `apps.py`: lista de apps instalados (`0x00a0`, byte `0x02`)
  - `conexao.py`: sessão Bluetooth LE com bleak (conecta, autentica, envia/recebe por endpoint)
  - `pacote_app.py` + `instalador.py`: instala `.zab` na pulseira (características `0x1531`/`0x1532`)
  - `ponte.py`: o PC como "side service" de um app (SHAKE, DATA, respostas)
  - `servico.py`: serviço residente (reconexão, configurações, última mensagem, API e interface em 127.0.0.1:4950)
  - `web/index.html`: a interface web
  - `atalhos.py`: atalho na área de trabalho e iniciar com o Windows
  - `latex.py`: LaTeX → texto Unicode (∫, ∑, x², aₙ...) para a tela da pulseira
  - `config.py`: lê o `.env`
- `app-pulseira/`: o app "Ponte" para a pulseira (Zepp OS 1.0, JS), que mostra o que o PC manda
- `ferramentas/`: scripts de linha de comando (primeiro contato, instalar app, enviar)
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
