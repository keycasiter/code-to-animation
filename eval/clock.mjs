import {pathToFileURL} from "node:url";
const {segmentProgress: p, firstFrameAtOrAfterTick: f} = await import(pathToFileURL(process.argv[2]));
const results = [];
function check(id, lines, goal, fn, expected) {
  let value;
  try { value = fn(); } catch (e) { value = e.name; }
  results.push(["clock."+id, lines, goal, value === expected, String(value), String(expected)]);
}
for (const [id, i, expected] of [["before",-1,0],["first",4,0],["middle",5,0.5],
  ["last",6,1],["outside",7,1]]) {
  check(id,"17-19","progress("+i+",4,7)",()=>p(i,4,7),expected);
}
check("single","18","单帧直达",()=>p(8,8,9),1);
for (const [id, args] of [["fraction",[1.1,0,2]],["unsafe",[2**53,0,2]],
  ["start",[0,-1,2]],["end",[0,0,0]],["empty",[2,2,2]],["reverse",[3,3,2]]]) {
  check(id,"3-16","非法区间或帧 "+args,()=>p(...args),"RangeError");
}
for (const [id,args] of [["negative",[-1,1,1]],["tick",[0.5,1,1]],["rate",[1,0,1]],
  ["numerator",[1,1,0]],["denominator",[1,1,1,0]],["overflow",[Number.MAX_SAFE_INTEGER,1,2]]]) {
  check(id,"24-33","非法事件 "+args,()=>f(...args),"RangeError");
}
check("zero","28-34","时间原点",()=>f(0,1,30),0);
check("default","23","默认分母",()=>f(1,3,30),10);
for (const [t,n] of [[8007,5],[8008,5],[8009,6]]) {
  check("tick"+t,"28-34","48kHz 事件 "+t,()=>f(t,48000,30000,1001),n);
}
check("large","28-34","大整数乘积换算",()=>f(Number.MAX_SAFE_INTEGER,30000,30000),Number.MAX_SAFE_INTEGER);
check("grid","28-34","不同采样率下前一帧严格早于事件",()=>{
  for (const rate of [44100,48000,1000]) for (const [a,b] of [[24,1],[30000,1001],[60,1]]) {
    for (let t=0;t<=100000;t+=37) {
      const n=f(t,rate,a,b);
      if ((n-1)*rate*b>=t*a || n*rate*b<t*a) return false;
    }
  }
  return true;
}, true);
console.log(JSON.stringify(results));
