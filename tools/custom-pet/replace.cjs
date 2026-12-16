// Rebuild only the 41 transparent animation planes in the exact, unsigned 0.9.2 image.
const {Resvg}=require('@resvg/resvg-js');
const fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path');
const layout=require('./layout.json');
const check=(v,s)=>{if(!v)throw Error(s)};
const sha=b=>crypto.createHash('sha256').update(b).digest();
const [, ,input,atlas,dest]=process.argv;
check(input&&atlas&&dest,'用法  node replace.cjs 官方完整.bin 图集.png 自定义.bin');
const data=fs.readFileSync(input);
check(sha(data).toString('hex')===layout.sha256,'输入必须是原版 Codex Buddy 0.9.2 完整 BIN');
const raw=fs.readFileSync(atlas);
check(raw.toString('hex',0,8)==='89504e470d0a1a0a'&&raw.readUInt32BE(16)===1536&&raw.readUInt32BE(20)===1872,'请使用 1536 × 1872 透明 PNG');
const svg='<image width="1536" height="1872" href="data:image/png;base64,'+raw.toString('base64')+'"/>';
const opts={font:{loadSystemFonts:false}};
const pixels=new Resvg('<svg xmlns="http://www.w3.org/2000/svg" width="1536" height="1872">'+svg+'</svg>',opts).render().pixels;
let idx=0;
for(const [row,n] of [[0,6],[7,6],[3,4],[4,5],[5,8],[6,6],[8,6]])for(let col=0;col<n;col++){
 const [offset,w,h]=layout.frames[idx++];
 const x0=col*192,y0=row*208;
 let left=192,right=-1,top=208,bottom=-1,solid=0;
 for(let y=0;y<208;y++)for(let x=0;x<192;x++){
  const a=pixels[4*((y+y0)*1536+x0+x)+3];
  if(a>32){left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y);solid++;}
 }
 check(solid>=20&&solid<192*208,'第 '+(row+1)+' 行第 '+(col+1)+' 格为空或没有透明背景');
 const scale=Math.min((w-2)/(right-left+1),(h-2)/(bottom-top+1),1.05);
 const x=x0+(left+right+1)/2-w/scale/2,y=y0+bottom+1-(h-1)/scale;
 // Clip to the original cell even when fitting a narrow costume.
 const view='<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'" viewBox="'+[x,y,w/scale,h/scale].join(' ')+'"><clipPath id="tile"><rect x="'+x0+'" y="'+y0+'" width="192" height="208"/></clipPath><g clip-path="url(#tile)">'+svg+'</g></svg>';
 const p=new Resvg(view,opts).render().pixels;
 let count=0;
 for(let j=0;j<w*h;j++){
  const a=p[j*4+3],c=i=>a?Math.min(255,Math.round(p[j*4+i]*255/a)):0;
  if(a>32)count++;
  data.writeUInt16LE((c(0)>>3)<<11|(c(1)>>2)<<5|(c(2)>>3),offset+2*j);
  data[offset+2*w*h+j]=a;
 }
 check(count>10,'转换失败，第 '+idx+' 帧');
}
const base=0x200000;let at=base+24,sum=0xef;
check(data[base]===0xe9&&data[base+23]===1,'应用分区不匹配');
for(let i=0;i<data[base+1];i++){
 const length=data.readUInt32LE(at+4);at+=8;
 check(at+length<data.length,'无效的应用段');
 for(let q=at;q<at+length;q++)sum^=data[q];
 at+=length;
}
const end=Math.ceil((at+1)/16)*16;
check(end+32===data.length,'未知的应用格式');
data[end-1]=sum;
sha(data.subarray(base,end)).copy(data,end);
fs.writeFileSync(dest,data,{flag:'wx'});
console.log('已生成 41 帧自定义固件',path.basename(dest),'SHA256',sha(data).toString('hex'));
