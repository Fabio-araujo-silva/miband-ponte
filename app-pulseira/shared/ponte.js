// Protocolo do canal de mensagens dos apps Zepp OS, do lado da pulseira.
// Mesmo cabeçalho de 16 bytes do mibandponte/mensagens_app.py (e do message.js oficial):
//   flag(1)=1  version(1)=1  type(2)  port1(2)  port2(2)  appId(4)  extra(4)  + corpo
// Tudo little-endian. Quem fala com o PC é o hmBle (createConnect/send) do Zepp OS 1.0.

export const TIPO_SHAKE = 1
export const TIPO_CLOSE = 2
export const TIPO_DATA = 4

export const PORTA_APP = 20

export function montarQuadro(tipo, appId, porta2, corpo) {
  const tamanhoCorpo = corpo ? corpo.length : 0
  const buf = new ArrayBuffer(16 + tamanhoCorpo)
  const v = new DataView(buf)
  v.setUint8(0, 1)
  v.setUint8(1, 1)
  v.setUint16(2, tipo, true)
  v.setUint16(4, PORTA_APP, true)
  v.setUint16(6, porta2, true)
  v.setUint32(8, appId, true)
  v.setUint32(12, 0, true)
  if (tamanhoCorpo) new Uint8Array(buf, 16).set(corpo)
  return buf
}

export function lerQuadro(buf) {
  if (!buf || buf.byteLength < 16) return null
  const v = new DataView(buf)
  if (v.getUint8(0) !== 1) return null
  return {
    tipo: v.getUint16(2, true),
    porta1: v.getUint16(4, true),
    porta2: v.getUint16(6, true),
    appId: v.getUint32(8, true),
    corpo: new Uint8Array(buf, 16),
  }
}

// O Zepp OS 1.0 não tem TextEncoder/TextDecoder: UTF-8 na mão.
export function paraUtf8(texto) {
  const bytes = []
  for (let i = 0; i < texto.length; i++) {
    let c = texto.charCodeAt(i)
    if (c >= 0xd800 && c < 0xdc00 && i + 1 < texto.length) {
      c = 0x10000 + ((c - 0xd800) << 10) + (texto.charCodeAt(++i) - 0xdc00)
    }
    if (c < 0x80) bytes.push(c)
    else if (c < 0x800) bytes.push(0xc0 | (c >> 6), 0x80 | (c & 63))
    else if (c < 0x10000) bytes.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
    else bytes.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63))
  }
  return new Uint8Array(bytes)
}

export function deUtf8(bytes) {
  let s = ''
  for (let i = 0; i < bytes.length; ) {
    const b = bytes[i++]
    let c
    if (b < 0x80) c = b
    else if (b < 0xe0) c = ((b & 31) << 6) | (bytes[i++] & 63)
    else if (b < 0xf0) c = ((b & 15) << 12) | ((bytes[i++] & 63) << 6) | (bytes[i++] & 63)
    else {
      c = ((b & 7) << 18) | ((bytes[i++] & 63) << 12) | ((bytes[i++] & 63) << 6) | (bytes[i++] & 63)
      c -= 0x10000
      s += String.fromCharCode(0xd800 + (c >> 10), 0xdc00 + (c & 1023))
      continue
    }
    s += String.fromCharCode(c)
  }
  return s
}
