
// Frame-free separation probe: does the pair of bodies actually separate, or is the
// joint-frame offset just a lever arm times a relative rotation?
const fs = require('fs');
function mul(a,b){const o=new Array(16).fill(0);for(let r=0;r<4;r++)for(let c=0;c<4;c++){let s=0;for(let k=0;k<4;k++)s+=a[r*4+k]*b[k*4+c];o[r*4+c]=s;}return o;}
function invRigid(m){const R=[[m[0],m[1],m[2]],[m[4],m[5],m[6]],[m[8],m[9],m[10]]];const t=[m[3],m[7],m[11]];
 const Rt=[[R[0][0],R[1][0],R[2][0]],[R[0][1],R[1][1],R[2][1]],[R[0][2],R[1][2],R[2][2]]];
 const nt=[-(Rt[0][0]*t[0]+Rt[0][1]*t[1]+Rt[0][2]*t[2]),-(Rt[1][0]*t[0]+Rt[1][1]*t[1]+Rt[1][2]*t[2]),-(Rt[2][0]*t[0]+Rt[2][1]*t[1]+Rt[2][2]*t[2])];
 return [Rt[0][0],Rt[0][1],Rt[0][2],nt[0],Rt[1][0],Rt[1][1],Rt[1][2],nt[1],Rt[2][0],Rt[2][1],Rt[2][2],nt[2],0,0,0,1];}
function make(o,e){const [rx,ry,rz]=e;const qx=[Math.sin(rx/2),0,0,Math.cos(rx/2)],qy=[0,Math.sin(ry/2),0,Math.cos(ry/2)],qz=[0,0,Math.sin(rz/2),Math.cos(rz/2)];
 const qm=(a,b)=>[a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1],a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3],a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];
 const q=qm(qm(qy,qx),qz);const [x,y,z,w]=q;
 const R=[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)];
 return [R[0],R[1],R[2],o[0],R[3],R[4],R[5],o[1],R[6],R[7],R[8],o[2],0,0,0,1];}
function tr(o){return [1,0,0,o[0],0,1,0,o[1],0,0,1,o[2],0,0,0,1];}
const load=p=>{const m=new Map();for(const l of fs.readFileSync(p,'utf8').split(/\r?\n/)){if(!l.trim())continue;const r=JSON.parse(l);m.set(Number(r.idx),r.m);return m;}return m;};
const byFrame=p=>{const m=new Map();for(const l of fs.readFileSync(p,'utf8').split(/\r?\n/)){if(!l.trim())continue;const r=JSON.parse(l);if(!m.has(Number(r.frame)))m.set(Number(r.frame),new Map());m.get(Number(r.frame)).set(Number(r.idx),r.m);}return m;};
const M=JSON.parse(fs.readFileSync(process.argv[2],'utf8')).models[0];
const JI=Number(process.argv[3]);
const fr=byFrame(process.argv[4]);
const restBones=load(process.argv[5]);
const j=M.joints[JI], A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
const offA=mul(invRigid(tr(M.bones[A.bone].origin)),make(A.origin,A.orientation));
const offB=mul(invRigid(tr(M.bones[B.bone].origin)),make(B.origin,B.orientation));
const W=(f,rb,off)=>mul(fr.get(f).get(rb.bone),off);
const frames=[...fr.keys()].sort((a,b)=>a-b);
const f0=frames[0];
const d3=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);
console.log('joint', j.name, 'bodies', A.name, '('+A.mode+') ->', B.name, '('+B.mode+')');
const A0=W(f0,A,offA), B0=W(f0,B,offB);
const dist0=d3([A0[3],A0[7],A0[11]],[B0[3],B0[7],B0[11]]);
const rel0=mul(invRigid(A0),B0);
const t0=[rel0[3],rel0[7],rel0[11]];
const R0=[[rel0[0],rel0[1],rel0[2]],[rel0[4],rel0[5],rel0[6]],[rel0[8],rel0[9],rel0[10]]];
console.log('at frame', f0, ': origin-to-origin distance', dist0.toFixed(4), ' relative translation', JSON.stringify(t0.map(v=>+v.toFixed(4))));
console.log('frame  dist   |d-dist0|  |relT - relT0|   relAngleDeg');
let worstDist=0, worstRelT=0;
for(const f of frames){
  const Af=W(f,A,offA), Bf=W(f,B,offB);
  const dist=d3([Af[3],Af[7],Af[11]],[Bf[3],Bf[7],Bf[11]]);
  const rel=mul(invRigid(Af),Bf);
  const t=[rel[3],rel[7],rel[11]];
  const Rf=[[rel[0],rel[1],rel[2]],[rel[4],rel[5],rel[6]],[rel[8],rel[9],rel[10]]];
  const trace=R0[0][0]*Rf[0][0]+R0[0][1]*Rf[0][1]+R0[0][2]*Rf[0][2]+R0[1][0]*Rf[1][0]+R0[1][1]*Rf[1][1]+R0[1][2]*Rf[1][2]+R0[2][0]*Rf[2][0]+R0[2][1]*Rf[2][1]+R0[2][2]*Rf[2][2];
  const ang=Math.acos(Math.max(-1,Math.min(1,(trace-1)/2)))*180/Math.PI;
  const dDist=Math.abs(dist-dist0), dT=d3(t,t0);
  worstDist=Math.max(worstDist,dDist); worstRelT=Math.max(worstRelT,dT);
  if(f%10===0||f===74) console.log(String(f).padStart(5), dist.toFixed(4).padStart(8), dDist.toFixed(4).padStart(10), dT.toFixed(4).padStart(14), ang.toFixed(1).padStart(12));
}
console.log('WORST over', frames.length, 'frames: |distance change| =', worstDist.toFixed(4), ' |relative translation change| =', worstRelT.toFixed(4));
