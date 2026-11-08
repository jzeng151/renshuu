import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const url = process.env.GALLERY_URL ?? 'http://127.0.0.1:5174/mockups/world-gallery/';
const data = JSON.parse(await readFile(new URL('./worlds.json', import.meta.url)));
const representativeIds = [
  'clay-ceramics-fracture-coiled-earth-tower',
  'operate-b-exposure-record-zone-sheets',
  'scientific-notation-oscilloscope-signal-bench',
  'emigre-bitmap-specimen',
  'pop-culture-shelf-cereal-box-aisle',
  'broadcast-programming-teletext-service',
  'brand-identity-canon-brodovitch-bazaar-spread',
];

assert.equal(data.worlds.length, 254, 'worlds.json must contain 254 worlds');
assert.equal(new Set(data.worlds.map(({ id }) => id)).size, 254, 'world IDs must be unique');

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const pageErrors = [];
page.on('pageerror', (error) => pageErrors.push(error.message));

try {
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.locator('[data-world-id]').first().waitFor();

  const ids = await page.locator('[data-world-id]').evaluateAll((nodes) =>
    nodes.map((node) => node.dataset.worldId),
  );
  assert.equal(ids.length, 254, 'catalog must render 254 world buttons');
  assert.equal(new Set(ids).size, 254, 'catalog world buttons must be unique');

  for (const id of representativeIds) {
    const world = data.worlds.find((candidate) => candidate.id === id);
    assert.ok(world, `missing representative world ${id}`);
    await page.locator(`[data-world-id="${id}"]`).click();
    await page.waitForFunction(
      (name) => document.querySelector('#world-name')?.textContent?.trim() === name,
      world.name,
    );
    assert.ok((await page.locator('#mock-stage').innerText()).trim(), `${world.name} rendered an empty mock`);
  }

  const tabs = page.locator('#screen-tabs [data-screen]');
  assert.equal(await tabs.count(), 9, 'gallery must expose all 9 screen tabs');
  const screenRenders = new Set();
  for (let index = 0; index < 9; index += 1) {
    await tabs.nth(index).click();
    await page.waitForTimeout(50);
    const content = (await page.locator('#mock-stage').innerText()).replace(/\s+/g, ' ').trim();
    assert.ok(content, `screen ${index + 1} rendered empty`);
    screenRenders.add(content);
  }
  assert.equal(screenRenders.size, 9, 'each screen tab must render distinct content');
  assert.equal(await page.locator('#mock-stage').getAttribute('aria-labelledby'), 'tab-sources', 'tabpanel must follow the active tab');

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(100);
  await page.locator('#catalog-toggle').click();
  assert.equal(await page.locator('#catalog-panel').getAttribute('aria-modal'), 'true', 'mobile catalog must be modal');
  assert.ok(await page.locator('#gallery-main').getAttribute('inert') !== null, 'mobile catalog must inert the page');
  await page.locator('#catalog-close').click();
  const mobile = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
    stageWidth: document.querySelector('#mock-stage')?.getBoundingClientRect().width ?? 0,
  }));
  assert.ok(mobile.stageWidth > 0, 'mock stage must remain visible on mobile');
  assert.ok(
    mobile.scrollWidth <= mobile.clientWidth + 1,
    `mobile page overflows by ${mobile.scrollWidth - mobile.clientWidth}px`,
  );
  assert.deepEqual(pageErrors, [], `page errors: ${pageErrors.join('; ')}`);

  console.log(`world gallery smoke check passed: 254 worlds, 9 screens, ${representativeIds.length} representative worlds, mobile ${mobile.clientWidth}px`);
} finally {
  await browser.close();
}
