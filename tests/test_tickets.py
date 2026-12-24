import json, os, tempfile, unittest
os.environ.setdefault("GTA_DATA", tempfile.mkdtemp())
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from unittest import mock
from PIL import Image, ImageDraw
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication
from gta import core, tickets, quotes
import main

app = QApplication.instance() or QApplication([])
PLACE = dict(name="Патагонія (Ель-Калафате)", country="Аргентина", lat=-50.34, lon=-72.26, iata="FTE", wiki="x")

class Tickets(unittest.TestCase):
    def test_full_flow(s):
        core.DATA = Path(tempfile.mkdtemp())
        core.run("insert into earnings values('t',100000000,0.01)")
        w = main.App(); s.assertEqual(w.day.date().year(), 2025)
        w.place = PLACE; w.opts = core.options(PLACE); w.fill_routes(); w.code.setText("FTE")
        for o in w.opts: s.assertEqual(o["route"][0], "Київ"); s.assertNotIn("Прилуки", o["route"])
        w.story.setChecked(True); w.day.setDate(QDate(2025, 3, 14))
        texts = []; real = ImageDraw.ImageDraw.text
        def spy(d, xy, text, *a, **k): texts.append(str(text)); return real(d, xy, text, *a, **k)
        numbers = set()
        for index, kind in enumerate(tickets.KINDS):
            w.kind.setCurrentIndex(index)
            with mock.patch.object(ImageDraw.ImageDraw, "text", spy): w.book()
            trip = json.loads(core.run("select data from trips order by rowid desc")[0][0])
            for name, f in zip(("Богдан", "Юра"), trip["files"]):
                png = Path(f)
                with Image.open(png) as picture: raw = tickets.read_qr(picture); size = picture.size
                q = json.loads(raw)
                s.assertEqual((q["пасажир"], q["дата"], q["відправлення"], q["прибуття"], q["подорож"]),
                              (name, "14.03.2025", ("Київ — Бориспіль (KBP), Україна", "Прилуки, Україна", "Прилуки, Україна")[index], "Ель-Калафате, Аргентина", trip["id"]))
                numbers.add(q["номер"])
                s.assertEqual(size, (1600, 760))
                s.assertEqual(png.with_suffix(".pdf").read_bytes()[:4], b"%PDF")
        s.assertEqual(len(numbers), 6)
        w.origin.setCurrentText("Київ"); w.book()  # автобус з Києва
        s.assertEqual(json.loads(core.run("select data from trips order by rowid desc")[0][0])["origin"], "Київ")
        joined = " ".join(texts)
        for bad in ("2022", "телепорт", "2027"): s.assertNotIn(bad, joined)
        s.assertIn(tickets.NOTE, joined)
        again = main.App()
        labels = [again.files.item(i).text() for i in range(again.files.count())]
        s.assertEqual(len(labels), 8); s.assertTrue(all("14.03.2025" in t and ".png" not in t for t in labels))

    def test_quote_tickets(s):
        core.DATA = Path(tempfile.mkdtemp())
        w = main.App(); made = []
        d = {"from": "Варшава, Польща (WAW)", "to": "Буенос-Айрес, Аргентина (EZE)", "depart": "12.03.2027",
             "price": "2161", "currency": "USD", "type": "total", "pax": "2"}
        w.quotes.fill(d); w.quotes.confirm(); before = quotes.saved_gta()
        w.quotes.make_tickets = made.append; w.quotes.tickets()
        s.assertEqual((made[0]["date"], made[0]["cost"]), ("12.03.2025", 2161))
        w.from_quote(made[0])
        with Image.open(made[0]["files"][0]) as picture: q = json.loads(tickets.read_qr(picture))
        s.assertEqual(q["відправлення"], "Київ — Бориспіль (KBP), Україна")
        s.assertEqual(quotes.load()[0]["from"], "Варшава, Польща (WAW)")
        s.assertEqual(quotes.saved_gta(), before)

    def test_qr_many(s):
        for i in range(60):
            text = json.dumps({"номер": f"GTE-{i*7919:08X}", "прибуття": "Ель-Калафате, Аргентина"}, ensure_ascii=False)
            s.assertEqual(tickets.read_qr(tickets.qr_image(text)), text)

if __name__ == "__main__":
    unittest.main()
