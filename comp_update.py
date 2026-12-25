#!/usr/bin/env python3
"""競技会ページ（competitions.html）の自動更新  2026-12-25

情報源（毎日1回、公開ページを読むだけ）
  jb  JBDF西部  https://jbdf-west.jp/compe-<年>/
  jd  JDSF西部  https://jdsf-seibu.com/data/competitions_seibu.json
  pd  PD西部    https://www.jdsf-pd-west.jp/ と competition/competition.html

考え方
  ・競技会データは competitions.html の const DATA=[ … ]; が唯一の元。1行＝1大会（JSON）
  ・前回読んだ内容を comp_state.json に残し、「情報源の側が変わった項目だけ」を書き換える
    → 手で直した大会名・会場・補足は、情報源が変わらないかぎり残る
  ・id のない大会（認定会など、手で足したもの）には触らない
  ・情報源から3回続けて消えた大会は削除する
  ・読み取れない、件数が急に減った団体は、その日は何も変えずにエラーとして知らせる

  python3 comp_update.py [--dry] [--today 2027-01-05] [--fixtures フォルダ]
"""
import argparse, difflib, json, os, re, sys, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from auto_update import nfkc, norm, decode, send_mail

ROOT = Path(__file__).resolve().parent
PAGE, STATE = ROOT / "competitions.html", ROOT / "comp_state.json"
FIRST = date(2027, 1, 1)      # これより前の大会は載せない
MISSING_LIMIT = 3             # 何回続けて消えたら削除するか
MIN_ROWS = {"jb": 5, "jd": 50, "pd": 5}
LABEL = {"jb": "JBDF西部", "jd": "JDSF西部ブロック", "pd": "PD西部ブロック"}
JD_URL = "https://jdsf-seibu.com/data/competitions_seibu.json"
PD_URL, PD_LINK = "https://www.jdsf-pd-west.jp/", "http://www.jdsf-pd-west.jp/"
KANSAI = ["兵庫", "大阪", "京都", "奈良", "滋賀", "和歌山"]
TBD, UNKNOWN = "会場未定", "開催地確認中"
DOW = "月火水木金土日"; HOLD = set()      # 読めたが判断を保留した大会。「消えた」とは数えない
EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# 会場： (名前に含まれる言葉, 府県, ページでの表記)。先に一致したものを使う
VENUES = [
    ("神戸常盤アリーナ|兵庫県立文化体育館", "兵庫", "兵庫県立文化体育館（旧 神戸常盤アリーナ／神戸市長田区）"),
    ("神戸サンボーホール", "兵庫", "神戸サンボーホール（神戸市中央区）"),
    ("神戸ポートピアホテル|ポートピアホテル", "兵庫", "ポートピアホテル（神戸市中央区）"),
    ("都ホテル尼崎", "兵庫", "都ホテル尼崎（尼崎市）"),
    ("姫路市灘市民センター", "兵庫", "姫路市灘市民センター（姫路市）"),
    ("五月山体育館", "大阪", "池田市五月山体育館（池田市）"),
    ("不死王閣", "大阪", "不死王閣グリーンホール（池田市）"),
    ("asueアリーナ大阪|大阪市中央体育館", "大阪", "Asueアリーナ大阪（大阪市中央体育館／大阪市港区）"),
    ("ららぽーと堺", "大阪", "三井ショッピングパーク ららぽーと堺（堺市美原区）"),
    ("長原会館", "大阪", "長原会館（大阪市平野区）"),
    ("鶴見区民センター", "大阪", "鶴見区民センター（大阪市鶴見区）"),
    ("阿倍野区民センター|阿部野区民センター", "大阪", "阿倍野区民センター（大阪市阿倍野区）"),
    ("平野区民ホール", "大阪", "平野区民ホール（大阪市平野区）"),
    ("伏見港公園体育館", "京都", "伏見港公園体育館（京都市伏見区）"),
    ("西宇治体育館", "京都", "西宇治体育館（宇治市）"),
    ("黄檗公園体育館", "京都", "黄檗公園体育館（宇治市）"),
    ("横大路運動公園体育館", "京都", "横大路運動公園体育館（京都市伏見区）"),
    ("ひとまち交流館京都", "京都", "ひと・まち交流館 京都（京都市下京区）"),
    ("香芝市総合体育館", "奈良", "香芝市総合体育館（香芝市）"),
    ("宇陀市総合体育館", "奈良", "宇陀市総合体育館（宇陀市）"),
    ("栗東市民体育館", "滋賀", "栗東市民体育館（栗東市）"),
    ("瀬田公園体育館", "滋賀", "瀬田公園体育館（大津市）"),
    ("プロシードアリーナ", "滋賀", "プロシードアリーナHIKONE（彦根市）"),
    ("片男波公園", "和歌山", "片男波公園「健康館」（和歌山市）"),
]
AREA = {
    "兵庫": "兵庫|神戸|尼崎|西宮|姫路|明石|加古川|宝塚|伊丹|三田市|淡路|芦屋|川西市",
    "大阪": "大阪|堺市|池田市|豊中|吹田|高槻|枚方|八尾|東大阪|岸和田|茨木市|柏原市|羽曳野|門真|泉佐野",
    "京都": "京都|宇治|亀岡|舞鶴|福知山|長岡京|城陽|向日市",
    "奈良": "奈良|香芝|橿原|大和高田|天理|生駒|宇陀",
    "滋賀": "滋賀|大津|草津|彦根|守山|栗東|近江|長浜",
    "和歌山": "和歌山|田辺市|海南市|橋本市",
}
OTHER = ("北海道|青森|岩手|宮城|仙台|秋田|山形|福島|茨城県|栃木|群馬|埼玉|千葉|幕張|東京|神奈川|横浜|藤沢|新潟|富山|石川県|金沢|福井|山梨|長野|岐阜|静岡|グランシップ|愛知|名古屋|千種|津島|三重|"
         "鳥取|米子|島根|松江|安来|岡山|倉敷|広島|福山市|尾道|びんご|山口県|徳島|鳴門|香川|高松|愛媛|今治|松山|高知|南国市|香南市|福岡|宗像|佐賀|長崎|熊本|大分|宮崎|鹿児島|沖縄|"
         "マエダハウジング|東区スポーツセンター|^中区スポーツセンター|きたえーる|YKK")


