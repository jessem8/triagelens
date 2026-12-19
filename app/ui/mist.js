export default function () {
  const app = document.querySelector('.stApp');
  if (!app || app.querySelector('#tl-mist')) return;
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  canvas.id = 'tl-mist';
  canvas.setAttribute('aria-hidden','true');
  app.prepend(canvas);
  app.dataset.mist = 'true';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const grid = Float32Array.from({length:4096}, () => Math.random());
  function noise(x, y) {
    const i = Math.floor(x), j = Math.floor(y);
    let a = x-i, b = y-j;
    a *= a*(3-2*a); b *= b*(3-2*b);
    const k = (i+64*j) & 4095;
    return (1-b)*((1-a)*grid[k]+a*grid[(k+1)&4095]) +
           b*((1-a)*grid[(k+64)&4095]+a*grid[(k+65)&4095]);
  }
  const w = canvas.width = 160, h = canvas.height = 96;
  const pixels = ctx.createImageData(w,h);
  let last = 0, t = 0;
  function frame(now) {
    if (!canvas.isConnected) return;
    requestAnimationFrame(frame);
    if (now-last < 50) return;
    const dt = Math.min(now-last,100);
    last = now;
    if (t && (reduced.matches || app.querySelector('.st-key-pause-fog input:checked'))) return;
    t += dt*.00019;
    for (let j=0, k=0;j<h;j++) for (let i=0;i<w;i++,k+=4) {
      const x=i/w*4.4, y=j/h*3.2;
      const curl=noise(x*.8+t,y*.9-t*.6);
      const u=x+curl*1.6, v=y+noise(y+t*.5,x-t)*1.3;
      const density=.56*noise(u+t,v)+.28*noise(u*2-t,v*2+t)+.16*noise(u*4,v*4-t);
      const strength=Math.max(0,Math.min(1,(density-.22)*1.95));
      pixels.data[k]=8+52*curl;
      pixels.data[k+1]=117+95*curl;
      pixels.data[k+2]=193-30*curl;
      pixels.data[k+3]=strength*(245-145*Math.sin(Math.PI*j/h));
    }
    ctx.putImageData(pixels,0,0);
  }
  requestAnimationFrame(frame);
}
