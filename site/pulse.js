// A projected (2,3) torus knot. Each filament follows a moving normal frame.
const canvas = document.querySelector('canvas'), ctx = canvas.getContext('2d')
const pause = document.querySelector('#pause'), reduced = matchMedia('(prefers-reduced-motion: reduce)')
const {sin, cos, PI, hypot} = Math, tau = 2*PI
let time = 0, last = 0, playing = !reduced.matches, visible = true, frame
function spine(t) {
  const r = 1.9 + .81*cos(3*t)
  return [r*cos(2*t), r*sin(2*t), 1.15*sin(3*t)]
}
const N = 240, M = 34
const pieces = Array.from({length:N}, (_,i) => {
  const t = i*tau/N, p = spine(t), q = spine(t+.001)
  const [dx,dy,dz] = q.map((x,k)=>x-p[k])
  const n = hypot(dx,dy), l = hypot(dx,dy,dz)
  return {p, t, normal:[dy/n,-dx/n,0], binormal:[dx*dz/(n*l),dy*dz/(n*l),-n/l]}
})
function draw() {
  const width = canvas.width, unit = width/7.5, tilt = .4 + sin(time*.39)*.21
  const roll = -.54 + time*.13, a=cos(roll), b=sin(roll), c=cos(tilt), d=sin(tilt)
  ctx.setTransform(1,0,0,1,0,0)
  ctx.clearRect(0,0,width,width)
  ctx.translate(width*.5,width*.49)
  const strips = pieces.map(({p,t,normal,binormal},i)=>{
    const ring=[], pulse = Math.pow(Math.max(0,cos(t*3-time*2.4)),15)
    const radius = .42 + .065*sin(6*t-time*1.5) + pulse*.14
    const twist = 2*t + .28*sin(3*t+time) + time*.32
    for(let j=0;j<M;j++){
      const v = tau*j/M + twist
      const r = radius*(1+.05*sin(v*5+t*8))
      const u = r*cos(v), w = r*sin(v)
      const x = p[0]+u*normal[0]+w*binormal[0]
      const y = p[1]+u*normal[1]+w*binormal[1]
      const z = p[2]+u*normal[2]+w*binormal[2]
      const h = b*x+a*y, depth = h*d+z*c, scale = unit*11/(11-depth)
      ring.push([(a*x-b*y)*scale,(h*c-z*d)*scale,depth])
    }
    return {ring,i,z:(b*p[0]+a*p[1])*d+p[2]*c,pulse}
  })
  const order = [...strips].sort((a,b)=>a.z-b.z)
  // Opaque core and reflected filaments in painter's order.
  ctx.lineCap='round'
  for (let {ring,i,z,pulse} of order) {
    const next=strips[(i+1)%N].ring
    const front = ring.map((p,j)=>[p,j]).sort(([p],[q])=>p[2]-q[2])
    for (const [p,j] of front){
      const q=next[j], h=(p[2]-z+.55)/1.1
      const light=Math.max(0,Math.min(1,h*.6+.17+z*.105))
      const spark=(j%7===0?.2:0)+pulse*.32
      const red=98+light*168, green=4+light*31+spark*220, blue=4+light*14+spark*100
      ctx.strokeStyle='rgb('+red+','+green+','+blue+')'
      ctx.lineWidth=unit*(.012+.011*light+(j%7===0?.014:0))
      ctx.beginPath();ctx.moveTo(p[0],p[1]);ctx.lineTo(q[0],q[1]);ctx.stroke()
    }
  }
  // Independent orbiting embers with depth-dependent parallax.
  for(let i=0;i<210;i++){
    const u=sin(i*17)*PI+time*.12, r=1.6+1.9*Math.abs(sin(i*65))
    ctx.fillStyle='rgba(255,82,39,'+(.38+.3*sin(time*2+i))+')'
    ctx.beginPath();ctx.arc(unit*r*cos(u),unit*r*sin(u),unit*(.003+.01*(i%5)/5),0,tau);ctx.fill()
  }
}
function animate(t) {
  if(!playing||!visible) return
  if (t-last>40) {time+=Math.min(.08,(t-last)/1000);last=t;draw()}
  frame=requestAnimationFrame(animate)
}
function reset() {
  cancelAnimationFrame(frame)
  pause.textContent=playing?'Ⅱ':'▶'
  pause.setAttribute('aria-label',playing?'Pause animation':'Play animation')
  if(playing&&visible)frame=requestAnimationFrame(animate)
}
pause.onclick=()=>{playing=!playing;reset()}
reduced.onchange=()=>{playing=!reduced.matches;reset()}
new ResizeObserver(()=>{
  canvas.width=canvas.height=Math.min(1300,Math.round(canvas.clientWidth*Math.min(2,devicePixelRatio)))
  draw()
}).observe(canvas)
new IntersectionObserver(([e])=>{visible=e.isIntersecting;reset()}).observe(canvas)
document.querySelectorAll('[data-copy],[data-install]').forEach(btn=>btn.onclick=async()=>{
  try{
    await navigator.clipboard.writeText(btn.dataset.copy||document.querySelector('#install').textContent)
    btn.textContent='Copied'
  }catch{btn.textContent='Select text'}
  setTimeout(()=>btn.textContent='Copy',1800)
})
const app=document.querySelector('#framework'), workload=document.querySelector('#case'), results=document.querySelector('#results')
fetch('results.json').then(r=>r.json()).then(rows=>{
  function chart(){
    const scores=rows.filter(r=>r.app===app.value&&r.case===workload.value)
    const peak=Math.max(1,...scores.map(r=>r.rps))
    results.replaceChildren()
    for(const name of ['Pulse','Uvicorn','Granian','Hypercorn']){
      const r=scores.find(r=>r.server===name.toLowerCase())
      const row=document.createElement('div'), bar=document.createElement('div'), fill=document.createElement('b'), num=document.createElement('code')
      row.className='bar';fill.style.width=(r?100*r.rps/peak:0)+'%'
      num.textContent=r?Math.round(r.rps).toLocaleString('en-US')+' /s · '+r.p99_ms.toFixed(1)+' ms':'No qualifying run'
      bar.append(fill);row.append(name,bar,num);results.append(row)
    }
  }
  app.onchange=workload.onchange=chart;chart()
}).catch(()=>results.textContent='Open the raw results on GitHub to see the comparison.')
