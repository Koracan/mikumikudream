
// Independent recount of the mode-2 angular excess, using Bullet's own reading
// (btGetMatrixElem(mat,k)=mat[k%3][k/3] with operator[] returning a row => transposed elements).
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
const DEG=180/Math.PI, TOL=15.0;
const M=JSON.parse(fs.readFileSync(process.argv[2],'utf8')).models[0];
const fr=byFrame(process.argv[3]);
const frames=[...fr.keys()].sort((a,b)=>a-b);
let samples=0, viol=[];
const perJoint=new Map();
for(const j of M.joints){
  const A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
  if(A.mode_byte!==2 && B.mode_byte!==2) continue;
  const offA=mul(invRigid(tr(M.bones[A.bone].origin)),make(A.origin,A.orientation));
  const offB=mul(invRigid(tr(M.bones[B.bone].origin)),make(B.origin,B.orientation));
  const J=make(j.origin,j.orientation);
  const fa=mul(invRigid(make(A.origin,A.orientation)),J), fb=mul(invRigid(make(B.origin,B.orientation)),J);
  const lo=j.angular_lower_limit.map(v=>v*DEG), hi=j.angular_upper_limit.map(v=>v*DEG);
  for(const f of frames){
    const WA=mul(fr.get(f).get(A.bone),offA), WB=mul(fr.get(f).get(B.bone),offB);
    const rel=mul(invRigid(mul(WA,fa)), mul(WB,fb));
    const R=[[rel[0],rel[1],rel[2]],[rel[4],rel[5],rel[6]],[rel[8],rel[9],rel[10]]];
    const eng=[Math.atan2(-R[2][1],R[2][2]), Math.asin(Math.max(-1,Math.min(1,R[2][0]))), Math.atan2(-R[1][0],R[0][0])].map(v=>v*DEG);
    let ex=0; for(let k=0;k<3;k++) ex=Math.max(ex, lo[k]-eng[k], eng[k]-hi[k]);
    samples++;
    if(ex>TOL){ viol.push({j:j.name,f,ex:+ex.toFixed(3),eng:eng.map(v=>+v.toFixed(3))});
      perJoint.set(j.name,(perJoint.get(j.name)||0)+1); }
  }
}
viol.sort((a,b)=>b.ex-a.ex);
console.log('mode-2 joints judged, samples:', samples);
console.log('samples over', TOL, 'deg:', viol.length);
console.log('worst 5:');
for(const v of viol.slice(0,5)) console.log('   '+v.j.padEnd(9)+' f'+String(v.f).padEnd(4)+' excess '+String(v.ex).padStart(8)+'  euler '+JSON.stringify(v.eng));
console.log('per joint:', [...perJoint.entries()].map(([k,v])=>k+'='+v).join(' '));
const early=viol.filter(v=>v.f<=8).length, late=viol.filter(v=>v.f>8).length;
console.log('frames 0..8 (start-pose settling):', early, '  frames >8 (steady state):', late);
