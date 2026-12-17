module.exports=({out,fs,path,svg,move,box,h,Face,renderSvg,label,ice,weather})=>{
 const dist=path.join(out,'publish');
 fs.mkdirSync(dist,{recursive:true});
 const save=(name,node)=>fs.writeFileSync(path.join(dist,name+'.png'),renderSvg(node).asPng());
 const ring=(x,y,r,opts)=>h('circle',{cx:x,cy:y,r,...opts});
 const hero=(x,y,k,scale,frame,mode=0,t=8)=>move(x,y,h('g',{transform:'scale('+scale+')'},
  ring(233,233,240,{fill:'#030508',stroke:'#343f50',strokeWidth:3}),h(Face,{mode,kind:k,t,frame})));
 const bg=()=>h('g',{},h('defs',{},h('radialGradient',{id:'back',cx:'.72',cy:'.42',r:'.8'},
 h('stop',{stopColor:'#14383b'}),h('stop',{offset:'1',stopColor:'#070c14'}))),box(0,0,1920,1080,0,'url(#back)'));
 const txt=(x,y,str,sz,c='#f5f8ff',weight=600)=>label(x,y,str,sz,c,weight,'start');
 save('cover',svg(1920,1080,bg(),...Array.from({length:4},(_,i)=>ring(1391,538,453+i*62,{fill:'none',stroke:ice,strokeOpacity:.12-i*.022,strokeWidth:1.6})),
  box(132,189,69,69,19,'none',{stroke:ice,strokeWidth:6}),h('path',{d:'M150 211l11 12-11 12m19 0h14',stroke:ice,strokeWidth:6,strokeLinecap:'round',fill:'none'}),
  txt(232,242,'Mac 助手 0.9.4   /   固件 0.9.6',42,ice,540),txt(120,444,'Codex',170),txt(122,615,'Buddy',170),
  txt(134,738,'按住你的桌宠，说出下一步。',54,'#dcf8f4',520),
  txt(135,866,'ESP32-S3-Touch-AMOLED-1.75C',35,'#a4bbca',480),hero(991,138,4,1.72,0)));
 const positions=[112,680,1248];
 save('weather',svg(1920,1080,bg(),txt(124,123,'会看天气的自定义桌宠',62),txt(125,184,'跟随 Mac「天气」列表的首个城市，五种动态背景',32,'#acc1d0',460),
 ...[1,2,3,4,5].map((k,i)=>{const x=80+i*360;return h('g',{},hero(x,379,k,.68,[2,0,9,18,6][i],0,10),label(x+159,803,weather.names[k],40,'#eaf5ff',560))}),
 txt(125,999,'界面预览    /    示例数据',26,ice,500)));
 save('guide',svg(1920,1080,bg(),txt(110,140,'用手势控制 Codex 和 Mac',65),...positions.map((x,i)=>
 h('g',{},hero(x+36,266,[2,1,5][i],.91,[0,13,8][i],i===1?1:0),label(x+248,817,['上下滑动','长按桌宠','双指静按'][i],48,ice,620),
 label(x+248,886,['切换正在查看的项目','松开发送，滑出取消','进入或退出触控板'][i],34,'#eaf5ff',480))),txt(115,1012,'界面预览    /    需配合 Mac 助手使用',26,'#adc2cf',500)));
};
