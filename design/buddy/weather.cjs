// One sprite sheet and one periodic motion timeline drive both LVGL and the preview.
const {Resvg}=require('@resvg/resvg-js');
const sprites={}, names=['关闭','晴天','多云','下雨','下雪','大风'];
const tau=Math.PI*2, range=n=>Array.from({length:n},(_,i)=>i);
const path=(d,c,a=1)=>'<path d="'+d+'" fill="'+c+'" opacity="'+a+'"/>';
const line=(d,c,w,a=1)=>'<path d="'+d+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" opacity="'+a+'" stroke-linecap="round"/>';
const oval=(x,y,r,h,c,a=1)=>'<ellipse cx="'+x+'" cy="'+y+'" rx="'+r+'" ry="'+h+'" fill="'+c+'" opacity="'+a+'"/>';
const grad=(a,b)=>'<linearGradient id="g" x2="0" y2="1"><stop stop-color="'+a+'"/><stop offset="1" stop-color="'+b+'"/></linearGradient>';
function art(id,w,h,body,view='0 0 '+w+' '+h){
 const markup='<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'" viewBox="'+view+'">'+body+'</svg>';
 const p=new Resvg(markup,{font:{loadSystemFonts:false}}).render();
 sprites[id]={w,h,p:p.pixels,uri:'data:image/png;base64,'+p.asPng().toString('base64')};
}
art('sun',94,94,'<radialGradient id="h"><stop stop-color="#ff9a17" stop-opacity=".75"/><stop offset="1" stop-color="#ff9816" stop-opacity="0"/></radialGradient>'+
 grad('#fff9ac','#ff9e12')+oval(47,47,47,47,'url(#h)')+range(10).map(i=>'<g transform="rotate('+i*36+' 47 47)">'+line('M47 16v6','#ffc24f',3.5)+'</g>').join('')+oval(47,47,19,19,'url(#g)')+line('M35 42q2-6 9-7','#fffcd8',2.6));
for(const [k,w,h] of [['a',90,50],['b',66,38],['c',50,28]])art('cloud'+k,w,h,
 grad('#e0f6ff','#5682b3')+path('M18 45a14 14 0 0 1-1-28q3-10 16-8C47-7 70 4 70 20C90 20 90 45 73 45Z','url(#g)')+
 path('M17 18q7-2 14 4Q36 3 56 6Q42 0 32 9Q21 6 17 18','#fff',.55)+
 line('M18 48h38m6 0h9','#4a6d93',2,.72),'0 0 90 50');
art('glint',12,12,path('M6 0L7.4 4.5 12 6 7.4 7.5 6 12 4.6 7.5 0 6 4.6 4.5Z','#fff5ae'));
art('wet',312,44,grad('#0d415a','#082030')+
 path('M9 18Q-6 10 35 10L80 10Q84 4 115 4H207Q241 4 238 9L272 9Q313 10 299 18L281 22Q305 31 266 32H211Q195 42 155 40L104 39Q77 39 83 34H35Q13 33 29 25Z','url(#g)')+
 line('M9 17h31m23-6h52m82 0h58m12 17h16m-249 1h36m44 7h27m16 0h27','#48bdea',1.8,.9)+
 line('M38 21h27m15 4h34m102-9h49m-65 11h32M107 31h16','#2f81ab',2));
art('snowground',312,68,grad('#d4f6ff','#5c8ab7')+
 path('M5 42Q33 16 84 37T214 34Q268 15 307 39L292 49H21Z','#2c5078')+
 [[42,0],[64,11],[250,14],[272,5]].map(([x,y])=>'<g transform="translate('+x+' '+y+')">'+path('M0 2l-9 16h4l-9 12h6l-10 13h36L8 30h6L5 18h4Z','#285274')+path('M0 1l9 17-9-4-9 4ZM-5 18l-9 12 14-5 14 5-8-12 1 5-8-3-7 3Z','#acd8f2')+'</g>').join('')+
 path('M6 41Q25 26 62 38T130 43L186 43Q213 47 247 38T307 41L293 54Q277 60 241 58Q215 68 180 65L123 65Q98 65 88 60L45 59Z','url(#g)')+
 path('M6 41Q25 26 62 38T130 43L186 43Q213 47 247 38T307 41L300 45Q284 37 248 44T159 51Q94 54 49 42Q28 36 10 45Z','#f7feff')+
 oval(153,53,63,6,'#365c87',.6)+line('M40 52h19m18 3h12m158-5h26m-79 10h24','#d9f6ff',2));
art('drop',8,18,line('M6 1L2 16','#70cbff',1.8)+line('M3 13l-1 3','#dbfbff',2));
art('flake',12,12,range(3).map(i=>'<g transform="rotate('+60*i+' 6 6)">'+line('M6 1v10','#ecfaff',1.7)+'</g>').join(''));
art('dot',6,6,oval(3,3,2.4,2.4,'#c9eaff'));
for(let i=0;i<5;i++)art('ripple'+i,40,14,'<ellipse cx="20" cy="7" rx="'+(3+3.7*i)+'" ry="'+(1+i*.9)+'" stroke="#70def9" stroke-width="1.5" fill="none"/>'+(i<2?line('M15 4l-2-2M25 4l2-2','#befbff',1.5):''));
art('gust',100,38,line('M3 29H68c32 0 29-25 13-25-13 0-12 14-4 14','#96dbeb',3)+line('M15 21h41m-28 15h20','#6099c2',2));
art('stream',56,8,grad('#6abde3','#dbffff')+path('M0 5L52 2Q59 4 52 6Z','url(#g)'));
for(let i=0;i<8;i++)art('leaf'+i,22,22,'<g transform="rotate('+i*45+' 11 11)">'+path('M3 16Q0 3 19 6Q16 21 3 16Z',i%2?'#a7e875':'#c9eb6f')+line('M2 18L14 9','#428f77',1.5)+'</g>');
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
   put('sun',115+3*sin(u),201+4*sin(2*u));
   [[352,188],[383,236],[94,261],[153,165],[331,266]].forEach(([x,y],i)=>put('glint',x,y+3*sin(2*u+i/3),.53+.46*sin(3*u+i*.3)));
 }else if(k===2){
   put('clouda',121+14*sin(u),194+4*sin(2*u),.94);
   put('cloudb',347-14*sin(u+.1),219+5*sin(u+.7),.78);
   put('cloudc',106+16*sin(u+.22),259+4*sin(2*u+.2),.52);
   put('cloudc',358+9*sin(u+.2),166+2*sin(2*u),.48);
 }else if(k===3 || k===4){
   const rain=k===3;
   if(rain)put('wet',233,322);
   else put('snowground',233,311);
   for(let i=0;i<(rain?38:33);i++){
     const v=(u*(rain?6+i%4:2+i%2)+(i*17%41)/41)%1;
     const y=153+v*(rain?157:153),x=66+(i*97)%342+(rain?19-v*38:9*sin(v+i*.14));
     put(rain?'drop':i%4?'dot':'flake',x,y,Math.min(1,v*8,(1-v)*10)*(.35+.18*(i%4)));
   }
   if(rain)[[121,318],[157,328],[312,327],[348,316]].forEach(([x,y],i)=>{
     const step=(t+i*5)%8;
     if(step<5)put('ripple'+step,x,y,1-step*.14);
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
module.exports={sprites,frames,names};
