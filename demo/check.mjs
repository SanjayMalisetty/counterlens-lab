// Exercise the embedded review logic without a server or browser dependencies.
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
const html = readFileSync(new URL('./CounterLens.html', import.meta.url), 'utf8');
const app = {};
const document = {getElementById: id => id === 'plot' ? {innerHTML: '<svg></svg>'} : app, querySelectorAll: () => []};
const script = html.split('<script>')[1].split('</script>')[0];
runInNewContext(script + `
page(0);
for(const key of Object.keys(study.effects)){
 transfer(key);
 assert(app.innerHTML.includes(fmt(study.effects[key].after.average)));
 assert.equal(app.innerHTML.match(/<tr>/g).length,17);
}
page(1);
for(let i=0;i<live.length;i++){
 postgres(i);
 assert(app.innerHTML.includes('PostgreSQL 16'));
 assert(app.innerHTML.includes(live[i].results.recompute.verdict));
 assert(app.innerHTML.includes(fmt(live[i].results.recompute.gain)));
}
`, {document,assert});
console.log("All release and throughput views passed");
