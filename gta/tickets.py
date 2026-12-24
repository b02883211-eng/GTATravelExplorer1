import json, uuid, qrcode
from PIL import Image, ImageDraw, ImageFont
from .core import DATA, ROOT

BG, PANEL, ORANGE, WHITE, MUTED = "#0b1730", "#13244a", "#f59e0b", "#f8fafc", "#93a4c4"
NOTE = "ВІРТУАЛЬНИЙ КВИТОК • НЕ ДІЙСНИЙ ДЛЯ ПОЇЗДКИ"
KINDS = {"air": "Авіаквиток", "rail": "Залізничний квиток", "bus": "Автобусний квиток"}
CITIES = {"FTE": "Ель-Калафате", "EZE": "Буенос-Айрес", "CAI": "Каїр", "RIO": "Ріо-де-Жанейро", "SYD": "Сідней", "BJS": "Пекін", "REK": "Рейк’явік"}

def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(ROOT / "assets" / "fonts" / name), size)

def fit(d, xy, text, size, width, fill=WHITE):
    while size > 14 and d.textlength(text, font=font(size, True)) > width: size -= 2
    while d.textlength(text, font=font(size, True)) > width: text = text[:-2] + "…"
    d.text(xy, text, font=font(size, True), fill=fill)

ORIGINS = {"air": ("Київ",), "rail": ("Прилуки",), "bus": ("Прилуки", "Київ")}

def endpoints(kind, city, code, origin):
    if kind == "rail": return "станція Прилуки", f"залізнична станція: {city}"
    if kind == "bus": return ("автостанція Прилуки" if origin == "Прилуки" else "Центральний автовокзал Києва"), f"автостанція: {city}"
    return "аеропорт Бориспіль (KBP)", f"аеропорт: {city}" + (f" ({code})" if code else "")

AIR_FROM = "Київ — Бориспіль"

def year2025(date):
    day, month = date.split(".")[:2]
    return f"{'28' if (day, month) == ('29', '02') else day}.{month}.2025"

def read_qr(img):
    """Текст QR із квитка або лише з коду; пробує кілька масштабів і два декодери."""
    import cv2, numpy as np
    if img.size == (1600, 760): img = img.crop((1215, 240, 1555, 580))
    detectors = [cv2.QRCodeDetector()]
    if hasattr(cv2, "QRCodeDetectorAruco"): detectors.append(cv2.QRCodeDetectorAruco())
    for scale in (1, 2, 3):
        a = np.array(img.convert("L").resize((img.width*scale, img.height*scale), Image.NEAREST))
        for det in detectors:
            try: text = det.detectAndDecode(a)[0]
            except cv2.error: continue
            if text: return text
    return ""

def qr_image(payload):
    """Перебирає маски, доки код не прочитається без помилок."""
    for mask in range(8):
        q = qrcode.QRCode(border=4, mask_pattern=mask); q.add_data(payload); q.make(fit=True)
        img = q.make_image().get_image().convert("RGB").resize((340, 340), Image.NEAREST)
        if read_qr(img) == payload: return img
    raise RuntimeError("Не вдалося створити читабельний QR-код.")

def icon(d, kind, x, y):
    if kind == "air":
        d.polygon([(x,y+20),(x+25,y+20),(x+40,y),(x+50,y),(x+43,y+20),(x+68,y+20),(x+76,y+25),(x+68,y+30),
                   (x+43,y+30),(x+50,y+50),(x+40,y+50),(x+25,y+30),(x,y+30)], fill=BG)
        return
    d.rounded_rectangle((x+8,y,x+68,y+42), radius=16 if kind == "rail" else 6, fill=BG)
    for wx in (x+16, x+42): d.rectangle((wx,y+8,wx+18,y+22), fill=ORANGE)
    for wx in (x+16, x+48): d.ellipse((wx,y+38,wx+12,y+50), fill=BG)

