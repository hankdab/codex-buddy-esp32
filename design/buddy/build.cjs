// React SVG artwork rendered at build time. ESP32 needs no JS engine.
const R = require('react'), h = R.createElement;
const {renderToStaticMarkup:render} = require('react-dom/server');
const {BatteryMedium,BatteryCharging,BatteryLow,MousePointer2,Bluetooth} = require('lucide-react');
const {Resvg} = require('@resvg/resvg-js');
const fs = require('fs'), path = require('path');
const root = path.resolve(__dirname,'../..');
const custom = process.argv.includes('--custom');
const cells = custom ? require('./atlas.cjs') : require('./embedded.cjs');
const weather=require('./weather.cjs');
const bg='#000000',ice='#39f5cb';
const range=n=>Array.from({length:n},(_,i)=>i);
const raw=(s)=>h('g',{dangerouslySetInnerHTML:{__html:s}});
const svg=(w,hgt,...layers)=>h('svg',{width:w,height:hgt,viewBox:'0 0 '+w+' '+hgt,xmlns:'http://www.w3.org/2000/svg'},...layers);
const move=(x,y,...c)=>h('g',{transform:'translate('+x+' '+y+')'},...c);
const box=(x,y,width,height,rx,fill,props={})=>h('rect',{x,y,rx,width,height,fill,...props});
const label=(x,y,text,size,fill,weight=500,align='middle')=>h('text',{x,y,fill,fontWeight:weight,fontSize:size,textAnchor:align,stroke:fill,strokeWidth:weight>=600?.55:.25,fontFamily:'PingFang SC, Helvetica Neue, Noto Sans SC, sans-serif'},text);
// Adapted from Magic UI Animated Circular Progress Bar (MIT), 330 degrees on the device.
function Ring({value}){
 const circumference=2*Math.PI*216.5,percentPx=circumference*330/360/100;
 const arc=(n,color)=>h('circle',{cx:233,cy:233,r:216.5,fill:'none',stroke:color,strokeWidth:19,
  strokeLinecap:'round',strokeDasharray:n*percentPx+' '+circumference,transform:'rotate(105 233 233)'});
 const angle=(105+3.3*value)*Math.PI/180;
 return h('g',{className:'meter'},arc(100,'#213037'),value>0&&arc(value,value<=15?'#ffae57':ice),value>0&&h('circle',{cx:233+216.5*Math.cos(angle),cy:233+216.5*Math.sin(angle),r:5,fill:'#fff'}));
}
const sprites={};
for(const [i,cell] of cells.entries())sprites[i]=svg(192,208,h('image',{width:192,height:208,href:'data:image/png;base64,'+cell.preview.toString('base64')}));
sprites.codex=svg(148,44,
 h('g',{fill:'none',stroke:ice,strokeWidth:3.1,strokeLinecap:'round',strokeLinejoin:'round'},
   h('rect',{x:14,y:7,width:30,height:30,rx:9}),
   h('path',{d:'M21 17l5 5-5 5M30 27h7'})),
 label(94,32,'Codex',28,'#f4f8ff',650));
sprites.pad=svg(192,192,
 box(0,0,192,192,0,'#000'),
 box(4,19,184,154,36,'#0c1a20',{stroke:'#346369',strokeWidth:2}),
 ...range(7).flatMap(i=>range(6).map(j=>h('circle',{cx:30+i*22,cy:41+j*22,r:2,fill:'#254750'}))),
 move(61,61,h(MousePointer2,{color:ice,size:70,fill:'#125957',strokeWidth:1.5})));
