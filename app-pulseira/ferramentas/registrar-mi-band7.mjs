// A zeus-cli só compila para aparelhos da lista oficial da Zepp (~/.zepp/.zeus_devices),
// e a Mi Band 7 (Xiaomi, codinome "l66") não está nela. Este script clona a entrada da
// Amazfit Band 7 (mesmo Zepp OS 1.0) para os deviceSources da Mi Band 7, com a tela dela.
// Roda antes de cada build; não faz nada se a Mi Band 7 já estiver registrada.
import { readFileSync, writeFileSync, existsSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'

const arquivo = join(homedir(), '.zepp', '.zeus_devices')
const MI_BAND_7 = { 260: 'l66', 261: 'l66w', 262: 'l66_1', 263: 'l66w_2', 264: 'l66_3', 265: 'l66_4', 266: 'l66_5' }

if (!existsSync(arquivo)) {
  console.log('cache da zeus ainda não existe: rode "npx zeus build" uma vez e depois este script')
  process.exit(0)
}
const cache = JSON.parse(readFileSync(arquivo, 'utf8'))
const modelo = cache.devices.find((d) => d.productName === 'Amazfit Band 7')
if (!modelo) throw new Error('não achei a Amazfit Band 7 no cache da zeus para usar de modelo')

let novos = 0
for (const [fonte, codigo] of Object.entries(MI_BAND_7)) {
  if (cache.devices.some((d) => d.deviceSource === Number(fonte))) continue
  const copia = structuredClone(modelo)
  copia.deviceSource = Number(fonte)
  copia.productName = 'Xiaomi Smart Band 7'
  copia.code = codigo
  copia.value.code = codigo
  copia.value.brand = 'Xiaomi'
  copia.value.bluetooth = 'Xiaomi Smart Band 7'
  copia.value.productName = 'Xiaomi Smart Band 7'
  copia.value.productNameEN = 'Xiaomi Smart Band 7'
  copia.value.productId = 103
  copia.value.screen = { ...copia.value.screen, size: '192*490' }
  cache.devices.push(copia)
  novos++
}
if (novos) writeFileSync(arquivo, JSON.stringify(cache))
console.log(novos ? `Mi Band 7 registrada na zeus (${novos} deviceSources)` : 'Mi Band 7 já estava registrada na zeus')
