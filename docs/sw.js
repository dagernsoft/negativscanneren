// Hent alltid nyeste versjon; bruk lagret kopi når mobilen er uten nett.
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET'||!e.request.url.startsWith(self.registration.scope))return;
  e.respondWith(caches.open('negativviser').then(c=>fetch(e.request)
    .then(r=>{if(r.ok)c.put(e.request,r.clone());return r})
    .catch(()=>c.match(e.request))));
});
