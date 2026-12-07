// Tela única do app "Ponte": abre o canal com o PC e mostra o que chegar.
//
// Fluxo (igual ao side service oficial, mas quem atende é o PC):
//   pulseira -> SHAKE            PC -> SHAKE (porta 1004)
//   PC -> DATA (texto ou JSON)   pulseira -> DATA "ok:<n>:<bytes>:<linhas>" (confirmação)

import {
  TIPO_CLOSE,
  TIPO_DATA,
  TIPO_SHAKE,
  deUtf8,
  lerQuadro,
  montarQuadro,
  paraUtf8,
} from '../shared/ponte'

const APP_ID = 1207262
const LARGURA = 192

let portaPC = 0
let recebidas = 0

function enviar(buf) {
  hmBle.send(buf, buf.byteLength)
}

function vibrar() {
  try {
    const v = hmSensor.createSensor(hmSensor.id.VIBRATE)
    v.stop()
    v.scene = 25
    v.start()
  } catch (e) {}
}

const TELA_ACESA_S = 120
const CHAVE_ULTIMA = 'ponte_ultima'

function manterTelaAcesa() {
  try {
    hmSetting.setBrightScreen(TELA_ACESA_S)
  } catch (e) {}
}

// Guarda a última mensagem na memória do sistema: abrir o app sem o PC ainda mostra ela.
function guardarUltima(texto) {
  try {
    hmFS.SysProSetChars(CHAVE_ULTIMA, texto)
  } catch (e) {}
}

function lerUltima() {
  try {
    return hmFS.SysProGetChars(CHAVE_ULTIMA) || ''
  } catch (e) {
    return ''
  }
}

const MARGEM = 8
const LARGURA_TEXTO = LARGURA - 2 * MARGEM
const TOPO_CONTEUDO = 130
const TAMANHO_LINHA = 22
const TAMANHO_TITULO = 26

// Altura de um texto com quebra de linha. Usa o medidor do sistema quando existe;
// senão estima pelo número de caracteres (sobra um pouco para não cortar).
function alturaDoTexto(texto, tamanho) {
  try {
    if (typeof hmUI.getTextLayout === 'function') {
      const { height } = hmUI.getTextLayout(texto || ' ', {
        text_size: tamanho, text_width: LARGURA_TEXTO, wrapped: 1,
      })
      if (height > 0) return height + 4
    }
  } catch (e) {}
  const porLinha = Math.max(1, Math.floor(LARGURA_TEXTO / (tamanho * 0.55)))
  const linhas = Math.max(1, Math.ceil((texto || ' ').length / porLinha))
  return linhas * Math.ceil(tamanho * 1.3) + 4
}