# ── 小道具 ────────────────────────────────────────────────────────
def sq(s): return re.sub(r"\s+", " ", nfkc(s or "")).strip()
def iso(y, m, d): return date(int(y), int(m), int(d)).isoformat()
def jd_(s): d = date.fromisoformat(s); return f"{d.year}/{d.month}/{d.day}（{DOW[d.weekday()]}）"
def sim(a, b): return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()
def nth(s): return re.findall(r"第(\d+)回", nfkc(s))
def http(u): return u if re.match(r"https?://[^\s\"'<>]+$", u or "") else ""

def holiday(ds):
    try:
        import jpholiday; return bool(jpholiday.is_holiday(date.fromisoformat(ds)))
    except ImportError: return False

def area(t):
    """文字の中の地名から府県を決める。関西以外は「外」、分からなければ None"""
    t = nfkc(t).replace("東京都", "東京")
    for p, rx in AREA.items():
        if re.search(rx, t): return p
    return "外" if re.search(OTHER, t) else None

def venue(raw):
    """(比べるための名前, 府県, 表記)"""
    r = sq(raw); k = norm(r)
    if not k or re.fullmatch(r"未定|調整中|会場未定", r): return "未定", TBD, "未定"
    for rx, p, show in VENUES:
        if re.search(rx.lower(), k):
            room = " 多目的室" if "多目的室" in k else ""
            return norm(show) + room, p, show + room
    return k, area(r), r

def clean(n):
    """長い大会名から、選考会・申込方法などの注記を落とす"""
    n = sq(n)
    n = re.sub(r"(※|要注意|変更点|【お詫び】|\*\s*20\d\d年|■).*$", "", n)
    n = re.sub(r"<[^>]*>|《[^》]*》|\([^()]*(ランキング|選考会|主催)[^()]*\)|【[^】]*】", "", n)
    n = re.sub(r"^JDSF公認\s*|\s*西部ブロックランキング(戦|対象競技会)", "", n)
    n = re.sub(r"(?<=[^\s])\s*Teacher", " Teacher", n).replace("・ Teacher", " Teacher")
    return re.sub(r"\s+", " ", n).strip(" ・/")

