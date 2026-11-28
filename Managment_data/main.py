import sys, csv
import pyodbc
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QLabel, QTableWidget, QTableWidgetItem,
    QMessageBox, QDialog, QFormLayout, QDialogButtonBox, QComboBox,
    QMenu, QFileDialog, QInputDialog, QHeaderView
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.lib.pagesizes import A4

# ---------------------------------------------------------------- подключение
def connect_db(server, db, user, pwd):
    conn_str = (
        "DRIVER={ODBC Driver 17 for SQL Server};"
        f"SERVER={server};DATABASE={db};UID={user};PWD={pwd}"
    )
    return pyodbc.connect(conn_str, timeout=5)

# ---------------------------------------------------------------- диалог подключения
class ConnectionDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Подключение к БД")
        self.setup_ui()

    def setup_ui(self):
        form = QFormLayout(self)
        self.server = QLineEdit("localhost\\SQLEXPRESS")
        self.db = QLineEdit("qtcourse")
        self.user = QLineEdit("sa")
        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.Password)
        for w in (self.server, self.db, self.user, self.pwd):
            w.setMinimumWidth(250)
        form.addRow("Сервер:", self.server)
        form.addRow("База данных:", self.db)
        form.addRow("Пользователь:", self.user)
        form.addRow("Пароль:", self.pwd)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)

    def values(self):
        return self.server.text(), self.db.text(), self.user.text(), self.pwd.text()

# ---------------------------------------------------------------- диалог добавления/редактирования
class ProductDialog(QDialog):
    def __init__(self, conn, parent=None, record=None):
        super().__init__(parent)
        self.conn = conn
        self.record = record
        self.setWindowTitle("Запись")
        self.setup_ui()
        if record:
            self.name.setText(record[1])
            self.cat.setCurrentText(record[2])

    def setup_ui(self):
        form = QFormLayout(self)
        self.name = QLineEdit()
        self.cat = QComboBox()
        self.cat.setEditable(True)  # п.5.4 — упрощение ввода
        self.cat.addItems(self.load_categories())
        form.addRow("Название:", self.name)
        form.addRow("Категория:", self.cat)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)

    def load_categories(self):
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT DISTINCT cat_ID FROM product")
            return sorted({r[0] for r in cur.fetchall() if r[0]})
        except Exception:
            return []

    def values(self):
        return self.name.text().strip(), self.cat.currentText().strip()

# ---------------------------------------------------------------- график
class ChartWindow(QWidget):
    def __init__(self, conn):
        super().__init__()
        self.setWindowTitle("График")
        self.resize(600, 400)
        layout = QVBoxLayout(self)
        fig = Figure(figsize=(5, 4))
        canvas = FigureCanvas(fig)
        layout.addWidget(canvas)
        ax = fig.add_subplot(111)
        cur = conn.cursor()
        cur.execute("SELECT cat_ID, COUNT(*) FROM product GROUP BY cat_ID")
        data = cur.fetchall()
        if data:
            ax.bar([d[0] for d in data], [d[1] for d in data])
            ax.set_title("Количество товаров по категориям")
        canvas.draw()

