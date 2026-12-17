const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('output/codex/preview.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
function widget(){return {attr:{},dataset:{},setAttribute(k,v){this.attr[k]=v}}}
const sky=widget(),choices=Array.from({length:6},widget);
const bar=widget(),bg=widget(),q=widget(),project=widget(),status=widget(),pet=widget(),tab=widget(),wave=widget();
pet.firstElementChild={};bar.previousElementSibling=bg;wave.children=Array.from({length:11},widget);
const face={getBoundingClientRect:()=>({top:0,left:0}),clientWidth:466,clientHeight:466,
 setPointerCapture(){},querySelector:q=>q==="#weather"?sky:wave,querySelectorAll:q=>q.includes('translate')?[tab,pet]:q.includes('text')?[globalQuota,project,status]:[bg,bar]};
const globalQuota=q,buttons=Array.from({length:5},widget);
let timer;
const c=vm.createContext({document:{querySelector:()=>face,querySelectorAll:q=>q.includes("#sky")?choices:buttons},
 matchMedia:()=>({matches:true}),setTimeout:f=>{timer=f;return 1},clearTimeout:()=>{timer=null}});
vm.runInContext(script,c);
assert.equal(q.textContent,'6d  81%');
for(const [minutes,label] of [[7200,'5d'],[1440,'1d'],[1380,'23h'],[60,'1h'],[59,'59m'],[1,'1m'],[0,'']]){
 assert.equal(c.resetTag(minutes),label);
}
function gesture(x,y,toX,toY){
 face.onpointerdown({clientX:x,clientY:y});
 if(toX!==undefined)face.onpointermove({clientX:toX,clientY:toY});
 face.onpointerup({type:'pointerup'});
}
assert.equal(project.textContent,'开发板 · 蓝牙连接');
buttons[4].onclick();assert.equal(status.textContent,'请在 Mac 打开对话');
assert.equal(project.textContent,'');assert.equal(bar.attr.width,0);
buttons[1].onclick();
gesture(233,250,233,120);assert.match(project.textContent,/2\/3/);
gesture(233,150,233,240);assert.match(project.textContent,/1\/3/);
assert.ok(!html.includes('ChatGPT')&&!html.includes('>Dot<'));
assert.ok(html.includes('>Codex<'));
gesture(350,230,220,233);assert.match(project.textContent,/1\/3/);
gesture(140,225,240,250);assert.match(project.textContent,/1\/3/);
gesture(144,82);assert.match(project.textContent,/1\/3/);
face.onpointerdown({clientX:235,clientY:225});timer();assert.equal(wave.attr.opacity,1);
face.onpointermove({clientX:360,clientY:225});assert.equal(wave.attr.opacity,0);
assert.match(project.textContent,/1\/3/);
console.log('Offline preview vertical swipes, ignored horizontal swipes, hold and cancel passed');

for(let i=0;i<6;i++){
 choices[i].onclick();assert.equal(choices[i].attr['aria-pressed'],true);
 assert.equal(sky.innerHTML.includes('<image'),i!==0);
}
const wx=require('../design/buddy/weather.cjs');
for(let i=1;i<=5;i++){
 const frames=wx.frames[i];
 assert.equal(frames.length,64);
 assert.ok(new Set(frames.map(f=>JSON.stringify(f))).size>=30);
 for(const frame of frames)for(const [name,x,y,a] of frame){
   const {w,h}=wx.sprites[name];
   assert.ok(y>=145&&y+h<=346&&a>0&&a<=255);
   for(const u of [x,x+w])for(const v of [y,y+h])assert.ok(Math.hypot(u-233,v-233)<=203)
 }
}
console.log("Weather, all 320 frames clear of the ring and labels");
