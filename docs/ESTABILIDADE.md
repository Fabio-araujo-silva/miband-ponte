# Uso estável no dia a dia

## Depois de desligar e ligar o PC

1. Clique no atalho **Ponte (Mi Band)** da área de trabalho (ou marque **Iniciar com o Windows** na
   interface, e o serviço já sobe sozinho no login).
2. O serviço conecta sozinho. Se não conectar, use **Procurar pulseiras** e **Conectar** na interface.
3. Abra o app **Ponte** na pulseira: a última mensagem e as configurações chegam sozinhas.

Nada disso mexe na auth key.

## As chaves podem trocar?

Existem duas chaves, e nenhuma delas dá trabalho no uso normal:

| Chave | Muda quando | O que fazer |
|---|---|---|
| **auth key** (a do `.env`) | só se a pulseira for **resetada de fábrica** ou **pareada de novo** (no Zepp Life ou em outro app) | nada. Conectar, desconectar, a tela apagar ou o Bluetooth cair **não** mudam a chave |
| **chave de sessão** | a cada conexão, de propósito (ECDH) | nada: é gerada sozinha a cada conexão |

Para não perder a auth key: **não desparear a pulseira no Zepp Life, não resetar a pulseira e não
parear com outro app**. Se um dia ela mudar, o serviço para e avisa ("a pulseira recusou a auth key")
em vez de ficar tentando; basta pegar a chave nova como em [AUTH-KEY.md](AUTH-KEY.md).

## A tela apaga e o app fecha

Desde a versão 0.3.0 o app usa `hmApp.setScreenKeep(true)`: quando a tela apaga, o app continua
aberto, com o canal com o PC vivo. Ao levantar o pulso, ele ainda está lá. Outras proteções:

- a última mensagem fica guardada na pulseira e aparece ao abrir o app, mesmo sem o PC;
- o serviço do PC reenvia a última mensagem toda vez que o app abre;
- a tela fica acesa pelo tempo escolhido nas configurações (padrão 120 s); com **Nunca apagar a tela**
  ligado, o app renova o tempo a cada 30 s enquanto estiver aberto (gasta bem mais bateria).

## A conexão Bluetooth cai

Rode o serviço residente em vez de conectar a cada mensagem:

```sh
.venv/Scripts/python ferramentas/servico.py
```

Ele reconecta sozinho (espera crescente até 60 s) e guarda a mensagem quando a pulseira está fora
de alcance. Os outros comandos (`enviar.py`, `mensagens_teste.py`) passam a falar com ele em
`http://127.0.0.1:4950`. Para instalar uma versão nova do app, pare o serviço antes: a pulseira só
aceita uma conexão por vez.

## O celular "rouba" a pulseira

A pulseira só fica ligada a um aparelho por vez. Se o iPhone estiver com o Bluetooth ligado e o
Zepp Life aberto, ele conecta assim que o PC solta. Em vez de desligar o Bluetooth do iPhone inteiro
(e perder fone, relógio etc.), desligue só o do app: **Ajustes → Zepp Life → Bluetooth (desligado)**.
Para sincronizar passos e sono de vez em quando, pare o serviço do PC e religue essa opção.
