
const fs=require('fs');
const M=JSON.parse(fs.readFileSync('build/recon/inspect-miku.json','utf8')).models[0];
const names=['ﾈｸﾀｲ１','ﾈｸﾀｲ２','ﾈｸﾀｲ３','ﾈｸﾀｲ４','ﾈｸﾀｲ５','左髪３','左髪４','左髪５','左髪６','しっぽ２'];
for(const j of M.joints){
  if(!names.includes(j.name)) continue;
  const A=M.rigid_bodies[j.rigid_body_a], B=M.rigid_bodies[j.rigid_body_b];
  const mb=M.bones;
  const flag=m=>m===0?'bone-driven(kinematic)':(m===1?'physics':(m===2?'physics+bone-align':'?'));
  const deg=v=>v.map(x=>(x*180/Math.PI).toFixed(0)).join(',');
  console.log(j.name.padEnd(9)+' | A '+A.name.padEnd(10)+' mode '+A.mode_byte+' '+flag(A.mode_byte).padEnd(24)
    +' | B '+B.name.padEnd(10)+' mode '+B.mode_byte+' '+flag(B.mode_byte).padEnd(24)
    +' | box lo ['+deg(j.angular_lower_limit)+'] hi ['+deg(j.angular_upper_limit)+']');
}
