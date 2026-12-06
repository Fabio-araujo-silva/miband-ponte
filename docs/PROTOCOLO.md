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

## A descobrir

- Transporte Zepp OS por baixo do endpoint: autenticação com a chave, criptografia, divisão em pedaços
  (chunks), características BLE usadas. Está no Gadgetbridge (`ZeppOsAuthenticationService`,
  `ZeppOsBtleSupport` e afins).
- Confirmar tudo isso numa Mi Band 7 real (o PR #7290 foi testado num Bip Max).
