// Tela única do app "Ponte": abre o canal com o PC e mostra o que chegar.
//
// Fluxo (igual ao side service oficial, mas quem atende é o PC):
//   pulseira -> SHAKE            PC -> SHAKE (porta 1004)
//   PC -> DATA (texto ou JSON)   pulseira -> DATA "ok:<bytes>" (confirmação)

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

function manterTelaAcesa() {
  try {
    hmSetting.setBrightScreen(600)
  } catch (e) {}
}

Page({
  build() {
    manterTelaAcesa()

    hmUI.createWidget(hmUI.widget.TEXT, {
      x: 0, y: 40, w: LARGURA, h: 50,
      text: 'Ponte', text_size: 36, color: 0x1478ff,
      align_h: hmUI.align.CENTER_H, align_v: hmUI.align.CENTER_V,
    })
    this.status = hmUI.createWidget(hmUI.widget.TEXT, {
      x: 0, y: 92, w: LARGURA, h: 30,
      text: 'esperando o PC...', text_size: 20, color: 0x999999,
      align_h: hmUI.align.CENTER_H, align_v: hmUI.align.CENTER_V,
    })
    this.titulo = hmUI.createWidget(hmUI.widget.TEXT, {
      x: 8, y: 150, w: LARGURA - 16, h: 60,
      text: '', text_size: 28, color: 0xffffff,
      align_h: hmUI.align.CENTER_H, align_v: hmUI.align.CENTER_V,
      text_style: hmUI.text_style.WRAP,
    })
    this.mensagem = hmUI.createWidget(hmUI.widget.TEXT, {
      x: 8, y: 215, w: LARGURA - 16, h: 250,
      text: '', text_size: 24, color: 0xdddddd,
      align_h: hmUI.align.CENTER_H, align_v: hmUI.align.TOP,
      text_style: hmUI.text_style.WRAP,
    })

    hmBle.createConnect((indice, dados, tamanho) => this.aoReceber(dados))
    enviar(montarQuadro(TIPO_SHAKE, APP_ID, 0, new Uint8Array([APP_ID & 0xff])))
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
    this.mostrar(deUtf8(q.corpo))
    vibrar()
    manterTelaAcesa()
    enviar(montarQuadro(TIPO_DATA, APP_ID, portaPC, paraUtf8('ok:' + recebidas + ':' + q.corpo.length)))
  },

  // Aceita texto puro ou JSON {"titulo": "...", "texto": "..."}
  mostrar(texto) {
    let titulo = ''
    let corpo = texto
    try {
      const obj = JSON.parse(texto)
      if (obj && typeof obj === 'object') {
        titulo = obj.titulo || ''
        corpo = obj.texto || ''
      }
    } catch (e) {}
    this.titulo.setProperty(hmUI.prop.TEXT, titulo)
    this.mensagem.setProperty(hmUI.prop.TEXT, corpo)
  },

  onDestroy() {
    try {
      enviar(montarQuadro(TIPO_CLOSE, APP_ID, portaPC, new Uint8Array([APP_ID & 0xff])))
      hmBle.disConnect()
    } catch (e) {}
  },
})
