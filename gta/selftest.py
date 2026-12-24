import sys, threading, time, traceback
from pathlib import Path
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from PIL import Image, ImageDraw
from . import core, tickets

def run(App):
    log, failed = [], 0
    app = QApplication.instance() or QApplication(sys.argv)
    def sqlite():
        core.set_setting("x", "Юра"); assert core.setting("x") == "Юра"
    def resources():
        for f in ("world.geojson", "fonts/DejaVuSans.ttf", "fonts/DejaVuSans-Bold.ttf"):
            assert (core.ROOT / "assets" / f).stat().st_size > 1000, f
        want = {p[5] for p in core.PLACES.values()}
        have = [t for t in want if (core.ROOT / "assets" / "photos" / f"{t}.img").exists()]
        log.append(f"INFO photos bundled: {len(have)}/{len(want)}")
        for t in have:
            data = (core.ROOT / "assets" / "photos" / f"{t}.img").read_bytes()
            assert not QImage.fromData(data).isNull(), f"bad photo: {t}"
    def interface():
        w = App(); assert w.map.shapes
        for i in range(w.menu.count()): w.menu.setCurrentRow(i)
        done = []
        w.job(lambda: 1, lambda _: done.append(threading.current_thread() is threading.main_thread()))
        end = time.time() + 10
        while not done and time.time() < end: app.processEvents()
        w.close(); assert done == [True], f"background job: {done}"
    def ticket():
        png = tickets.make("Богдан", dict(country="Японія", place="Токіо", cost=1, route=["Прилуки","Токіо"], date="01.01.2027"))
        assert png.with_suffix(".pdf").read_bytes()[:4] == b"%PDF"
        text = tickets.read_qr(Image.open(png))
        assert "GTE-" in text, "QR не читається"
    def ocr():
        path = core.DATA / "знімок.png"
        img = Image.new("RGB", (1280, 720), "black")
        ImageDraw.Draw(img).text((900, 80), "$00001250", font=tickets.font(56, True), fill="#5fbf4a")
        img.save(path)
        got = core.read_money(path); assert got == 1250, f"OCR: {got}"
    def real_tickets():
        from . import quotes
        path = core.DATA / "квиток.webp"
        img = Image.new("RGB", (900, 420), "white"); d = ImageDraw.Draw(img)
        for i, t in enumerate(("WAW - EZE", "2 adults  round trip", "Total $2161")):
            d.text((60, 50+i*110), t, font=tickets.font(48), fill="black")
        img.save(path, lossless=True)
        assert not QImage(str(path)).isNull(), "WEBP не відкривається"
        r = quotes.read(path)
        assert (r["price"], r["currency"], r["type"], r["pax"]) == ("2161","USD","total","2"), r
        w = App(); w.quotes.fill(r); w.quotes.set_image(str(path)); w.quotes.confirm()
        assert "216,100" in w.quotes.summary.text()
    for test in (real_tickets, sqlite, resources, interface, ticket, ocr):
        try: test(); log.append(f"OK   {test.__name__}")
        except Exception: failed = 1; log.append(f"FAIL {test.__name__}\n{traceback.format_exc()}")
    Path("selftest.log").write_text("\n".join(log), encoding="utf-8")
    print("\n".join(log).encode("ascii", "replace").decode())
    return failed
