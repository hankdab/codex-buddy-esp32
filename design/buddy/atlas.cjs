const fs=require('fs'),path=require('path'),{Resvg}=require('@resvg/resvg-js');
const base=path.resolve(__dirname,'private');
const raw=fs.readFileSync(path.join(base,'hab.png'));
if (raw.toString('hex',0,8)!=='89504e470d0a1a0a'||raw.readUInt32BE(16)!==1536||raw.readUInt32BE(20)!==1872) throw Error('需要一张 1536 × 1872 的透明 PNG 图集');
const input='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1536" height="1872"><image width="1536" height="1872" xlink:href="data:image/png;base64,'+raw.toString('base64')+'"/></svg>';
const opts={font:{loadSystemFonts:false}};
const atlas=new Resvg(input,opts).render().pixels;
const cells=[];
for(const [row,total] of [[0,6],[7,6],[3,4],[4,5],[5,8],[6,6],[8,6]]){
  for(let col=0;col<total;col++){
    const rgb=Buffer.alloc(192*208*2);let count=0;
    for(let y=0;y<208;y++)for(let x=0;x<192;x++){
      const i=4*((y+row*208)*1536+col*192+x);
      const r=atlas[i],g=atlas[i+1],b=atlas[i+2];
      rgb.writeUInt16LE(((r&248)<<8)|((g&252)<<3)|(b>>3),(y*192+x)*2);
      if(atlas[i+3]>100)count++;
    }
    if(count<300)throw new Error('Empty '+row+' '+col);
    const preview=new Resvg('<svg xmlns="http://www.w3.org/2000/svg" width="192" height="208" viewBox="'+col*192+' '+row*208+' 192 208">'+input+'</svg>',opts).render().asPng();
    cells.push({rgb,preview,row,col});
  }
}
module.exports=cells;
