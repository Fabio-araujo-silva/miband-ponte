// node --test testes/  (roda no Node, fora da pulseira)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { montarQuadro, lerQuadro, paraUtf8, deUtf8, TIPO_SHAKE, TIPO_DATA } from '../shared/ponte.js'

const hex = (buf) => Buffer.from(buf).toString('hex')

test('SHAKE igual ao que o Python espera (porta 20, appId, corpo = appId & 0xff)', () => {
  const appId = 391257
  // mesmo SHAKE dos vetores gerados pelo Java (tests/vetores/mensagens_app.json), com porta 20
  const q = montarQuadro(TIPO_SHAKE, appId, 0, new Uint8Array([appId & 0xff]))
  assert.equal(hex(q), '01010100140000005' + '9f805000000000059')
})

test('lê um DATA montado pelo PC', () => {
  const vetores = JSON.parse(readFileSync(new URL('../../tests/vetores/mensagens_app.json', import.meta.url)))
  for (const v of vetores) {
    const q = lerQuadro(new Uint8Array(Buffer.from(v.mensagem, 'hex')).buffer)
    assert.equal(q.tipo, TIPO_DATA)
    assert.equal(q.porta1, v.porta_app)
    assert.equal(q.porta2, 1004)
    assert.equal(q.appId, Number(v.app_id) >>> 0)
    assert.equal(hex(q.corpo), v.corpo)
  }
})

test('UTF-8 ida e volta, com acento e emoji', () => {
  for (const s of ['oi', 'ação, coração', 'ofensiva: 12 dias 🔥', '中文']) {
    const b = paraUtf8(s)
    assert.equal(Buffer.from(b).toString('utf8'), s)
    assert.equal(deUtf8(b), s)
  }
})

test('ignora o que não é quadro de app', () => {
  assert.equal(lerQuadro(new ArrayBuffer(4)), null)
  const outro = new Uint8Array(20); outro[0] = 2
  assert.equal(lerQuadro(outro.buffer), null)
})