def status(n):
    n = nfkc(n)
    if re.search(r"(開催|大会は|競技会は)\s*中止|^\s*[【\[(]?中止", n): return "中止"
    if re.search(r"(開催|大会は|競技会は)\s*延期|^\s*[【\[(]?延期", n): return "延期"
    return ""

def get(url, fx, missing_ok=False):
    if fx:
        p = Path(fx) / re.sub(r"\W+", "_", url)
        if missing_ok and not p.exists(): return None
        return decode(p.read_bytes())
    import requests
    err = None
    for i in range(3):
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; HyogoDanceBot/5.0; +https://urbanvillage.github.io/hyogo-dance-party.github.io/)"})
            if missing_ok and r.status_code == 404: return None
            r.raise_for_status(); return decode(r.content)
        except Exception as e: err = e; time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url} を取得できません: {err}")

def ev(id, d, n, raw_v, org, **k):
    vk, p, vs = venue(raw_v)
    return dict(id=id, d=d, e="", n=n, vk=vk, p=p, v=vs, o=org, c="", c2="", s="", s2="", sb=0, t=False, z="", u="", host="", **{}) | k


# ── 情報源の読み取り。戻り値：（日付のある大会, 日程未定の大会, 読めた行数, 対象の年, 注意） ──
def md(txt, y, base=None):
    """1/31(Sun) → ISO日付。曜日が合わなければ ValueError。base より後の月は前年とみなす（締切用）"""
    m = re.match(r"(\d{1,2})/(\d{1,2})\s*\((\w{3})\)", sq(txt))
    if not m: return ""
    if base and int(m[1]) > int(base[5:7]): y -= 1
    d = date(y, int(m[1]), int(m[2]))
    if EN[d.weekday()] != m[3]: raise ValueError(f"日付と曜日が合わない「{sq(txt)}」")
    return d.isoformat()

DAY = re.compile(r"\s*[(]?([1-3])日目[)]?\s*$")

def read_jb(fx, today):
    out, und, rows, years, notes = {}, [], 0, [], []
    y0 = max(today.year, FIRST.year)
    for y in (y0, y0 + 1):
        url = f"https://jbdf-west.jp/compe-{y}/"
        raw = get(url, fx, missing_ok=y != y0)
        if raw is None: continue
        years.append(y)
        tb = next((t for t in BeautifulSoup(raw, "html.parser").find_all("table") if "振込締切" in t.get_text()), None)
        if tb is None: raise RuntimeError("JBDF西部の日程表が見つかりません")
        trs = [t for t in (tb.find("tbody") or tb).find_all("tr") if t.find("td")]
        if len(trs) % 2: raise RuntimeError("JBDF西部の日程表の形が変わりました")
        for a, b in zip(trs[::2], trs[1::2]):
            A, B = a.find_all("td"), b.find_all("td")
            if len(A) != 2 or len(B) < 4: raise RuntimeError("JBDF西部の日程表の形が変わりました")
            rows += 1
            full = sq(A[1].get_text(" ", strip=True)); host = re.sub(r"\s", "", nfkc(B[0].get_text()))
            m = DAY.search(full); day = int(m[1]) if m else 0
            base = clean(DAY.sub("", full)); link = A[1].find("a", href=True)
            syl = http(urljoin(url, link["href"])) if link else ""
            vraw = B[1].get_text(" ", strip=True)
            where = area(host)
            if venue(vraw)[1] in (TBD, None) and where == "外" or venue(vraw)[1] == "外": continue
            if re.match(r"未定|調整中", sq(A[0].get_text())):
                hit = next((u for u in und if u["n"] == base), None)
                if hit: hit["days"] += 1
                else: und.append({"n": base, "host": host, "days": 1, "id": f"jb:{y}:{norm(base)}"})
                continue
            try: d = md(A[0].get_text(), y); c = md(B[2].get_text(), y, d)
            except ValueError as e: HOLD.add(f"jb:{y}:{norm(base)}"); notes.append(f"JBDF西部「{full}」: {e}"); continue
            if not d: raise RuntimeError(f"JBDF西部の開催日を読めません「{sq(A[0].get_text())}」")
            id = f"jb:{y}:{norm(base)}"; x = out.get(id)
            if x and day == 2 and 0 < (date.fromisoformat(d) - date.fromisoformat(x["d"])).days <= 3:
                x["e"] = d; x["s2"] = syl if syl != x["s"] else ""; x["c2"] = c if c != x["c"] else ""
                continue
            if x: id += "@" + d
            z = ev(id, d, base, vraw, "JBDF", c=c, s=syl, z=status(full), u=url, host=host)
            if day == 1: z["one"] = True
            if z["p"] is None: z["p"] = where if where in KANSAI else UNKNOWN
            if z["p"] == TBD and "西部日本" not in host: z["v"] = f"未定（主催：{host}）"
            out[id] = z
    for x in out.values():
        if x.pop("one", None) and not x["e"]: x["n"] += " 1日目"
    return list(out.values()), und, rows, years, notes

