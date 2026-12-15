const fs=require('fs'),path=require('path');
const root=path.resolve(__dirname,'..');
const {Resvg}=require(path.join(root,'design/buddy/node_modules/@resvg/resvg-js'));
let source='#include "lvgl.h"\n';
for(const name of ['navigation','settings']){
  const rendered=new Resvg(fs.readFileSync(path.join(root,'design/assets/app-'+name+'.svg')),{fitTo:{mode:'width',value:132}}).render();
  const pixels=rendered.pixels,data=[];
  for(let i=0;i<pixels.length;i+=4)data.push(pixels[i+2],pixels[i+1],pixels[i],pixels[i+3]);
  source+=`static const uint8_t ${name}_pixels[]={\n`;
  for(let i=0;i<data.length;i+=32)source+=data.slice(i,i+32).map(v=>'0x'+v.toString(16).padStart(2,'0')).join(',')+',\n';
  source+=`};\nconst lv_image_dsc_t app_${name}={.header={.magic=LV_IMAGE_HEADER_MAGIC,.cf=LV_COLOR_FORMAT_ARGB8888,.w=132,.h=132,.stride=528},.data_size=sizeof(${name}_pixels),.data=${name}_pixels};\n`;
}
fs.writeFileSync(path.join(root,'firmware/roundos/main/assets/app_images.c'),source);
console.log('Built two 132px LVGL ARGB8888 icons');
