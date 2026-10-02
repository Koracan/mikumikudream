
// Independent joint-limit instrument (tech lead's own; not part of the repo).
// Expected values come from the asset (PMX joint limits), not from the implementation.
const fs = require('fs');

function mul(a, b) { // row-major 4x4, translation at 3,7,11
  const o = new Array(16).fill(0);
  for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) {
    let s = 0; for (let k = 0; k < 4; k++) s += a[r * 4 + k] * b[k * 4 + c];
    o[r * 4 + c] = s;
  }
  return o;
}
function invRigid(m) {
  const R = [[m[0],m[1],m[2]],[m[4],m[5],m[6]],[m[8],m[9],m[10]]];
  const t = [m[3],m[7],m[11]];
  const Rt = [[R[0][0],R[1][0],R[2][0]],[R[0][1],R[1][1],R[2][1]],[R[0][2],R[1][2],R[2][2]]];
  const nt = [- (Rt[0][0]*t[0] + Rt[0][1]*t[1] + Rt[0][2]*t[2]),
              - (Rt[1][0]*t[0] + Rt[1][1]*t[1] + Rt[1][2]*t[2]),
              - (Rt[2][0]*t[0] + Rt[2][1]*t[1] + Rt[2][2]*t[2])];
  return [Rt[0][0],Rt[0][1],Rt[0][2],nt[0], Rt[1][0],Rt[1][1],Rt[1][2],nt[1], Rt[2][0],Rt[2][1],Rt[2][2],nt[2], 0,0,0,1];
}
function make(origin, euler) { // R = Ry * Rx * Rz  (MMD)
  const [rx, ry, rz] = euler;
  const qx = [Math.sin(rx/2), 0, 0, Math.cos(rx/2)];
  const qy = [0, Math.sin(ry/2), 0, Math.cos(ry/2)];
  const qz = [0, 0, Math.sin(rz/2), Math.cos(rz/2)];
  const qm = (a, b) => [a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],
                        a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],
                        a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],
                        a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];
  const q = qm(qm(qy, qx), qz);
  const [x,y,z,w] = q;
  const R = [
    1-2*(y*y+z*z), 2*(x*y - z*w), 2*(x*z + y*w),
    2*(x*y + z*w), 1-2*(x*x+z*z), 2*(y*z - x*w),
    2*(x*z - y*w), 2*(y*z + x*w), 1-2*(x*x+y*y)];
  return [R[0],R[1],R[2],origin[0], R[3],R[4],R[5],origin[1], R[6],R[7],R[8],origin[2], 0,0,0,1];
}
const I = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];
function translate(o){ return [1,0,0,o[0], 0,1,0,o[1], 0,0,1,o[2], 0,0,0,1]; }
function sub(a,b){ return [a[0]-b[0], a[1]-b[1], a[2]-b[2]]; }
function norm(a){ return Math.hypot(a[0],a[1],a[2]); }

const [modelJsonPath, boneJsonlPath, maxFrameArg] = process.argv.slice(2);
const M = JSON.parse(fs.readFileSync(modelJsonPath, 'utf8')).models[0];
const maxFrame = maxFrameArg === undefined ? Infinity : Number(maxFrameArg);

const frames = new Map(); // frame -> bone index -> matrix
for (const line of fs.readFileSync(boneJsonlPath, 'utf8').split(/\r?\n/)) {
  if (!line.trim()) continue;
  const r = JSON.parse(line);
  const f = Number(r.frame);
  if (f > maxFrame) continue;
  if (!frames.has(f)) frames.set(f, new Map());
  frames.get(f).set(Number(r.idx), r.m);
}
const frameList = [...frames.keys()].sort((a,b)=>a-b);

// offset per rigid body, exactly as the stepper does it
const offset = new Map();
for (const rb of M.rigid_bodies) {
  const rest = translate(rb.bone >= 0 ? M.bones[rb.bone].origin : rb.origin);
  offset.set(rb.index, mul(invRigid(rest), make(rb.origin, rb.orientation)));
}
function bodyWorld(frame, rbIndex) {
  const rb = M.rigid_bodies[rbIndex];
  const bones = frames.get(frame);
  const bw = bones.get(rb.bone);
  return mul(bw, offset.get(rbIndex));
}
// joint frames, exactly as the stepper does them (built once, at frame 0)
const f0 = frameList[0];
const rel0 = new Map(); const frameA = new Map(); const frameB = new Map();
for (const j of M.joints) {
  const jw = make(j.origin, j.orientation);
  const aw = bodyWorld(f0, j.rigid_body_a), bw = bodyWorld(f0, j.rigid_body_b);
  const fa = mul(invRigid(aw), jw), fb = mul(invRigid(bw), jw);
  frameA.set(j.index, fa); frameB.set(j.index, fb);
  const rel = mul(invRigid(mul(aw, fa)), mul(bw, fb));
  rel0.set(j.index, [rel[3], rel[7], rel[11]]);
}
let worst = [];
for (const j of M.joints) {
  const lo = j.linear_lower_limit, hi = j.linear_upper_limit;
  const zeroWidth = lo[0]===hi[0] && lo[1]===hi[1] && lo[2]===hi[2];
  let maxOver = 0, worstFrame = -1, worstVec = null;
  for (const f of frameList) {
    const A = mul(bodyWorld(f, j.rigid_body_a), frameA.get(j.index));
    const B = mul(bodyWorld(f, j.rigid_body_b), frameB.get(j.index));
    const rel = mul(invRigid(A), B);
    const t = [rel[3], rel[7], rel[11]];
    let over;
    if (zeroWidth) over = norm(sub(t, rel0.get(j.index)));
    else {
      over = 0;
      for (let k = 0; k < 3; k++) {
        if (t[k] < lo[k]) over = Math.max(over, lo[k] - t[k]);
        if (t[k] > hi[k]) over = Math.max(over, t[k] - hi[k]);
      }
    }
    if (over > maxOver) { maxOver = over; worstFrame = f; worstVec = t.map(v=>+v.toFixed(3)); }
  }
  const m1 = M.rigid_bodies[j.rigid_body_a].mode_byte, m2 = M.rigid_bodies[j.rigid_body_b].mode_byte;
  worst.push({ joint: j.name, index: j.index, zeroWidth, modes: m1 + "-" + m2, maxOver: +maxOver.toFixed(4), frame: worstFrame, rel: worstVec });
}
worst.sort((a,b)=>b.maxOver - a.maxOver);
console.log('frames', frameList[0], '..', frameList[frameList.length-1], 'joints', M.joints.length);
for (const w of worst.slice(0, 12)) {
  console.log('  ' + (w.zeroWidth ? 'lock ' : 'box  ') + w.joint.padEnd(12) + ' modes=' + w.modes + ' over=' + String(w.maxOver).padStart(10) + ' @frame ' + w.frame + ' rel=' + JSON.stringify(w.rel));
}
console.log('joints violating the asset limit box by > 0.05 units:', worst.filter(w=>w.maxOver>0.05).length);
// exact subset: both bodies are mode 1 (a mode-2 body's position is not recoverable from a bone dump)
const exact = worst.filter(w => w.modes.indexOf('2') < 0);
console.log('EXACT SUBSET (no mode-2 body; positions recoverable from the bone dump):',
            exact.length, 'joints; worst =', exact.length ? (exact[0].joint + ' ' + exact[0].maxOver + ' units @frame ' + exact[0].frame) : '-');