def read_jd(fx, today):
    j = json.loads(get(JD_URL, fx)); L = j["competitions"]; out, notes = [], []
    for c in L:
        d = c.get("date_iso") or ""
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", d) or date.fromisoformat(d) < FIRST: continue
        name = c.get("name") or ""
        pd = "PD" in name[:10] or "奈良県ダンス連盟" in name
        m = re.search(r"(\d{4})年(\d+)月(\d+)日", c.get("entry_deadline") or "")
        x = ev("jd:" + str(c["comp_no"]), d, clean(name), c.get("venue"), "JDSF-PD" if pd else "JDSF",
               c=iso(*m.groups()) if m else "", sb=1 if c.get("syllabus_url") and not pd else 0, z=status(name), u=PD_LINK if pd else "")
        if x["p"] in (TBD, None):
            w = area(name)
            if w == "外": continue
            if w: x["p"] = w if x["p"] is None else TBD
            else: HOLD.add(x["id"]); notes.append(f"JDSF西部 {jd_(d)} {x['n']}（会場：{x['v']}）は、関西の大会か判断できないため載せていません"); continue
        if x["p"] == "外": continue
        out.append(x)
    ys = {int(c["date_iso"][:4]) for c in L if c.get("date_iso")}
    return out, [], len(L), sorted(ys), notes

def read_pd(fx, today):
    s = BeautifulSoup(get(PD_URL, fx), "html.parser"); out, und, notes, rows, years = [], [], [], 0, []
    for sec in s.select("section.index_event"):
        h = sq(sec.find("h2").get_text()); m = re.match(r"(20\d\d)", h)
        if m: years.append(int(m[1]))
        if not years: raise RuntimeError("PD西部ブロックの行事予定の年を読めません")
        y = years[0]
        for tr in sec.select("tbody tr"):
            td = tr.find_all("td")
            if len(td) < 4: continue
            rows += 1
            lab = (td[3].find("a") or {}).get("class") or [""]
            if lab[0] not in ("event_label1", "event_label2", "event_label6"): continue
            dt, raw = sq(td[0].get_text()), sq(td[1].get_text(" "))
            name = clean(raw); nat = lab[0] == "event_label6"
            pdorg = not nat and "ダンススポーツ連盟主催" not in raw or "PD" in name[:10]
            days = re.match(r"(\d+)月(\d+)日(?:・(?:(\d+)月)?(\d+)日)*", dt)
            w = area(name)
            if not days:
                if not nat and w != "外": und.append({"n": name, "host": "", "days": 1, "id": f"pd:{y}:{norm(name)}"})
                continue
            last = re.findall(r"(\d+)日", dt)[-1]
            x = ev(f"pd:{y}:{norm(name)}", iso(y, days[1], days[2]), name, td[2].get_text(" "), "JDSF-PD" if pdorg else "JDSF",
                   t="予定" in dt or venue(td[2].get_text())[1] == TBD, z=status(raw), u=PD_LINK if pdorg else "")
            if last != days[2]: x["e"] = iso(y, days[1], last)
            if x["p"] in (TBD, None):
                if w == "外" or (nat and w is None): continue
                if x["p"] is None:
                    if w: x["p"] = w
                    else: HOLD.add(x["id"]); notes.append(f"PD西部 {jd_(x['d'])} {name}（会場：{x['v']}）は、関西の大会か判断できないため載せていません"); continue
            if x["p"] == "外": continue
            if any(o["id"] == x["id"] for o in out): x["id"] += "@" + x["d"]
            out.append(x)
    # シラバスは競技会のページにある
    cu = urljoin(PD_URL, "competition/competition.html")
    for b in BeautifulSoup(get(cu, fx), "html.parser").select("#compe_west .compe_list"):
        t = [sq(l.get_text(" ")) for l in b.select(".compe_title_inner")]
        a = b.select_one(".compe_syllabus a[href]"); m = re.match(r"(\d+)月(\d+)日", t[0]) if len(t) > 1 else None
        if a and m:
            d = iso(years[0], m[1], m[2])
            for x in out:
                if x["d"] == d and sim(x["n"], clean(t[1])) > .6: x["s"] = http(urljoin(cu, a["href"]))
    return out, und, rows, years[:1], notes


