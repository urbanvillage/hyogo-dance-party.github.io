#!/usr/bin/env python3
"""お知らせメールのテスト送信。Actions →「Mail test」→ Run workflow で動く。アドレスやパスワードは表示しない"""
import base64, os, re, smtplib, sys
from email.mime.text import MIMEText
u, p = os.getenv("GMAIL_USER") or "", os.getenv("GMAIL_PASS") or ""
yn = lambda b: "はい" if b else "いいえ"
print("GMAIL_USER がメールアドレスの形:", yn(re.fullmatch(r"[\x21-\x7e]+@[\x21-\x7e]+\.[a-z]+", u)))
q = re.sub(r"\s", "", p)
print("GMAIL_PASS の状態:", "空（登録されていない）" if not q else "正しい形" if re.fullmatch(r"[a-z]{16}", p) else "空白か改行が混ざっているが、除けば正しい形" if re.fullmatch(r"[a-z]{16}", q)
      else "桁数がちがう" if re.fullmatch(r"[a-z]+", q) else "英小文字以外の文字が入っている")
p = q  # 空白が混ざっていても試せるようにする
m = MIMEText("兵庫ダンスパーティー情報の自動更新から、お知らせメールのテストです。\nこのメールが届いていれば、設定は正しくできています。", "plain", "utf-8")
m["Subject"] = "【テスト】兵庫ダンスパーティー情報 お知らせメール"; m["From"] = m["To"] = u
def ssl():  return smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30)
def tls():  s = smtplib.SMTP("smtp.gmail.com", 587, timeout=30); s.starttls(); return s
ok = False
for name, f in (("465", ssl), ("587", tls)):
    step = "接続"
    try:
        with f() as s:
            step = "ログイン"; s.login(u, p); step = "送信"
            if not ok: s.send_message(m)
        print(f"ポート{name}: 成功"); ok = True
    except Exception as e: print(f"ポート{name}: {step}で失敗 {type(e).__name__} {getattr(e, 'smtp_code', '')}")
if not ok:   # Gmailの返事だけを表示（アドレスは伏せる）
    hide = lambda t: re.sub(r"\S+@\S+", "＊＊＊", str(t)).replace(u, "＊＊＊")[:300]
    for kind in ("PLAIN", "LOGIN"):
        try:
            s = ssl(); c, _ = s.ehlo(); print(f"{kind}: EHLO {c} AUTH={s.esmtp_features.get('auth')}")
            b = lambda t: base64.b64encode(t.encode()).decode()
            if kind == "PLAIN": print("  返事:", hide(s.docmd("AUTH", "PLAIN " + b("\0" + u + "\0" + p))))
            else:
                print("  返事1:", hide(s.docmd("AUTH", "LOGIN"))); print("  返事2:", hide(s.docmd(b(u)))); print("  返事3:", hide(s.docmd(b(p))))
        except Exception as e: print("  ", type(e).__name__, hide(e))
sys.exit(0 if ok else 1)
