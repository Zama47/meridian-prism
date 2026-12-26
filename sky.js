const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d')
function draw(){
 const w=canvas.width=Math.round(canvas.clientWidth/3),h=canvas.height=Math.round(canvas.clientHeight/3)
 let seed=32
 const rand=()=> (seed=seed*16807%2147483647)/2147483647
 function box(x,y,a,b,c){ctx.fillStyle=c;ctx.fillRect(Math.floor(x),Math.floor(y),a,b)}
 const horizon=h*(w<h?.43:.77), sx=w*.76,sy=horizon*.51,r=Math.floor(Math.min(w*.114,horizon*.22))
 const sky=ctx.createLinearGradient(0,0,0,horizon)
 ;['#182340','#64517b','#dc7973','#ffbd76'].forEach((c,i)=>sky.addColorStop(i/3,c))
 box(0,0,w,h,sky)
 for(let i=0;i<w/3;i++)box(rand()*w,rand()*sy,1,1,'#ffefd399')
 for(let y=-r;y<=r;y++){let a=Math.round(Math.sqrt(r*r-y*y));box(sx-a,sy+y,2*a,1,'#ffdd94')}
 for(let i=0;i<36;i++)box(rand()*w,sy*(.65+rand()),Math.floor(rand()*32)+3,1,'#ffc28a66')
 ;['#91546a','#563f60','#332e4a','#141e30'].forEach((color,k)=>{
 let noise=0
 for(let x=0;x<w;x++){
 noise=noise*.88+rand()*2-1
 const top=Math.round(horizon*(.98+k*.115-.34*Math.abs(Math.sin((x-sx)/41+k*.38))-.09*Math.sin(x/8+k))+noise)
 box(x,top,1,h,color)
 if(k>=2&&rand()<.16){
 let size=Math.floor(rand()*5)+k
 for(let a=0;a<size;a++)box(x-a,top-size*3+a*3,2*a+1,4,color)
 }
 }
 })
}
new ResizeObserver(draw).observe(canvas)
