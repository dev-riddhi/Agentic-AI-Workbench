// From the repository root after installing the console dependencies, run node .documents/brand/render.cjs.
const fs = require("node:fs");
const sharp = require("../../frontend/node_modules/sharp");
const mark = fs.readFileSync("frontend/app/icon.svg", "utf8");
const body = mark.slice(mark.indexOf("<rect"), mark.indexOf("</svg>"));
const svg = (w,h,content) => `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" font-family="Segoe UI, sans-serif">${content}</svg>`;
const logo = (x,y,scale) => `<g transform="translate(${x} ${y}) scale(${scale})">${body}</g>`;
const word = (color) => `<text x="81" y="49" fill="${color}" font-size="51" font-weight="700" letter-spacing="-2">DeskLoom</text>`;
const save = (name,data) => fs.writeFileSync(__dirname + "/" + name, data);
for (const [variant,color] of [["light","#092b30"],["dark","#f3fffe"]]) {
  save(variant + ".svg",svg(344,64,body + word(color)));
}
save("motion.svg", mark.replace('<rect', '<style>@media(prefers-reduced-motion:no-preference){path:nth-child(2){animation:stitch .6s ease-out}@keyframes stitch{from{stroke-dasharray:56;stroke-dashoffset:56}to{stroke-dasharray:56;stroke-dashoffset:0}}}</style><rect'));
save("concepts.svg", svg(960,308,`<rect width="960" height="308" fill="#f6f9f4"/>
  ${logo(96,40,2)}
  <g fill="none" stroke="#07383b" stroke-width="15">
    <path d="M425 70l55-28 55 28-55 28z M425 105l55 28 55-28 M425 140l55 28 55-28"/>
    <path d="M774 50h-26v108h99v-26M782 50h22a34 34 0 0 1 0 68h-22z"/>
  </g>
  <g font-size="24" text-anchor="middle" fill="#07383b"><text x="160" y="233">01  Woven D</text>
  <text x="480" y="233">02  Layers</text><text x="800" y="233">03  DL monogram</text></g>`));
const ribbons = Array.from({length:21},(_,i) =>
  `<path d="M515 ${940-i*12} C 920 ${650-i*13} 800 ${80+i*14} 1270 ${30+i*14}" stroke="${i%6===0?'#f1ad60':'#53dfbc'}" stroke-width="${i%6===0?4:2}" fill="none"/>`).join("");
const banner = svg(1200,630,`<rect width="1200" height="630" fill="#092b30"/>
  ${ribbons}<g transform="translate(84 100) scale(1.35)">${body}${word("#fff")}</g>
  <text x="82" y="341" fill="#fff" font-size="76" font-weight="600" letter-spacing="-3">Your workspace,</text>
  <text x="82" y="431" fill="#75e6cd" font-size="84" font-family="Georgia,serif" font-style="italic" letter-spacing="-3">woven together.</text>
  <text x="86" y="530" fill="#eafff9" font-size="26">Local AI agents for individuals and teams</text>`);
async function render() {
  await sharp(Buffer.from(banner)).png().toFile(__dirname + "/banner.png");
  fs.copyFileSync(__dirname + "/banner.png","frontend/public/deskloom.png");
  const icon = size => sharp(Buffer.from(mark),{density:360}).resize(size).png().toBuffer();
  fs.writeFileSync("frontend/app/apple-icon.png",await icon(180));
  const sizes = [16,32,48,64];
  const header = Buffer.alloc(6+16*sizes.length);
  header.writeUInt16LE(1,2);
  header.writeUInt16LE(sizes.length,4);
  const chunks = [header];
  let offset = header.length;
  for (const [i,size] of sizes.entries()) {
    const data = await icon(size);
    const n = 6+i*16;
    header[n] = header[n+1] = size;
    header.writeUInt16LE(1,n+4);
    header.writeUInt16LE(32,n+6);
    header.writeUInt32LE(data.length,n+8);
    header.writeUInt32LE(offset,n+12);
    chunks.push(data);
    offset += data.length;
  }
  fs.writeFileSync("frontend/app/favicon.ico",Buffer.concat(chunks));
}
render().catch(error => { console.error(error); process.exitCode = 1; });
