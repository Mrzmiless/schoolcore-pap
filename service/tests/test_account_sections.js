const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'frontend', 'js', 'account-sections.js'), 'utf8');

function setup(hash = '', { reduced = false, animate = true } = {}) {
  const elements = {};
  const animations = [];
  for (const id of ['account-menu', 'account-section', 'settings-section', 'security-section']) {
    const element = {
      hidden: false, events: [], focused: false,
      dispatchEvent(event) { this.events.push(event.type); },
      querySelector() { return { focus: () => { this.focused = true; } }; }
    };
    if (animate) element.animate = frames => animations.push({ id, frames });
    elements[id] = element;
  }
  const document = { getElementById: id => elements[id], documentElement: { dataset: {} } };
  const location = { hash };
  const window = { addEventListener(name, handler) { this[name] = handler; }, matchMedia: () => ({ matches: reduced }) };
  vm.runInNewContext(source, { document, location, window, Event: class { constructor(type) { this.type = type; } } });
  return {
    elements, animations,
    navigate(hash) { location.hash = hash; window.hashchange(); }
  };
}

test('menu opens each category as a separate view and back returns to menu', () => {
  const app = setup();
  assert.equal(app.elements['account-menu'].hidden, false);
  for (const name of ['account', 'settings', 'security']) {
    app.navigate('#' + name);
    assert.equal(app.elements['account-menu'].hidden, true);
    for (const other of ['account', 'settings', 'security']) {
      assert.equal(app.elements[other + '-section'].hidden, name !== other);
    }
    assert.equal(app.elements[name + '-section'].focused, true);
  }
  app.navigate('#');
  assert.equal(app.elements['account-menu'].hidden, false);
  assert.equal(app.elements['account-menu'].focused, true);
  assert.deepEqual(app.elements['security-section'].events, ['schoolcore:section-leave']);
});

test('direct links and unknown hashes select the expected view', () => {
  const app = setup('#settings');
  assert.equal(app.elements['settings-section'].hidden, false);
  assert.equal(app.elements['account-menu'].hidden, true);
  app.navigate('#unknown');
  assert.equal(app.elements['account-menu'].hidden, false);
  assert.equal(app.elements['settings-section'].hidden, true);
});

test('views slide in from the direction of travel', () => {
  const app = setup();
  app.navigate('#account');
  assert.match(app.animations.at(-1).frames[0].transform, /22px/);
  app.navigate('#security');
  assert.match(app.animations.at(-1).frames[0].transform, /22px/);
  app.navigate('#settings');
  assert.match(app.animations.at(-1).frames[0].transform, /-22px/);
  app.navigate('#');
  assert.match(app.animations.at(-1).frames[0].transform, /-22px/);
  assert.equal(app.animations.at(-1).id, 'account-menu');
});

test('reduced motion skips the slide animation', () => {
  const app = setup('', { reduced: true });
  app.navigate('#account');
  assert.equal(app.animations.length, 0);
  const noApi = setup('', { animate: false });
  noApi.navigate('#settings');
  assert.equal(noApi.elements['settings-section'].hidden, false);
});
