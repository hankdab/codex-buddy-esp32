// Build an offline preview from the public RGB565+A8 firmware assets.
// The original artwork is not needed, and this path never rewrites the firmware.
const fs = require('node:fs');
const path = require('node:path');
const {crc32, deflateSync} = require('node:zlib');
const root = path.resolve(__dirname, '../../firmware/roundos/main');
const binary = fs.readFileSync(path.join(root,'buddy_sprites.bin'));
const descriptors = fs.readFileSync(path.join(root,'assets/buddy_sprites.c'),'utf8');
const weather = fs.readFileSync(path.join(root,'assets/weather.inc'),'utf8');
const positions = [...weather.split('pet_pos[41][2]=')[1].split(';')[0].matchAll(/\{(\d+),(\d+)\}/g)];
const frames = [...descriptors.matchAll(/\.w=(\d+),\.h=(\d+).*?buddy_data\+(\d+)/g)].slice(0,41);
if (positions.length !== 41 || frames.length !== 41) throw Error('Unexpected firmware atlas layout');

function u32(n) {
  const b = Buffer.alloc(4);
  b.writeUInt32BE(n);
  return b;
}
function chunk(type, data) {
  const payload = Buffer.concat([Buffer.from(type), data]);
  return Buffer.concat([u32(data.length), payload, u32(crc32(payload))]);
}
function png(scan) {
  const header = Buffer.concat([u32(172),u32(186),Buffer.from([8,6,0,0,0])]);
  return Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',header),
    chunk('IDAT',deflateSync(scan)),chunk('IEND', Buffer.alloc(0))]);
}
module.exports = frames.map(([,width,height,addr],i) => {
  const w=+width, h=+height, base=+addr;
  const ox=Number(positions[i][1])-147, oy=Number(positions[i][2])-153;
  if (ox<0 || oy<0 || ox+w>172 || oy+h>186 || base+3*w*h>binary.length)
    throw Error('Bad embedded image bounds');
  const stride = 1+172*4;
  const pixels = Buffer.alloc(stride*186);
  for (let y=0; y<h; y++) for (let x=0; x<w; x++) {
    const n=y*w+x, pos=(y+oy)*stride+1+(x+ox)*4;
    const rgb=binary.readUInt16LE(base+2*n);
    pixels[pos]=Math.round((rgb>>>11)*255/31);
    pixels[pos+1]=Math.round(((rgb>>5)&63)*255/63);
    pixels[pos+2]=Math.round((rgb&31)*255/31);
    pixels[pos+3]=binary[base+2*w*h+n];
  }
  return {preview:png(pixels)};
});
