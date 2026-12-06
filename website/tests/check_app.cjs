// Exercise the production app.js against a small DOM test double. This is
// behavior regression, not browser layout, rendering or accessibility proof.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const script = fs.readFileSync(path.join(root, 'app.js'), 'utf8');

class Element {
  constructor(dataset = {}) {
    this.dataset = dataset;
    this.attributes = {};
    this.listeners = {};
    this.hidden = true;
    this.textContent = '';
    const values = new Set();
    this.classList = {
      add: (name) => values.add(name),
      remove: (name) => values.delete(name),
      contains: (name) => values.has(name),
      toggle: (name, present) => present ? values.add(name) : values.delete(name),
    };
  }
  addEventListener(event, handler) { this.listeners[event] = handler; }
  setAttribute(key, value) { this.attributes[key] = value; }
  getAttribute(key) { return this.attributes[key]; }
  fire(event, payload = {}) { this.listeners[event](payload); }
  focus() {}
  querySelector(tag) { return (this[tag] ||= new Element()); }
}

function setup(config = {}, repo = '', reduce = false) {
  const elements = Object.fromEntries([...html.matchAll(/\bid="([^" ]+)"/g)].map((x) => [x[1], new Element()]));
  const stages = Array.from({length: 6}, (_, i) => new Element({stage: String(i)}));
  const outfits = ['classic','pixel','christmas','office'].map((outfit) => new Element({outfit}));
  const groups = {'[data-stage]': stages, '[data-outfit]': outfits};
  for (const name of ['[data-repo-link]','[data-releases-link]','[data-download-cta]','[data-cta-label]','[data-release-status]']) groups[name] = [new Element()];
  groups['.install-steps li'] = [new Element(),new Element(),new Element()];
  const window = {KANSHAN_SITE_CONFIG: config, KANSHAN_REPOSITORY: repo, matchMedia: () => ({matches: reduce, addEventListener() {}}), setTimeout: () => 1, clearTimeout() {}};
  const document = {getElementById: id => elements[id], querySelectorAll: selector => groups[selector] || []};
  vm.runInNewContext(script, {document, window, URL});
  return {elements, stages, outfits, groups};
}

const actualConfigContext = {window:{}};
vm.runInNewContext(fs.readFileSync(path.join(root,'site-config.js'),'utf8'),actualConfigContext);
const configured = actualConfigContext.window.KANSHAN_SITE_CONFIG;
const current = setup(configured);
assert.equal(current.groups['[data-repo-link]'][0].href, 'https://github.com/killerfirst/zhizhu_kanshan_pet');
for (const kind of ['portable','installer']) {
  const published = configured.release.artifacts[kind].status === 'published';
  assert.equal(current.elements[`${kind}-download`].hidden,!published);
  assert.equal(current.elements[`${kind}-status`].textContent,published?'可下载':'已打包 · 待发布');
}
assert.match(current.elements['portable-meta'].textContent,/198\.35 MiB/);
assert.equal(current.elements['portable-checksum'].hidden,false);
assert.match(current.elements['installer-meta'].textContent,/KanshanPet-v1\.0\.0-Windows-x64-Setup\.exe · 174\.70 MiB/);
assert.equal(current.elements['installer-checksum'].hidden,false);
assert.equal(current.elements['installer-digest'].textContent,'28ec663a4b6bbb6c19cd6a77fe0bcc0be13e62de51f3c2869b4d4c18c0c71a01');
const {elements:e,stages,outfits} = current;
assert.match(e['hero-pet'].getAttribute('src'),/pixel\.gif$/);
e['hero-pet-button'].fire('click'); assert.match(e['hero-pet'].getAttribute('src'),/heart\.gif$/);
e['motion-toggle'].fire('click'); assert.match(e['hero-pet'].getAttribute('src'),/pixel\.png$/);
stages[2].fire('click'); assert.equal(e['feed-cookie'].hidden,false);
e['feed-cookie'].fire('click'); assert.equal(stages[3].getAttribute('aria-pressed'),'true'); assert(e['new-book'].classList.contains('visible'));
stages[2].fire('click');
e['feed-target'].fire('drop',{preventDefault(){},dataTransfer:{getData:()=> 'wrong'}});
assert.equal(stages[2].getAttribute('aria-pressed'),'true');
e['feed-target'].fire('drop',{preventDefault(){},dataTransfer:{getData:()=> 'kanshan-demo-cookie'}});
assert.equal(stages[3].getAttribute('aria-pressed'),'true');
e['next-stage'].fire('click'); assert.equal(e['demo-tag'].textContent,'回忆');
e['next-stage'].fire('click'); e['next-stage'].fire('click'); assert.equal(stages[0].getAttribute('aria-pressed'),'true');
outfits[2].fire('click'); assert.match(e['hero-pet'].getAttribute('src'),/christmas\.png$/); assert.equal(outfits[2].getAttribute('aria-pressed'),'true');
assert.match(setup({},'',true).elements['hero-pet'].getAttribute('src'),/\.png$/);
const testRepo = 'https://github.com/test-owner/test-repo'; // local mock, never published
const fixture = {status:'published',fileName:'test.zip',downloadUrl:testRepo+'/releases/download/v-test/test.zip',sizeBytes:1234,sizeLabel:'test size',sha256:'a'.repeat(64),mirrorUrl:'https://example.invalid/test'};
const installer = {...fixture,fileName:'setup.exe',downloadUrl:testRepo+'/releases/download/v-test/setup.exe',mirrorUrl:''};
const makeRelease = (portable, installer) => ({release:{version:'v-test',artifacts:{portable,installer}}});
const ready=setup(makeRelease(fixture,installer),testRepo);
assert.equal(ready.elements['portable-download'].hidden,false);
assert.equal(ready.elements['portable-download'].href,fixture.downloadUrl);
assert.equal(ready.elements['portable-mirror'].hidden,false);
assert.equal(ready.elements['installer-download'].hidden,false);
assert.equal(ready.elements['installer-download'].href,installer.downloadUrl);
assert.equal(ready.elements['installer-mirror'].hidden,true);
assert.equal(ready.groups['[data-download-cta]'][0].href,'#download');
assert.equal(ready.groups['[data-repo-link]'][0].href,testRepo);
const portableOnly=setup(makeRelease(fixture,{status:'pending'}),testRepo);
assert.equal(portableOnly.elements['portable-download'].hidden,false);
assert.equal(portableOnly.elements['installer-download'].hidden,true);
for(const asset of [{...fixture,status:'prepared'},{...fixture,status:'pending'},{...fixture,downloadUrl:'https://example.invalid/file.zip'},{...fixture,downloadUrl:testRepo+'/releases/download/other/test.zip'},{...fixture,sha256:''},{...fixture,sizeLabel:''},{...fixture,sizeBytes:0},{...fixture,fileName:'test.exe'}]) {
  assert.equal(setup(makeRelease(asset,installer),testRepo).elements['portable-download'].hidden,true);
}
console.log('PASS: motion, click, outfit, 6-stage loop, feeding click/drop, repository config, portable and installer release gates and invalid cases');