const opts={font:{fontFiles:[],defaultFontFamily:'PingFang SC'}};
const renderSvg=tree=>new Resvg(render(tree),opts).render();
if (custom || process.argv.includes('--weather')) {
const binary=[],index=[];
let offset=0;
const ids={},bounds=[];
function add(name,w,hgt,p,alpha=true){
 const opaque=!alpha;
 const b=Buffer.alloc(w*hgt*(opaque?2:3));
 for(let i=0;i<p.length;i+=4){
  const a=p[i+3];
  const channel=j=>a?Math.min(255,Math.round(p[i+j]*255/a)):0;
  b.writeUInt16LE(((channel(0)&248)<<8)|((channel(1)&252)<<3)|(channel(2)>>3),i/2);
  if(alpha)b[2*w*hgt+i/4]=a;
 }
 if(offset%4)throw Error('unaligned');
 binary.push(b); ids[name]=index.length;
 index.push('    ['+index.length+']={.header={.magic=LV_IMAGE_HEADER_MAGIC,.cf=LV_COLOR_FORMAT_'+(alpha?'RGB565A8':'RGB565')+',.w='+w+',.h='+hgt+',.stride='+(2*w)+'},.data_size='+b.length+',.data=buddy_data+'+offset+'}, // '+name);
 offset+=b.length;
}
if(!custom){
 // Preserve all custom frames, positions, branding and pad art byte-for-byte.
 const dir=path.join(root,'firmware/roundos/main');
 const positions=fs.readFileSync(path.join(dir,'assets/weather.inc'),'utf8').split('pet_pos[41][2]=')[1].split(';')[0];
 bounds.push(...positions.match(/\{\d+,\d+\}/g));
 const rows=fs.readFileSync(path.join(dir,'assets/buddy_sprites.c'),'utf8').split('\n').filter(s=>s.includes('.header='));
 const base=fs.readFileSync(path.join(dir,'buddy_sprites.bin'));
 for(const row of rows.slice(0,43)){
   const [,length,addr]=row.match(/data_size=(\d+),.data=buddy_data\+(\d+)/);
   if(+addr!==offset)throw Error('Unexpected sprite offset');
   offset+=+length;
   index.push(row);
 }
 if(bounds.length!==41||!index[42]?.endsWith('// pad')||offset>base.length)throw Error('Unexpected base atlas');
 binary.push(base.subarray(0,offset));
}else for(const [name,node] of Object.entries(sprites)){
 const cell=cells[name];
 if(!cell){
   const {width:w,height:hgt,pixels:p}=renderSvg(node);
   if(name==='codex')for(let i=0;i<p.length;i+=4){
     if(p[i+3]>0 && Math.hypot(159+(i/4)%w-233,63+Math.floor(i/4/w)-233)>195)throw Error('title too close to ring');
   }
   add(name,w,hgt,p,name!=='pad');continue;
 }
 // Pre-scale to avoid resampling two planes on every draw. Trim only clear borders.
 const p=new Resvg('<svg xmlns="http://www.w3.org/2000/svg" width="172" height="186"><image width="172" height="186" href="data:image/png;base64,'+cell.preview.toString('base64')+'"/></svg>',{font:{loadSystemFonts:false}}).render().pixels;
 let l=171,t=185,r=0,b=0;
 for(let i=0;i<p.length;i+=4)if(p[i+3]){
   const x=(i/4)%172,y=(i/4-x)/172;
   l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
 }
 l&=~3;r|=3;
 const w=r-l+1,h=b-t+1,trim=Buffer.alloc(w*h*4);
 for(let y=t;y<=b;y++)p.copy(trim,(y-t)*w*4,(y*172+l)*4,(y*172+r+1)*4);
 bounds.push('{'+(147+l)+','+(153+t)+'}');
 add(name,w,h,trim);
}
for(const [name,{w,h,p}] of Object.entries(weather.sprites))add(name,w,h,p);
const moves=[],timing=[];
for(const scene of weather.frames){
  timing.push('{'+scene.map(frame=>{
    const begin=moves.length;
    for(const [id,x,y,a] of frame)moves.push('{'+[x,y,ids[id],a].join(',')+'}');
    return '{'+begin+','+frame.length+'}';
  }).join(',')+'}');
}
fs.writeFileSync(path.join(root,'firmware/roundos/main/assets/weather.inc'),
 '// Generated by design/buddy/build.cjs\nstatic const uint16_t pet_pos[41][2]={'+bounds.join(',')+'};\n'+
 '#define BUDDY_MIC_ID '+ids.mic+'\n#define BUDDY_METER_ID '+ids.meter0+'\n'+
 'static const struct {uint16_t x,y; uint8_t id,opa;} drops[]={\n'+moves.join(',\n')+'};\n'+
 'static const struct {uint16_t start,count;} skies[6][64]={\n'+timing.join(',\n')+'};\n');
fs.writeFileSync(path.join(root,'firmware/roundos/main/buddy_sprites.bin'),Buffer.concat(binary));
fs.writeFileSync(path.join(root,'firmware/roundos/main/assets/buddy_sprites.c'),'// Generated by design/buddy/build.cjs\n#include "lvgl.h"\nextern const uint8_t buddy_data[] asm("_binary_buddy_sprites_bin_start");\nconst lv_image_dsc_t buddy_sprites[]={\n'+index.join('\n')+'\n};\n');
console.log('Built',index.length,'sprites,',offset,'bytes');
}
function sky(kind,t){
 return h('g',{id:'weather'},...weather.frames[kind][t%64].map(([id,x,y,a])=>{
  const {uri,w,h:hgt}=weather.sprites[id];
  return h('image',{x,y,width:w,height:hgt,opacity:a/255,href:uri});
 }));
}
// The standalone preview simulates the switch without accessing host Bluetooth.
function LinkSheet({state}){
 const on=state!=='off',linked=state==='linked',color=on?ice:'#a3b9d0';
 return h('g',{},
  h('circle',{cx:233,cy:233,r:203,fill:bg}),
  box(61,129,344,208,44,'#111923'),
  move(99,171,h(Bluetooth,{size:28,color,strokeWidth:2.5})),
  label(189,195,'蓝牙',28,'#f5faff',620),
  box(297,166,82,46,23,on?ice:'#303c4a'),
  h('circle',{cx:on?356:320,cy:189,r:18,fill:on?'#062c29':'#d9e4f1'}),
  label(233,253,linked?'已连接 Mac':on?'等待连接 Mac':'蓝牙已关闭',28,color,620),
  label(233,303,linked?'关闭会断开当前连接':on?'请在 Mac 上启动助手':'保留配对，开启后可重连',22,'#a3b9d0'),
  box(169,343,128,54,27,'#19222c'),label(233,380,'完成',28,'#f5faff',620));
}
function Face({mode,kind=0,t=8,frame,interactive=false}){
 const s=mode===1;
 const pet=frame??[9,13,18][mode], color=s?'#ff8798':ice;
 return svg(466,466,h('circle',{cx:233,cy:233,r:233,fill:bg}),h(Ring,{value:81}),
 interactive&&h('g',{id:'titleHighlight',opacity:0},box(142,55,182,58,29,'#103530',{stroke:ice,strokeWidth:2})),
 move(159,63,sprites.codex),label(220,137,'6d  81%',20,ice,650,'end'),
 h('g',{},box(232,120,2,18,1,'#364049'),move(246,115,h([BatteryMedium,BatteryCharging,BatteryLow][mode],{size:28,color:['#e6ebf3','#87ef96','#ffb159'][mode],strokeWidth:2})),label(281,137,['68%','69%','18%'][mode],20,['#e6ebf3','#87ef96','#ffb159'][mode],600,'start')),
 sky(kind,t),move(147,153,h("g",{transform:"scale(.896)"},sprites[pet])),label(233,366,s?'':'开发板 · 蓝牙连接',22,'#abbcd2',500),
 label(233,398,['修改文件  2 / 5','','已完成'][mode],28,'#f4f8ff',650),
 box(141,408,s?0:184,5,2,'#1c2732'),box(141,408,[74,0,184][mode],5,2,color),
 h('g',{id:'wave',opacity:s?1:0},...weather.voice[t%64].map(([key,x,y])=>{
   const {w,h:height,uri}=weather.sprites[key];
   return h('image',{x,y,width:w,height,href:uri});
 })),box(204,436,58,5,2.5,'#96a3b4'),interactive&&h('g',{id:'linkSheet'}));
}
const faces=[0,1,2].map((mode,i)=>move(15+i*489,13,h(Face,{mode,kind:[3,1,4][mode]})));
const out=path.join(root,'output/codex');
fs.mkdirSync(out,{recursive:true});
fs.writeFileSync(path.join(out,'preview.png'),renderSvg(svg(1474,492,box(0,0,1474,492,0,'#11151c'),...faces)).asPng());
fs.writeFileSync(path.join(out,'touchpad.png'),renderSvg(svg(466,466,h('circle',{cx:233,cy:233,r:233,fill:bg}),
 h(Ring,{value:81}),box(164,67,138,42,21,'#133c3c'),label(233,96,'触控板',22,ice),
 label(220,137,'6d  81%',20,ice,650,'end'),box(232,120,2,18,1,'#364049'),
 move(246,115,h(BatteryMedium,{size:28,color:'#e6ebf3',strokeWidth:2})),label(281,137,'68%',20,'#e6ebf3',580,'start'),
 move(137,146,sprites.pad),label(233,385,'双指长按退出',28,'#f4f8ff',650))).asPng());
const html=fs.readFileSync(path.join(__dirname,'template.html'),'utf8');
const frameSvg=Object.fromEntries(Object.entries(sprites).map(([k,v])=>[k,render(v)]));
fs.writeFileSync(path.join(out,'preview.html'),html.replace('/*SPRITES*/',JSON.stringify(frameSvg)).replace('/*SKIES*/',JSON.stringify({voice:weather.voice,frames:weather.frames,sprites:Object.fromEntries(Object.entries(weather.sprites).map(([key,{w,h,uri}])=>[key,{w,h,uri}]))})).replace('/*LINK_SHEETS*/',JSON.stringify(Object.fromEntries(
 ['linked','waiting','off'].map(state=>[state,render(h(LinkSheet,{state}))])
))).replace('<!--FACE-->',render(h(Face,{mode:0,interactive:true}))));
console.log('Preview generated in output/codex');

require('./publication.cjs')({out,fs,path,svg,move,box,h,Face,renderSvg,label,ice,weather});
