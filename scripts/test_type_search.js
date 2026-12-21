// Cancer type search on the research page (original/original.js findTypes): every one of the
// 151 names finds itself first; abbreviations and synonyms work; exclusive siblings stay apart.
const fs = require('fs'), path = require('path'), assert = require('assert');
const root = path.join(__dirname, '..');
const src = fs.readFileSync(path.join(root, 'original', 'original.js'), 'utf8');
const fold = eval('(' + src.match(/const fold=(s=>[^\n]*);/)[1] + ')');
const isChild = c => c.population === 'pediatric';
const topics = JSON.parse(fs.readFileSync(path.join(root, 'feeds', 'original', 'topics.json'), 'utf8')).groups;
const typeNames = eval(src.slice(src.indexOf('const extraAliases='), src.indexOf('const typeExact=')) + '\ntypeNames');
eval(src.slice(src.indexOf('function findTypes'), src.indexOf('/* Sidebar search')));
const kids = topics.flatMap(t => t.children);
assert.strictEqual(kids.length, 151);
for (const c of kids) assert.strictEqual(findTypes(c.label)[0].id, c.id, 'own name: ' + c.label);
const first = q => (findTypes(q)[0] || {}).id, ids = q => findTypes(q).map(c => c.id);
assert.strictEqual(first('small cell lung cancer'), 'small-cell-lung-cancer');
assert.ok(!ids('small cell lung cancer').includes('non-small-cell-lung-cancer'), 'SCLC query must not list NSCLC');
assert.ok(!ids('SCLC').includes('non-small-cell-lung-cancer'));
assert.strictEqual(first('NSCLC'), 'non-small-cell-lung-cancer');
assert.ok(!ids('hodgkin').some(k => k.includes('non-hodgkin')), 'Hodgkin query must not list non-Hodgkin');
assert.ok(ids('non-hodgkin lymphoma').includes('non-hodgkin-lymphoma'));
assert.ok(!ids('all').includes('small-cell-lung-cancer'), 'ALL must not match small cell by substring');
assert.strictEqual(first('pLGG'), 'childhood-low-grade-gliomas');
assert.strictEqual(first('pediatric low-grade glioma'), 'childhood-low-grade-gliomas');
assert.strictEqual(first('DIPG'), 'childhood-diffuse-intrinsic-pontine-glioma');
assert.strictEqual(first('GBM'), 'childhood-glioblastoma-multiforme');
assert.strictEqual(first('prost'), 'prostate-cancer');
assert.ok(ids('lung').includes('non-small-cell-lung-cancer') && ids('lung').includes('small-cell-lung-cancer'));
console.log('type search: 151 names and aliases checked');
