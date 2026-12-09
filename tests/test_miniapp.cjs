const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '../examples/miniapp-catwhack');
function load(name, stored = {}) {
  let page, next = 0;
  const jobs = new Map();
  const wx = {getStorageSync: () => structuredClone(stored), setStorageSync: (_, v) => {stored = structuredClone(v);},
    navigateTo() {}, showToast() {}, vibrateShort() {}};
  vm.runInNewContext(fs.readFileSync(path.join(root, 'pages', name, name+'.js'), 'utf8'), {
    wx, Page: p => {page = p;}, setInterval: fn => {jobs.set(++next, fn);return next;},
    setTimeout: fn => {jobs.set(++next, fn);return next;}, clearInterval: id => jobs.delete(id), clearTimeout: id => jobs.delete(id),
    Date, Math
  });
  page.data = structuredClone(page.data);
  page.setData = patch => Object.assign(page.data, structuredClone(patch));
  return {page, jobs, saved: () => stored};
}
test('starting, hiding, resuming and unloading a game respects state and timers', () => {
  const {page, jobs} = load('game');
  page.onLoad({level: 5});
  assert.equal(page.data.level, 1);
  assert.equal(page.data.holes.filter(h=>h.shown).length, 4);
  const remaining = page.data.remaining;
  page.onHide();page.tick();assert.equal(page.data.remaining, remaining);
  page.togglePause();page.tick();assert.equal(page.data.remaining, remaining-1);
  page.onUnload();assert.equal(jobs.size, 0);
});
test('armor takes two hits, trap removes a life, win unlocks next level', () => {
  const {page, saved} = load('game');page.onLoad({});
  page.data.holes[0] = {...page.data.holes[0], visible: true, type: 'armor', hp: 2, token: 'x'};
  const event = {currentTarget: {dataset: {index: 0}}};
  page.hitTarget(event);assert.equal(page.data.defeated,0);assert.equal(page.data.holes[0].hp,1);
  page.hitTarget(event);assert.equal(page.data.defeated,1);assert.equal(saved().fish,2);
  page.data.holes[0] = {...page.data.holes[0], visible:true, type:'fakecat', token:'y'};
  page.hitTarget(event);assert.equal(page.data.lives.length,2);
  page.finish(true);assert.equal(saved().maxLevel,2);assert.ok(page.data.result);
});
test('skin purchases deduct fish exactly once and preserve unlocked skins', () => {
  const {page, saved} = load('index', {fish:200,unlocked:{cream:true}});page.onShow();
  const event = {currentTarget:{dataset:{id:'gold'}}};page.selectSkin(event);
  assert.equal(saved().fish,80);assert.equal(saved().skin,'gold');assert.equal(saved().unlocked.gold,true);
  page.selectSkin(event);assert.equal(saved().fish,80);
});

test('malformed level query falls back and fractional levels use an integer', () => {
  for (const level of ['bad', 'Infinity', '-10', '1.5']) {
    const {page} = load('game');page.onLoad({level});
    assert.equal(page.data.level, 1);page.onUnload();
  }
});
