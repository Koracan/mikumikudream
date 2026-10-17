
// Independent check of the fix's premise: where does the joint frame land in each body's local space?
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
const load=p=>{const m=new Map();for(const l of fs.readFileSync(p,'utf8').split(/\r?\n/)){if(!l.trim())continue;const r=JSON.parse(l);m.set(Number(r.idx),r.m);}return m;};
const M=JSON.parse(fs.readFileSync(process.argv[2],'utf8')).models[0];
const restBones=load(process.argv[3]);       // dump_bones, no motion, frame 0
const posedBones=load(process.argv[4]);      // dump_bones with the motion, frame 0
function bodyWorld(bones, rb){const base=tr(rb.bone>=0?M.bones[rb.bone].origin:rb.origin);const off=mul(invRigid(base),make(rb.origin,rb.orientation));return mul(bones.get(rb.bone),off);}
let rows=[];
for(const j of M.joints){
  const A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
  const J=make(j.origin,j.orientation);
  const faOld=invRigid(bodyWorld(posedBones,A)).length?mul(invRigid(bodyWorld(posedBones,A)),J):null;
  const fbOld=mul(invRigid(bodyWorld(posedBones,B)),J);
  const faNew=mul(invRigid(make(A.origin,A.orientation)),J);
  const fbNew=mul(invRigid(make(B.origin,B.orientation)),J);
  const d=(f,g)=>Math.hypot(f[3]-g[3],f[7]-g[7],f[11]-g[11]);
  rows.push({j:j.name, oldA:Math.hypot(faOld[3],faOld[7],faOld[11]), newA:Math.hypot(faNew[3],faNew[7],faNew[11]),
             oldB:Math.hypot(fbOld[3],fbOld[7],fbOld[11]), newB:Math.hypot(fbNew[3],fbNew[7],fbNew[11]),
             movedA:d(faOld,faNew), movedB:d(fbOld,fbNew)});
}
rows.sort((a,b)=>b.movedA-a.movedA);
console.log('joint frame origin in the body-local space (units from the body origin):');
console.log('  joint            |A| old -> new   |B| old -> new   frame moved by');
for(const r of rows.slice(0,10)) console.log('  '+r.j.padEnd(14)+r.oldA.toFixed(2).padStart(7)+' ->'+r.newA.toFixed(2).padStart(6)+'   '+r.oldB.toFixed(2).padStart(7)+' ->'+r.newB.toFixed(2).padStart(6)+'   A '+r.movedA.toFixed(2)+' / B '+r.movedB.toFixed(2));
const maxA=Math.max(...rows.map(r=>r.movedA)), maxNew=Math.max(...rows.map(r=>r.newA));
console.log('max |A| under the new formula =', maxNew.toFixed(3), '; max frame displacement old->new =', maxA.toFixed(3));
