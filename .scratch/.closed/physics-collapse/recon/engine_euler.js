
// Reproduce Bullet's own angular extraction from the asset data, without instrumenting the engine.
//   btGetMatrixElem(m,k) = m[k%3][k/3]   and  operator[](i) returns row i
//   -> engine reads: x=atan2(-M[2][1],M[2][2])  y=asin(M[2][0])  z=atan2(-M[1][0],M[0][0])
//   the "natural row-major" reading of the same comment would be:
//      x=atan2(-M[1][2],M[2][2])  y=asin(M[0][2])  z=atan2(-M[0][1],M[0][0])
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
const wanted=process.argv[4];
const f=Number(process.argv[5]||0);
for(const j of M.joints){
  if(wanted && j.name.indexOf(wanted)<0) continue;
  const A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
  const offA=mul(invRigid(tr(M.bones[A.bone].origin)),make(A.origin,A.orientation));
  const offB=mul(invRigid(tr(M.bones[B.bone].origin)),make(B.origin,B.orientation));
  const J=make(j.origin,j.orientation);
  const fa=mul(invRigid(make(A.origin,A.orientation)),J);
  const fb=mul(invRigid(make(B.origin,B.orientation)),J);
  const WA=mul(fr.get(f).get(A.bone),offA), WB=mul(fr.get(f).get(B.bone),offB);
  const calcA=mul(WA,fa), calcB=mul(WB,fb);
  const rel=mul(invRigid(calcA),calcB);
  const R=[[rel[0],rel[1],rel[2]],[rel[4],rel[5],rel[6]],[rel[8],rel[9],rel[10]]];
  const engine=[Math.atan2(-R[2][1],R[2][2]), Math.asin(Math.max(-1,Math.min(1,R[2][0]))), Math.atan2(-R[1][0],R[0][0])].map(v=>v*DEG);
  const natural=[Math.atan2(-R[1][2],R[2][2]), Math.asin(Math.max(-1,Math.min(1,R[0][2]))), Math.atan2(-R[0][1],R[0][0])].map(v=>v*DEG);
  const lo=j.angular_lower_limit.map(v=>v*DEG), hi=j.angular_upper_limit.map(v=>v*DEG);
  const excess=(v)=>v.map((x,k)=>Math.max(0, lo[k]-x, x-hi[k])).reduce((a,b)=>Math.max(a,b),0);
  console.log(j.name, 'frame', f);
  console.log('   box  lo', lo.map(v=>v.toFixed(1)).join(','), ' hi', hi.map(v=>v.toFixed(1)).join(','));
  console.log('   engine  reading', engine.map(v=>v.toFixed(3)).join(', '), ' excess', excess(engine).toFixed(3));
  console.log('   natural reading', natural.map(v=>v.toFixed(3)).join(', '), ' excess', excess(natural).toFixed(3));
}
