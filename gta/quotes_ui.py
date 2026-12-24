import re, uuid
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import *
from . import quotes

TEXT = (("title","Назва подорожі"),("from","Відправлення (країна, місто, аеропорт)"),("to","Призначення (країна, місто, аеропорт)"),
        ("depart","Дата вильоту"),("back","Дата повернення"),("airline","Авіакомпанія"),("pax","Пасажирів"),
        ("price","Ціна"),("rate","Курс: USD за 1 одиницю валюти (не для USD)"))
CHOICES = (("currency","Валюта",[("— оберіть —","")]+[(c,c) for c in sorted(set(quotes.CUR.values()))]),
           ("type","Тип ціни",[("— оберіть —",""),("за всіх","total"),("за одного пасажира","person")]),
           ("round","Зворотний переліт",[("не вказано",""),("включено","yes"),("не включено","no")]))

class QuotesPage(QScrollArea):
    def __init__(s, job, make_tickets):
        super().__init__(); s.job = job; s.make_tickets = make_tickets; s.image = ""; s.qid = None; s.setWidgetResizable(True)
        body = QWidget(); lay = QVBoxLayout(body); s.setWidget(body)
        row = QHBoxLayout(); lay.addLayout(row)
        for text, fn in (("Нова подорож",s.clear),("Завантажити скриншот квитків",s.pick),
                         ("Видалити зображення",lambda: s.set_image("")),("Розпізнати інформацію",s.recognize)):
            b = QPushButton(text); b.clicked.connect(lambda _, fn=fn: fn()); row.addWidget(b)
        s.preview = QLabel(); lay.addWidget(s.preview)
        form = QFormLayout(); lay.addLayout(form); s.edit = {}; s.combo = {}
        for k, label in TEXT: s.edit[k] = QLineEdit(); form.addRow(label, s.edit[k])
        for k, label, items in CHOICES:
            box = s.combo[k] = QComboBox()
            for name, value in items: box.addItem(name, value)
            form.addRow(label, box)
        ok = QPushButton("Підтвердити та розрахувати"); ok.clicked.connect(lambda: s.confirm()); lay.addWidget(ok)
        s.card = QFrame(); s.card.setStyleSheet("QFrame{background:#151f32;border-radius:14px} QLabel{background:transparent}")
        c = QVBoxLayout(s.card); s.summary = QLabel(); s.summary.setWordWrap(True); s.shot = QLabel(); s.bar = QProgressBar()
        s.bar.setRange(0, 10000); s.bar.setStyleSheet("QProgressBar{height:26px;text-align:center;background:#26344d;border-radius:8px} QProgressBar::chunk{background:#f59e0b;border-radius:8px}")
        for w in (s.summary, s.bar, s.shot): c.addWidget(w)
        make = QPushButton("Створити віртуальні квитки (Київ — Бориспіль, 2025)"); make.clicked.connect(lambda: s.tickets()); c.addWidget(make)
        lay.addWidget(s.card); s.card.hide()
        lay.addWidget(QLabel("Збережені цілі (натисніть, щоб відкрити)"))
        s.saved = QListWidget(); s.saved.setMinimumHeight(160); s.saved.itemClicked.connect(lambda it: s.open(it.data(Qt.UserRole))); lay.addWidget(s.saved)

    def data(s):
        d = {k: e.text().strip() for k, e in s.edit.items()}
        d.update({k: b.currentData() for k, b in s.combo.items()})
        return d
    def fill(s, d):
        for k, e in s.edit.items(): e.setText(str(d.get(k, "")))
        for k, b in s.combo.items(): b.setCurrentIndex(max(b.findData(d.get(k, "")), 0))
    def clear(s):
        s.qid = None; s.fill({}); s.set_image(""); s.card.hide()
    def set_image(s, path):
        s.image = path; px = QPixmap(path) if path else QPixmap()
        if px.isNull(): s.preview.clear()
        else: s.preview.setPixmap(px.scaled(600, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    def pick(s):
        f = QFileDialog.getOpenFileName(s, "Скриншот квитків", "", "Зображення (*.png *.jpg *.jpeg *.webp)")[0]
        if f: s.set_image(f)
    def recognize(s):
        path = s.image
        if not path: return
        def done(r):
            if path != s.image: return
            s.fill(dict(r, title=s.edit["title"].text())); s.card.hide()
            QMessageBox.information(s, "Перевірте дані", "Звірте кожне поле зі скриншотом і заповніть порожні вручну.")
        s.job(lambda: quotes.read(path), done)
    def confirm(s):
        d = s.data()
        try: quotes.calculate(d, quotes.saved_gta())
        except ValueError as e: QMessageBox.warning(s, "Перевірте поля", str(e)); return
        s.qid = quotes.save(d, s.image, s.qid); s.refresh(); s.open(s.qid)
    def open(s, qid):
        d = next(x for x in quotes.load() if x["id"] == qid)
        s.qid = qid; s.fill(d); s.set_image(d["image"])
        r = quotes.calculate(d, quotes.saved_gta())
        route = f"{d['from'] or '—'} → {d['to']}"
        price = f"{r['total']:,.2f} {d['currency']}"
        extra = f"Перевищення: {r['extra']:,} GTA$" if r["extra"] else f"Залишилося: {r['left']:,} GTA$"
        s.summary.setTextFormat(Qt.PlainText)
        s.summary.setText(f"✈ {d['title'] or d['to']}\nМаршрут: {route}\nЦіна квитків: {price} · пасажирів: {d['pax']}\n"
                          f"Ціль: {r['target']:,} GTA$\nНакопичено: {r['saved']:,} GTA$\n{extra}")
        s.bar.setValue(int(r["percent"]*100)); s.bar.setFormat(f"{r['percent']:.2f}%".replace(".", ","))
        px = QPixmap(d["image"]) if d["image"] else QPixmap()
        s.shot.clear()
        if not px.isNull(): s.shot.setPixmap(px.scaled(420, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        s.card.show()
    def tickets(s):
        d = next(x for x in quotes.load() if x["id"] == s.qid)  # лише підтверджені дані
        m = re.search(r"\(([A-Z]{3})\)", d["to"]); code = m[1] if m else ""
        city, _, country = re.sub(r"\([A-Z]{3}\)", "", d["to"]).strip().rpartition(",")
        if not city.strip() or not country.strip():
            QMessageBox.warning(s, "Призначення", "Напишіть «Місто, Країна» і знову підтвердьте."); return
        date = quotes.day_month(d["depart"])
        if not date:
            text, ok = QInputDialog.getText(s, "Дата 2025", "День і місяць (ДД.ММ):")
            date = quotes.day_month(text + ".2025") if ok else ""
        if not date: return
        r = quotes.calculate(d, 0)
        s.make_tickets(dict(place=city.strip(), city=city.strip(), country=country.strip(), code=code, kind="air",
            date=date, cost=round(r["target"] / quotes.GTA_PER_USD), id=uuid.uuid4().hex[:10], quote=s.qid, free=True))

    def refresh(s):
        s.saved.clear(); gta = quotes.saved_gta()
        for d in quotes.load():
            r = quotes.calculate(d, gta)
            it = QListWidgetItem(f"{d['title'] or d['to']} · ціль {r['target']:,} GTA$ · {r['percent']}%")
            it.setData(Qt.UserRole, d["id"]); s.saved.addItem(it)
        if s.qid and not s.card.isHidden():
            r = quotes.calculate(next(x for x in quotes.load() if x["id"] == s.qid), gta)
            s.bar.setValue(int(r["percent"]*100)); s.bar.setFormat(f"{r['percent']:.2f}%")
