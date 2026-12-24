import os, sys, json, uuid, shutil, tempfile, datetime as dt
from pathlib import Path
if sys.stdout is None: sys.stdout = open(os.devnull, "w", encoding="utf-8")  # EXE без консолі
if sys.stderr is None: sys.stderr = open(os.devnull, "w", encoding="utf-8")
if "--selftest" in sys.argv: os.environ["GTA_DATA"] = tempfile.mkdtemp()  # не чіпати справжні дані
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from gta import core, tickets, quotes
from gta.quotes_ui import QuotesPage

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
STYLE = """*{font-family:'Segoe UI';font-size:14px;color:#e5e7eb} QWidget{background:#0b1220}
QListWidget,QTextBrowser,QLineEdit,QSpinBox,QDoubleSpinBox,QDateEdit{background:#151f32;border:1px solid #26344d;border-radius:8px;padding:6px}
QListWidget::item{padding:10px} QListWidget::item:selected{background:#f59e0b;color:#111}
QPushButton{background:#f59e0b;color:#111;border-radius:8px;padding:10px;font-weight:bold}
QLabel#h{font-size:26px;font-weight:bold}"""

class Job(QThread):
    ok = Signal(object); fail = Signal(str)
    def __init__(s, fn, parent): super().__init__(parent); s.fn = fn
    def run(s):
        try: s.ok.emit(s.fn())
        except Exception as e: s.fail.emit(str(e))

class Map(QWidget):
    picked = Signal(str)
    def __init__(s):
        super().__init__(); s.setMinimumHeight(260); s.dest = None
        geo = json.loads((ROOT/"assets/world.geojson").read_text(encoding="utf-8"))
        s.shapes = []
        for f in geo["features"]:
            g = f["geometry"]; polys = g["coordinates"] if g["type"]=="MultiPolygon" else [g["coordinates"]]
            path = QPainterPath()
            for p in polys: path.addPolygon(QPolygonF([QPointF(x+180, 90-y) for x,y in p[0]]))
            s.shapes.append((f["properties"].get("NAME_UK") or f["properties"]["NAME"], path))
    def tr_(s): return QTransform.fromScale(s.width()/360, s.height()/180)
    def paintEvent(s, _):
        q = QPainter(s); q.setRenderHint(QPainter.Antialiasing); q.setTransform(s.tr_())
        q.setPen(QPen(QColor("#0b1220"), 0)); q.setBrush(QColor("#2b3f63"))
        for _, p in s.shapes: q.drawPath(p)
        if s.dest:
            a = QPointF(core.START[1]+180, 90-core.START[0]); b = QPointF(s.dest[1]+180, 90-s.dest[0])
            q.setPen(QPen(QColor("#f59e0b"), 0.7)); q.drawLine(a, b); q.drawEllipse(b, 2, 2)
    def mousePressEvent(s, e):
        pt = s.tr_().inverted()[0].map(e.position())
        for name, p in s.shapes:
            if p.contains(pt): s.picked.emit(name); return

