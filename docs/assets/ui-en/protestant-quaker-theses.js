// 자동 생성(build.py): 본문 쪽의 영어 화면. 한국어판 쪽 하나를 두 언어가 같이 쓴다
(function(){var D={"title|근대 개신교회 「로버트 바클리의 신학 명제」 제1편 · KLCCL 한국어 기독교 고전 도서관":"Modern Protestant Churches, The Confession of the Society of Friends (Barclay's Theses), Part 1 · KLCCL Korean-Language Christian Classics Library","button@aria-label|서가 열기":"Open shelf","button|목차":"Contents","small|한국어 기독교 고전 도서관 · AI 번역판":"Korean-Language Christian Classics Library · AI translation","a|홈":"Home","a|성경":"Bible","a|신조":"Creeds","a|도서":"Books","a|시편찬송":"Psalter","a|저자":"Authors","a|칼럼":"Columns","a|찾기":"Search","a|소개":"About","div@aria-label|색 모드":"Color mode","button|라이트":"Light","button|다크":"Dark","button|리딩":"Reading","h3|저자":"Author","a|근대 개신교회 (17–19세기)":"Modern Protestant Churches (17th–19th c.)","h3|저작":"Work","a|「로버트 바클리의 신학 명제」":"The Confession of the Society of Friends (Barclay's Theses)","summary|1권 『로버트 바클리의 신학 명제』 1–1":"Vol. 1 The Confession of the Society of Friends (Barclay's Theses) 1–1","a|제1편":"Part 1","span|대역":"Parallel","a|근대 개신교회":"Modern Protestant Churches","a|로버트 바클리의 신학 명제":"The Confession of the Society of Friends (Barclay's Theses)","b|제1편":"Part 1","button|목차 보기":"Contents","div@aria-label|보기 방식":"View","button|대역":"Parallel","button|한국어":"Korean","button|원문":"Original","div@aria-label|글자 크기":"Text size","button|가−":"A−","button|가+":"A+","input@placeholder|이 글에서 찾기 (한국어·원문)":"Find in this text (Korean or original)","button|본문 복사":"Copy Korean text","button@data-on|전체화면":"Full screen","button@data-off|전체화면 끝":"Exit full screen","button|전체화면":"Full screen","button@aria-label|전체화면 끝":"Exit full screen","button|전체화면 끝":"Exit","div|제1편":"Part 1","div|AI로 옮긴 번역입니다. 신학 감수를 거치지 않았으니, 인용할 때는 원문(Schaff 판 쪽)을 확인해 주십시오.":"This is a translation made with AI and has not been theologically reviewed. When quoting, please check the original (the original text and the page of the source edition).","div|제1항":"§1","button@title|인용 표기 복사":"Copy citation","button|인용":"Cite","div|한국어 번역":"Korean translation","div|원문 (영어)":"Original (English)","div|제2항":"§2","div|제3항":"§3","div|제4항":"§4","div|제5항":"§5","div|제6항":"§6","div|제7항":"§7","div|제8항":"§8","div|제9항":"§9","div|제10항":"§10","div|제11항":"§11","div|제12항":"§12","div|제13항":"§13","div|제14항":"§14","div|제15항":"§15","div|제16항":"§16","div|제17항":"§17","div|제18항":"§18","h4|각주":"Notes","span|KLCCL 한국어 기독교 고전 도서관 · 번역문 CC0 1.0 ·":"KLCCL Korean-Language Christian Classics Library · Translations CC0 1.0 ·","span|AI 번역판 · 신학 감수 전 ·":"AI translation · not yet theologically reviewed ·","a|원칙":"Principles","a|오류 제보":"Report errors","span|기준일 2026-12-07":"As of 2026-12-07","span|· 방문자 오늘":"· Visitors today","span|· 전체":"· total"};

var A=['placeholder','aria-label','title','data-on','data-off','alt'];
function tr(s,c){var k=s.trim(),v=D[c+'|'+k];return v===undefined?null:s.replace(k,v)}
var w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT,null),n,ns=[];
while(n=w.nextNode())ns.push(n);
ns.forEach(function(n){var p=n.parentNode?n.parentNode.nodeName.toLowerCase():'';if(p==='script'||p==='style')return;var t=tr(n.nodeValue,p);if(t!==null)n.nodeValue=t});
document.querySelectorAll('*').forEach(function(el){var g=el.nodeName.toLowerCase();A.forEach(function(a){var v=el.getAttribute(a);if(v){var t=tr(v,g+'@'+a);if(t!==null)el.setAttribute(a,t)}})});
var tt=tr(document.title,'title');if(tt!==null)document.title=tt;
var root=new URL(document.body.dataset.root||'./',location.href).pathname;
document.querySelectorAll('a[href]').forEach(function(a){
 var h=a.getAttribute('href');if(/^(#|mailto:|https?:|javascript:)/.test(h))return;
 var u=new URL(h,location.href);if(u.origin!==location.origin||u.pathname.indexOf(root)!==0)return;
 var r=u.pathname.slice(root.length);
 if(a.closest('.seg.lang')){return}
 if(/^[^\/]+\/[^\/]+\/\d{3}\.html$/.test(r)&&!/^(bible|psalter|columns)\//.test(r)){u.search='?lang=en';a.setAttribute('href',u.pathname+u.search+u.hash);return}
 if(/\.(pdf|jpg|png|json|mp3|xml|txt)$/.test(r)||/^(assets|data)\//.test(r)||/^en\//.test(r))return;
 a.setAttribute('href',root+'en/'+r+u.hash)});
var b=document.querySelectorAll('.seg.lang a');if(b.length===2){b[0].classList.remove('on');b[1].classList.add('on')}
})();