def make(passenger, trip, seat=0):
    kind = trip.get("kind", "air"); number = "GTE-" + uuid.uuid4().hex[:8].upper()
    code = trip.get("code", ""); city = trip.get("city") or CITIES.get(code) or trip["place"]
    origin = trip.get("origin")
    if origin not in ORIGINS[kind]: origin = ORIGINS[kind][0]
    start, end = endpoints(kind, city, code, origin)
    date = year2025(trip["date"])
    if kind == "air": origin = AIR_FROM
    img = Image.new("RGB", (1600, 760), BG); d = ImageDraw.Draw(img)
    d.rounded_rectangle((16,16,1584,744), radius=28, outline=ORANGE, width=3)
    d.rounded_rectangle((16,16,1584,120), radius=28, fill=ORANGE)
    icon(d, kind, 48, 42)
    d.text((150,32), "GTA TRAVEL EXPLORER", font=font(40,True), fill=BG)
    d.text((150,82), "ВІРТУАЛЬНИЙ ТУРИСТИЧНИЙ КВИТОК", font=font(20,True), fill=BG)
    fit(d, (1090,52), KINDS[kind].upper(), 32, 460, BG)
    def field(x, y, label, value, width, size=28):
        d.text((x,y), label, font=font(17), fill=MUTED); fit(d, (x,y+25), str(value), size, width)
    field(50,145,"ПАСАЖИР",passenger,500,40)
    field(620,145,"КЛАС","Економ",200); field(860,145,"БАГАЖ","1 місце (умовно)",290)
    for x, label, town, country, stop in ((50,"ВІДПРАВЛЕННЯ",origin,"Україна (KBP)" if kind == "air" else "Україна",start), (650,"ПРИБУТТЯ",city,trip["country"],end)):
        d.rounded_rectangle((x,240,x+510,440), radius=18, fill=PANEL)
        d.text((x+24,255), label, font=font(18,True), fill=ORANGE)
        fit(d, (x+24,290), "МІСТО: " + town.upper(), 34, 465)
        fit(d, (x+24,345), "КРАЇНА: " + country, 24, 465)
        fit(d, (x+24,392), stop, 20, 465, MUTED)
    d.text((578,310), "→", font=font(56,True), fill=ORANGE)
    seats = ("12A","12B") if kind == "air" else ("вагон 3, місце 11","вагон 3, місце 12") if kind == "rail" else ("11","12")
    field(50,475,"ДАТА ВІДПРАВЛЕННЯ",date,330)
    field(420,475,"ЧАС ВІДПРАВЛЕННЯ",trip.get("time","10:00"),260)
    field(720,475,"НОМЕР РЕЙСУ","ВІРТ-" + trip.get("id", number)[-3:].upper(),190)
    field(940,475,"МІСЦЕ",seats[seat],220)
    field(50,575,"ТУРИСТИЧНИЙ БЮДЖЕТ",f"${trip['cost']} на двох",450)
    field(620,575,"НОМЕР КВИТКА",number,500)
    d.rounded_rectangle((50,670,760,716), radius=23, outline=ORANGE, width=2)
    fit(d, (74,682), NOTE, 19, 670, ORANGE)
    for y in range(140,730,24): d.line((1190,y,1190,y+12), fill=MUTED, width=3)
    data = {"номер": number, "пасажир": passenger, "відправлення": f"{origin} (KBP), Україна" if kind == "air" else f"{origin}, Україна",
            "прибуття": f"{city}, {trip['country']}", "дата": date, "подорож": trip.get("id", "")}
    img.paste(qr_image(json.dumps(data, ensure_ascii=False)), (1215,240))
    d.text((1250,595), "Дані віртуальної подорожі", font=font(17), fill=MUTED)
    folder = DATA / "tickets"; folder.mkdir(exist_ok=True)
    img.save(folder/f"{number}.png"); img.save(folder/f"{number}.pdf", resolution=150)
    return folder/f"{number}.png"