# ── 照合と更新 ────────────────────────────────────────────────────
SNAP = ("d", "e", "n", "vk", "c", "c2", "s", "s2", "sb", "t", "z")
NAME = {"d": "開催日", "e": "最終日", "n": "大会名", "vk": "会場", "c": "申込締切", "c2": "2日目の申込締切", "s": "シラバス", "s2": "シラバス（2日目）", "sb": "シラバス・申込の案内", "t": "予定の表示", "z": "中止・延期"}
def group(o): return "JBDF" if o == "JBDF" else "JDSF"
def snap(x): return {k: x[k] for k in SNAP}

def same(a, x):
    """掲載中の a と、情報源の x が同じ大会か"""
    if group(a["o"]) != group(x["o"]) or a["d"] != x["d"]: return False
    k = venue(a["v"].split("（主催")[0])[0].split(" ")[0]; xk = x["vk"].split(" ")[0]
    r = sim(a["n"], x["n"])
    return k == xk != "未定" or r >= .8 or ("未定" in (k, xk) and r >= .4)

def put(a, k, v):
    if v: a[k] = v
    else: a.pop(k, None)

def set_venue(a, x): a["v"], a["p"] = x["v"], x["p"]

def merge(src, got, und, years, data, st, log, today):
    S = st["events"]; now = {x["id"]: x for x in got}
    old = [i for i in S if i.startswith(src + ":")]
    owner = lambda i: next((a for a in data if i in a.get("id", [])), None)
    # 大会名の表記だけが変わったものは、同じ大会として引き継ぐ
    gone = [i for i in old if i not in now and i not in HOLD and owner(i)]
    for x in got:
        if x["id"] in S: continue
        for g in gone:
            p = S[g]["snap"]
            if (p["d"] == x["d"] and sim(p["n"], x["n"]) >= .5) or (sim(p["n"], x["n"]) >= .9 and nth(p["n"]) == nth(x["n"]) and g[:7] == x["id"][:7]):
                a = owner(g); a["id"] = [x["id"] if i == g else i for i in a["id"]]
                S[x["id"]] = S.pop(g); gone.remove(g); break
    for x in got:
        if date.fromisoformat(x["e"] or x["d"]) < today: continue
        id, sn, a = x["id"], snap(x), owner(x["id"])
        if a and id in S:
            p, ch = S[id]["snap"], []
            for k in SNAP:
                if p.get(k) == sn[k]: continue
                if k in ("c", "c2", "s", "s2", "sb") and not sn[k]:      # 掲載が外れただけでは消さない
                    if not (k == "c2" and sn["c"] != p["c"]): sn[k] = p[k]; continue
                before = a.get({"vk": "v"}.get(k, k), "")
                if k == "vk": set_venue(a, x); a.update(t=x["t"]) if x["t"] else a.pop("t", None)
                else: put(a, k, sn[k])
                after = a.get({"vk": "v"}.get(k, k), "")
                if before != after: ch.append(f"{NAME[k]}「{before or 'なし'}」→「{after or 'なし'}」" if k not in ("s", "s2", "sb", "t") else NAME[k] + ("を更新" if before else "を追加") if after else NAME[k] + "を外した")
                if k in ("d", "vk"):
                    if a.pop("m", None): ch.append("古くなった補足文を外した")
                    a.pop("s3", None)
                if k == "d": put(a, "h", 1 if holiday(x["d"]) else 0)
            if ch: a["up"] = today.isoformat(); log["changed"].append(f"{jd_(a['d'])} {a['n']}：" + "、".join(ch))
        else:
            a = a or next((a for a in data if not any(i.startswith(src + ":") for i in a.get("id", [])) and not a.get("k") and same(a, x)), None)
            if a:                                   # すでに載っている大会と結びつける
                a["id"] = [i for i in a.get("id", []) if i != id] + [id]; add = []
                for k in ("c", "c2", "s", "s2", "sb", "e", "z"):
                    if x[k] and not a.get(k): a[k] = x[k]; add.append(NAME[k])
                if a["p"] == TBD and x["p"] != TBD: set_venue(a, x); add.append("会場")
                if src == "jd" and a.get("t"):
                    a.pop("t"); a.pop("m", None); add.append("「予定」を外した")
                if x["c"] and a.get("c") != x["c"]: log["review"].append(f"申込締切が違う: {jd_(a['d'])} {a['n']} 掲載「{a.get('c')}」{LABEL[src]}「{x['c']}」")
                if add:
                    log["changed"].append(f"{jd_(a['d'])} {a['n']}：" + f"{LABEL[src]}の情報を反映（" + "・".join(add) + "）")
                    if not st["first"]: a["up"] = today.isoformat()
            else:
                a = {"id": [id], "d": x["d"], "n": x["n"], "p": x["p"], "o": x["o"], "v": x["v"], "add": today.isoformat()}
                for k in ("e", "c", "c2", "s", "s2", "sb", "t", "z", "u"): put(a, k, x[k])
                if holiday(x["d"]): a["h"] = 1
                data.append(a); log["added"].append(f"{jd_(a['d'])} {a['n']}（{a['p']}・{a['v']}）")
                if a["p"] == UNKNOWN: log["review"].append(f"会場の府県を判断できない: {jd_(a['d'])} {a['n']}（{a['v']}）")
        S[id] = {"snap": sn, "missing": 0}
    # 情報源から消えた大会
    for id in [i for i in S if i.startswith(src + ":") and i not in now and i not in HOLD]:
        a = owner(id)
        if not a or date.fromisoformat(a.get("e") or a["d"]) < today: S.pop(id); continue
        undated = id in {u["id"] for u in und}
        if not undated and int(S[id]["snap"]["d"][:4]) not in years: continue     # 年度替わりでページが切り替わっただけ
        S[id]["missing"] += 1
        if undated or S[id]["missing"] >= MISSING_LIMIT:
            S.pop(id); a["id"].remove(id)
            if not a["id"]:
                data.remove(a); log["cancelled"].append(f"{jd_(a['d'])} {a['n']}" + ("（日程未定に変更）" if undated else ""))
        elif S[id]["missing"] == 1: log["review"].append(f"{LABEL[src]}の日程から消えています（あと{MISSING_LIMIT-1}回続いたら削除）: {jd_(a['d'])} {a['n']}")


