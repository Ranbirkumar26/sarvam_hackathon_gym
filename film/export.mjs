import * as M from './motion.js';import fs from'fs';
const A=72*Math.PI/180,J=['shoulder','hip','knee','ankle','elbow','wrist'];
const run=(set,end)=>{const o=[];for(let i=0;i<=end*30;i++){const p=M.pose(set,i/30-1);o.push([i/30-1+1,J.flatMap(j=>['L','R'].flatMap(k=>{const q=p[j+k];return[.8+.5*(q[0]*Math.sin(A)+q[2]*Math.cos(A)),.93-.5*q[1],.96]}))])}return o};
fs.writeFileSync('poses.json',JSON.stringify({set:run(M.SET,27),easy:run(M.COMPARE.easy,15),hard:run(M.COMPARE.hard,24)}));
