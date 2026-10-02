
// What would saba's reset (all bodies at the asset's MODELING pose) look like for our
// necktie chain at frame 0?  mode 0 bodies are driven by the bone, mode 1/2 sit at rest.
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
const byFrame=p=>{const m=new Map();for(const l of fs.readFileSync(p,'utf8').split(/\r?\n/)){if(!l.trim())continue;const r=JSON.parse(l);if(!m.has(Number(r.frame)))m.set(Number(r.frame),new Map());m.get(Number(r.frame)).set(Number(r.idx),r.m);}return m;};
const DEG=180/Math.PI;
const M=JSON.parse(fs.readFileSync(process.argv[2],'utf8')).models[0];
const fr=byFrame(process.argv[3]);
const f0=Math.min(...[...fr.keys()]);
console.log('frame', f0, '(physics has not advanced: bone poses here are the authored ones)');
for(const j of M.joints){
  const A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
  if(!(A.mode_byte===0||B.mode_byte===0)) continue;
  const offA=mul(invRigid(tr(M.bones[A.bone].origin)),make(A.origin,A.orientation));
  const offB=mul(invRigid(tr(M.bones[B.bone].origin)),make(B.origin,B.orientation));
  const J=make(j.origin,j.orientation);
  const fa=mul(invRigid(make(A.origin,A.orientation)),J), fb=mul(invRigid(make(B.origin,B.orientation)),J);
  const lo=j.angular_lower_limit.map(v=>v*DEG), hi=j.angular_upper_limit.map(v=>v*DEG);
  const read=(WA,WB)=>{const rel=mul(invRigid(mul(WA,fa)),mul(WB,fb));
    const R=[[rel[0],rel[1],rel[2]],[rel[4],rel[5],rel[6]],[rel[8],rel[9],rel[10]]];
    const e=[Math.atan2(-R[2][1],R[2][2]),Math.asin(Math.max(-1,Math.min(1,R[2][0]))),Math.atan2(-R[1][0],R[0][0])].map(v=>v*DEG);
    let ex=0;for(let k=0;k<3;k++)ex=Math.max(ex,lo[k]-e[k],e[k]-hi[k]);
    return {e:e, ex:ex};};
  const animA=mul(fr.get(f0).get(A.bone),offA), animB=mul(fr.get(f0).get(B.bone),offB);
  const restA=make(A.origin,A.orientation), restB=make(B.origin,B.orientation);
  const cur=read(animA,animB), saba=read(A.mode_byte===0?animA:restA, B.mode_byte===0?animB:restB);
  const fmt=v=>v.map(x=>x.toFixed(1)).join(',');
  console.log('  '+j.name.padEnd(9)+' modes ('+A.mode_byte+','+B.mode_byte+')  box X['+lo[0].toFixed(0)+','+hi[0].toFixed(0)+'] Y['+lo[1].toFixed(0)+','+hi[1].toFixed(0)+'] Z['+lo[2].toFixed(0)+','+hi[2].toFixed(0)+']');
  console.log('      ADR-0009 (animated pose):  ('+fmt(cur.e)+')  excess '+cur.ex.toFixed(2));
  console.log('      saba rest start:           ('+fmt(saba.e)+')  excess '+saba.ex.toFixed(2));
}
