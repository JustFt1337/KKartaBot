// Disabled until origin policy, edge authentication and routing are approved.
export default {
 async fetch(req,env) {
   const u=new URL(req.url);
   const routes={'/kk/stats':'POST','/kk/stats/preferences':'GET','/kk/stats/registry':'GET'};
   if(env.KK_ENABLED!=='1'||!env.KK_ORIGIN||routes[u.pathname]!==req.method||u.search) return new Response(null,{status:404});
   if(req.headers.has('content-encoding'))return new Response(null,{status:415});
   const origin=new URL(env.KK_ORIGIN);
   if(origin.protocol!=='https:')return new Response(null,{status:503});
   const headers=new Headers();
   for(const k of ['authorization','content-type'])if(req.headers.has(k))headers.set(k,req.headers.get(k));
   if(req.method==='POST' && (!req.headers.has('content-length')||Number(req.headers.get('content-length'))>524288))return new Response(null,{status:413});
   const r=await fetch(new URL(u.pathname,origin),{method:req.method,headers,body:req.body,redirect:'manual',cache:'no-store'});
   const out=new Headers({'cache-control':'no-store','content-type':'application/json'});
   if(r.headers.has('retry-after'))out.set('retry-after',r.headers.get('retry-after'));
   return new Response(r.body,{status:r.status,headers:out});
 }
};