# ---------------------------------------------------------------- главное окно
class MainWindow(QMainWindow):
    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.setWindowTitle("БД: qtcourse")
        self.resize(800, 500)
        self.setup_ui()
        self.load_data()

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # строка поиска
        search_layout = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по названию...")
        self.search.textChanged.connect(self.filter_table)
        search_layout.addWidget(QLabel("Поиск:"))
        search_layout.addWidget(self.search)
        layout.addLayout(search_layout)

        # таблица
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["ID", "Название", "Категория"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.doubleClicked.connect(self.edit_record)
        layout.addWidget(self.table)

        # кнопки
        btn_layout = QHBoxLayout()
        for text, slot in [
            ("Добавить", self.add_record),
            ("Редактировать", self.edit_record),
            ("Удалить", self.delete_record),
            ("Экспорт CSV", self.export_csv),
            ("Экспорт PDF", self.export_pdf),
            ("График", self.show_chart),
        ]:
            b = QPushButton(text)
            b.clicked.connect(slot)
            btn_layout.addWidget(b)
        layout.addLayout(btn_layout)

    # --- загрузка данных
    def load_data(self):
        self.data = []
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT ID, name, cat_ID FROM product ORDER BY ID")
            self.data = cur.fetchall()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", str(e))
        self.fill_table(self.data)

    def fill_table(self, rows):
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                item = QTableWidgetItem(str(v) if v is not None else "")
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(i, j, item)

    def filter_table(self, text):
        if not text:
            self.fill_table(self.data)
            return
        filtered = [r for r in self.data if text.lower() in str(r[1]).lower()]
        self.fill_table(filtered)

    # --- CRUD
    def add_record(self):
        dlg = ProductDialog(self.conn, self)
        if dlg.exec_() == QDialog.Accepted:
            name, cat = dlg.values()
            if not name:
                QMessageBox.warning(self, "Ошибка", "Название не может быть пустым")
                return
            try:
                self.conn.cursor().execute(
                    "INSERT INTO product (name, cat_ID) VALUES (?, ?)", name, cat)
                self.conn.commit()
                self.load_data()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def edit_record(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите запись")
            return
        rec = self.data[row]
        dlg = ProductDialog(self.conn, self, rec)
        if dlg.exec_() == QDialog.Accepted:
            name, cat = dlg.values()
            try:
                self.conn.cursor().execute(
                    "UPDATE product SET name=?, cat_ID=? WHERE ID=?", name, cat, rec[0])
                self.conn.commit()
                self.load_data()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def delete_record(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Ошибка", "Выберите запись")
            return
        rec = self.data[row]
        if QMessageBox.question(self, "Удаление",
                                f"Удалить '{rec[1]}'?") == QMessageBox.Yes:
            try:
                self.conn.cursor().execute("DELETE FROM product WHERE ID=?", rec[0])
                self.conn.commit()
                self.load_data()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    # --- контекстное меню
    def context_menu(self, pos):
        menu = QMenu(self)
        menu.addAction("Редактировать", self.edit_record)
        menu.addAction("Удалить", self.delete_record)
        menu.exec_(self.table.viewport().mapToGlobal(pos))

    # --- экспорт
    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "CSV", "", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["ID", "Название", "Категория"])
            for r in self.data:
                w.writerow(r)

    def export_pdf(self):
        path, _ = QFileDialog.getSaveFileName(self, "PDF", "", "PDF (*.pdf)")
        if not path:
            return
        c = pdfcanvas.Canvas(path, pagesize=A4)
        y = 800
        c.setFont("Helvetica", 12)
        c.drawString(50, y, "Отчёт по таблице product")
        y -= 25
        for r in self.data:
            c.drawString(50, y, f"{r[0]}  |  {r[1]}  |  {r[2]}")
            y -= 18
            if y < 50:
                c.showPage()
                y = 800
        c.save()

    def show_chart(self):
        self.chart = ChartWindow(self.conn)
        self.chart.show()

# ---------------------------------------------------------------- точка входа
def main():
    app = QApplication(sys.argv)
    dlg = ConnectionDialog()
    if dlg.exec_() != QDialog.Accepted:
        return
    server, db, user, pwd = dlg.values()
    try:
        conn = connect_db(server, db, user, pwd)
    except Exception as e:
        QMessageBox.critical(None, "Ошибка подключения", str(e))
        return
    w = MainWindow(conn)
    w.show()
    sys.exit(app.exec_())

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from reportlab.lib import colors
import os

def export_pdf(self):
    path, _ = QFileDialog.getSaveFileName(self, "PDF", "", "PDF (*.pdf)")
    if not path:
        return

    # --- 1. Регистрация шрифта с кириллицей ---
    font_candidates = [
        ("DejaVuSans", [
            "C:/Windows/Fonts/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/Library/Fonts/DejaVuSans.ttf",
        ]),
        ("Arial", [
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
        ]),
    ]
    font_name = "Helvetica"
    for name, paths in font_candidates:
        for p in paths:
            if os.path.exists(p):
                pdfmetrics.registerFont(TTFont(name, p))
                font_name = name
                break
        if font_name != "Helvetica":
            break

    if font_name == "Helvetica":
        QMessageBox.warning(self, "Предупреждение",
                            "Не найден шрифт с кириллицей, PDF будет содержать кракозябры.\n"
                            "Установите DejaVuSans.ttf или Arial.ttf.")

    # --- 2. Формирование PDF через Table (правильно переносит страницы) ---
    styles = getSampleStyleSheet()
    styles["Title"].fontName = font_name
    styles["BodyText"].fontName = font_name
    styles["BodyText"].fontSize = 10

    title = Paragraph("Отчёт по таблице product", styles["Title"])
    header = [Paragraph(f"<b>{h}</b>", styles["BodyText"])
              for h in ("ID", "Название", "Категория")]
    rows = [header]
    for r in self.data:
        rows.append([Paragraph(str(v) if v is not None else "", styles["BodyText"])
                     for v in r])

    table = Table(rows, colWidths=[60, 250, 150])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    doc = SimpleDocTemplate(path, pagesize=A4,
                            leftMargin=40, rightMargin=40,
                            topMargin=40, bottomMargin=40)
    doc.build([title, table])

if __name__ == "__main__":
    main()
