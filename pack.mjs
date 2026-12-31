// A fresh AES key for each file. The only persistent key here is a public recipient.
import { constants, publicEncrypt, randomBytes, createCipheriv } from 'node:crypto';
import { gzipSync } from 'node:zlib';
import { readFileSync, writeFileSync } from 'node:fs';

const input=readFileSync(0,'utf8').trim();
if(input){
  const data=JSON.parse(input);
  if(data.version!==1 || !data.news || !data.prices)throw Error('Invalid source');
  const key=randomBytes(32),iv=randomBytes(12);
  const recipient=readFileSync(new URL('./market-public.pem',import.meta.url));
  const envelope=publicEncrypt({key:recipient,oaepHash:'sha256',padding:constants.RSA_PKCS1_OAEP_PADDING},key);
  const aes=createCipheriv('aes-256-gcm',key,iv);
  aes.setAAD(Buffer.from('market-desk/intraday/v1'));
  const payload=Buffer.concat([envelope,iv,aes.update(gzipSync(input,{level:9})),aes.final(),aes.getAuthTag()]);
  key.fill(0);
  writeFileSync(process.argv[2],payload,{flag:'wx'});
  console.log('UTC',data.checked,'quotes',Object.keys(data.prices).length,'news',data.news.KR.length,data.news.US.length);
}
