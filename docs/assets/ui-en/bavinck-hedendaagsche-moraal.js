// 자동 생성(build.py): 본문 쪽의 영어 화면. 한국어판 쪽 하나를 두 언어가 같이 쓴다
(function(){var D={"title|헤르만 바빙크 「현대의 도덕」 제1편 · KLCCL 한국어 기독교 고전 도서관":"Herman Bavinck, Modern Morality, Part 1 · KLCCL Korean-Language Christian Classics Library","button@aria-label|서가 열기":"Open shelf","button|목차":"Contents","small|한국어 기독교 고전 도서관 · AI 번역판":"Korean-Language Christian Classics Library · AI translation","a|홈":"Home","a|성경":"Bible","a|신조":"Creeds","a|도서":"Books","a|시편찬송":"Psalter","a|저자":"Authors","a|칼럼":"Columns","a|찾기":"Search","a|소개":"About","div@aria-label|색 모드":"Color mode","button|라이트":"Light","button|다크":"Dark","button|리딩":"Reading","h3|저자":"Author","a|헤르만 바빙크 (1854–1921)":"Herman Bavinck (1854–1921)","h3|저작":"Work","a|「현대의 도덕」":"Modern Morality","summary|1권 『현대의 도덕』 1–1":"Vol. 1 Modern Morality 1–1","a|1권 PDF 내려받기":"Vol. 1 PDF download","a|제1편":"Part 1","span|대역":"Parallel","a|헤르만 바빙크":"Herman Bavinck","a|현대의 도덕":"Modern Morality","b|제1편":"Part 1","button|목차 보기":"Contents","div@aria-label|보기 방식":"View","button|대역":"Parallel","button|한국어":"Korean","button|원문":"Original","div@aria-label|글자 크기":"Text size","button|가−":"A−","button|가+":"A+","input@placeholder|이 글에서 찾기 (한국어·원문)":"Find in this text (Korean or original)","button|본문 복사":"Copy Korean text","button@title|기기의 음성 기능으로 한국어 번역을 읽어 줍니다":"Reads the Korean translation aloud with your device’s text-to-speech","button|소리로 듣기":"Listen","button@data-on|전체화면":"Full screen","button@data-off|전체화면 끝":"Exit full screen","button|전체화면":"Full screen","button@aria-label|전체화면 끝":"Exit full screen","button|전체화면 끝":"Exit","div|제1편":"Part 1","div|원서 6쪽":"p. 6","div|AI로 옮긴 번역입니다. HEIMATSUCHE 블로그(heimatsuche.tistory.com)에 공개된 AI 번역 자료를 바탕으로 KLCCL이 원문과 대조해 다시 편집했습니다. 신학 감수를 거치지 않았으니, 인용할 때는 네덜란드어 원문의 해당 쪽을 확인해 주십시오.":"This is an AI translation, re-edited by KLCCL against the original from AI translation material published on the HEIMATSUCHE blog (heimatsuche.tistory.com). It has not been theologically reviewed; when quoting, please check the page of the Dutch original.","button@title|인용 표기 복사":"Copy citation","button|인용":"Cite","div|한국어 번역":"Korean translation","span|KLCCL 한국어 기독교 고전 도서관 · 번역문 CC0 1.0 ·":"KLCCL Korean-Language Christian Classics Library · Translations CC0 1.0 ·","span|AI 번역판 · 신학 감수 전 ·":"AI translation · not yet theologically reviewed ·","a|원칙":"Principles","a|오류 제보":"Report errors","span|기준일 2026-12-08":"As of 2026-12-08","span|· 방문자 오늘":"· Visitors today","span|· 전체":"· total"};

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
