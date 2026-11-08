import { mkdir, writeFile } from 'node:fs/promises'

const API = 'https://impeccable.style/api/roll'
const target = 254
const worlds = new Map()
let poolRevision = ''
let approvedCount = 0
let catalogCount = 0

for (let batch = 0; worlds.size < target && batch < 60; batch += 1) {
  for (let reroll = 0; worlds.size < target && reroll < 9; reroll += 1) {
    const url = new URL(API)
    url.search = new URLSearchParams({ scope: 'direction', key: `renshuu-254-worlds-${batch}`, reroll: String(reroll) })
    const response = await fetch(url)
    if (!response.ok) throw new Error(`Impeccable roll ${batch}/${reroll} returned ${response.status}`)
    const roll = await response.json()
    poolRevision = roll.poolRevision
    approvedCount = roll.approvedCount
    catalogCount = roll.catalogCount
    for (const world of roll.challengers ?? []) worlds.set(world.id, world)
  }
}

if (worlds.size < target) throw new Error(`Only collected ${worlds.size} unique approved worlds`)

await mkdir(new URL('.', import.meta.url), { recursive: true })
await writeFile(new URL('worlds.json', import.meta.url), JSON.stringify({
  generatedAt: new Date().toISOString(),
  source: API,
  poolRevision,
  approvedCount,
  catalogCount,
  requestedCount: target,
  worlds: [...worlds.values()].slice(0, target),
}, null, 2))

console.log(`Saved ${target} of ${approvedCount} approved worlds from catalog ${poolRevision}`)
