import { getCache } from '@vercel/functions';
import { relay } from '../relay.mjs';
export default async function handler(req,res){
  res.setHeader('Cache-Control','private, no-store, max-age=0');
  res.setHeader('Vary','Authorization');
  try {
    if(req.method==='POST' && (!/^application\/json\b/.test(req.headers['content-type']||'') ||
            Number(req.headers['content-length'])>4096)) return res.status(400).json({});
    const [code,body]=await relay(req.method,req.headers.authorization,req.body,
                                  process.env.SHOPSIGHT_PAIR?.trim(),getCache());
    return res.status(code).json(body);
  } catch {
    return res.status(503).json({error:'unavailable'});
  }
}
