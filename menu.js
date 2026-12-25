/* スマホ・タブレット用の「メニュー」（全ページ共通）
   項目を増やす・変えるときは、下の MENU だけを書き換えてください。全ページに反映されます。 */
(function () {
  var MENU = [
    ['さがす', [
      ['index.html#party-list', 'パーティー一覧'],
      ['calendar.html', 'カレンダー'],
      ['venues.html', '会場別一覧'],
      ['studios.html', '教室・サークル'],
      ['competitions.html', '競技会'],
      ['https://urbanvillage.github.io/oosaka-dance-party/', '大阪のパーティー情報']
    ]],
    ['はじめる・準備する', [
      ['beginner.html', '社交ダンスが初めての方へ'],
      ['standard-style.html', '装いガイド スタンダード編'],
      ['latin-style.html', '装いガイド ラテン編'],
      ['https://urbanvillage.github.io/promenade/', 'PROMENADE（靴・衣装・小物）']
    ]],
    ['掲載・お問い合わせ', [
      ['submit.html', 'パーティーを掲載する'],
      ['request.html', 'HP作成・リンク依頼'],
      ['about.html', 'このサイトについて'],
      ['about.html#contact', 'お問い合わせ']
    ]]
  ];
  var header = document.querySelector('.site-header'), inner = header && header.querySelector('.header-inner');
  if (!inner || document.getElementById('site-menu')) return;

  var css = document.createElement('style');
  css.textContent =
    '.menu-btn,.site-menu{display:none}' +
    '@media(max-width:1000px){' +
    '.header-inner{gap:10px!important}' +
    '.header-nav{overflow:visible!important;flex-shrink:0}' +
    '.header-nav a:not(.btn-post){display:none!important}' +
    '.header-nav .btn-post{display:inline-block!important;font-size:13px!important;padding:8px 14px!important;line-height:1.5}' +
    '.menu-btn{display:inline-flex;align-items:center;gap:8px;flex-shrink:0;min-height:44px;padding:0 12px;background:none;border:1px solid rgba(255,255,255,.55);border-radius:8px;color:#fff;font:500 14px/1 "Noto Sans JP",sans-serif;cursor:pointer}' +
    '.menu-btn i{position:relative;width:16px;height:12px;border-top:2px solid;border-bottom:2px solid}' +
    '.menu-btn i::after{content:"";position:absolute;left:0;right:0;top:3px;border-top:2px solid}' +
    '.menu-btn[aria-expanded=true] i{border-color:transparent}' +
    '.menu-btn[aria-expanded=true] i::before,.menu-btn[aria-expanded=true] i::after{content:"";position:absolute;left:-1px;right:-1px;top:3px;border-top:2px solid #fff;transform:rotate(45deg)}' +
    '.menu-btn[aria-expanded=true] i::after{transform:rotate(-45deg)}' +
    '.menu-btn:focus-visible,.site-menu a:focus-visible{outline:3px solid #E5C77A;outline-offset:2px}' +
    '.site-menu.open{display:block;position:absolute;left:0;right:0;top:100%;max-height:calc(100vh - 56px);max-height:calc(100dvh - 56px);overflow-y:auto;overscroll-behavior:contain;background:#1C1A14;border-top:1px solid rgba(255,255,255,.2);padding:6px 20px 28px;box-shadow:0 16px 32px rgba(0,0,0,.35)}' +
    '.site-menu p{margin:18px 0 2px;font-size:13px;line-height:1.6;color:#D9B45C}' +
    '.site-menu ul{list-style:none;margin:0;padding:0}' +
    '.site-menu a{display:flex;align-items:center;min-height:48px;padding:8px 0;border-bottom:1px solid rgba(255,255,255,.16);color:#fff;text-decoration:none;font-size:16px;line-height:1.5}' +
    '.site-menu a[aria-current]{color:#E5C77A;font-weight:500}' +
    '}' +
    '@media(min-width:601px) and (max-width:1000px){.site-menu.open{display:grid;grid-template-columns:repeat(3,1fr);gap:0 32px}}' +
    '@media(max-width:600px){.btn-post .wide{display:none}.menu-btn{font-size:13px;padding:0 10px}}' +
    '@media(max-width:374px){.header-inner{gap:6px!important}.header-nav .btn-post{font-size:12px!important;padding:8px 10px!important}.menu-btn{gap:6px;padding:0 8px}}' +
    '@media(max-width:340px){.header-nav{display:none!important}.menu-btn{margin-left:auto}}';
  document.head.appendChild(css);

  // ロゴ画像が読み込めないページでは、代わりの文字がはみ出すので画像を外す
  var logo = inner.querySelector('.site-logo img');
  if (logo) {
    if (logo.complete && !logo.naturalWidth) logo.remove();
    else logo.addEventListener('error', function () { logo.remove(); });
  }

  // スマホでは「＋ パーティーを掲載する」を「＋ 掲載する」に縮めて、メニューボタンの場所を作る
  var post = inner.querySelector('.btn-post');
  if (post && post.textContent.indexOf('パーティーを掲載する') > -1) {
    post.setAttribute('aria-label', 'パーティーを掲載する');
    post.innerHTML = '＋ <span class="wide">パーティーを</span>掲載する';
  }

  var here = location.pathname.split('/').pop() || 'index.html';
  var nav = document.createElement('nav');
  nav.id = 'site-menu'; nav.className = 'site-menu'; nav.setAttribute('aria-label', 'サイトメニュー');
  MENU.forEach(function (g) {
    var box = document.createElement('div'), h = document.createElement('p'), ul = document.createElement('ul');
    h.textContent = g[0];
    g[1].forEach(function (m) {
      var li = document.createElement('li'), a = document.createElement('a');
      a.href = m[0]; a.textContent = m[1];
      if (m[0].split('#')[0] === here && m[0].indexOf('#contact') < 0) a.setAttribute('aria-current', 'page');
      li.appendChild(a); ul.appendChild(li);
    });
    box.appendChild(h); box.appendChild(ul); nav.appendChild(box);
  });
  var btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'menu-btn';
  btn.setAttribute('aria-expanded', 'false'); btn.setAttribute('aria-controls', 'site-menu');
  btn.innerHTML = '<i aria-hidden="true"></i><span>メニュー</span>';
  inner.appendChild(btn); header.appendChild(nav);

  function set(open) {
    nav.classList.toggle('open', open);
    btn.setAttribute('aria-expanded', String(open));
    btn.lastChild.textContent = open ? '閉じる' : 'メニュー';
  }
  btn.addEventListener('click', function () { set(!nav.classList.contains('open')); });
  nav.addEventListener('click', function (e) { if (e.target.closest('a')) set(false); });
  document.addEventListener('click', function (e) { if (!header.contains(e.target)) set(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && nav.classList.contains('open')) { set(false); btn.focus(); } });
  window.addEventListener('resize', function () { if (window.innerWidth > 1000) set(false); });
})();
