const $ = s => document.querySelector(s)
const paths = {
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 pulse:'M2 12h5l3-9 4 18 3-9h5',
 clock:'M3 12a9 9 0 1 0 9-9 9 9 0 0 0-8 5M3 4v5h5M12 7v5l3 2',
 info:'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 11v5M12 8h.01',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 arrow:'M4 12h16m-6-6 6 6-6 6',
 warning:'M10.3 4a2 2 0 0 1 3.4 0l8 14a2 2 0 0 1-1.7 3H4a2 2 0 0 1-1.7-3zM12 10v4m0 3h.01',
 check:'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M8 12l3 3 5-6',
 percent:'M5 19 19 5M5 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M15 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
 pause:'M9 6v12M15 6v12',play:'M7 4l12 8-12 8z'
}
function icon(name){
 return '<svg width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[name]+'"/></svg>'
}
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)))
const colors=['#43d5ff','#ae8cff','#47e6b1']
const axes=['X','Y','Z']
const example = Array.from({length:100},(_,i)=>Array.from({length:6},(_,j)=>{
 const k=i-(j<3?61:38)
 const spike=Math.exp(-k*k/9)*Math.cos(k*2.6+j*.34)
 return +(Math.sin(i*2.1+j*4)*.14+Math.sin(i*.6+j*3)*.2+Math.cos(i*i*1.3+j)*.24+spike*[2.9,-2.4,1.6,2,-3,3][j]+Math.sin(i*2+j)*Math.exp(-((i-22)**2)/14)*.95).toFixed(3)
}))
const demo=Array.from({length:1284},(_,i)=>{
 const hit=(i*101+4)%1284<86, p=hit?.92-(i%8)*.03:.03+(i%11)*.017
 return {id:1284-i,timestamp:new Date(Date.now()-i*36000).toISOString(),device_id:'ESP32-01',prediction:hit?'POTHOLE':'NOT_POTHOLE',pothole_probability:p,latitude:null,longitude:null}
})
let live=false,health=null,stats={},historyRows=[],telemetry=null,offset=0,channel=0,paused=false,frozen,preview=null,busy=false
const muted=new Set()
const route=()=>['history','sensor'].includes(location.hash.slice(1))?location.hash.slice(1):'overview'
const samples=()=>route()==='sensor'&&preview?preview:paused?frozen:live?telemetry?.samples||[]:example
const fmt=n=>n.toLocaleString('en-US')
function metrics(){
 const {predictions:n,pothole_detections:p}=live?stats:{predictions:demo.length,pothole_detections:demo.filter(r=>r.prediction==='POTHOLE').length}
 const items=[['Total predictions',n,'pulse','#226afa'],['Potholes',p,'warning','#f36b39'],['No pothole',n-p,'check','#08ac80'],['Detection rate',n?(100*p/n).toFixed(1)+'%':'—','percent','#8656e7']]
 $('#metrics').innerHTML=items.map(([title,value,symbol,color],i)=>{
 const points=Array.from({length:30},(_,j)=>j*4+','+(30+Math.sin(j*1.32+i*3)*4+Math.cos(j*.65+i)*6+Math.sin(j*j+i)*4-j*.57)).join(' ')
 const spark='<svg class="spark" viewBox="0 0 116 46" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="g'+i+'" x2="0" y2="1"><stop stop-color="'+color+'" stop-opacity=".23"/><stop offset="100%" stop-color="'+color+'" stop-opacity="0"/></linearGradient></defs><polygon points="0,46 '+points+' 116,46" fill="url(#g'+i+')"/><polyline points="'+points+'" stroke="'+color+'" stroke-width="2.1" stroke-linejoin="round" fill="none"/></svg>'
 return '<article><div class="label"><span class="badge" style="--color:'+color+';--tint:'+color+'16">'+icon(symbol)+'</span>'+title+'</div><div class="row"><strong>'+(n==null?'—':fmt(value))+'</strong>'+(live?'':spark)+'</div></article>'
 }).join('')
}
function filtered(){
 const rows=live?historyRows:demo
 return route()==='history'&&$('#filter').value?rows.filter(r=>r.prediction===$('#filter').value):rows
}
function table(){
 const full=route()==='history',rows=filtered(),size=full?15:5
 if(offset>=rows.length)offset=0
 $('#tableTitle').textContent=full?'Detection log':'Recent detections'
 $('#all').hidden=full
 $('#filter').hidden=$('#pagination').hidden=!full
 $('#prev').disabled=offset===0
 $('#next').disabled=offset+size>=rows.length
 $('#page').textContent=rows.length?(offset+1)+'–'+Math.min(rows.length,offset+size)+' of '+fmt(rows.length):'0 records'
 const body=$('tbody')
 body.replaceChildren()
 for(const r of rows.slice(offset,offset+size)){
  const tr=body.insertRow(), hit=r.prediction==='POTHOLE'
  for(const v of ['#RS-'+String(r.id).padStart(4,'0'),new Date(r.timestamp).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'medium'}),r.device_id||'Direct API'])tr.insertCell().textContent=v
  tr.insertCell().innerHTML=hit?'<span class="tag alert">Pothole</span>':'<span class="tag">No pothole</span>'
  tr.insertCell().textContent=r.latitude==null?'—':r.latitude+', '+r.longitude
 }
 if(!rows.length){
  let cell=body.insertRow().insertCell()
  cell.colSpan=5
  cell.textContent='No matching detections.'
 }
 $('#export').disabled=!rows.length
}
const canvas=$('canvas'),ctx=canvas.getContext('2d')
function draw(hover){
 const rows=samples(),w=canvas.clientWidth,h=canvas.clientHeight
 if(!w||!h)return
 const dpr=window.devicePixelRatio||1
 canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr)
 const x=t=>39+(w-57)*t,y=t=>10+(h-40)*(1-t)/2
 const values=rows.map(r=>r.slice(channel,channel+3))
 const max=Math.max(1,Math.ceil(Math.max(...values.flat().map(Math.abs))/2)*2)
 const count=w>600?10:5
 ctx.font='12px Segoe UI, sans-serif';ctx.fillStyle='#9aacc6'
 function line(x1,y1,x2,y2){
  ctx.beginPath();ctx.moveTo(x1,y1);ctx.lineTo(x2,y2);ctx.stroke()
 }
 ctx.strokeStyle='#ffffff17';ctx.textAlign='right'
 for(let i=-2;i<=2;i++){
  const cy=y(i/2)
  line(x(0),cy,x(1),cy);ctx.fillText(i*max/2,29,cy+4)
 }
 ctx.textAlign='center'
 for(let i=0;i<=count;i++){
  const cx=x(i/count)
  line(cx,y(-1),cx,y(1));ctx.fillText((i/count).toFixed(1)+'s',cx,h-5)
 }
 $('#source').textContent=(route()==='sensor'&&preview?'Local preview':paused?'Paused':live?telemetry?telemetry.device_id+' · '+new Date(telemetry.timestamp).toLocaleTimeString():'Waiting for data':'ESP32-01 · Demo')+'  ·  100 Hz  ·  '+rows.length+' samples'
 if(!rows.length)ctx.fillText('Waiting for sensor readings',w/2,y(0)-10)
 colors.forEach((color,j)=>{
  if(muted.has(j))return
  ctx.strokeStyle=color;ctx.lineWidth=1.8;ctx.beginPath()
  values.forEach((r,i)=>ctx.lineTo(x(i/100),y(r[j]/max)))
  ctx.stroke()
  if(rows.length===1){ctx.fillStyle=color;ctx.fillRect(x(0)-2,y(values[0][j]/max)-2,4,4)}
 })
 const tip=$('output')
 tip.hidden=true
 if(typeof hover==='number'&&rows.length){
  const i=Math.max(0,Math.min(rows.length-1,Math.round((hover-39)*100/(w-57))))
  const cx=x(i/100)
  ctx.strokeStyle='#ffffff88';ctx.lineWidth=1;line(cx,y(-1),cx,y(1))
  tip.textContent=(i/100).toFixed(2)+' s\n'+values[i].map((v,j)=>axes[j]+'  '+v.toFixed(3)).join('\n')
  tip.hidden=false;tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,cx+9))+'px'
 }
}
function controls(){
 $('#acc').classList.toggle('chosen',!channel)
 $('#gyro').classList.toggle('chosen',!!channel)
 $('#pause').innerHTML=icon(paused?'play':'pause')
 $('#pause').title=paused?'Resume updates':'Pause updates'
 $('#pause').setAttribute('aria-label',$('#pause').title)
 $('#pause').hidden=!live||!!(preview&&route()==='sensor')
 $('#legend').replaceChildren()
 axes.forEach((axis,j)=>{
  const b=document.createElement('button')
  b.textContent=axis+'-axis';b.style.setProperty('--axis',colors[j])
  b.className=muted.has(j)?'off':''
  b.setAttribute('aria-pressed',!muted.has(j))
  b.onclick=()=>{muted.has(j)?muted.delete(j):muted.add(j);controls()}
  $('#legend').append(b)
 })
 draw()
}
function render(){
 const page=route()
 $('h1').textContent={overview:'Overview',history:'History',sensor:'Sensor lab'}[page]
 document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+page))
 $('#metrics').hidden=page!=='overview'
 $('#signal').hidden=page==='history'
 $('#records').hidden=$('#export').hidden=page==='sensor'
 $('#lab').hidden=page!=='sensor'
 $('.select').classList.toggle('live',live)
 $('#submit').disabled=!live||!health
 $('#submit').title=live?'Send to the local backend':'Select Live data to submit'
 $('#notice').hidden=!live
 $('#notice').textContent=!health?'API unavailable. Reconnecting…':!health.model_loaded?'Model offline. You can still view raw readings and send samples from Sensor lab.':''
 if(!$('#notice').textContent)$('#notice').hidden=true
 metrics();table();controls()
}
async function get(url){
 const res=await fetch(url,{signal:AbortSignal.timeout(5000)})
 if(!res.ok)throw Error('Request failed')
 return res.json()
}
async function sync(){
 if(busy)return
 busy=true
 try{
  health=await get('/health')
  if(live){
   const [s,t]=await Promise.all([get('/api/statistics'),get('/api/telemetry')])
   telemetry=t
   if(s.predictions!==historyRows.length){
    const rows=[]
    for(let i=0;i<s.predictions;i+=500)rows.push(...await get('/api/history?limit=500&offset='+i))
    historyRows=rows
   }
   stats=s
  }
 }catch{health=null}
 finally{
  busy=false
  $('#api').textContent=health?'API online':'API offline'
  $('#api').classList.toggle('ok',!!health)
  if(live)render()
 }
}
window.onhashchange=()=>{offset=0;render()}
$('#mode').onchange=e=>{live=e.target.value==='live';paused=false;preview=null;offset=0;render();sync()}
$('#filter').onchange=()=>{offset=0;table()}
$('#prev').onclick=()=>{offset-=15;table()}
$('#next').onclick=()=>{offset+=15;table()}
$('#acc').onclick=()=>{channel=0;controls()}
$('#gyro').onclick=()=>{channel=3;controls()}
$('#pause').onclick=()=>{frozen=samples();paused=!paused;controls()}
canvas.onpointermove=e=>draw(e.offsetX)
canvas.onpointerleave=()=>draw()
new ResizeObserver(()=>draw()).observe(canvas)
$('#info').onclick=()=>{
 $('#details').textContent=health?'API online · '+(health.model_loaded?'Model loaded':'Model offline'):'API unavailable'
 $('dialog').showModal()
}
$('#export').onclick=()=>{
 const fields=['id','timestamp','device_id','prediction','pothole_probability','latitude','longitude']
 const csv=[fields.join(','),...filtered().map(r=>fields.map(key=>{
  const val=r[key]??''
  return key==='device_id'&&String(val).startsWith('-')?"'"+val:val
 }).join(','))].join('\r\n')
 const link=document.createElement('a')
 link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}))
 link.download='roadsense-'+(live?'live':'demo')+'.csv';link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
$('#example').onclick=()=>{$('#input').value=JSON.stringify(example);$('#preview').click()}
function read(){
 const rows=JSON.parse($('#input').value)
 if(!Array.isArray(rows)||!rows.length||rows.length>100||!rows.every(r=>Array.isArray(r)&&r.length===6&&r.every(Number.isFinite)))throw Error()
 return rows
}
$('#preview').onclick=()=>{
 try{preview=read();$('#feedback').textContent='Previewing '+preview.length+' samples locally.';controls()}
 catch{$('#feedback').textContent='Use 1–100 JSON rows of six finite numbers.'}
}
$('#submit').onclick=async()=>{
 try{
  const rows=read()
  const res=await fetch('/api/telemetry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({device_id:'browser-lab',samples:rows})})
  if(!res.ok)throw Error()
  preview=null;paused=false;$('#feedback').textContent='Stored '+rows.length+' samples for browser-lab.';sync()
 }catch{$('#feedback').textContent='Could not send. Check your JSON rows and API connection.'}
}
render();sync();setInterval(()=>{if(!document.hidden)sync()},4000)
