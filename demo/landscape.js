// 程序绘制远山、雾带、松林与望楼。画景使用独立随机序列。
(() => {
  const canvas = document.querySelector('#art');
  canvas.width=2400; canvas.height=320;
  const c=canvas.getContext('2d');
  c.scale(2,2);
  let seed=133;
  const rand=()=> (seed=seed*16807%2147483647)/2147483647;
  c.fillStyle='#f4e9cf'; c.fillRect(0,0,1200,160);
  c.fillStyle='#c65b40';c.beginPath();c.arc(758,45,26,0,Math.PI*2);c.fill();
  function line(x,y,a,b,color,w=1) {
    c.strokeStyle=color;c.lineWidth=w;c.beginPath();c.moveTo(x,y);c.lineTo(a,b);c.stroke();
  }
  function pine(x,y,h,col){
    line(x,y,x+1,y-h,col,1);
    for(let j=0;j<17;j++){
      let t=rand()*.8;
      line(x+1,y-h+h*t,x+(rand()-.5)*h*(.2+t*.6),y-h+h*t+h*.13,col,1.6);
    }
  }
  function range(points,col,trees){
    const fill=c.createLinearGradient(0,30,0,165);
    fill.addColorStop(0,col);fill.addColorStop(1,trees?col:'#f1ecd9');
    let noise=0;
    for(let i=1;i<points.length;i++){
      const [a,b]=points[i-1],[d,e]=points[i];
      for(let x=a;x<d;x+=.5){
        noise=noise*.94+(rand()-.5)*2.5;
        const y=b+(e-b)*(x-a)/(d-a)+noise+Math.sin(x/7)*2;
        c.fillStyle=fill;c.fillRect(x,y,1,165-y);
        if(rand()<.35)line(x,y,x-6,y+rand()*35,'#fff9e517',.8);
        if(trees&&rand()<.14)pine(x,y+3,4+rand()*trees,col);
      }
    }
  }
  range([[0,110],[340,42],[460,68],[540,32],[570,48],[609,22],[680,65],[721,58],[776,81],[846,36],[865,42],[912,13],[1030,55],[1200,11]],'#a6b5a7',0);
  range([[0,149],[410,74],[461,86],[530,58],[606,96],[658,57],[701,79],[742,98],[813,82],[946,46],[997,62],[1110,26],[1200,59]],'#648b80',0);
  range([[0,136],[322,76],[455,109],[524,77],[600,116],[688,138],[760,128],[837,100],[925,85],[1110,60],[1200,15]],'#426f66',0);
  for(let i=0;i<145;i++){
    let x=430+rand()*650,y=120+rand()*40;
    line(x,y,x+rand()*110,y,'#fff7dd63',rand()*1.6);
  }
  range([[0,140],[480,109],[565,136],[684,163],[758,154],[845,120],[890,104],[962,115],[1019,82],[1173,117],[1200,95]],'#26544d',15);
  const dark='#183e38';
  function tower(x,y){
    c.fillStyle=dark;c.fillRect(x-10,y-10,20,20);
    for(let k=0;k<4;k++){
      let top=y-8-k*12,w=23-k*3;
      c.fillStyle=dark;c.fillRect(x-w*.53,top-4,w*1.06,11);
      for(let d=-1;d<=1;d++)line(x+d*5,top+1,x+d*5,top+5,'#e9cc92',1.5);
      c.beginPath();c.moveTo(x-w,top-4);c.quadraticCurveTo(x-w*.6,top,x,top-13);
      c.quadraticCurveTo(x+w*.6,top,x+w,top-4);c.lineTo(x+w*.7,top);
      c.lineTo(x-w*.7,top);c.fill();
    }
    line(x,y-53,x,y-66,dark,1.5);
  }
  tower(888,107);
  for(let i=0;i<20;i++)pine(927+rand()*46,121,13+rand()*34,dark);
  for(let i=0;i<7;i++){
    const x=604+rand()*108,y=23+rand()*25,w=2+rand()*4;
    line(x-w,y-2,x,y+1,dark);line(x,y+1,x+w,y-3,dark);
  }
  let data=c.getImageData(0,0,2400,320);
  for(let i=0;i<data.data.length;i+=4){
    const n=(rand()-.5)*14;
    for(let j=0;j<3;j++)data.data[i+j]+=n;
  }
  c.putImageData(data,0,0);
})();
