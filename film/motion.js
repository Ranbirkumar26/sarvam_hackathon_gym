// How the 3D lifter moves. The film draws these poses, and coach.py sends the same ones to the app's real coach.
const cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),R=Math.PI/180;
const ease=x=>(1-Math.cos(Math.PI*cl(x)))/2;
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k),len=a=>Math.hypot(...a),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
// middle joint of a two-part limb from a to b, bending towards `pole`
function bend(a,b,l1,l2,pole){const d=sub(b,a),D=cl(len(d),.001,l1+l2-1e-4),n=mul(d,1/len(d)),x=(l1*l1-l2*l2+D*D)/(2*D),h=Math.sqrt(Math.max(0,l1*l1-x*x));let p=sub(pole,mul(n,dot(pole,n)));p=mul(p,1/len(p));return add(a,add(mul(n,x),mul(p,h)))}
const SHIN=.43,THIGH=.43,BACK=.5,ARM=.29,FORE=.26,W=.19;
function build(sh,hip,knees,feet,hands,pole,bar,head){const p={bar,head,mid:sh,pel:hip};[1,-1].forEach((s,i)=>{const k='LR'[i],S=add(sh,[0,0,s*W]);p['shoulder'+k]=S;p['hip'+k]=add(hip,[0,0,s*.1]);p['knee'+k]=knees[i];p['ankle'+k]=feet[i];p['wrist'+k]=hands[i];p['elbow'+k]=bend(S,hands[i],ARM,FORE,[pole[0],pole[1],pole[2]*s])});return p}
// u: 0 standing, 1 bottom. deep: thigh angle at the bottom (90 = level)
export function squat(u,deep=99,tip=0){const a=33*R*Math.min(1,u*deep/99),f=(3+(deep-3)*u)*R,kx=.0+SHIN*Math.sin(a),ky=.09+SHIN*Math.cos(a),hx=kx-THIGH*Math.sin(f),hy=ky+THIGH*Math.cos(f);
 const b=Math.asin(cl((.05-hx)/BACK,-.9,.9))+tip*R*u,sh=[hx+BACK*Math.sin(b),hy+BACK*Math.cos(b),0],bar=add(sh,[-.085*Math.cos(b*.6),.05,0]);
 const head=add(sh,[.03+.10*Math.sin(b),.27,0]);
 return build(sh,[hx,hy,0],[1,-1].map(s=>[kx,ky,s*(.15+.07*u)]),[1,-1].map(s=>[0,.09,s*.17]),[1,-1].map(s=>add(bar,[0,0,s*.4])),[-.5,-1,.35],bar,head)}
export function press(u){const sh=[0,1.45,0],y=1.47+.50*u,bar=[.13*(1-u)+.02*u,y,0];return build(sh,[0,.95,0],[1,-1].map(s=>[.01,.52,s*.15]),[1,-1].map(s=>[0,.09,s*.17]),[1,-1].map(s=>add(bar,[0,0,s*.27])),[.5,-1,.3],bar,[-.02,1.72,0])}
export function bench(u){const sh=[0,.56,0],bar=[-.05-.0*u,.70+.38*(1-u),0];return build(sh,[-.5,.54,0],[1,-1].map(s=>[-.86,.52,s*.2]),[1,-1].map(s=>[-.8,.09,s*.24]),[1,-1].map(s=>add(bar,[0,0,s*.33])),[-.35,-1,1.1],bar,[.27,.60,0])}
// reps: [start, down, up, deep, stuck]
export const SET=[[0,1.05,.95,99],[3.55,1.05,.95,99],[6.35,.95,.85,74],[9.3,1.05,1.4,99],[13.6,1.05,2.4,99],[19.4,1.15,4.2,99,1]];
export const COMPARE={easy:[0,1,2,3,4,5].map(i=>[i*2.1,.8,.85,99]),hard:[.95,1.05,1.3,1.7,2.4,3.4].map((up,i,a)=>[a.slice(0,i).reduce((s,q)=>s+q+1.6,0),1,up,99,i>4?1:0])};
export function at(set,t){for(const[s,d,q,deep,stuck]of set){const x=t-s;if(x<0||x>d+q)continue;if(x<d)return[ease(x/d),deep];let k=(x-d)/q;
  if(stuck)k=k<.16?.5*ease(k/.16/2)*2*.86:k<.72?.43+.09*(k-.16)/.56+.008*Math.sin(k*70):.52+.48*ease((k-.72)/.28);else k=ease(k);return[1-k,deep]}return[0,99]}
export const pose=(set,t)=>squat(...at(set,t));
