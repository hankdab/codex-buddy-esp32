const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('output/codex/preview.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
function widget(){return {attr:{},dataset:{},setAttribute(k,v){this.attr[k]=v}}}
const sheet=widget(),title=widget(),sky=widget(),choices=Array.from({length:6},widget);
const bar=widget(),bg=widget(),q=widget(),project=widget(),status=widget(),pet=widget(),tab=widget(),wave=widget();
pet.firstElementChild={};bar.previousElementSibling=bg;
const face={...widget(),getBoundingClientRect:()=>({top:0,left:0}),clientWidth:466,clientHeight:466,
 setPointerCapture(){},querySelector:q=>q==="#weather"?sky:q==="#titleHighlight"?title:q==="#linkSheet"?sheet:wave,querySelectorAll:q=>q.includes('translate')?[tab,pet]:q.includes('text')?[globalQuota,project,status]:[bg,bar]};
const globalQuota=q,buttons=Array.from({length:5},widget);
let timer,now=10000;const timers=new Map();
const c=vm.createContext({document:{querySelector:()=>face,querySelectorAll:q=>q.includes("#sky")?choices:buttons},
 matchMedia:()=>({matches:true}),Date:{now:()=>now},
 setTimeout:(f,t)=>{timer=f;timers.set(t,f);return t},clearTimeout:t=>{timers.delete(t);timer=null}});
vm.runInContext(script,c);
assert.equal(q.textContent,'6d  81%');
for(const [minutes,label] of [[7200,'5d'],[1440,'1d'],[1380,'23h'],[60,'1h'],[59,'59m'],[1,'1m'],[0,'']]){
 assert.equal(c.resetTag(minutes),label);
}
function gesture(x,y,toX,toY){
 face.onpointerdown({clientX:x,clientY:y});
 if(toX!==undefined)face.onpointermove({clientX:toX,clientY:toY});
 face.onpointerup({type:'pointerup',clientX:toX??x,clientY:toY??y});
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
assert.equal(wave.innerHTML.split("<image").length-1,13);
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
for(const {w,h,p} of Object.values(wx.sprites)){
 assert.equal(w*h%4,0);
 for(let a=3;a<p.length;a+=4)assert.ok(p[a]===0||p[a]===255,'pixel edges must be sharp');
}
for(const [mode,key] of [[1,'sun'],[2,'cloud'],[3,'wet'],[4,'snowground'],[5,'gust']])
 for(const f of wx.frames[mode])assert.ok(f.some(([name])=>name.startsWith(key)),key);
for(const frame of wx.voice){
 assert.equal(frame[0][0],'mic');assert.equal(frame.length,13);
 for(const [name,x,y] of frame){
  const {w,h}=wx.sprites[name];assert.ok(y>=346 && y+h<=410);
  for(const u of [x,x+w])for(const v of [y,y+h])assert.ok(Math.hypot(u-233,v-233)<=203);
 }
}

gesture(233,85);assert(!timers.has(800)&&!sheet.innerHTML);
gesture(233,85,252,85);assert(!timers.has(800)&&!sheet.innerHTML);
gesture(288,128);assert(!timers.has(800));
function openSheet(){
 face.onpointerdown({clientX:222,clientY:85});
 assert.equal(title.attr.opacity,1);timers.get(800)();
 face.onpointerup({clientX:333,clientY:185});
 assert.equal(title.attr.opacity,0);
}
openSheet();assert.match(sheet.innerHTML,/已连接 Mac/);
gesture(330,186,330,213);assert.match(sheet.innerHTML,/已连接 Mac/);
gesture(330,186);assert.match(sheet.innerHTML,/蓝牙已关闭/);
assert.equal(sky.innerHTML,'');assert.equal(status.textContent,'蓝牙已关闭');
gesture(330,186);assert.match(sheet.innerHTML,/蓝牙已关闭/);
gesture(233,370);assert.equal(sheet.innerHTML,'');
now+=900;openSheet();assert.match(sheet.innerHTML,/蓝牙已关闭/);
gesture(330,186);assert.match(sheet.innerHTML,/等待连接 Mac/);
timers.get(1800)();assert.match(sheet.innerHTML,/已连接 Mac/);
timers.get(6000)();assert.equal(sheet.innerHTML,'');
assert.equal(project.textContent,'开发板 · 蓝牙连接');
assert.equal(q.textContent,'6d  81%');
console.log('Bluetooth preview held title, switch, cancel, debounce, auto-dismiss and reconnect passed');
