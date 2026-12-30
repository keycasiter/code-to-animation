import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
const src=readFileSync(process.argv[2],"utf8").split("\n");
const {take,replay,camera}=await import(pathToFileURL(process.argv[2]));
const report={};
function test(id,fn,f,negative=false){
 let ok;
 try{ok=f()===true && !negative;}catch(e){ok=negative && e instanceof RangeError}
 report[id]=[src.findIndex(s=>s.includes("function "+fn+"("))+1,ok];
}
const rules={build:'v1',fps:24,initial:{x:0},step(s,a){s.x+=a}};
const t=take(rules);[1,1,-1,0].forEach(a=>t.push(a));
const tape=t.save(), seek=replay(rules,tape,2);
test('branch','take',()=>tape.inputs.join()==='1,1,-1,0');
test('seek','replay',()=>{seek(1).x=123;return [3,0,2,1].map(i=>seek(i).x).join()==='1,1,1,2'&&rules.initial.x===0});
test('reset','take',()=>take(rules).push(-1).x===-1);
test('build','replay',()=>replay(rules,{...tape,build:'v2'}),true);
test('rate','replay',()=>replay(rules,{...tape,fps:25}),true);
test('range','replay',()=>seek(4),true);
test('axis','take',()=>t.push(1.5),true);
test('order','camera',()=>camera([[1,0],[1,5]],1),true);
test('ease','camera',()=>camera([[0,10],[4,30]],2)===20);
test('mutate','replay',()=>{const s=replay(rules,tape);tape.inputs[0]=0;return s(0).x===1});
console.log(JSON.stringify(report));
