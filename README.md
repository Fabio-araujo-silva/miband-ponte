# miband-ponte

Fazer o **PC (Windows) conversar direto com a Xiaomi Smart Band 7 por Bluetooth LE**, sem o app oficial,
e mandar dados para um **app próprio rodando na pulseira**.

```
[ PC Windows ] ──Bluetooth LE──> [ Mi Band 7 + app próprio ]
 Python (bleak)                   app Zepp OS (JS)
 faz o papel do app Zepp          usa hmBle / messaging normal
```

> Status: **pesquisa**. Nada aqui funciona ponta a ponta ainda. Acompanhe em [docs/PROTOCOLO.md](docs/PROTOCOLO.md).

## Por que isso é possível

Apps Zepp OS têm uma metade na pulseira e uma metade ("side service") que roda dentro do app Zepp do celular.
A Mi Band 7 usa o Zepp Life, que não roda side service. Mas o canal de mensagens existe no firmware, e o formato
dele já foi documentado por gente da comunidade Gadgetbridge. A ideia é o PC fazer o papel do celular.

## Estrutura

- `docs/PROTOCOLO.md`: o que sabemos do protocolo, com fontes
- `scripts/baixar-referencias.sh`: baixa os códigos de terceiros estudados para `referencias/` (fora do git)

## Créditos e licença

Boa parte do conhecimento de protocolo vem do [Gadgetbridge](https://codeberg.org/Freeyourgadget/Gadgetbridge)
(AGPL-3.0), em especial do PR [#7290](https://codeberg.org/Freeyourgadget/Gadgetbridge/pulls/7290) e da
issue [#3266](https://codeberg.org/Freeyourgadget/Gadgetbridge/issues/3266), e do app
[ha-zepp](https://github.com/ga2mer/ha-zepp). Como o código daqui é portado da lógica do Gadgetbridge,
este projeto também é **AGPL-3.0**.

Projeto independente, sem ligação com Xiaomi, Huami ou Zepp Health.
