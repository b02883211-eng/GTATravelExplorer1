"""Реальні квитки: розбір тексту OCR, розрахунок цілі, збереження."""
import json, re, shutil, uuid, datetime as dt
from pathlib import Path
from . import core

GTA_PER_USD = 100
CUR = {"$":"USD","US$":"USD","USD":"USD","€":"EUR","EUR":"EUR","£":"GBP","GBP":"GBP","₴":"UAH","UAH":"UAH",
       "ГРН":"UAH","ZŁ":"PLN","PLN":"PLN","CZK":"CZK","KČ":"CZK","HUF":"HUF","MDL":"MDL"}
AIRPORTS = {"WAW":"Варшава, Польща","WMI":"Варшава, Польща","KRK":"Краків, Польща","RZE":"Жешув, Польща",
 "BUD":"Будапешт, Угорщина","RMO":"Кишинів, Молдова","KBP":"Київ, Україна","EZE":"Буенос-Айрес, Аргентина",
 "FTE":"Ель-Калафате, Аргентина","HND":"Токіо, Японія","NRT":"Токіо, Японія","CDG":"Париж, Франція",
 "FCO":"Рим, Італія","LHR":"Лондон, Велика Британія","JFK":"Нью-Йорк, США","CAI":"Каїр, Єгипет",
 "GIG":"Ріо-де-Жанейро, Бразилія","SYD":"Сідней, Австралія","PEK":"Пекін, Китай","KEF":"Рейк'явік, Ісландія"}
AIRLINES = ("Ryanair","Wizz Air","LOT","Lufthansa","KLM","Air France","Turkish Airlines","Qatar Airways",
 "Emirates","British Airways","Iberia","ITA Airways","Aerolineas Argentinas","ANA","Japan Airlines","Etihad")

def number(s):
    s = re.sub(r"[\s\u00a0\u202f']", "", str(s))
    m = re.fullmatch(r"(\d[\d.,]*?)(?:[.,](\d{1,2}))?", s)
    if not m: return None
    return float(re.sub(r"[.,]", "", m[1]) + "." + (m[2] or "0"))

def parse(lines):
    """Повертає лише те, що є в тексті; невпевнені поля лишаються порожніми."""
    text = "\n".join(lines); low = text.lower()
    r = dict.fromkeys(("from","to","depart","back","airline","pax","price","currency","type","round"), "")
    cur = r"(US\$|[$€£₴]|(?<![A-Za-z])(?:USD|EUR|GBP|UAH|PLN|CZK|HUF|MDL|zł|Kč|грн)(?![A-Za-z]))"
    num = r"(\d{1,3}(?:[ ,.\u00a0]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
    found = []
    for line in lines:
        total = bool(re.search(r"total|всього|разом", line, re.I))
        for m in re.finditer(f"{cur} ?{num}|{num} ?{cur}", line, re.I):
            c, v = (m[1], m[2]) if m[1] else (m[4], m[3])
            found.append((total, number(v), CUR[c.upper()]))
    best = {f[1:] for f in found if f[0]} or {f[1:] for f in found}
    if len(best) == 1:
        value, r["currency"] = best.pop(); r["price"] = f"{value:.2f}".removesuffix(".00")
    each = bool(re.search(r"per (person|adult|passenger|travell?er)|/ ?person|(за|на) (особу|пасажира|одного)", low))
    whole = bool(re.search(r"total|for \d (adults|people|passengers|travell?ers)|всього|разом|за всіх", low))
    if each != whole: r["type"] = "person" if each else "total"
    m = re.search(r"(\d)\s*(adults?|passengers?|travell?ers?|дорос|пасажир)", low)
    if m: r["pax"] = m[1]
    codes = re.search(r"\b([A-Z]{3})\s*(?:→|->|—|–|-|>|\bto\b)\s*([A-Z]{3})\b", text)
    if codes:
        r["from"], r["to"] = (f"{AIRPORTS[c]} ({c})" if c in AIRPORTS else c for c in codes.groups())
    if re.search(r"round[ -]?trip|return|зворотн|туди й назад", low): r["round"] = "yes"
    elif re.search(r"one[ -]?way|в один бік", low): r["round"] = "no"
    dates = re.findall(r"\b(\d{4}-\d\d-\d\d|\d{1,2}\.\d\d\.\d{4}|\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*(?: \d{4})?)\b", text)
    if dates: r["depart"] = dates[0]
    if len(dates) > 1 and r["round"] == "yes": r["back"] = dates[1]
    r["airline"] = ", ".join(a for a in AIRLINES if re.search(rf"\b{re.escape(a)}\b", text, 0 if len(a) < 4 else re.I))
    return r

