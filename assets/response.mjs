// One scalar channel. Time in seconds, velocity in units/second.
export function response({x, v = 0}, target, t, hz = 3, damping = 1) {
  if (![x, v, target, t, hz, damping].every(Number.isFinite) ||
      t < 0 || hz <= 0 || damping < 0) throw new RangeError("invalid spring");
  const w = 2 * Math.PI * hz, a = w * damping, y = x - target;
  let c, s;
  if (damping === 1) {
    c = Math.exp(-a*t);
    s = t*c;
  } else if (damping < 1) {
    const b = w*Math.sqrt(1-damping*damping), decay = Math.exp(-a*t);
    c = decay*Math.cos(b*t);
    s = decay*Math.sin(b*t)/b;
  } else {
    const b = w*Math.sqrt(damping*damping-1);
    const slow = Math.exp(-w*w*t/(a+b)), fast = Math.exp(-(a+b)*t);
    c = (slow+fast)/2;
    s = (slow-fast)/(2*b);
  }
  return {x: target+y*c+(v+a*y)*s, v: v*c-(a*v+w*w*y)*s};
}

// Sample the old trajectory before replacing it. No timers or DOM ownership.
export function channel(x, hz, damping) {
  let state = {x, v:0}, target = x, at = 0;
  const sample = now => response(state, target, now-at, hz, damping);
  return {sample, to(value, now, reduced=false) {
    const current = sample(now);
    if (!Number.isFinite(value)) throw new RangeError("invalid target");
    state = reduced ? {x:value,v:0} : current;
    at = now;
    target = value;
    return state;
  }};
}

export function delays(count, deadline, duration, read = 0) {
  if (!Number.isSafeInteger(count) || count < 1 ||
      ![deadline,duration,read].every(n=>Number.isFinite(n) && n>=0) ||
      duration+read > deadline) throw new RangeError("no feasible window");
  return Array.from({length:count}, (_,i)=>{
    const t = i/Math.max(count-1,1);
    return (deadline-duration-read)*t*t*(3-2*t);
  });
}

// Keep semantic state in the host. This adapter owns only the visual value.
export function animate(write, initial, {hz=3, damping=1, epsilon=.001,
  host=globalThis, reduced=host.matchMedia?.("(prefers-reduced-motion: reduce)")}={}) {
  if (!(epsilon>0 && hz>0 && damping>0) ||
      ![initial,epsilon,hz,damping].every(Number.isFinite)) throw new RangeError("invalid channel");
  const track = channel(initial,hz,damping);
  let pending = null, target = initial, disposed = false;
  function cancel() {
    if (pending !== null) host.cancelAnimationFrame(pending);
    pending = null;
  }
  function tick() {
    pending = null;
    if (disposed) return;
    const now = host.performance.now()/1000;
    const {x,v} = track.sample(now);
    if (reduced?.matches || (Math.abs(x-target)<epsilon && Math.abs(v)<epsilon)) {
      track.to(target,now,true);
      write(target);
    } else {
      pending = host.requestAnimationFrame(tick);
      write(x);
    }
  }
  function change() {
    if (reduced.matches && pending !== null) { cancel(); tick(); }
  }
  reduced?.addEventListener("change",change);
  write(initial);
  return {
    to(next) {
      if (disposed) throw new Error("disposed");
      track.to(next,host.performance.now()/1000,reduced?.matches);
      target = next;
      cancel();
      tick();
    },
    dispose() {
      disposed = true;
      cancel();
      reduced?.removeEventListener("change",change);
    }
  };
}
