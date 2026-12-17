// Integer grid art. All motion and colour work happens at build time.
// The preview and LVGL read the same 8-second, 8 fps sprite timeline.
const {Resvg}=require('@resvg/resvg-js');
const sprites={}, names=['关闭','晴天','多云','下雨','下雪','大风'];
const tau=Math.PI*2, range=n=>Array.from({length:n},(_,i)=>i);
function art(id,w,h,step,paint){
 const blocks=[];
 function rect(x,y,width,height,color){
   if(x<0||y<0||x+width>w||y+height>h)throw Error('Outside '+id);
   blocks.push('<rect x="'+x*step+'" y="'+y*step+'" width="'+width*step+'" height="'+height*step+'" fill="#'+color+'"/>');
 }
 function stamp(x,y,rows,palette){
   rows.forEach((s,j)=>{for(const m of s.matchAll(/([^.])\1*/g))
     rect(x+m.index,y+j,m[0].length,1,palette[m[1]]);
   });
 }
 paint(rect,stamp);
 w*=step;h*=step;
 if(w*h%4)throw Error('Unaligned '+id);
 const svg='<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'">'+blocks.join('')+'</svg>';
 const p=new Resvg(svg,{font:{loadSystemFonts:false}}).render();
 sprites[id]={w,h,p:p.pixels,uri:'data:image/png;base64,'+p.asPng().toString('base64')};
}
const gold={o:'dc7836',s:'ffa73b',y:'ffda56',l:'fff39b',w:'ffffed'};
for(let f=0;f<3;f++)art('sun'+f,23,23,4,(rect,stamp)=>{
 const a=[0,1,2][f];
 for(let i=0;i<4;i++){
   const turn=(x,y)=>[[x,y],[22-y,x],[22-x,22-y],[y,22-x]][i];
   for(let j=0;j<3;j++)rect(...turn(11,j+(a===2?1:0)),1,1,j===2?gold.s:gold.l);
   for(let j=0;j<2;j++)rect(...turn(3+j+(a===0?1:0),3+j+(a===0?1:0)),1,1,j?gold.s:gold.y);
 }
 stamp(4,4,[
  '.....ooooo.....','...ooyyyysoo...','..oylllllyyso..','.oylwwlyyyysso.',
  '.olwwlyyyyyyyso','oylllyyyyyyyyso','oylyyyyyyyyyyso','oyyyyyyyyyyylso',
  'oyyyyyyyyyyyyso','osyyyyyyyyyysso','.osyyyyyyyysso.','.ossyyyyyyssso.',
  '..ossssssssso..','...oosssssoo...','.....ooooo.....'
 ],gold);
});
const ice={o:'405781',d:'6488b5',s:'88b4d7',b:'b8dcf5',l:'e4f7ff',w:'ffffff'};
const clouds=[
 '.........oooooo.........','.......oolllllloo.......','......olwwwllllblo......',
 '.....olwwllllllbblo.....','..ooolwllllllllbbbo.....','.ollblllllllbbbbbbbooo..',
 '.owlllbbbbbbbbbbbbblblo.','ollllbbbbbbbbbbbbbbbbblo','olbbbbbbbbbbbbbbbbbbbsbo',
 'obbbbbbbbbbbssbbbbbsssso','osbbbbbbbbbssssssssssddo','.odssssssssssssssdddddo.',
 '..ooddddddddddddddddoo..','....oooooooooooooooo....'
];
for(const [key,size] of [['a',4],['b',3],['c',2]])art('cloud'+key,24,14,size,(_,s)=>s(0,0,clouds,ice));
art('glint',5,5,4,(_,s)=>s(0,0,['..y..','..l..','ylwly','..l..','..y..'],gold));
art('wet',76,10,4,(r)=>{
 [36,58,68,74,70,64,70,62,44,26].forEach((w,y)=>r((76-w)/2,y,w,1,['25597f','326c97','164363','164363','1a5072','123654','123654','133653','225d7c','164363'][y]));
 for(const [x,y,w] of [[3,3,6],[11,2,9],[18,5,6],[7,7,11],[25,8,4],[33,9,7],[50,2,8],[57,7,7],[66,3,6],[54,5,7],[63,4,3]])r(x,y,w,1,y%2?'75d4fc':'4398c2');
});
art('snowground',76,18,4,(r,s)=>{
 const tree=['.....l.....','....lwl....','....lbl....','...lwbbl...','..lbssssl..','...oddso...','..lwlbbbl..','.lbssssssl.','..odsdddo..','.lwblbbbbl.','lbssssssssl','.odddddddo.','....ooo....'];
 for(const x of [7,58])s(x,0,tree,ice);
 for(const x of [16,51])s(x,4,tree.slice(0,9),ice);
 [12,18,26,36].forEach((w,y)=>{r(9-(y*2),9+y,w,1,ice.d);r(67+y*2-w,9+y,w,1,ice.d)});
 [68,74,72,64,56,40,26].forEach((w,y)=>r((76-w)/2,11+y,w,1,[ice.w,ice.l,ice.b,ice.s,ice.s,ice.d,ice.o][y]));
 for(const x of [6,54]){r(x,10,15,1,ice.w);r(x+3,9,8,1,ice.w);r(x+1,12,9,1,ice.b);r(x+5,14,5,1,ice.l)}
 r(28,13,20,1,ice.d);r(32,14,12,1,ice.d);r(23,15,5,1,ice.l);r(47,15,4,1,ice.b);
});
art('drop',2,6,3,(_,s)=>s(0,0,['.o','.d','.s','s.','b.','w.'],ice));
art('flake',5,5,4,(_,s)=>s(0,0,['b.l.b','.lwl.','lwwwl','.lwl.','b.l.b'],ice));
art('dot',1,1,4,r=>r(0,0,1,1,ice.b));
for(let i=0;i<5;i++)art('ripple'+i,11,5,4,(r)=>{
 if(i<3)for(const sign of [-1,1])r(5+sign*(i+1),[2,0,1][i],1,1,ice.l);
 const w=i+1;
 r(5-w,3,1,1,ice.b);r(5+w,3,1,1,ice.b);r(6-w,4,2*w-1,1,'57b3dd');
});
art('gust',24,10,4,(_,s)=>s(0,0,[
 '..................bbbb..','................bl....l.','...............bl......l',
 '...............b..l....l','................bb.....l','......................l.',
 '....................bl..','..sbbbbbbbbbbbbbbbbbb...','........................','......dssssssss.........'
],ice));
art('stream',12,1,4,(_,s)=>s(0,0,['odssssbbbbll'],ice));
const leaf=['....oo','.ooolo','oyllso','ollsso','ossso.','o...o.'];
for(let i=0;i<8;i++)art('leaf'+i,6,6,4,(r)=>{
 const palette={o:'347a69',y:'effe95',l:'b8e770',s:'61c07f'};
 leaf.forEach((row,y)=>[...row].forEach((key,x)=>{
   if(key==='.')return;
   const u=[x,Math.round((x+2)/2),x,Math.round((x+2)/2)][i%4],v=y;
   r(...[[u,v],[5-v,u],[5-u,5-v],[v,5-u]][i>>1],1,1,palette[key]);
 }));
});
// The microphone and both sides of its level meter share a 3 px grid.
art('mic',12,16,3,(_,s)=>s(0,0,[
 '....oooo....','...oppppo...','..opwpppro..','..opwpppro..','..opppprro..',
 '..opppprro..','l.opppprro.l','l.orrrrroo.l','l..oooooo..l','.l........l.',
 '.bl......lb.','..bbllllbb..','.....ll.....','.....ll.....','..bllllllb..','..ssssssss..'
],{...ice,o:'b3365d',p:'ff8091',r:'f65970'}));
for(let n=0;n<=4;n++)art('meter'+n,2,14,3,r=>{
 for(let j=-n;j<=n;j++)r(0,6+j,2,1,['ffb3bb','ff8597','ff667b','ef526a','c23962'][Math.abs(j)]);
});
const frames=names.map((_,k)=>range(64).map(t=>{
 const result=[],sin=x=>Math.sin(x*tau),u=t/64;
 function put(id,x,y,a=1){
   const {w,h}=sprites[id];x=Math.round(x-w/2);y=Math.round(y-h/2);
   if(a<.035||x<34||y<145||x+w>432||y+h>346)return;
   const r=Math.hypot(Math.max(Math.abs(x-233),Math.abs(x+w-233)),Math.max(Math.abs(y-233),Math.abs(y+h-233)));
   if(r>203)return;
   result.push([id,x,y,Math.round(Math.min(a,1)*255)]);
 }
 if(k===1){
   put('sun'+[0,1,2,1][(t>>1)%4],115+3*sin(u),201+4*sin(2*u));
   [[352,188],[383,236],[94,261],[153,165],[331,266]].forEach(([x,y],i)=>put('glint',x,y+3*sin(2*u+i/3),.53+.46*sin(3*u+i*.3)));
 }else if(k===2){
   put('clouda',121+14*sin(u),194+4*sin(2*u),.94);
   put('cloudb',347-14*sin(u+.1),219+5*sin(u+.7),.78);
   put('cloudc',106+16*sin(u+.22),259+4*sin(2*u+.2),.52);
   put('cloudc',358+9*sin(u+.2),166+2*sin(2*u),.48);
 }else if(k===3 || k===4){
   const rain=k===3;
   if(rain)put('wet',233,322);
   else put('snowground',233,309);
   for(let i=0;i<(rain?27:25);i++){
     const v=(u*(rain?6+i%4:2+i%2)+(i*17%41)/41)%1;
     const y=153+v*(rain?157:153),x=66+(i*97)%342+(rain?19-v*38:9*sin(v+i*.14));
     put(rain?'drop':i%4?'dot':'flake',x,y,Math.min(1,v*8,(1-v)*10)*(.57+.14*(i%4)));
   }
   if(rain)[[121,318],[157,328],[312,327],[348,316]].forEach(([x,y],i)=>{
     const phase=(t+i*5)%16;
     if(phase<11)put('drop',x+(10-phase)*3,y-14-(10-phase)*14,.95);
     else put('ripple'+(phase-11),x,y,1-(phase-11)*.14);
   });
 }else if(k===5){
   put('gust',121+14*sin(2*u),199+6*sin(2*u),.87);
   put('gust',346+13*sin(2*u+.5),266+6*sin(2*u+.5),.8);
   for(let i=0;i<13;i++){
     const v=(u*(2+i%3)+i*.387)%1;
     put(i%2?'stream':'leaf'+((Math.floor(t/2)+i)%8),75+316*v,170+(i*53)%142+13*sin(v+i*.1),Math.min(1,v*6,(1-v)*6)*(i%2?.43:.94));
   }
 }
 return result;
}));
// Symmetrical level meter. Firmware uses the live PCM peak for these steps.
const voice=range(64).map(t=>{
 const result=[['mic',215,355]];
 for(let i=0;i<12;i++){
   const d=i<6?5-i:i-6;
   const n=Math.floor((4.6-d*.51)*(.58+.42*Math.sin(t*tau/8-d*.85)));
   result.push(['meter'+n,230+(i<6?-1:1)*(30+10*d),358]);
 }
 return result;
});
module.exports={sprites,frames,names,voice};
