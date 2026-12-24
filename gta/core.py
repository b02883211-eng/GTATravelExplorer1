import json, math, os, re, sys, sqlite3
from pathlib import Path
from urllib.parse import quote, quote_plus
import requests

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
DATA = Path(os.getenv("GTA_DATA") or Path(os.getenv("APPDATA", Path.home())) / "GTATravelExplorer")
DATA.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "GTATravelExplorer/1.0 (https://github.com/b02883211-eng/GTATravelExplorer_Windows11_source)"}
START = (50.450, 30.523)  # Київ
# основа слова: назва, країна, lat, lon, IATA, стаття Вікіпедії
PLACES = {
 "патагон": ("Патагонія (Ель-Калафате)","Аргентина",-50.34,-72.26,"FTE","Патагонія"),
 "буенос": ("Буенос-Айрес","Аргентина",-34.60,-58.38,"EZE","Буенос-Айрес"),
 "аргентин": ("Буенос-Айрес","Аргентина",-34.60,-58.38,"EZE","Аргентина"),
 "токіо": ("Токіо","Японія",35.68,139.76,"TYO","Токіо"),
 "япон": ("Токіо","Японія",35.68,139.76,"TYO","Японія"),
 "париж": ("Париж","Франція",48.86,2.35,"PAR","Париж"),
 "рим": ("Рим","Італія",41.90,12.50,"ROM","Рим"),
 "лондон": ("Лондон","Велика Британія",51.51,-0.13,"LON","Лондон"),
 "нью-йорк": ("Нью-Йорк","США",40.71,-74.01,"NYC","Нью-Йорк"),
 "єгип": ("Каїр","Єгипет",30.04,31.24,"CAI","Єгипет"),
 "бразил": ("Ріо-де-Жанейро","Бразилія",-22.91,-43.17,"RIO","Ріо-де-Жанейро"),
 "австрал": ("Сідней","Австралія",-33.87,151.21,"SYD","Сідней"),
 "кита": ("Пекін","Китай",39.90,116.40,"BJS","Пекін"),
 "ісланд": ("Рейк'явік","Ісландія",64.15,-21.94,"REK","Ісландія"),
}
# хаби для виїзду з України (наземним транспортом)
HUBS = {"WAW":("Варшава",52.17,20.97), "KRK":("Краків",50.08,19.78),
        "RMO":("Кишинів",46.93,28.93), "BUD":("Будапешт",47.44,19.26)}

def db():
    c = sqlite3.connect(DATA / "data.db")
    c.executescript("""create table if not exists commands(at text, text text, place text);
    create table if not exists earnings(at text, gta integer, rate real);
    create table if not exists trips(at text, data text);
    create table if not exists settings(k text primary key, v text);""")
    return c

def run(sql, args=()):
    c = db()
    with c: rows = c.execute(sql, args).fetchall()
    c.close()
    return rows

def setting(k, default=""):
    r = run("select v from settings where k=?", (k,))
    return r[0][0] if r else default

def set_setting(k, v): run("insert or replace into settings values(?,?)", (k, str(v)))

def budget():
    earned = sum(g * r for g, r in run("select gta, rate from earnings"))
    trips = [json.loads(d) for (d,) in run("select data from trips")]
    spent = sum(t["cost"] for t in trips if not t.get("free"))
    return round(earned - spent, 2)

def geocode(q):
    r = requests.get("https://nominatim.openstreetmap.org/search", headers=UA, timeout=15,
        params={"q":q,"format":"jsonv2","limit":1,"addressdetails":1,"accept-language":"uk"})
    r.raise_for_status()
    if not r.json(): return None
    x = r.json()[0]; name = x.get("name") or q
    return dict(name=name, country=x.get("address",{}).get("country",""), lat=float(x["lat"]),
                lon=float(x["lon"]), iata="", wiki=name)

def parse(text):
    """Найконкретніший напрямок із тексту: відомі місця, потім OpenStreetMap."""
    low = text.lower()
    for stem, p in PLACES.items():   # порядок: спершу конкретні місця
        if re.search(r"(?<!\w)" + re.escape(stem), low):
            return dict(zip(("name","country","lat","lon","iata","wiki"), p))
    parts = re.split(r"[.!?;]|—|–| - |,", text)
    for part in reversed(parts):
        q = re.sub(r"(?i)\b(наступна|подорож|хочу|хочемо|відвідати|поїхати|полетіти|летимо|до|в|у|на|серія|super wings)\b|\d+", " ", part)
        q = " ".join(q.split())
        if len(q) < 3: continue
        for cand in dict.fromkeys([q, re.sub("ію$","ія",q), re.sub("у$","а",q)]):
            hit = geocode(cand)
            if hit: return hit
    return None

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 12742 * math.asin(math.sqrt(h))

def options(p):
    """Маршрути для двох. Вартість — формула за відстанню, НЕ ціна квитка."""
    dest, out = (p["lat"], p["lon"]), []
    if km(START, dest) < 1200:
        d = km(START, dest) * 1.25
        return [dict(route=["Київ",p["name"]], hub="", transport="потяг / автобус",
                     cost=round(2*(10+d*0.06)), links=ground_links(p))]
    for code, (city, la, lo) in HUBS.items():
        cost = 2 * (60 + km((la,lo), dest)*0.07 + 45)
        arrive = p["iata"] or "аеропорт біля: " + p["name"]
        out.append(dict(route=["Київ",f"{city} ({code})",arrive,p["name"]], hub=code,
            transport="автобус/потяг + літак", cost=round(cost), links=flight_links(code, p)))
    return sorted(out, key=lambda o: o["cost"])

def flight_links(hub, p):
    q = quote_plus(f"Flights from {hub} to {p['iata'] or p['name']} for 2 adults")
    return [("Google Flights (рейси й пересадки)", "https://www.google.com/travel/flights?q="+q),
            ("Skyscanner", "https://www.skyscanner.net/"), ("Укрзалізниця", "https://booking.uz.gov.ua/")]

def ground_links(p):
    return [("Укрзалізниця","https://booking.uz.gov.ua/"),
            ("Карта","https://www.openstreetmap.org/search?query="+quote(p["name"]))]

def photo(title):
    local = ROOT / "assets" / "photos" / f"{title}.img"
    if local.exists(): return local.read_bytes()
    r = requests.get("https://uk.wikipedia.org/api/rest_v1/page/summary/"+quote(title), headers=UA, timeout=15)
    src = r.json().get("thumbnail",{}).get("source")
    if not src: return None
    img = requests.get(src, headers=UA, timeout=20)
    img.raise_for_status()
    return img.content

def read_money(path):
    import numpy as np
    from PIL import Image
    from rapidocr import RapidOCR
    img = Image.open(path).convert("RGB"); w, h = img.size; ocr = RapidOCR()
    for part in (img.crop((w//2, 0, w, h//3)), img):
        part = part.resize((part.width*2, part.height*2))
        for t in (ocr(np.array(part)).txts or []):
            m = re.search(r"\$\s*([\d ,]{1,11})", t) or re.fullmatch(r"\s*(\d{8})\s*", t)
            if m and re.sub(r"\D","",m[1]): return int(re.sub(r"\D","",m[1]))
    return None
