import os, tempfile, unittest
os.environ["GTA_DATA"] = tempfile.mkdtemp()
from pathlib import Path
from gta import core, quotes

BASE = dict(to="Патагонія", price="2161", currency="USD", type="total", pax="2", rate="")

class Quotes(unittest.TestCase):
    def setUp(s):
        core.DATA = Path(tempfile.mkdtemp())
    def test_parse(s):
        r = quotes.parse(["WAW → EZE", "€1 234,50 per person", "2 adults", "12.03.2027"])
        s.assertEqual((r["price"], r["currency"], r["type"], r["pax"], r["depart"]), ("1234.50","EUR","person","2","12.03.2027"))
        s.assertIn("Буенос-Айрес", r["to"]); s.assertEqual((r["back"], r["round"]), ("", ""))
    def test_no_guessing(s):
        r = quotes.parse(["$500", "$900"])
        s.assertEqual((r["price"], r["type"], r["pax"], r["to"]), ("", "", "", ""))
    def test_total_and_per_person(s):
        s.assertEqual(quotes.calculate(BASE, 7360)["left"], 208740)
        s.assertEqual(quotes.calculate(BASE, 7360)["percent"], 3.41)
        s.assertEqual(quotes.calculate(dict(BASE, type="person"), 0)["target"], 432200)
    def test_currency_and_excess(s):
        d = dict(BASE, price="1000", currency="EUR", rate="1,10")
        s.assertEqual(quotes.calculate(d, 120000)["extra"], 10000)
        with s.assertRaises(ValueError): quotes.calculate(dict(d, rate=""), 0)
    def test_balance_counts_only_increase(s):
        s.assertEqual(quotes.add_income(5000, True), 5000)
        s.assertEqual(quotes.add_income(5000, True), 0)
        s.assertEqual(quotes.add_income(7360, True), 2360)
        quotes.add_income(100, False)
        s.assertEqual(quotes.saved_gta(), 7460)
    def test_history_and_image_persist(s):
        src = core.DATA / "скрін.png"; src.write_bytes(b"x")
        qid = quotes.save(BASE, str(src)); src.unlink()
        stored = quotes.load()[0]
        s.assertTrue(Path(stored["image"]).exists())
        quotes.save(BASE, "", qid)
        s.assertEqual(len(quotes.load()), 1); s.assertFalse(Path(stored["image"]).exists())

if __name__ == "__main__":
    unittest.main()
