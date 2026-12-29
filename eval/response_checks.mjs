import {pathToFileURL} from "node:url";
const mod = await import(pathToFileURL(process.argv[2]));
const rows = {};
const {response, channel, delays, animate} = mod;
for (const d of [.4,1,2]) {
  const a = response({x:2,v:1},4,0,3,d);
  const b = response({x:2,v:1},4,2,3,d);
  rows["start"+d] = a.x===2 && a.v===1;
  rows["settle"+d] = Math.abs(b.x-4)<.001 && Math.abs(b.v)<.001;
  const at = t=>response({x:2,v:1},4,t,3,d);
  rows["velocity"+d] = Math.abs((at(.080001).x-at(.079999).x)/.000002-at(.08).v)<1e-5;
}
const c = channel(0,3,.8);
c.to(10,0);
const before = c.sample(.08);
c.to(0,.08);
rows.turn = Math.abs(before.x-c.sample(.08).x)<1e-9 && before.v===c.sample(.08).v && before.v>0;
rows.single = delays(1,350,100)[0]===0;
rows.deadline = delays(24,350,100,60).at(-1)===190;
rows.impossible = false;
try { delays(1,50,100); } catch(e) { rows.impossible = e instanceof RangeError; }
let now=0, next, listener, x;
const host = {performance:{now:()=>now}, requestAnimationFrame(fn){next=fn;return 0;},
  cancelAnimationFrame(){next=null;}};
const reduced = {matches:false,addEventListener(k,f){listener=f;},removeEventListener(){listener=null;}};
const a = animate(v=>x=v,0,{host,reduced});
a.to(1); now=65; next();
const mid=x;
a.to(0);
rows.reverse = mid>0 && mid<1 && Math.abs(x-mid)<1e-9;
reduced.matches = true; listener();
rows.reduce = next===null && x===0;
a.to(1);
rows.direct = next===null && x===1;
reduced.matches=false; a.to(0); a.dispose();
rows.stop = !listener && !next;
console.log(JSON.stringify(rows));
