import { mkdirSync, copyFileSync, readFileSync, writeFileSync } from 'node:fs';
mkdirSync('public',{recursive:true});
for(const file of ['app.js','style.css']) copyFileSync(file,'public/'+file);
const html=readFileSync('index.html','utf8').replace('<html lang="en">','<html lang="en" data-cloud="yes">');
writeFileSync('public/index.html',html);
