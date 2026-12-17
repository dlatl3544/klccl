/**
 * KLCCL 문단별 오류 제보 받기 (구글 시트 + Apps Script 웹 앱)
 *
 * 하는 일
 * - 사이트의 '제보' 양식이 보낸 내용을 이 시트의 '제보' 탭에 한 줄씩 쌓는다.
 * - 같은 사람(같은 브라우저)은 한 건을 보낸 뒤 1분 동안 다시 보낼 수 없다(사이트에서도 막고, 여기서도 막는다).
 * - 시트 전체로도 1분에 30건이 넘으면 받지 않는다(장난 제보가 몰릴 때 대비).
 * - 시트 수식으로 읽힐 수 있는 글(=, +, -, @로 시작)은 앞에 '를 붙여 글로만 저장한다.
 * - NOTIFY_EMAIL에 주소를 적으면 제보가 올 때마다 그 주소로 짧은 알림 메일을 보낸다.
 *
 * 설치 차례(처음 한 번)
 * 1. 구글 드라이브에서 새 스프레드시트를 만든다(이름 예: KLCCL 오류 제보).
 * 2. 메뉴 [확장 프로그램] > [Apps Script]를 열고, 이 파일 내용을 모두 붙여 넣어 저장한다.
 * 3. 위 함수 목록에서 setup을 골라 [실행]한다. 권한 허용 창이 뜨면 자기 계정으로 허용한다.
 *    (시트에 '제보' 탭과 머리줄이 생긴다)
 * 4. [배포] > [새 배포] > 유형 [웹 앱]:
 *      실행 사용자: 나
 *      액세스 권한이 있는 사용자: 모든 사용자
 *    [배포]를 누르고 나온 '웹 앱 URL'(https://script.google.com/macros/s/.../exec)을 복사한다.
 * 5. 그 주소를 저장소 site.json의 contact.report_url에 넣고 사이트를 다시 빌드한다.
 *
 * 이 코드를 고친 뒤에는 [배포] > [배포 관리]에서 같은 배포를 '새 버전'으로 고쳐야 반영된다(주소는 그대로).
 */

const SHEET_NAME = '제보';
const NOTIFY_EMAIL = 'klccl.org@gmail.com';   // 알림을 받지 않으려면 '' 로 둔다
const PER_CLIENT_SECONDS = 60;                // 한 사람의 제보 간격
const GLOBAL_PER_MINUTE = 30;                 // 시트 전체 1분 한도

const HEAD = ['접수 시각(KST)', '상태', '저자', '저작', '편', '쪽', '종류', '문제가 되는 곳', '제안', '까닭',
              '연락처', '문단 번역', '문단 주소', '화면 언어', '보낸 이 ID', '브라우저', '처리 메모'];

function doPost(e) {
  let lock = null;
  try {
    const d = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (d.website) return out_('ok');                       // 봇이 숨긴 칸을 채운 경우
    if (!d.quote && !d.suggest && !d.reason) return out_('empty');

    lock = LockService.getScriptLock();
    lock.waitLock(10000);
    const cache = CacheService.getScriptCache();
    const cid = String(d.client || '').replace(/[^a-z0-9]/gi, '').slice(0, 40);
    if (cid && cache.get('c_' + cid)) return out_('wait');   // 1분 안에 다시 보냄
    const n = Number(cache.get('g') || 0);
    if (n >= GLOBAL_PER_MINUTE) return out_('busy');
    cache.put('g', String(n + 1), 60);
    if (cid) cache.put('c_' + cid, '1', PER_CLIENT_SECONDS);

    const row = [
      Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyy-MM-dd HH:mm:ss'), '새 제보',
      cut_(d.author, 100), cut_(d.work, 200), cut_(d.unit, 100), cut_(d.page, 100), cut_(d.kind, 40),
      cut_(d.quote, 500), cut_(d.suggest, 1000), cut_(d.reason, 1500), cut_(d.email, 120),
      cut_(d.paragraph, 3000), cut_(d.url, 500), cut_(d.lang, 5), cid, cut_(d.ua, 200), ''
    ];
    sheet_().appendRow(row);

    if (NOTIFY_EMAIL) {
      MailApp.sendEmail(NOTIFY_EMAIL, '[KLCCL 제보] ' + row[3] + ' ' + row[4] + ' · ' + row[5],
        '종류: ' + row[6] + '\n문제가 되는 곳: ' + row[7] + '\n제안: ' + row[8] + '\n까닭: ' + row[9] +
        '\n연락처: ' + row[10] + '\n문단 주소: ' + row[12] + '\n\n시트: ' + SpreadsheetApp.getActiveSpreadsheet().getUrl());
    }
    return out_('ok');
  } catch (err) {
    console.error(err);
    return out_('error');
  } finally {
    if (lock) try { lock.releaseLock(); } catch (x) {}
  }
}

// 주소를 브라우저로 열었을 때 살아 있는지 확인용
function doGet() { return out_('KLCCL report endpoint'); }

// 처음 한 번 실행: 권한 허용과 '제보' 탭·머리줄 만들기
function setup() { sheet_(); }

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let s = ss.getSheetByName(SHEET_NAME);
  if (!s) {
    s = ss.insertSheet(SHEET_NAME);
    s.appendRow(HEAD);
    s.setFrozenRows(1);
    s.getRange(1, 1, 1, HEAD.length).setFontWeight('bold');
    // 상태 칸에 고르기 목록
    s.getRange('B2:B').setDataValidation(SpreadsheetApp.newDataValidation()
      .requireValueInList(['새 제보', '확인 중', '반영함', '반영 안 함', '중복'], true).build());
  }
  return s;
}

// 글자 수를 자르고, 시트가 수식으로 읽지 않게 막는다
function cut_(v, n) {
  let t = String(v == null ? '' : v).slice(0, n);
  if (/^[=+\-@]/.test(t)) t = "'" + t;
  return t;
}

function out_(t) { return ContentService.createTextOutput(t); }
