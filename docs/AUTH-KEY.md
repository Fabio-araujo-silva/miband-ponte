# Como pegar a auth key da Mi Band 7

A pulseira só conversa com quem conhece a **auth key** (16 bytes, 32 dígitos hex). Ela fica nos
servidores da Zepp depois que a pulseira é pareada no **Zepp Life** (ou no Zepp).

> ⚠️ Depois de pegar a chave, **não desparear a pulseira no Zepp Life**: um novo pareamento gera outra chave.

## Conta com e-mail e senha

Use o [huami-token](https://codeberg.org/argrento/huami-token):
`huami-token --method amazfit --email ... --password ... --bt_keys`.

## Conta com login pelo Google (ou outro login social)

O huami-token não aceita login social. O que funcionou (método "On a computer" da
[documentação do Gadgetbridge](https://gadgetbridge.org/basics/pairing/huami-xiaomi-server/)),
testado com Zepp Life + Mi Band 7 (firmware 2.2.0.1):

1. Entrar em https://watchface.zepp.com com a mesma conta do Zepp Life (botão do Google).
2. No console do navegador (F12), rodar o trecho da documentação do Gadgetbridge. Ele lê o token
   do cookie `hm-user-login-info` e consulta `https://api-mifit-us3.zepp.com/users/<user_id>/devices`.
3. Na resposta, cada aparelho tem `additionalInfo` (um JSON em texto) com o campo `auth_key`.

O servidor `api-mifit-us3.zepp.com` funcionou para uma conta do Brasil.

## Onde guardar

Num arquivo `.env` na raiz do projeto (já está no `.gitignore`):

```
MIBAND_AUTH_KEY=<32 dígitos hex>
MIBAND_ENDERECO=<endereço Bluetooth da pulseira, ex. AA:BB:CC:DD:EE:FF>
```