class App(QMainWindow):
    def __init__(s):
        super().__init__(); s.setWindowTitle("GTA Travel Explorer"); s.resize(1150, 760)
        s.place = None; s.opts = []; s.shot = None
        s.menu = QListWidget(); s.menu.setFixedWidth(230); s.pages = QStackedWidget()
        root = QWidget(); box = QHBoxLayout(root); box.addWidget(s.menu); box.addWidget(s.pages); s.setCentralWidget(root)
        for name, build in [("Головна",s.home),("Мої команди",s.commands),("GTA San Andreas — заробіток",s.money),
                ("Пошук подорожей",s.search),("Маршрути",s.routes),("Туристичні квитки",s.tix),
                ("Мої реальні квитки",s.real),("Історія подорожей",s.history),("Налаштування",s.config)]:
            page = QWidget(); lay = QVBoxLayout(page); h = QLabel(name); h.setObjectName("h"); lay.addWidget(h)
            build(lay); s.menu.addItem(name); s.pages.addWidget(page)
        s.menu.currentRowChanged.connect(s.show_page); s.menu.setCurrentRow(0); s.refresh()

    def closeEvent(s, e):
        for j in s.findChildren(Job): j.wait(30000)  # не руйнувати потік під час OCR чи запиту
        e.accept()

    def show_page(s, i):
        s.pages.setCurrentIndex(i); w = s.pages.currentWidget()
        fx = QGraphicsOpacityEffect(w); w.setGraphicsEffect(fx)
        a = QPropertyAnimation(fx, b"opacity", w); a.setDuration(250); a.setStartValue(0); a.setEndValue(1)
        a.finished.connect(lambda: w.setGraphicsEffect(None)); a.start(); s.refresh()
    def button(s, lay, text, fn):
        b = QPushButton(text); b.clicked.connect(lambda: fn()); lay.addWidget(b); return b
    def add(s, lay, w): lay.addWidget(w); return w
    def job(s, fn, ok):
        s.statusBar().showMessage("Зачекайте…")
        j = Job(fn, s); j.ok.connect(lambda r: (s.statusBar().clearMessage(), ok(r)))
        j.fail.connect(lambda m: (s.statusBar().clearMessage(), QMessageBox.warning(s, "Помилка", m))); j.start()

    def home(s, lay):
        s.wallet = s.add(lay, QLabel()); s.map = s.add(lay, Map()); s.map.picked.connect(s.find)
        lay.addWidget(QLabel("Натисніть країну на карті або картку напрямку:"))
        grid = QGridLayout(); lay.addLayout(grid)
        for i, n in enumerate(["Патагонія","Токіо","Париж","Рим","Єгипет","Ісландія","Бразилія","Австралія"]):
            b = QPushButton("🌍 "+n); b.setMinimumHeight(60); b.clicked.connect(lambda _, n=n: s.find(n)); grid.addWidget(b, i//4, i%4)
    def commands(s, lay):
        s.cmd = s.add(lay, QLineEdit()); s.cmd.setPlaceholderText("1 серія Super Wings — Аргентина. Хочу відвідати Патагонію")
        s.cmd.returnPressed.connect(lambda: s.find(s.cmd.text()))
        s.button(lay, "Виконати команду", lambda: s.find(s.cmd.text())); s.cmds = s.add(lay, QListWidget())
        s.cmds.itemDoubleClicked.connect(lambda it: s.find(it.data(Qt.UserRole)))
    def find(s, text):
        if not text.strip(): return
        def done(p):
            if not p: QMessageBox.information(s, "Не знайдено", "Уточніть місто або країну."); return
            core.run("insert into commands values(?,?,?)", (dt.datetime.now().isoformat(" ","minutes"), text, p["name"]))
            s.place = p; s.opts = core.options(p); s.code.setText(p["iata"]); s.map.dest = (p["lat"], p["lon"]); s.map.update()
            s.title.setText(f"{p['name']}, {p['country']}"); s.pic.clear(); s.fill_routes(); s.menu.setCurrentRow(3)
            def show(data):
                px = QPixmap()
                if data and s.place is p and px.loadFromData(data):
                    s.pic.setPixmap(px.scaled(800, 280, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            s.job(lambda: core.photo(p["wiki"]), show)
        s.job(lambda: core.parse(text), done)

    def real(s, lay):
        s.quotes = s.add(lay, QuotesPage(s.job, s.from_quote))

    def from_quote(s, trip):
        trip["files"] = [str(tickets.make(n, trip, i)) for i, n in enumerate(("Богдан","Юра"))]
        core.run("insert into trips values(?,?)", (dt.datetime.now().isoformat(), json.dumps(trip, ensure_ascii=False)))
        s.refresh(); s.open_trip(trip["files"][0])

    def money(s, lay):
        s.button(lay, "Завантажити скриншот", s.load)
        s.preview = s.add(lay, QLabel()); s.amount = s.add(lay, QSpinBox()); s.amount.setRange(0, 999999999); s.amount.setPrefix("GTA$ ")
        s.total = s.add(lay, QCheckBox("Це весь баланс GTA (зарахувати лише приріст від попереднього)"))
        s.button(lay, "Додати до заробітку", s.earn); s.earns = s.add(lay, QListWidget())
    def load(s):
        f = QFileDialog.getOpenFileName(s, "Скриншот", "", "Зображення (*.png *.jpg *.jpeg *.bmp)")[0]
        if not f: return
        s.preview.setPixmap(QPixmap(f).scaled(600, 300, Qt.KeepAspectRatio)); s.amount.setValue(0); s.total.setChecked(True)
        s.job(lambda: core.read_money(f), lambda v: s.amount.setValue(v) if v is not None else
              QMessageBox.information(s, "OCR", "Суму не розпізнано — введіть вручну."))
    def earn(s):
        v, whole = s.amount.value(), s.total.isChecked()
        if not v: return
        if QMessageBox.question(s, "Підтвердження", f"Буде зараховано нового заробітку: GTA$ {quotes.new_income(v, whole):,}. Продовжити?") != QMessageBox.Yes: return
        quotes.add_income(v, whole); s.amount.setValue(0); s.total.setChecked(False); s.refresh()

    def search(s, lay):
        s.title = s.add(lay, QLabel("Спочатку введіть команду")); s.pic = s.add(lay, QLabel()); s.pic.setAlignment(Qt.AlignCenter)
        lay.addWidget(QLabel("Дата відправлення"))
        now = QDate.currentDate(); s.day = s.add(lay, QDateEdit(now.addYears(2025 - now.year()))); s.day.setCalendarPopup(True); s.day.setDateRange(QDate(2025, 1, 1), QDate(2025, 12, 31)); s.day.setDisplayFormat("dd.MM.yyyy")
        s.choice = s.add(lay, QListWidget()); s.choice.currentRowChanged.connect(s.detail)
    def routes(s, lay):
        s.story = s.add(lay, QCheckBox("Сюжетний режим (2022 → телепорт у 2025 → Бориспіль)")); s.story.toggled.connect(lambda: s.detail(s.choice.currentRow()))
        s.info = s.add(lay, QTextBrowser()); s.info.setOpenExternalLinks(True)
        form = QFormLayout(); lay.addLayout(form)
        s.kind = QComboBox()
        for k, n in tickets.KINDS.items(): s.kind.addItem(n, k)
        s.time = QTimeEdit(QTime(10, 0)); s.time.setDisplayFormat("HH:mm")
        s.code = QLineEdit(); s.code.setMaxLength(3); s.code.setPlaceholderText("3 латинські літери, якщо треба змінити")
        s.origin = QComboBox()
        def origins(*_):
            s.origin.clear(); s.origin.addItems(tickets.ORIGINS[s.kind.currentData()])
        s.kind.currentIndexChanged.connect(origins); origins()
        form.addRow("Тип квитка", s.kind); form.addRow("Відправлення з", s.origin); form.addRow("Час відправлення", s.time); form.addRow("Код IATA прибуття", s.code)
        s.button(lay, "Обрати маршрут і створити 2 квитки", s.book)
    def fill_routes(s):
        s.choice.clear()
        for o in s.opts: s.choice.addItem(f"≈ ${o['cost']} на двох · {o['transport']} · {' → '.join(o['route'])}")
        s.choice.setCurrentRow(0)
    def route(s, o):
        if s.story.isChecked() and o["hub"]:
            return ["Прилуки (2022)","⚡ телепорт у 2025","Київ","Бориспіль (сюжет)",s.place["name"]]
        return o["route"]
    def detail(s, i):
        if not 0 <= i < len(s.opts): return
        o = s.opts[i]
        links = "".join(f'<p><a style="color:#fbbf24" href="{u}">{n}</a></p>' for n,u in o["links"])
        s.info.setHtml(f"<h2>{' → '.join(s.route(o))}</h2><p>Оцінка на двох: ≈ ${o['cost']} (формула за відстанню, не ціна квитка; в один бік)</p>"
          f"<p>Реальний шлях: {' → '.join(o['route'])}. Бориспіль і все небо України закриті для цивільних рейсів (станом на грудень 2026). "
          f"Рейси, пересадки, наявність і правила виїзду за кордон перевірте перед поїздкою.</p>{links}")
    def book(s):
        if not s.opts: return
        o = s.opts[s.choice.currentRow()]
        if o["cost"] > core.budget():
            QMessageBox.information(s, "Бюджет", f"Бракує ${o['cost']-core.budget():.0f}. Заробіть ще в GTA!"); return
        trip = dict(place=s.place["name"], country=s.place["country"], cost=o["cost"], origin=s.origin.currentText(), route=[s.origin.currentText(), s.place["name"]], date=s.day.date().toString("dd.MM.yyyy"),
            time=s.time.time().toString("HH:mm"), kind=s.kind.currentData(), code=s.code.text().strip().upper(), id=uuid.uuid4().hex[:10])
        trip["files"] = [str(tickets.make(n, trip, i)) for i, n in enumerate(("Богдан","Юра"))]
        core.run("insert into trips values(?,?)", (dt.datetime.now().isoformat(), json.dumps(trip, ensure_ascii=False)))
        s.refresh(); s.menu.setCurrentRow(5)

    def tix(s, lay):
        s.files = s.add(lay, QListWidget()); s.view = s.add(lay, QLabel())
        s.files.currentItemChanged.connect(lambda it, _: it and s.view.setPixmap(QPixmap(it.data(Qt.UserRole)).scaled(820, 400, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        for ext in ("png","pdf"): s.button(lay, "Зберегти як "+ext.upper(), lambda e=ext: s.save(e))
    def save(s, ext):
        if not s.files.currentItem(): return
        src = Path(s.files.currentItem().data(Qt.UserRole)).with_suffix("."+ext)
        dst = QFileDialog.getSaveFileName(s, "Зберегти", src.name, f"*.{ext}")[0]
        if dst and Path(dst) != src: shutil.copy(src, dst)
    def history(s, lay):
        s.hist = s.add(lay, QListWidget()); s.hist.itemDoubleClicked.connect(lambda it: s.open_trip(it.data(Qt.UserRole)))
    def open_trip(s, first):
        s.menu.setCurrentRow(5)
        for i in range(s.files.count()):
            if s.files.item(i).data(Qt.UserRole) == first: s.files.setCurrentRow(i)
    def config(s, lay):
        lay.addWidget(QLabel("Курс для віртуального бюджету (реальні квитки завжди 100 GTA$ = 1 USD)"))
        rate = s.add(lay, QDoubleSpinBox()); rate.setDecimals(4); rate.setRange(0.0001, 100); rate.setValue(float(core.setting("rate","0.01")))
        s.button(lay, "Зберегти", lambda: core.set_setting("rate", rate.value()))
        lay.addStretch()
    def refresh(s):
        if not hasattr(s, "hist"): return
        s.wallet.setText(f"💰 Туристичний бюджет: ${core.budget():,.2f} · Накопичено: {quotes.saved_gta():,} GTA$"); s.quotes.refresh()
        for w in (s.cmds, s.earns, s.hist, s.files): w.clear()
        for at,t,p in core.run("select * from commands order by rowid desc"):
            it = QListWidgetItem(f"{at} · {t} → {p}"); it.setData(Qt.UserRole, t); s.cmds.addItem(it)
        for at,g,r in core.run("select * from earnings order by rowid desc"): s.earns.addItem(f"{at} · GTA$ {g:,} → ${g*r:,.2f}")
        for (d,) in core.run("select data from trips order by rowid desc"):
            t = json.loads(d); title = f"{t['place']}, {t['country']}"
            h = QListWidgetItem(f"{t['date']} · {title} · ${t['cost']}"); h.setData(Qt.UserRole, t["files"][0]); s.hist.addItem(h)
            for name, f in zip(("Богдан","Юра"), t["files"]):
                it = QListWidgetItem(f"{title} · {name} · {t['date']} · {tickets.KINDS[t.get('kind','air')]}"); it.setData(Qt.UserRole, f); s.files.addItem(it)

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        from gta.selftest import run
        sys.exit(run(App))
    app = QApplication(sys.argv); app.setStyleSheet(STYLE); w = App(); w.show(); sys.exit(app.exec())
