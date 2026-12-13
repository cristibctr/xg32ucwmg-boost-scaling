// Node built-ins only. Exercise the exact offline analyser with synthetic panel samples.
'use strict'
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const vm = require('node:vm')

const page = fs.readFileSync(path.join(__dirname, '../tools/pixel-check.html'), 'utf8')
const source = page.slice(page.indexOf('function redProfile('), page.indexOf('function plot('))
const redProfile = vm.runInNewContext(source + '\nredProfile', {})

function trial(values, pitch=30, tilt=0, focus=.12) {
  const w = 600, h = 280, data = new Uint8ClampedArray(w*h*4)
  for (let y=0;y<h;y++) {
    for (let x=0;x<w;x++) {
      const col = (x - w/2 - tilt*(y-h/2))/pitch + .5
      const i = Math.round(col)
      const red = values[i+1] ?? 22
      const dot = Math.exp(-.5*((col-i)/focus)**2)
      const row = Math.abs(y/pitch-Math.round(y/pitch)) < .36 ? 1 : .08
      const noise = (x*7 + y*3)%11
      const pos = (y*w+x)*4
      data[pos] = red * dot * row + noise
      data[pos+1] = data[pos+2] = noise
      data[pos+3] = 255
    }
  }
  return redProfile(data,w,h)
}

for (const pitch of [12,22,32,49]) {
  for (const tilt of [-.11,-.043,0,.027,.12]) {
    const control = trial([22,187,190,22],pitch,tilt)
    assert.equal(control.judgement,'Two-column profile')
    assert(!control.clippedLight)
    assert(Math.abs(control.step-pitch) <= 1)
    assert(Math.abs(control.slope-tilt) < .01)
    const blended = trial([69,146,146,69],pitch,tilt)
    assert.equal(blended.judgement,'Side light detected')
    for (const n of [1,4]) assert(Math.abs(blended.pct[n]-38) < 4)
    assert.equal(trial([22,177,177,66],pitch,tilt).judgement,'Uncertain side light')
  }
}
assert(trial([22,320,320,22]).clippedLight)
assert.throws(()=>trial([22,175,175,22],30,0,.65))
assert.throws(()=>trial([22,22,22,22]))
assert.throws(()=>trial([22,195,22,22]))
assert.throws(()=>trial([181,181,181,181]))
assert.throws(()=>redProfile(new Uint8Array(80*80*4),80,80))
console.log('PASS. 60 synthetic profiles plus six exposure, resolution and rejection checks.')
