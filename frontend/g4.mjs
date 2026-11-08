import { chromium } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
const OUT=fileURLToPath(new URL('../.impeccable/mocks/', import.meta.url))
await mkdir(OUT, {recursive:true})
const b=await chromium.launch()
const p=await b.newPage({viewport:{width:1320,height:800},deviceScaleFactor:1.4})
p.on('pageerror',e=>console.log('PAGEERROR:',e.message))
await p.goto('http://127.0.0.1:8790/explore.html')
const D={a:'A · NHK booklet',e:'E · 原稿用紙 grid',g:'G · Karaoke scoring',h:'H · Language lab',
 i:'I · Exam sheet',j:'J · Dictionary',k:'K · 添削 red ink',m:'M · 棋譜 game record',
 n:'N · 絵巻 handscroll',o:'O · カルテ chart',p:'P · 五線譜 pitch score',d:'D · Category standard'}
for(const [sk,sn] of Object.entries({talk:'Conversation',session:'Session',review:'Review card'})){
  await p.getByRole('button',{name:sn}).click()
  for(const [dk,dn] of Object.entries(D)){
    await p.getByRole('button',{name:dn}).click(); await p.waitForTimeout(190)
    await p.locator('#stage').screenshot({path:`${OUT}/w-${sk}-${dk}.png`})
  }
}
await p.getByRole('button',{name:'Conversation'}).click()
const o=[]
for(const [dk,dn] of Object.entries(D)){
  await p.getByRole('button',{name:dn}).click(); await p.waitForTimeout(130)
  o.push(dk+':'+await p.locator('#stage *').count())
}
console.log('nodes',o.join('  '))
await b.close()
