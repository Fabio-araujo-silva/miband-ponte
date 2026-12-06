# Protocolo: o que já sabemos

## Pulseira

- **Xiaomi Smart Band 7**, sistema **Zepp OS** (API 1.0), tela 192×490
- Anuncia por BLE o nome `Xiaomi Smart Band 7 XXXX`, fabricante Huami (company ID `0x0157`), serviço `FEE0`
- Enquanto conectada ao celular, **para de se anunciar** (não aparece pro PC)
- Exige **chave de autenticação** (auth key) da conta Zepp Life

## Canal de mensagens dos apps (endpoint `0x00a0`)

Fontes: `ZeppOsAppsService.java` (Gadgetbridge master, `CMD_JS = 0x01` "not implemented"),
`ZeppOsJsMessage.java` do PR #7290, `shared/message.js` do ha-zepp.

Payload do endpoint `0x00a0` do protocolo Zepp OS:

| offset | tam | campo | valor |
|---|---|---|---|
| 0 | 1 | flag | `0x01` (APP), o mesmo byte que o Gadgetbridge chama de `CMD_JS` |
| 1 | 1 | version | `1` |
| 2 | 2 | type (LE) | 1 SHAKE, 2 CLOSE, 3 HEART, 4 DATA, 5 DATA_WITH_SYSTEM_TOOL, 6 LOG |
| 4 | 2 | port1 (LE) | porta do app na pulseira (ex.: 20) |
| 6 | 2 | port2 (LE) | porta do lado "celular": o PR usa `1004` |
| 8 | 4 | appId (LE) | id do app (`app.json`) |
| 12 | 4 | extra | `0` |
| 16 | … | corpo | bytes livres do app |

Conversa:
1. O app na pulseira chama `hmBle.createConnect(...)` e manda **SHAKE** (type 1).
2. O lado "celular" responde SHAKE com `port2 = 1004`.
3. Depois, **DATA** (type 4) nos dois sentidos. Como escrevemos o app da pulseira, o corpo é nosso (ex.: JSON).

## Transporte Zepp OS ("Huami 2021"), por baixo dos endpoints

Fontes no Gadgetbridge: `InitOperation2021.java`, `Huami2021ChunkedEncoder.java`, `Huami2021ChunkedDecoder.java`,
`ZeppOsSupport.java`, `ZeppOsServicesService.java`, `AbstractZeppOsService.java`, `util/ECDH_B163.java`,
`util/CryptoUtils.java`, `devices/huami/HuamiService.java`.

**Características BLE** (serviço `FEE0`):
- escrita: `00000016-0000-3512-2118-0009af100700`
- leitura/notificação: `00000017-0000-3512-2118-0009af100700`
- MTU pedido: 247

**Pedaço (chunk)**, com cabeçalho estendido (Zepp OS):

```
[0x03][flags][0x00][handle][count] (+ no 1º pedaço: [tamanho total u32 LE][endpoint u16 LE]) + dados
flags: 0x01 primeiro · 0x02 último · 0x04 pede ack · 0x08 criptografado
ack de volta: [0x04][0x00][handle][0x01][count]   (escrito na característica 0x0017)
```

**Autenticação** (endpoint `0x0082`, sem criptografia):
1. PC gera par de chaves ECDH na curva **B-163** (porte do tiny-ECDH: privada 24 bytes, pública 48)
   e manda `04 02 00 02` + pública(48).
2. Pulseira responde `10 04 01` + aleatório(16) + pública dela(48).
3. `compartilhado = ECDH(privada, pública da pulseira)`.
   `seq_inicial = compartilhado[0..3]` (u32 LE).
   `chave_sessao[i] = compartilhado[8+i] XOR auth_key[i]` (16 bytes).
4. PC manda `05` + AES-ECB(aleatório, auth_key) + AES-ECB(aleatório, chave_sessao).
5. Pulseira responde `10 05 01` = sucesso (`10 05 25` = chave errada).

**Criptografia de um envio** (quando o endpoint é criptografado):
- `chave_msg[i] = chave_sessao[i] XOR handle`
- texto = dados + seq(u32 LE, depois seq++) + CRC32(dados+seq)(u32 LE), completado com zeros até múltiplo de 16
- AES-ECB sem padding; o campo "tamanho total" leva o tamanho **original** dos dados.

**Quais endpoints são criptografados:** depois da autenticação, mandar `03` no endpoint `0x0000`.
A pulseira responde `04` + quantidade(u16) + lista de [endpoint(u16) + criptografado(u8)].

## A descobrir / validar

- Se a Mi Band 7 (Zepp OS 1.0, FW 2.x) aceita tudo isso igual aos relógios mais novos.
- Se o endpoint `0x00a0` dela vem marcado como criptografado ou não.
- O mínimo de inicialização que a pulseira exige depois da autenticação antes de aceitar mensagens de app.