def read(path):
    import numpy as np
    from PIL import Image
    from rapidocr import RapidOCR
    return parse(list(RapidOCR()(np.array(Image.open(path).convert("RGB"))).txts or []))

def day_month(text):
    """'12.03.2027', '2027-03-12' або '12 Mar' -> '12.03.2025'; інакше ''."""
    t = str(text).strip()
    for pattern, fmt in ((r"\d{1,2}\.\d{1,2}(?=\.|$)", "%d.%m"), (r"(?<=\d{4}-)\d\d-\d\d", "%m-%d"), (r"\d{1,2} [A-Z][a-z]{2}", "%d %b")):
        m = re.search(pattern, t)
        if m:
            try: return dt.datetime.strptime(m[0] + " 2024", fmt + " %Y").strftime("%d.%m.2025").replace("29.02.", "28.02.")
            except ValueError: pass
    return ""

def calculate(d, saved):
    price, rate = number(d["price"]), 1.0 if d["currency"] == "USD" else number(d.get("rate",""))
    pax = int(d["pax"]) if str(d["pax"]).isdigit() else 0
    if not d["to"].strip(): raise ValueError("Вкажіть напрямок.")
    if not price: raise ValueError("Вкажіть ціну.")
    if not d["currency"]: raise ValueError("Оберіть валюту.")
    if not rate: raise ValueError("Вкажіть курс: скільки USD за 1 одиницю валюти.")
    if d["type"] not in ("total","person"): raise ValueError("Оберіть тип ціни.")
    if pax < 1: raise ValueError("Вкажіть кількість пасажирів.")
    total = price * (pax if d["type"] == "person" else 1)
    target = round(total * rate * GTA_PER_USD)
    return dict(total=round(total,2), target=target, saved=saved, left=max(target-saved,0),
                extra=max(saved-target,0), percent=round(min(saved/target*100,100),2))

def saved_gta():
    """Спільний баланс: увесь заробіток мінус витрачене на віртуальні квитки."""
    earned = sum(g for (g,) in core.run("select gta from earnings"))
    trips = [json.loads(d) for (d,) in core.run("select data from trips")]
    spent = sum(t["cost"] for t in trips if not t.get("free"))
    return max(round(earned - spent * GTA_PER_USD), 0)

def new_income(value, is_balance):
    if not is_balance: return value
    return max(value - int(core.setting("last_balance","0")), 0)

def add_income(value, is_balance):
    income = new_income(value, is_balance)
    if income:
        core.run("insert into earnings values(?,?,?)", (dt.datetime.now().isoformat(" ","minutes"), income, float(core.setting("rate","0.01"))))
    if is_balance: core.set_setting("last_balance", value)
    return income

def table():
    core.run("create table if not exists quotes(id text primary key, at text, data text)")

def save(d, image="", qid=None):
    table(); qid = qid or uuid.uuid4().hex
    folder = core.DATA / "quotes"; folder.mkdir(exist_ok=True)
    old = next((x for x in load() if x["id"] == qid), {}).get("image", "")
    new = ""
    if image:
        new = image
        if Path(image).parent != folder:
            new = str(folder / (uuid.uuid4().hex + Path(image).suffix.lower())); shutil.copy(image, new)
    if old and old != new: Path(old).unlink(missing_ok=True)
    d = dict(d, id=qid, image=new)
    core.run("insert or replace into quotes values(?,?,?)", (qid, dt.datetime.now().isoformat(" ","minutes"), json.dumps(d, ensure_ascii=False)))
    return qid

def load():
    table()
    return [json.loads(d) for (d,) in core.run("select data from quotes order by at desc")]
