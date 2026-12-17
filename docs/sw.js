/* KLCCL 서비스 워커: 휴대폰에 앱처럼 설치하고, 한 번 연 쪽은 인터넷이 끊겨도 다시 열리게 한다.
   build.py 가 이 파일의 d7fb53419e 를 바꿔 docs/sw.js 로 낸다(사이트를 다시 빌드하면 판이 바뀌어 새로 받는다).
   - 쪽(HTML): 인터넷 먼저. 끊겼으면 저장해 둔 쪽, 그것도 없으면 오프라인 안내 쪽
   - 스타일·스크립트·그림·글꼴·자료: 저장해 둔 것을 바로 보여 주고 뒤에서 새로 받아 둔다
   - PDF·MP3·압축 파일은 용량이 커서 저장하지 않는다 */
const 판 = 'd7fb53419e';
const 바탕함 = 'klccl-shell-' + 판;   // 판이 바뀌면 새로 만든다
const 쪽함 = 'klccl-pages';            // 읽은 쪽(판이 바뀌어도 남긴다)
const 자료함 = 'klccl-media';          // 그림·글꼴·자료
const 쪽한도 = 400, 자료한도 = 600;
const 미리받기 = ["offline.html", "assets/kccl.css?v=e4e533ee", "assets/kccl.js?v=e613e029", "assets/icons/icon-192.png?v=64a1f587", "assets/icons/icon-512.png?v=f1998d88", "assets/icons/favicon-32x32.png?v=7aae0fa1"];   // 오프라인 안내 쪽과 그 쪽이 쓰는 스타일·스크립트·아이콘

self.addEventListener('install', ev => {
  ev.waitUntil(caches.open(바탕함).then(c => c.addAll(미리받기.map(u => new URL(u, self.registration.scope)))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', ev => {
  ev.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('klccl-shell-') && k !== 바탕함).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function 줄이기(이름, 한도) {
  const c = await caches.open(이름);
  const ks = await c.keys();
  for (let i = 0; i < ks.length - 한도; i++) await c.delete(ks[i]);   // 오래 넣은 것부터 지운다
}

async function 쪽받기(req) {
  const c = await caches.open(쪽함);
  try {
    const res = await fetch(req);
    if (res.ok && res.type === 'basic') { c.put(req, res.clone()); 줄이기(쪽함, 쪽한도) }
    return res;
  } catch (e) {
    // 본문 쪽의 영어 화면(?lang=en)은 같은 파일이므로 주소 뒤 물음표 부분은 보지 않고 찾는다
    const 저장 = await c.match(req, { ignoreSearch: true }) || await caches.match(req, { ignoreSearch: true });
    if (저장) return 저장;
    return (await caches.match(new URL('offline.html', self.registration.scope))) || Response.error();
  }
}

async function 바로주고새로받기(req, 이름) {
  const c = await caches.open(이름);
  const 저장 = await c.match(req);
  const 새것 = fetch(req).then(res => {
    if (res.ok && (res.type === 'basic' || res.type === 'cors')) { c.put(req, res.clone()); 줄이기(이름, 자료한도) }
    return res;
  }).catch(() => 저장);
  return 저장 || 새것;
}

self.addEventListener('fetch', ev => {
  const req = ev.request;
  if (req.method !== 'GET') return;
  const u = new URL(req.url);
  if (u.origin !== location.origin) {
    // 구글 웹글꼴만 저장한다(방문 통계 같은 다른 곳은 건드리지 않음)
    if (u.hostname === 'fonts.googleapis.com' || u.hostname === 'fonts.gstatic.com') ev.respondWith(바로주고새로받기(req, 자료함));
    return;
  }
  if (/\.(pdf|mp3|zip|musicxml|mxl)$/i.test(u.pathname)) return;
  if (req.mode === 'navigate' || (req.headers.get('accept') || '').includes('text/html')) { ev.respondWith(쪽받기(req)); return }
  ev.respondWith(바로주고새로받기(req, /\/assets\/.*\.(css|js)$/.test(u.pathname) ? 바탕함 : 자료함));
});
