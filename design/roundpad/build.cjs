const fs = require('node:fs'), path = require('node:path');
const {execFileSync}=require('node:child_process');
const {Resvg}=require('../buddy/node_modules/@resvg/resvg-js');
const root=path.resolve(__dirname,'../..');
const source=fs.readFileSync(path.join(__dirname,'RoundPad.svg'));
const set=path.join(root,'.cache','RoundPad.iconset'),out=path.join(root,'output','codex');
fs.mkdirSync(set,{recursive:true});
fs.mkdirSync(out,{recursive:true});
for(const size of [16,32,128,256,512])for(const mult of [1,2]){
  const width=size*mult;
  const png=new Resvg(source,{fitTo:{mode:'width',value:width}}).render().asPng();
  fs.writeFileSync(path.join(set,'icon_'+size+'x'+size+(mult===2?'@2x':'')+'.png'),png);
  if(width===256)fs.writeFileSync(path.join(out,'RoundPad.png'),png);
  if(width===1024)fs.writeFileSync(path.join(out,'RoundPad-1024.png'),png);
}
execFileSync('/usr/bin/iconutil',['-c','icns','-o',path.join(out,'RoundPad.icns'),set]);