Page({
  build() {
    // Sem isto o app fecha quando a tela apaga (e o canal com o PC cai junto).
    try {
      hmApp.setScreenKeep(true)
    } catch (e) {}
    manterTelaAcesa()
    hmUI.setLayerScrolling(true)
    this.widgets = []

    hmUI.createWidget(hmUI.widget.TEXT, {
      x: 0, y: 30, w: LARGURA, h: 44,
      text: 'Ponte', text_size: 34, color: 0x1478ff,
      align_h: hmUI.align.CENTER_H, align_v: hmUI.align.CENTER_V,
    })
    this.status = hmUI.createWidget(hmUI.widget.TEXT, {
      x: 0, y: 76, w: LARGURA, h: 28,
      text: 'esperando o PC...', text_size: 18, color: 0x999999,
      align_h: hmUI.align.CENTER_H, align_v: hmUI.align.CENTER_V,
    })

    const ultima = lerUltima()
    if (ultima) this.mostrar(ultima)

    hmBle.createConnect((indice, dados, tamanho) => this.aoReceber(dados))
    enviar(montarQuadro(TIPO_SHAKE, APP_ID, 0, new Uint8Array([APP_ID & 0xff])))

    // Mostra se o Bluetooth com o PC caiu; quando volta, abre o canal de novo.
    this.ligado = true
    try {
      this.vigia = timer.createTimer(3000, 3000, () => this.vigiarConexao())
    } catch (e) {}
  },

  vigiarConexao() {
    let ligado = true
    try {
      ligado = hmBle.connectStatus()
    } catch (e) {}
    if (ligado === this.ligado) return
    this.ligado = ligado
    if (!ligado) {
      this.status.setProperty(hmUI.prop.TEXT, 'sem Bluetooth')
      this.status.setProperty(hmUI.prop.COLOR, 0xff5544)
    } else {
      this.status.setProperty(hmUI.prop.TEXT, 'religando...')
      this.status.setProperty(hmUI.prop.COLOR, 0x999999)
      enviar(montarQuadro(TIPO_SHAKE, APP_ID, 0, new Uint8Array([APP_ID & 0xff])))
    }
  },

  aoReceber(dados) {
    const q = lerQuadro(dados)
    if (!q || q.appId !== APP_ID) return

    if (q.tipo === TIPO_SHAKE) {
      portaPC = q.porta2
      this.status.setProperty(hmUI.prop.TEXT, 'PC conectado')
      this.status.setProperty(hmUI.prop.COLOR, 0x22cc66)
      return
    }
    if (q.tipo === TIPO_CLOSE) {
      this.status.setProperty(hmUI.prop.TEXT, 'PC saiu')
      this.status.setProperty(hmUI.prop.COLOR, 0x999999)
      return
    }
    if (q.tipo !== TIPO_DATA) return

    if (!portaPC) portaPC = q.porta2
    recebidas++
    const texto = deUtf8(q.corpo)
    const linhas = this.mostrar(texto)
    guardarUltima(texto)
    vibrar()
    manterTelaAcesa()
    enviar(montarQuadro(TIPO_DATA, APP_ID, portaPC,
      paraUtf8('ok:' + recebidas + ':' + q.corpo.length + ':' + linhas)))
  },

  limpar() {
    for (const w of this.widgets) hmUI.deleteWidget(w)
    this.widgets = []
  },

  texto(y, texto, tamanho, cor) {
    const h = alturaDoTexto(texto, tamanho)
    this.widgets.push(hmUI.createWidget(hmUI.widget.TEXT, {
      x: MARGEM, y, w: LARGURA_TEXTO, h,
      text: texto, text_size: tamanho, color: cor,
      align_h: hmUI.align.LEFT, align_v: hmUI.align.TOP,
      text_style: hmUI.text_style.WRAP,
    }))
    return y + h
  },

  // Aceita texto puro ou JSON {"titulo": "...", "texto": "..."}; cada \n vira uma linha
  // e a página rola quando passa da tela. Devolve quantas linhas desenhou.
  mostrar(mensagem) {
    let titulo = ''
    let corpo = mensagem
    try {
      const obj = JSON.parse(mensagem)
      if (obj && typeof obj === 'object') {
        titulo = obj.titulo || ''
        corpo = obj.texto || ''
      }
    } catch (e) {}

    this.limpar()
    let y = TOPO_CONTEUDO
    if (titulo) y = this.texto(y, titulo, TAMANHO_TITULO, 0xffffff) + 8
    const linhas = String(corpo).split('\n')
    for (let i = 0; i < linhas.length; i++) {
      y = this.texto(y, linhas[i] === '' ? ' ' : linhas[i], TAMANHO_LINHA, i % 2 ? 0xc8d8ff : 0xeeeeee) + 2
    }
    this.texto(y + 10, '· fim · ' + linhas.length + ' linhas ·', 16, 0x666666)
    return linhas.length
  },

  onDestroy() {
    try {
      if (this.vigia) timer.stopTimer(this.vigia)
      hmSetting.setBrightScreenCancel()
    } catch (e) {}
    try {
      enviar(montarQuadro(TIPO_CLOSE, APP_ID, portaPC, new Uint8Array([APP_ID & 0xff])))
      hmBle.disConnect()
    } catch (e) {}
  },
})