# ── ページの読み書き ──────────────────────────────────────────────
BLOCK = re.compile(r"(const DATA=\[\n)(.*?)(\n\];)", re.S)
def load(s): return json.loads("[" + BLOCK.search(s)[2] + "]")
ORDER = ["id", "d", "e", "h", "n", "p", "o", "k", "v", "c", "c2", "t", "z", "m", "u", "s", "s2", "s3", "sb", "add", "up"]
def dump(s, data):
    data.sort(key=lambda a: (a["d"], a["n"]))
    L = [" " + json.dumps({k: a[k] for k in ORDER if k in a} | {k: v for k, v in a.items() if k not in ORDER}, ensure_ascii=False).replace("<", "\\u003c") for a in data]
    return BLOCK.sub(lambda m: m[1] + ",\n".join(L) + m[3], s, count=1)

def esc(t): return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def undated_html(U):
    li = "".join(f"\n      <li>{esc(u['n'])}{esc('（' + u['host'] + '）') if u['host'] and '西部日本' not in u['host'] else ''}{'（2日間）' if u['days'] > 1 else ''}</li>" for u in U)
    return f'''<!--UND-->{"" if not U else f"""
  <div class="box">
    <h2>日程が未定の大会</h2>
    <p style="margin-bottom:8px">主催団体の日程表に載っていますが、開催日がまだ発表されていません（会場が関西以外になる場合もあります）。</p>
    <ul>{li}
    </ul>
  </div>
"""}<!--/UND-->'''


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--today"); ap.add_argument("--fixtures"); ap.add_argument("--dry", action="store_true"); a = ap.parse_args()
    today = date.fromisoformat(a.today) if a.today else datetime.now(timezone(timedelta(hours=9))).date()
    st = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {"events": {}, "counts": {}, "undated": {}, "reported": []}
    st["first"] = not st["events"]
    log = {k: [] for k in ("errors", "review", "added", "changed", "cancelled")}
    s = PAGE.read_text("utf-8"); data = load(s); info = []
    for src, fn in (("jb", read_jb), ("jd", read_jd), ("pd", read_pd)):
        try:
            got, und, rows, years, notes = fn(a.fixtures, today)
            last = st["counts"].get(src, 0)
            if rows < max(MIN_ROWS[src], last * .5) and not (src != "jd" and last and st.get("years", {}).get(src) != years):
                raise RuntimeError(f"{LABEL[src]}の件数が少なすぎます（{rows}件、前回{last}件）。ページの形が変わった可能性があります")
            if rows < 2: raise RuntimeError(f"{LABEL[src]}の日程を読み取れません")
            snap_data, snap_st = json.dumps(data), json.dumps(st)
            try: merge(src, got, und, years, data, st, log, today)
            except Exception: data[:] = json.loads(snap_data); st.clear(); st.update(json.loads(snap_st)); raise
            log["review"] += notes; st["counts"][src] = rows; st.setdefault("years", {})[src] = years; st["undated"][src] = und
            info.append(f"{LABEL[src]} {rows}行（うち関西・今後 {sum((x['e'] or x['d']) >= today.isoformat() for x in got)}件）")
        except Exception as e: log["errors"].append(f"{LABEL[src]}: {e}")
    data = [x for x in data if date.fromisoformat(x.get("e") or x["d"]) >= today - timedelta(days=31)]
    out = dump(s, data)
    out = re.sub(r"<!--UND-->.*?<!--/UND-->", lambda m: undated_html([u for k in ("jb", "pd") for u in st["undated"].get(k, [])]), out, flags=re.S)
    if not log["errors"]: out = re.sub(r'(<strong id="checked">)[^<]*', rf"\g<1>{today.year}年{today.month}月{today.day}日確認", out)
    if load(out) != sorted(data, key=lambda a: (a["d"], a["n"])) or len(out) < len(s) * .6: raise RuntimeError("書き出し結果の検算が合いません")

    lab = [("errors", "エラー（この団体の分は、前回のまま）"), ("review", "要確認"), ("added", "追加"), ("changed", "変更"), ("cancelled", "情報源から消えたため削除")]
    rep = f"# 競技会ページの自動更新 {jd_(today.isoformat())}\n\n掲載 {sum((x.get('e') or x['d']) >= today.isoformat() for x in data)}件\n" + "".join(f"- {i}\n" for i in info)
    for k, t in lab:
        if log[k]: rep += f"\n## {t} {len(log[k])}件\n" + "".join(f"- {x}\n" for x in log[k])
    print(rep)
    if os.getenv("GITHUB_STEP_SUMMARY"): Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(rep, "utf-8")
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"failed={'true' if log['errors'] else 'false'}\n")
    if a.dry: return
    rv = sorted(log["review"] + log["errors"])
    if (log["added"] or log["changed"] or log["cancelled"] or (rv and rv != st["reported"])) and not a.fixtures:
        send_mail(f"【競技会】追加{len(log['added'])}件・変更{len(log['changed'])}件・要確認{len(rv)}件 兵庫ダンスパーティー情報", rep)
    st["reported"] = rv; st.pop("first")
    PAGE.write_text(out, "utf-8"); STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), "utf-8")

if __name__ == "__main__": main()
