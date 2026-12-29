#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
兵庫ダンスパーティー情報 - サイト自動更新

毎日 GitHub Actions から実行され、次の3ページを書き換えます。
  index.html    … 特別パーティーのカード、件数、ミニカレンダー、最終更新日
  venues.html   … 会場別の日程表（全件）
  calendar.html … カレンダーのデータ（全件）

【動き】
  1. 終了したパーティー（開催日が昨日以前）を3ページから削除
  2. 情報源を読み取り、新しい日程を追加。時間・会費の変更も反映
  3. 情報源から3回続けて消えた日程は、中止とみなして削除
     （手作業で載せた日程は対象外。開催日が過ぎたときだけ削除）
  4. 自動で判断できないものは載せず「要確認」として報告

【安全装置】
  情報源を読めない、または件数が急に減ったときは、追加・中止判定をせず
  終了分の削除だけを行い、GitHub Actions を「失敗」にして知らせます。

使い方:  python3 auto_update.py
テスト:  python3 auto_update.py --today 2026-12-22 --fixtures フォルダ
"""
import argparse, calendar as cal, html, json, os, re, smtplib, sys, time, unicodedata
from datetime import date, datetime, timedelta, timezone
from email.mime.text import MIMEText
from pathlib import Path

# ── 設定（必要ならここだけ変更） ─────────────────────────────────
HORIZON_MONTHS = 3          # 何か月先の月末まで載せるか
SPECIAL_FEE    = 2000       # この金額以上はトップページにも載せる
NEW_DAYS       = 14         # 自動追加カードの「NEW」を外すまでの日数
MISSING_LIMIT  = 3          # 情報源から何回続けて消えたら中止とみなすか
MIN_ROWS       = 30         # 読み取り件数がこれ未満なら異常とみなす
INDEX_ALWAYS   = {"okubo-shimin"}   # 通常回もトップページに載せる会場
EXCLUDE = [
    # 載せたくない日程。例: ("sannomiya-crea", "2027-01-09", "フレッシュ"),
]

TATSUMI = "https://tatsumi-n.private.coocan.jp/PartySch1.htm"
THREE7  = "https://threeseven0777.com/schedule/"
SITE    = "https://urbanvillage.github.io/hyogo-dance-party.github.io/"

# 会場ID: (情報源での目印, カレンダー用の会場名, 短い名前, 地域, トップページ用の会場名, 電話)
VENUES = {
 "kobe-chuo":          ("中央区文化センター", "神戸市中央区文化センター", "中央区文化センター", "kobe", "神戸市中央区文化センター 1F多目的ルーム", ""),
 "sannomiya-crea":     ("クレアホール", "三宮クレアホール", "クレアホール", "kobe", "三宮クレアホール（神戸市中央区）", "078-265-6566"),
 "three-seven":        ("スリーセブン", "スリーセブン", "スリーセブン", "kobe", "ダンスホール スリーセブン（神戸市長田区）", "078-578-0777"),
 "shinkaichi":         ("新開地アートひろば", "新開地アートひろば", "新開地アートひろば", "kobe", "新開地アートひろば 2Fホール（神戸市兵庫区）", "078-512-5500"),
 "tarumi-nenkin":      ("垂水年金会館", "垂水年金会館", "垂水年金会館", "kobe", "垂水年金会館（神戸市垂水区）", ""),
 "tarumi-suisan":      ("垂水水産会館", "垂水水産会館", "垂水水産会館", "kobe", "垂水水産会館（神戸市垂水区）", "078-707-4626"),
 "tarumi-taiiku":      ("垂水体育館", "垂水体育館", "垂水体育館", "kobe", "垂水体育館（神戸市垂水区）", ""),
 "nada-bunka":         ("灘区文化センター", "灘区文化センター", "灘区文化センター", "kobe", "灘区文化センター 5F大会議室（神戸市灘区）", "078-841-1711"),
 "minatogawa":         ("湊川ホール", "湊川ホール", "湊川ホール", "kobe", "湊川ホール（神戸市兵庫区）", "078-511-2111"),
 "ashiya-luna":        ("芦屋ルナホール", "芦屋ルナホール", "芦屋ルナホール", "hanshin", "芦屋ルナホール（芦屋市）", "0797-31-4995"),
 "amagasaki-suncivic": ("サンシビック尼崎", "サンシビック尼崎", "サンシビック尼崎", "hanshin", "サンシビック尼崎 3F大ホール（尼崎市）", "06-6413-8171"),
 "amagasaki-chuo":     ("尼崎中央北", "尼崎中央北生涯学習プラザ", "尼崎中央北", "hanshin", "尼崎中央北生涯学習プラザ（尼崎市）", "06-6482-1750"),
 "amagasaki-sonoda":   ("園田東", "尼崎園田東生涯学習プラザ", "園田東", "hanshin", "尼崎園田東生涯学習プラザ 3F（尼崎市）", "06-6493-0140"),
 "amagasaki-tachibana":("立花南", "尼崎立花南生涯学習プラザ", "立花南", "hanshin", "尼崎立花南生涯学習プラザ 3F（尼崎市）", ""),
 "itami-suncity":      ("伊丹サンシティ", "伊丹サンシティホール", "伊丹サンシティホール", "hanshin", "伊丹サンシティホール（伊丹市）", ""),
 "hirono-sanda":       ("広野市民センター", "広野市民センター（三田）", "広野市民センター", "sanda", "三田市広野市民センター", "079-567-0490"),
 "shiawase-no-mura":   ("しあわせの村", "しあわせの村 研修館", "しあわせの村", "kobe", "しあわせの村 研修館（神戸市北区）", "078-743-8000"),
 "inagawa":            ("日生公民館", "日生公民館", "日生公民館", "hanshin", "日生公民館 2F（猪名川町）", ""),
 "okubo-shimin":       ("大久保市民センター", "大久保市民センター（明石）", "大久保市民センター", "harima", "大久保市民センター 3F（明石市）", ""),
 "miki-minami":        ("三木南交流センター", "三木南交流センター", "三木南交流センター", "harima", "三木南交流センター（三木市）", ""),
}
REGION = {"kobe": "神戸市内", "hanshin": "阪神", "sanda": "三田・北摂", "harima": "播磨", "other": "その他"}
# トップページの「定期開催」カード → 会場ID（開催月・開催日を自動で書き換える）
RECURRING = {
 "神戸中央区文化センター 定期": "kobe-chuo", "三宮クレアホール 定期": "sannomiya-crea",
 "スリーセブン 定期": "three-seven", "サンシビック尼崎 社交ダンス": "amagasaki-suncivic",
}
DOW = "月火水木金土日"
ROOT = Path(__file__).resolve().parent
STATE = ROOT / "auto_state.json"


# ── 小道具 ────────────────────────────────────────────────────────
def nfkc(s): return unicodedata.normalize("NFKC", s)
def norm(s): return re.sub(r"[\W_]+", "", nfkc(html.unescape(re.sub(r"<[^>]+>", "", s)))).lower()
def esc(s):  return html.escape(s, quote=False)
def same_org(a, b):
    a, b = norm(a), norm(b)
    return bool(a and b) and (a in b or b in a)
def jdate(d): return f"{d.year}/{d.month}/{d.day}（{DOW[d.weekday()]}）"
def add_months_end(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, cal.monthrange(y, m + 1)[1])

def resolve_date(mo, da, dow, today):
    """年の書かれていない日付の年を、曜日と近さで決める。曜日が合わなければ None"""
    hits = []
    for y in (today.year - 1, today.year, today.year + 1):
        try: d = date(y, mo, da)
        except ValueError: continue
        if -200 <= (d - today).days <= 330: hits.append(d)
    want = [c for c in dow if c in DOW]
    if want: hits = [d for d in hits if DOW[d.weekday()] in want]
    return min(hits, key=lambda d: abs((d - today).days)) if hits else None

def to_lines(raw):
    """HTMLを画面表示どおりの行に直す（文字の装飾で行が切れないようにする）"""
    t = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    t = re.sub(r"<(script|style|title)\b.*?</\1>", "", t, flags=re.S | re.I)
    t = re.sub(r"[\r\n]+", "", t)
    t = re.sub(r"<br\s*/?>|</?(p|div|tr|li|ul|dl|dt|dd|section|h\d|table)\b[^>]*>", "\n", t, flags=re.I)
    t = nfkc(html.unescape(re.sub(r"<[^>]+>", "", t)))
    return [l.strip() for l in t.split("\n") if l.strip()]

def decode(b):
    # 情報源の文字コードが変わっても読めるように、固定せず判定する
    try: return b.decode("utf-8")
    except UnicodeDecodeError: return b.decode("cp932", errors="replace")

def fetch(url, fixtures):
    if fixtures:
        return decode((Path(fixtures) / re.sub(r"\W+", "_", url)).read_bytes())
    import requests
    err = None
    for i in range(3):
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": f"Mozilla/5.0 (compatible; HyogoDanceBot/5.0; +{SITE})"})
            r.raise_for_status()
            return decode(r.content)
        except Exception as e:
            err = e; time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url} を取得できません: {err}")


# ── 情報源の読み取り ──────────────────────────────────────────────
def parse_fee(s):
    """→ (表示, 数値, カード用数値, カード用単位)"""
    n = lambda x: int(x.replace(",", ""))
    m = re.search(r"女性\D{0,2}([\d,]+)円?\s*[(、 ]*男性\D{0,2}([\d,]+)", s)
    if m: f, ma = n(m[1]), n(m[2])
    else:
        m = re.search(r"男性\D{0,2}([\d,]+)円?\s*[(、 ]*女性\D{0,2}([\d,]+)", s)
        if m: ma, f = n(m[1]), n(m[2])
    if m: return (f"女性{f:,}円／男性{ma:,}円", min(f, ma), f"{min(f, ma):,}", f"円〜（女性{f:,}円・男性{ma:,}円）")
    m = re.search(r"[\\¥]\s*(\d[\d,]*)|(\d[\d,]*)円", s)
    if not m: return ("要確認", None, "要確認", "")
    v = n(m[1] or m[2])
    return (f"{v:,}円", v, f"{v:,}", "円")

ROW = re.compile(r"^[・･]\s*(\d{1,2})月(\d{1,2})日\s*\(([日月火水木金土祝・]+)\)\s*(\d{1,2}:\d{2})\s*[~〜～\-]\s*(\d{1,2}:\d{2})\s*(.*)$")
FEE = re.compile(r"(?:女性|男性)?\s*[\\¥]\s*\d[\d,]*(?:\s*\((?:女性|男性)\s*[\\¥]\s*\d[\d,]*\))?")

def parse_tatsumi(raw, today):
    rows, review, seen, vid, sub, title = [], [], set(), None, "", ""
    lines = to_lines(raw)
    for i, l in enumerate(lines):
        h = re.match(r"^\((\d+)(?:-\d+)?\)\s*(.+)$", l)
        if h:
            title = h[2]
            vid = next((k for k, v in VENUES.items() if v[0] in title), None)
            sub = ""
            if vid == "amagasaki-chuo":
                sub = "1F大ホール" if "大ホール" in title else "3F小ホール" if "小ホール" in title else ""
            if vid: seen.add(vid)
            continue
        m = ROW.match(l)
        if not m:
            if re.match(r"^[・･]", l) and re.search(r"\d月\d+日", l): review.append("読み取れない行: " + l)
            continue
        rest, v = m[6], vid
        more = []
        for nx in lines[i + 1:i + 4]:
            if re.match(r"^[・･☆(\[]", nx): break
            more.append(nx)
        if v is None:                       # 「その他」: 会場名が行の中にある
            blob = " ".join([rest] + more)
            v = next((k for k, x in VENUES.items() if x[0] in blob), None)
        d = resolve_date(int(m[1]), int(m[2]), m[3], today)
        if d is None:
            review.append(f"日付と曜日が合わない: {l}（{title}）"); continue
        if d < today: continue
        fees = FEE.findall(rest)
        if v is None or len(fees) != 1:
            review.append({"venue": v, "date": d, "text": " ".join([l] + more)}); continue
        body = FEE.sub(" ", rest, count=1)
        if vid is None: body = body.split(VENUES[v][0])[0]
        notes = [sub] if sub else []
        for p in re.findall(r"\(([^)]*)\)", body): notes += [x.strip() for x in re.split(r"[、,]", p) if x.strip()]
        body = re.sub(r"\([^)]*\)", " ", body)
        for w in ("前売のみ", "前売", "満員御礼", "軽食付き", "軽食付", "要予約"):
            if w in body: notes.append(w.replace("付き", "付")); body = re.sub(re.escape(w) + "[!！]*", " ", body)
        org = re.sub(r"\s+", " ", body).strip(" ・!")
        if not org: review.append({"venue": v, "date": d, "text": " ".join([l] + more)}); continue
        t = f"{m[4]}〜{m[5]}"
        rows.append({"venue": v, "date": d, "time": t, "org": org.replace("&", "＆"),
                     "note": "・".join(dict.fromkeys(notes)), "fee": parse_fee(fees[0]), "src": TATSUMI})
    return rows, review, seen

def parse_three7(raw, today):
    """「21日木曜日／学生パーティー／7000円」形式。月の記載がないため曜日から特定する"""
    lines = to_lines(raw)
    idx = [i for i, l in enumerate(lines) if l == "パーティー情報"]
    if not idx: return [], ["スリーセブン: パーティー情報の欄が見つかりません"]
    ev, cur = [], None
    for l in lines[idx[0] + 1:]:
        if l.startswith("朝活") or l == "INSTRUCTOR": break
        m = re.match(r"^(\d{1,2})日\s*([月火水木金土日])曜日$", l)
        if m: cur = [int(m[1]), m[2], []]; ev.append(cur)
        elif cur and not re.match(r"^\d+月", l): cur[2].append(l)
        else: cur = None
    if not ev: return [], []
    month = None
    for k in (0, 1):                        # 全件の曜日が合う月（今月を優先）
        e = add_months_end(today, k)
        if all(da <= e.day and DOW[date(e.year, e.month, da).weekday()] == w for da, w, _ in ev): month = e; break
    if not month: return [], ["スリーセブン: 開催月を特定できません"]
    rows = []
    for da, w, body in ev:
        d, txt = date(month.year, month.month, da), "".join(body)
        if d < today or "貸切" in txt or "花" in txt: continue     # 花＆はなは乾さんのHPから取得
        name = re.split(r"(?:男性|女性)?[\d,]+円|満員", txt)[0].strip()
        if not name: continue
        if "スリーセブン" not in name: name = "スリーセブン" + name
        rows.append({"venue": "three-seven", "date": d, "time": "要確認", "org": name,
                     "note": "満員御礼" if "満員" in txt else "", "fee": parse_fee(txt), "src": THREE7})
    return rows, []


# ── venues.html ──────────────────────────────────────────────────
SEC = re.compile(r'(?=  <div class="venue-section" id=")')
TR  = re.compile(r'<tr>\s*<td class="date-cell">(\d+)/(\d+)/(\d+)（.）</td>\s*<td class="time-cell">(.*?)</td>\s*<td>(.*?)</td>\s*<td><span class="fee-cell"[^>]*>(.*?)</span></td>\s*<td><span class="contact-cell">(.*?)</span></td>\s*</tr>', re.S)
END = "</tbody></table></div></div>"

def red(r): return ' style="color:var(--red)"' if (fee_num(r["fee_txt"]) or 0) >= 5000 else ""

class Venues:
    def __init__(self, s):
        parts = SEC.split(s)
        self.head, self.secs, self.rows = parts[0], [], []
        for p in parts[1:]:
            vid = re.search(r'id="([^"]+)"', p)[1]
            a, b = p.index('    <div class="month-tabs">'), p.rindex(END) + len(END)
            if p.count('class="date-cell"') != len(TR.findall(p)):
                raise ValueError(f"venues.html の {vid} に読み取れない行があります")
            self.secs.append([vid, p[:a], p[b:]])
            for y, m, d, t, org, fee, con in TR.findall(p):
                o, _, n = org.partition("<br>")
                self.rows.append({"venue": vid, "date": date(int(y), int(m), int(d)), "time": t,
                                  "org": html.unescape(o.strip()), "note": html.unescape(re.sub(r"<[^>]+>", "", n)),
                                  "fee_txt": fee, "contact": con})
        self.tail = self.secs[-1][2]
        if self.tail.count("</div>") < 2: self.tail = "\n  </div>\n" + self.tail.lstrip("\n")

    def ensure(self, vid):
        if any(x[0] == vid for x in self.secs): return
        _, name, _, reg, _, tel = VENUES[vid]
        no = len(self.secs) + 1
        tag = f'<span class="tag tag-{reg}"'
        telh = f' ／ TEL：<a href="tel:{tel}">{tel}</a>' if tel else ""
        self.secs.append([vid, f'''  <div class="venue-section" id="{vid}">
    <div class="venue-header">
      <div class="venue-num">({no})</div>
      <div>
        <div class="venue-name">{name}{tag} style="margin-left:8px">{REGION[reg]}</span></div>
        <div class="venue-meta">{VENUES[vid][4]}{telh} ／ 計0件</div>
      </div>
    </div>
''', self.tail])
        item = f'''    <a href="#{vid}" class="toc-item">
      <span class="toc-num">({no})</span>
      {name}
      {tag} style="margin-left:auto;flex-shrink:0">{REGION[reg]}</span>
    </a>
'''
        k = self.head.rindex('class="toc-item"'); k = self.head.index("</a>\n", k) + 5
        self.head = self.head[:k] + item + self.head[k:]

    def render(self):
        self.rows.sort(key=lambda r: (r["date"], r["time"], r["org"]))
        out = []
        th = '<div class="table-wrap"><table class="party-table"><thead><tr><th>開催日</th><th>時間</th><th>主催サークル</th><th>参加費</th><th>連絡先</th></tr></thead><tbody>\n'
        for i, (vid, top, _) in enumerate(self.secs):
            rs = [r for r in self.rows if r["venue"] == vid]
            months = sorted({(r["date"].year, r["date"].month) for r in rs})
            top = re.sub(r"計\d+件", f"計{len(rs)}件", top)
            tabs, body = "", ""
            for j, (y, m) in enumerate(months or [(0, 0)]):
                act, mr = ("active" if j == 0 else ""), [r for r in rs if (r["date"].year, r["date"].month) == (y, m)]
                label = f"{m}月（{len(mr)}件）" if months else "情報なし"
                tabs += f'''<button class="month-tab {act}" onclick="switchTab(this,'{vid}-{j}')">{label}</button>'''
                body += f'\n<div class="month-content{" active" if j == 0 else ""}" id="{vid}-{j}">' + th
                for r in mr:
                    note = f'<br><span style="font-size:10px;color:var(--ink3)">{esc(r["note"])}</span>' if r["note"] else ""
                    body += f'''          <tr>
            <td class="date-cell">{jdate(r["date"])}</td>
            <td class="time-cell">{r["time"]}</td>
            <td>{esc(r["org"])}{note}</td>
            <td><span class="fee-cell"{red(r)}>{r["fee_txt"]}</span></td>
            <td><span class="contact-cell">{r["contact"]}</span></td>
          </tr>
'''
                if not mr: body += '          <tr><td colspan="5" style="text-align:center;color:var(--ink3);padding:20px">現在掲載中の情報はありません</td></tr>\n'
                body += END
            last = i == len(self.secs) - 1
            # 会場ごとの枠を閉じる（閉じないと、月タブを押したとき下の会場の表まで消える）
            out.append(f'{top}    <div class="month-tabs">{tabs}</div>{body}' + (self.tail if last else "\n  </div>\n\n"))
        h = self.head
        if self.rows:
            a, b = self.rows[0]["date"], self.rows[-1]["date"]
            h = re.sub(r"全\d+会場・\d+件のパーティー情報を掲載（[^）]*）",
                       f"全{len(self.secs)}会場・{len(self.rows)}件のパーティー情報を掲載（{a.year}年{a.month}月〜{b.year}年{b.month}月）", h)
        return h + "".join(out)


# ── calendar.html ────────────────────────────────────────────────
def fee_num(txt):
    n = [int(x.replace(",", "")) for x in re.findall(r"([\d,]+)円", txt)]
    return min(n) if n else None

def update_calendar(s, rows, vids, today):
    m = re.search(r"const PARTIES = (\[.*?\n\]);", s, re.S)
    old = json.loads(re.sub(r",\s*\]$", "\n]", m[1]))
    keep = [p for p in old if p["id"] not in vids and date.fromisoformat(p["date"]) >= today]
    for r in rows:
        _, name, short, reg, _, _ = VENUES[r["venue"]]
        ds, fee = r["date"].isoformat(), fee_num(r["fee_txt"])
        e = next((p for p in old if p["id"] == r["venue"] and p["date"] == ds and p["time"] == r["time"]
                  and same_org(re.sub(r"（[^）]*）$", "", p["name"]), r["org"])), None)
        if e and not r.get("changed"): keep.append(e); continue
        note = f" {r['note']}" if r["note"] else ""
        keep.append({"id": r["venue"], "date": ds, "name": f"{r['org']}{note}（{short}）", "venue": name, "time": r["time"],
                     "fee": fee, "region": reg, "type": "big" if (fee or 0) >= 5000 else "normal"})
    keep.sort(key=lambda p: (p["date"], p["id"], p["time"], p["name"]))
    # 「<」を無害化して、情報源の文字がスクリプトとして働かないようにする
    js = "[\n" + ",\n".join("  " + json.dumps(p, ensure_ascii=False).replace("<", "\\u003c") for p in keep) + "\n]"
    return s[:m.start(1)] + js + s[m.end(1):], keep


# ── index.html ───────────────────────────────────────────────────
CARD = re.compile(r'[ \t]*(?:<!--(?:(?!-->).)*-->\s*)?<a class="party-card".*?</a>\n?', re.S)
IC = {
 "time":  '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
 "place": '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
 "org":   '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>',
 "tel":   '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6A19.79 19.79 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/>',
}
NEW_TAG = '<span class="tag tag-new">NEW</span>'
DULL = {"1F大ホール", "3F小ホール", "前売", "前売のみ", "満員御礼", "要予約"}

def is_special(r):
    notes = [n for n in r["note"].split("・") if n and n not in DULL]
    return bool(notes) or (fee_num(r["fee_txt"]) or 0) >= SPECIAL_FEE or r["venue"] in INDEX_ALWAYS

def card_title(r):
    if "パーティー" in r["org"]: return r["org"]
    notes = [n for n in r["note"].split("・") if n and n not in DULL]
    if not notes: return f"{r['org']} ダンスパーティー"
    a = notes[0]
    if re.search(r"(DP|P)$", a): t = re.sub(r"DP$", "ダンスパーティー", a); t = re.sub(r"P$", "パーティー", t); rest = notes[1:]
    else: t, rest = "ダンスパーティー", notes
    return f"{r['org']} {t}" + (f"（{'・'.join(rest)}）" if rest else "")

def make_card(r, today):
    _, _, _, reg, place, tel = VENUES[r["venue"]]
    d, (_, fee, num, unit) = r["date"], r["fee"]
    extra = "・".join(n for n in r["note"].split("・") if n in DULL)
    t = "時間は公式ページでご確認ください" if r["time"] == "要確認" else r["time"]
    items = [("time", t + (f"（{extra}）" if extra else "")), ("place", place), ("org", r["org"])]
    if tel: items.append(("tel", "TEL：" + tel))
    meta = "".join(f'''
            <span>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">{IC[k]}</svg>
              {esc(v)}
            </span>''' for k, v in items)
    big = '\n            <span class="tag tag-big">大型</span>' if (fee or 0) >= 5000 else ""
    name = esc(card_title(r))
    return f'''      <!-- 自動追加: {name.replace("--", "")} {d.month}/{d.day} -->
      <a class="party-card" href="{r["src"]}" target="_blank" rel="noopener" data-region="{reg}" data-auto="{today.isoformat()}" data-key="{r["venue"]}|{d.isoformat()}">
        <div class="card-border-left"></div>
        <div class="card-date-block">
          <div class="card-month">{d.month}月</div>
          <div class="card-day">{d.day}</div>
          <div class="card-weekday">{DOW[d.weekday()]}</div>
        </div>
        <div class="card-body">
          <div class="card-tags">
            <span class="tag tag-region">{REGION[reg]}</span>{big}
            {NEW_TAG}
          </div>
          <div class="card-name">{name}</div>
          <div class="card-meta">{meta}
          </div>
        </div>
        <div class="card-fee">
          <div class="fee-num">{num}</div>
          <div class="fee-unit">{unit}</div>
        </div>
      </a>
'''

def card_dates(c, today):
    mo = re.search(r'class="card-month">(\d+)月<', c); da = re.search(r'class="card-day"[^>]*>(\d+)<', c)
    if not (mo and da): return None
    dow = re.search(r'class="card-weekday">([^<]*)<', c)[1]
    s = resolve_date(int(mo[1]), int(da[1]), dow[:1], today) or resolve_date(int(mo[1]), int(da[1]), "", today)
    e, name = s, re.search(r'class="card-name">(.*?)</div>', c, re.S)[1]
    rng = re.search(r"\d+/\d+\s*[〜~～\-]\s*(\d+)/(\d+)", name)
    if rng:
        x = resolve_date(int(rng[1]), int(rng[2]), "", s)
        if x and x >= s: e = x
    return s, e, name

def month_label(ms): return f"{ms[0]}月" if len(ms) == 1 else f"{ms[0]}〜{ms[-1]}月"

def update_index(s, rows, entries, gone, today, fresh, log):
    a = s.index('<div class="card-list" id="party-list">') + len('<div class="card-list" id="party-list">')
    b = s.index("</div><!-- /card-list -->")
    b = s.rindex("\n", 0, b) + 1
    block = s[a:b]
    if CARD.sub("", block).strip(): raise ValueError("index.html のカード欄に想定外の記述があります")
    dated, regular = [], []
    for c in CARD.findall(block):
        dd = card_dates(c, today)
        if dd is None: regular.append(c); continue
        if dd[1] < today: log["removed_cards"].append(f"{dd[0].month}/{dd[0].day} {html.unescape(dd[2])}"); continue
        auto = re.search(r'data-auto="([\d-]+)" data-key="([^"]+)"', c)
        hit = [g for g in gone if g["date"] == dd[0] and same_org(g["org"], re.sub(r"<[^>]+>", " ", c)) ]
        if hit and auto: continue
        if hit: log["review"].append(f"トップページの「{dd[2]}」が情報源から消えています。中止かご確認ください")
        if auto and (today - date.fromisoformat(auto[1])).days >= NEW_DAYS: c = re.sub(r"\s*" + re.escape(NEW_TAG), "", c)
        if auto:                              # 自動カードは最新の内容で作り直す
            r = next((r for r in rows if f'{r["venue"]}|{r["date"].isoformat()}' == auto[2] and r.get("changed") and r.get("fee") and same_org(r["org"], c)), None)
            if r: c = make_card(r, date.fromisoformat(auto[1]))
        dated.append((dd[0], dd[1], c))
    for r in rows:
        if not r.get("fee") or not is_special(r): continue
        v = VENUES[r["venue"]]
        dup = any(x <= r["date"] <= y and (same_org(r["org"], re.sub(r"<[^>]+>", " ", c)) or (x != y and v[2] in c)) for x, y, c in dated)
        if dup: continue
        dated.append((r["date"], r["date"], make_card(r, today)))
        log["added_cards"].append(f"{r['date'].month}/{r['date'].day} {card_title(r)}")
    dated.sort(key=lambda x: x[0])
    for i, c in enumerate(regular):
        vid = next((v for k, v in RECURRING.items() if k in c), None)
        rs = [r for r in rows if r["venue"] == vid]
        if not vid or not rs: continue
        ms = list(dict.fromkeys(r["date"].month for r in rs))
        lab = month_label(ms)
        c = re.sub(r'(class="card-month">)[^<]*', rf"\g<1>{lab}", c)
        c = re.sub(r"[\d月〜]+も随時開催", f"{lab}に随時開催", c)
        by = "　".join(f"{m}月：" + "・".join(f"{d}日" for d in dict.fromkeys(r["date"].day for r in rs if r["date"].month == m)) for m in ms)
        c = re.sub(r"\d+月：\d+日(?:・\d+日)*(?:　\d+月：\d+日(?:・\d+日)*)*(?:、12/31〜1/3 年末年始)?", by, c, count=1)
        regular[i] = c
    fix = lambda c: "      " + c.strip() + "\n\n"
    s = s[:a] + "\n" + "".join(fix(c) for _, _, c in dated) + "".join(fix(c) for c in regular) + s[b:]
    pd = {}
    for p in entries:
        d = date.fromisoformat(p["date"]); pd.setdefault(f"{d.year}-{d.month}", set()).add(d.day)
    for x, y, _ in dated:
        while x <= y: pd.setdefault(f"{x.year}-{x.month}", set()).add(x.day); x += timedelta(1)
    order = sorted(pd, key=lambda k: tuple(map(int, k.split("-"))))
    s = re.sub(r"const partyDates = \{.*?\};", lambda _: "const partyDates = " + json.dumps({k: sorted(pd[k]) for k in order}) + ";", s, count=1, flags=re.S)
    s = re.sub(r"会場別・全\d+件", f"会場別・全{len(rows)}件", s)
    if fresh: s = re.sub(r"最終更新：\d+年\d+月\d+日", f"最終更新：{today.year}年{today.month}月{today.day}日", s)
    return s, len(dated)


# ── メール ────────────────────────────────────────────────────────
def send_mail(subject, body):
    u, p = (re.sub(r"\s", "", os.getenv(k) or "") for k in ("GMAIL_USER", "GMAIL_PASS"))   # 貼り付けたときの空白は除く
    if not (u and p): return
    try:
        msg = MIMEText(body, "plain", "utf-8"); msg["From"] = msg["To"] = u; msg["Subject"] = subject
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s: s.login(u, p); s.send_message(msg)
    except Exception as e: print("メールを送れませんでした:", type(e).__name__)


# ── 本体 ──────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--today"); ap.add_argument("--fixtures"); a = ap.parse_args()
    today = date.fromisoformat(a.today) if a.today else datetime.now(timezone(timedelta(hours=9))).date()
    log = {k: [] for k in ("added", "changed", "removed", "removed_cards", "added_cards", "cancelled", "review", "errors")}
    st = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {"rows": {}, "last_count": 0}
    first = os.getenv("RUN_KIND") == "first"     # 今日の1回目（このあと再試行の予定がある）
    if os.getenv("RUN_KIND") == "retry" and st.get("ok_date") == today.isoformat():
        print("今日の更新は1回目で成功しているため、再試行は不要です"); return
    F = {n: ROOT / n for n in ("index.html", "venues.html", "calendar.html")}
    src = {n: p.read_text("utf-8") for n, p in F.items()}
    V = Venues(src["venues.html"])

    # 1) 終了分の削除
    for r in V.rows:
        if r["date"] < today: log["removed"].append(f"{jdate(r['date'])} {r['org']}（{VENUES[r['venue']][2]}）")
    V.rows = [r for r in V.rows if r["date"] >= today]

    # 2) 情報源の読み取り
    got, seen, ok = [], set(), False
    try:
        got, rv, seen = parse_tatsumi(fetch(TATSUMI, a.fixtures), today)
        if len(got) < max(MIN_ROWS, st["last_count"] * 0.5):
            raise RuntimeError(f"乾さんのHPの読み取り件数が少なすぎます（{len(got)}件、前回{st['last_count']}件）。ページの形が変わった可能性があります")
        ok = True; st["last_count"] = len(got)
        for x in rv:
            if isinstance(x, str): log["review"].append(x)
            elif not any(r["venue"] == x["venue"] and r["date"] == x["date"] for r in V.rows): log["review"].append("自動で判断できない: " + x["text"])
    except Exception as e: got, seen = [], set(); log["errors"].append(str(e))
    try:
        r3, rv3 = parse_three7(fetch(THREE7, a.fixtures), today); got += r3; log["review"] += rv3
    except Exception as e: log["errors"].append(str(e))

    # 3) 追加・変更
    if log["errors"] and first: print("取得に失敗しました。このあとの再試行で取り直します")
    limit, now = add_months_end(today, HORIZON_MONTHS), {}
    for g in got:
        if g["date"] > limit: continue
        if any(v == g["venue"] and d == g["date"].isoformat() and same_org(o, g["org"]) for v, d, o in EXCLUDE): continue
        key = f"{g['venue']}|{g['date'].isoformat()}|{norm(g['org'])}"
        now[key] = snap = {"time": g["time"], "fee": g["fee"][0], "missing": 0}
        r = next((r for r in V.rows if r["venue"] == g["venue"] and r["date"] == g["date"] and same_org(r["org"], g["org"])), None)
        where = f"{jdate(g['date'])} {g['org']}（{VENUES[g['venue']][2]}）"
        if r is None:
            con = next((x["contact"] for x in V.rows if x["venue"] == g["venue"] and x["contact"] != "—" and same_org(x["org"], g["org"])), "—")
            V.ensure(g["venue"])
            V.rows.append({**g, "fee_txt": g["fee"][0], "contact": con})
            log["added"].append(f"{where} {g['time']} {g['fee'][0]}")
            continue
        r["fee"], r["src"] = g["fee"], g["src"]
        prev = st["rows"].get(key)
        for f, cur in (("time", "time"), ("fee", "fee_txt")):
            if snap[f] == r[cur] or snap[f] == "要確認": continue
            # 手作業の修正を尊重し、情報源側が前回から変わったときだけ上書きする
            if prev and prev[f] != snap[f]:
                log["changed"].append(f"{where} {r[cur]} → {snap[f]}"); r[cur] = snap[f]; r["changed"] = True
            elif not prev: log["review"].append(f"掲載内容と情報源が違う: {where} 掲載「{r[cur]}」情報源「{snap[f]}」")
        if "満員御礼" in g["note"] and "満員" not in r["note"]:
            r["note"] = "・".join(x for x in (r["note"], "満員御礼") if x); r["changed"] = True
            log["changed"].append(f"{where} 満員御礼")

    # 4) 情報源から消えた日程
    gone = []
    count_miss = ok and st.get("miss_date") != today.isoformat()   # 中止の判定は1日1回だけ数える
    if ok: st["miss_date"] = today.isoformat()
    for key, old in st["rows"].items():
        v, ds, o = key.split("|"); d = date.fromisoformat(ds)
        if key in now or d < today: continue
        if count_miss and v in seen and old["time"] != "要確認": old["missing"] += 1
        if old["missing"] >= MISSING_LIMIT:
            hit = [r for r in V.rows if r["venue"] == v and r["date"] == d and same_org(r["org"], o)]
            for r in hit:
                V.rows.remove(r); gone.append(r); log["cancelled"].append(f"{jdate(d)} {r['org']}（{VENUES[v][2]}）")
        else: now[key] = old
    st["rows"] = dict(sorted(now.items()))

    if not log["errors"]: st["ok_date"] = today.isoformat()

    # 5) 書き出し（3ページ分がすべて組み立てられてから保存）
    out = {"venues.html": V.render()}
    out["calendar.html"], entries = update_calendar(src["calendar.html"], V.rows, {x[0] for x in V.secs}, today)
    out["index.html"], ncards = update_index(src["index.html"], V.rows, entries, gone, today, ok, log)
    if len(Venues(out["venues.html"]).rows) != len(V.rows): raise RuntimeError("書き出し結果の検算が合いません")
    for n, t in out.items(): F[n].write_text(t, "utf-8")
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), "utf-8")

    # 6) 報告
    lab = [("errors", "エラー"), ("review", "要確認（自動では載せていません）"), ("added", "追加（会場別・カレンダー）"), ("added_cards", "追加（トップページ）"),
           ("changed", "変更"), ("cancelled", "情報源から消えたため削除"), ("removed", "終了のため削除（会場別・カレンダー）"), ("removed_cards", "終了のため削除（トップページ）")]
    rep = f"# サイト自動更新 {jdate(today)}\n\n会場別 {len(V.rows)}件 ／ トップページの日程カード {ncards}件\n"
    for k, t in lab:
        if log[k]: rep += f"\n## {t} {len(log[k])}件\n" + "".join(f"- {x}\n" for x in log[k])
    print(rep)
    if os.getenv("GITHUB_STEP_SUMMARY"): Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(rep, "utf-8")
    # 要確認だけが毎日続く場合は、内容が変わった日だけ送る
    rv = sorted(log["review"] + ([] if first else log["errors"]))   # 1回目の失敗は再試行の結果を待つ
    if log["added"] or log["changed"] or log["cancelled"] or rv != st.get("reported", []):
        if not a.fixtures: send_mail(f"【自動更新】追加{len(log['added'])}件・要確認{len(rv)}件 兵庫ダンスパーティー情報", rep)
    st["reported"] = rv
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), "utf-8")
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"failed={'true' if log['errors'] else 'false'}\n")

if __name__ == "__main__":
    main()
