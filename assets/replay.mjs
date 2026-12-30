// A tick consumes one signed control value. State belongs to the simulation, never to the renderer.
function validate({build, fps, step}) {
  if (typeof build !== 'string' || !build.trim() || !Number.isSafeInteger(fps) ||
      fps < 1 || typeof step !== 'function') throw new RangeError("invalid rules");
}
function axis(a) {
  if (!Number.isFinite(a) || Math.abs(a)>1) throw new RangeError("invalid control");
  return a;
}
export function take(rules) {
  validate(rules);
  const {initial, step, build, fps}=rules, state=structuredClone(initial), inputs=[];
  return {
    push(a) {
      step(state,axis(a),inputs.length);
      inputs.push(a);
      return structuredClone(state);
    },
    save:()=>({build,fps,inputs:inputs.slice()})
  };
}

export function replay(rules,tape,interval=60) {
  validate(rules);
  if (rules.build!==tape?.build || rules.fps!==tape.fps || !Array.isArray(tape.inputs) ||
      !Number.isSafeInteger(interval) || interval<1) throw new RangeError("incompatible recording");
  const inputs=Array.from(tape.inputs,axis), {step}=rules;
  const checkpoints=[structuredClone(rules.initial)];
  let cursor=-1, state;
  return frame=>{
    if (!Number.isSafeInteger(frame) || frame<0 || frame>=inputs.length) throw new RangeError("missing frame");
    const key=Math.min(Math.floor(frame/interval),checkpoints.length-1);
    if (frame<cursor || cursor<key*interval || cursor===-1) {
      cursor=key*interval-1;
      state=structuredClone(checkpoints[key]);
    }
    while(cursor<frame) {
      cursor++;
      step(state,inputs[cursor],cursor);
      if(cursor+1===interval*checkpoints.length) checkpoints.push(structuredClone(state));
    }
    return structuredClone(state);
  };
}

// Smooth scalar track. Duplicate frames are ambiguous, use separate tracks for hard cuts.
export function camera(keys,frame) {
  if (!Number.isFinite(frame) || !Array.isArray(keys) || !keys.length ||
      keys.some(([t,v],i)=>!Number.isFinite(t)||!Number.isFinite(v)||(i && t<=keys[i-1][0])))
    throw new RangeError("invalid camera track");
  if(frame<=keys[0][0]) return keys[0][1];
  for(let i=1;i<keys.length;i++) {
    const [t,v]=keys[i], [a,b]=keys[i-1];
    if(frame<=t) {
      const u=(frame-a)/(t-a);
      return b+(v-b)*u*u*(3-2*u);
    }
  }
  return keys.at(-1)[1];
}
