
// Second-opinion on the mode-2 angular claim: scalar relative rotation of the two bodies,
// no joint frames, no Euler convention. Compared against a rest-start control.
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
const angleOf=m=>{const t=m[0]+m[5]+m[10];return Math.acos(Math.max(-1,Math.min(1,(t-1)/2)))*180/Math.PI;};
const M=JSON.parse(fs.readFileSync(process.argv[2],'utf8')).models[0];
const fr=byFrame(process.argv[3]);
const frames=[...fr.keys()].sort((a,b)=>a-b), f0=frames[0];
const rows=[];
for(const j of M.joints){
  const A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
  if(A.mode_byte!==2 && B.mode_byte!==2) continue;
  const oA=mul(invRigid(tr(M.bones[A.bone].origin)),make(A.origin,A.orientation));
  const oB=mul(invRigid(tr(M.bones[B.bone].origin)),make(B.origin,B.orientation));
  const W=(f,rb,o)=>mul(fr.get(f).get(rb.bone),o);
  const rel0=invRigid(W(f0,A,oA)); const R0=mul(rel0, W(f0,B,oB));
  const ang0=angleOf(R0);
  let worst=0, at=0;
  for(const f of frames){ const R=mul(invRigid(W(f,A,oA)), W(f,B,oB));
    const a=Math.abs(angleOf(R)-ang0); if(a>worst){worst=a;at=f;} }
  // the asset box, for scale: the widest span the box allows on any single axis
  const span=Math.max(...[0,1,2].map(k=>Math.abs(j.angular_upper_limit[k]-j.angular_lower_limit[k])))*180/Math.PI;
  rows.push({j:j.name, worst:+worst.toFixed(1), at, span:+span.toFixed(0), t:j.angular_upper_limit[1]!=null?(j.angular_upper_limit[1]-j.angular_lower_limit[1])*180/Math.PI:0});
}
rows.sort((a,b)=>b.worst-a.worst);
for(const r of rows.slice(0,6)) console.log('   '+r.j.padEnd(10)+' |relative rotation| = '+String(r.worst).padStart(7)+' deg @f'+String(r.at).padEnd(5)+'   asset box widest single-axis span = '+r.span+' deg');
console.log('   mode-2 joints:', rows.length, ' worst:', rows[0].j, rows[0].worst, 'deg');
