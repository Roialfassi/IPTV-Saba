"""Ruby desktop palette, scalable artwork and list controls for IPTV Saba."""
from functools import lru_cache

from PyQt5.QtCore import Qt, QSize, QRect, QRectF, QPointF, pyqtSignal
from PyQt5.QtGui import (
    QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QRadialGradient,
)
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QLabel, QListWidget, QPushButton,
    QStyle, QStyledItemDelegate, QWidget,
)

BUTTONS = """
QPushButton {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #2d2d36,stop:1 #212129);
    border: 1px solid #3d3d48; border-radius: 8px; color: #f6f6fb;
    padding: 7px 11px; font: 600 13px "Segoe UI";
}
QPushButton:hover { background: #393945; border-color: #5d5d69; }
QPushButton#primary, QPushButton#scheduleButton {
    background: qlineargradient(x1:0,y1:0,x2:0.45,y2:1,stop:0 #ff485e,stop:1 #c41737);
    border-color: #fc5068; color: white;
}
QPushButton#primary:hover, QPushButton#scheduleButton:hover { background: #fa3b56; }
QPushButton#rose { background: #42232f; border-color:#683343; color:#ffafba; }
QPushButton#rose:hover { background:#5a2838; }
QPushButton:pressed { background:#16161d; }
QPushButton:focus, QPushButton#primary:focus, QPushButton#rose:focus { border-color:#ff93a1; }
QPushButton:disabled { background:#202027; color:#868693; border-color:#2e2e37; }
"""

TRACKS = """
QComboBox { background:#131319; color:#eeeeF6; border:1px solid #3b3b47;
    border-radius:6px; padding:5px 8px; font:12px "Segoe UI"; }
QComboBox:hover,QComboBox:focus { border-color:#ed4662; }
QComboBox::drop-down { border:none; width:20px; }
QComboBox::down-arrow { image:none; }
QComboBox QAbstractItemView { background:#202029; color:white; selection-background-color:#803346; }
QSlider::groove:horizontal { height:4px; border-radius:2px; background:#51515d; }
QSlider::sub-page:horizontal { background:#f8405e; border-radius:2px; }
QSlider::handle:horizontal { background:#ff506a; width:14px; margin:-5px 0; border-radius:7px; }
"""

MENU = """
QMenu { background:#24242d; color:#f6f6fa; border:1px solid #454550; padding:5px; }
QMenu::item { padding:8px 25px; border-radius:6px; }
QMenu::item:selected { background:#563044; }
QMenu::separator { height:1px; margin:4px 8px; background:#444451; }
"""

STYLE = BUTTONS + MENU + TRACKS + """
QWidget { color:#f6f6fb; font:14px "Segoe UI"; }
QDialog, QMessageBox, QWidget#studio { background:#101015; }
QLabel { background:transparent; }
QLabel#title { font-size:30px; font-weight:600; }
QLabel#brand { font-size:21px; }
QLabel#muted { color:#b3b3c1; font-size:13px; }
QLabel#overline { color:#c1c1ce; font-size:12px; font-weight:600; }
QFrame#card {
    background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #24242b,stop:0.65 #17171d,stop:1 #1e1821);
    border:1px solid #46434e; border-radius:23px;
}
QWidget#sidebar, QWidget#header { background:#16161c; }
QWidget#sidebar { border-right:1px solid #2b2b35; }
QWidget#header { border-bottom:1px solid #2b2b35; }
QWidget#deck { background:#1d1d25; border:1px solid #30303a; border-radius:14px; }
QWidget#tracks { border-top:1px solid #34343e; }
QWidget#tracks QLabel { color:#c0bfca; font-size:12px; }
QGroupBox { border:1px solid #40404c; border-radius:10px; margin-top:12px; padding:14px 8px 5px; }
QGroupBox::title { subcontrol-origin:margin; left:12px; }
QLineEdit,QDateTimeEdit { background:#0e0e14; border:1px solid #353540; border-radius:8px;
    padding:8px 10px; selection-background-color:#9d2644; font-size:13px; }
QDialog QLineEdit { padding:11px; font-size:14px; }
QLineEdit:focus,QDateTimeEdit:focus { border-color:#f55571; }
QCheckBox { color:#dedee6; spacing:10px; }
QCheckBox::indicator { width:15px; height:15px; border:1px solid #727280; border-radius:4px; background:#24242e; }
QCheckBox::indicator:checked { background:#f53f5a; border-color:#ff7e92; }
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color:#ff8696; }
QListWidget { background:transparent; border:none; outline:none; }
QScrollBar:vertical { width:8px; background:transparent; }
QScrollBar::handle:vertical { background:#50505c; border-radius:4px; min-height:25px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical { background:none; }
QTabBar { background:#0d0d13; border-radius:8px; }
QTabBar::tab { color:#b7b7c3; padding:7px 9px; margin:3px; font-size:13px; border-radius:6px; }
QTabBar::tab:selected { color:white; background:#33333f; }
QTabBar::tab:hover { color:white; }
QToolTip { color:white; background:#272731; border:1px solid #474750; padding:5px; }
"""

# Paths use a 24-unit grid. Render icons at multiple sizes for scaled displays.
PATHS = {
    "star": "M12 2l3 6.4 7 1-5 5 1.2 7L12 18l-6.2 3.4 1.2-7-5-5 7-1Z",
    "time": "M12 3a9 9 0 1 0 .01 0M12 7v5l3 2",
    "search": "M10 3a7 7 0 1 0 .01 0M15 15l6 6",
    "full": "M3 9V4h6M15 4h6v5M21 15v5h-6M9 20H3v-5",
    "play": "M6 4l14 8-14 8Z",
    "pause": "M6 4h4v16H6zM14 4h4v16h-4z",
    "next": "M9 5l7 7-7 7",
    "prev": "M15 5l-7 7 7 7",
    "tv": "M2 4h20v14H2zM8 21h8",
    "user": "M12 3a4 4 0 1 0 .1 0M4 21v-2a8 6 0 0 1 16 0v2",
    "family": "M9 4a3.5 3.5 0 1 0 .1 0M2 20v-2a7 5 0 0 1 14 0v2M16 4a3.5 3.5 0 0 1 0 7M18 14q4 1 4 6",
    "home": "M3 10l9-8 9 8v10h-6v-7H9v7H3Z",
    "plus": "M5 12h14M12 5v14",
    "tick": "M5 12l4 4L19 6",
    "more": "M4 12h1 M11.5 12h1 M19 12h1",
    "easy": "M12 2a10 10 0 1 1-.1 0M8 10h.1M16 10h.1M8 14q4 5 8 0",
    "refresh": "M21 4v6h-6M3 20v-6h6M4 10a8 8 0 0 1 14-4l3 4M20 14a8 8 0 0 1-14 4l-3-4",
    "out": "M10 4H4v16h6M9 12h12M16 7l5 5-5 5",
    "speaker": "M3 9h4l5-4v14l-5-4H3zM16 8q4 4 0 8M19 5q7 7 0 14",
    "stop": "M5 5h14v14H5Z",
    "down": "M5 9l7 7 7-7",
    "up": "M5 15l7-7 7 7",
    "dl": "M12 3v12M7 10l5 5 5-5M4 16v5h16v-5",
    "captions": "M3 5h18v14H3zM6 12h4M13 12h4M7 15h9",
    "edit": "M4 20l1-5L17 3l4 4L9 19ZM14 6l4 4",
    "remove": "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7",
    "folder": "M3 5h7l2 2h9v12H3z",
    "rec": "M12 3a9 9 0 1 0 .1 0M12 9a3 3 0 1 0 .1 0",
}


@lru_cache(maxsize=96)
def icon(name, color="#f6f6fb", filled=False):
    fill = color if filled else "none"
    shape = ('<path fill="url(#ruby)" d="M3 4 Q3 0 8 3 L22 11 Q24 12 22 13 L8 21 Q3 24 3 20Z"/>'
             '<path fill="white" d="M9 8 L16 12 L9 16Z"/>') if name == "brand" else (
        f'<path d="{PATHS[name]}" fill="{fill}" stroke="{color}" stroke-width="1.8" '
        'stroke-linecap="round" stroke-linejoin="round"/>')
    renderer = QSvgRenderer((
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<defs><linearGradient id="ruby" x2="100%" y2="100%">'
        '<stop stop-color="#ff8791"/><stop offset="0.48" stop-color="#fb3150"/>'
        '<stop offset="1" stop-color="#a40727"/></linearGradient></defs>'
        + shape + '</svg>').encode())
    result = QIcon()
    for size in (16, 20, 24, 32, 40, 64, 80):
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        renderer.render(painter)
        painter.end()
        result.addPixmap(pix)
    return result


def button(text, glyph=None, tone="", tip=""):
    control = QPushButton(text)
    control.setObjectName(tone)
    control.setCursor(Qt.PointingHandCursor)
    if glyph:
        control.setIcon(icon(glyph))
    if tip:
        control.setToolTip(tip)
    return control


def brand(size=34):
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    layout.setAlignment(Qt.AlignCenter)
    mark = QLabel()
    mark.setPixmap(icon("brand").pixmap(size))
    label = QLabel('<span style="color:#cdccd6">IPTV</span> <b>Saba</b>')
    label.setObjectName("brand")
    layout.addWidget(mark)
    layout.addWidget(label)
    return widget


def backdrop(size, ratio):
    """Cache this painting on the login window, repainting only on resize."""
    pix = QPixmap(size * ratio)
    pix.setDevicePixelRatio(ratio)
    pix.fill(QColor("#09090f"))
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size.width() / 1600, size.height() / 940)
    for x, y in ((180, 615), (1420, 335)):
        glow = QRadialGradient(x, y, 660)
        glow.setColorAt(0, QColor(185, 12, 49, 83))
        glow.setColorAt(1, QColor(79, 7, 32, 0))
        p.fillRect(0, 0, 1600, 940, glow)
    for j, angle in enumerate((0, -9, 12)):
        p.save()
        p.translate(800, 470)
        p.rotate(angle)
        p.translate(-800, -470)
        for i in range(90):
            path = QPainterPath(QPointF(-200, 280 + 4*i + j*135))
            path.cubicTo(245, 895 + 3*i, 431, 670 - i*5, 785, 474)
            path.cubicTo(1139, 278 + i*5, 1355, 830 - i*10, 1830, -150 + i*4 + j*85)
            p.setPen(QPen(QColor(240, 33, 75, int((17 + 80*(i/89)**4)/(1+j*.43))), 1.1))
            p.drawPath(path)
        p.restore()
    p.end()
    return pix


FAVORITE = Qt.UserRole + 1
BADGE = Qt.UserRole + 2
UNAVAILABLE = Qt.UserRole + 3
COUNT = Qt.UserRole + 4


class RubyList(QListWidget):
    """Keep native selection and keyboard behavior, with independent row actions."""
    favoriteClicked = pyqtSignal(str)

    def __init__(self, kind):
        super().__init__()
        self.kind = kind
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setItemDelegate(RowDelegate(self))
        self.setCursor(Qt.PointingHandCursor)
        self._action = None

    def _hit(self, event):
        item = self.itemAt(event.pos())
        if not item or self.kind == "group" or not item.flags() & Qt.ItemIsSelectable:
            return None
        offset = self.visualItemRect(item).right() - event.x()
        if offset < 34:
            return item, "star" if self.kind == "channel" else "menu"
        if self.kind == "channel" and offset < 60:
            return item, "menu"
        return None

    def mousePressEvent(self, event):
        self._action = self._hit(event) if event.button() == Qt.LeftButton else None
        if not self._action:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        action, self._action = self._action, None
        if not action:
            super().mouseReleaseEvent(event)
        elif action == self._hit(event):
            item, kind = action
            if kind == "star":
                self.favoriteClicked.emit(item.data(Qt.UserRole))
            else:
                self.setCurrentItem(item)
                self.customContextMenuRequested.emit(event.pos())

    def mouseDoubleClickEvent(self, event):
        if not self._hit(event):
            super().mouseDoubleClickEvent(event)


class RowDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        height = {"profile": 86, "channel": 49, "group": 36}[self.parent().kind]
        return QSize(120, height)

    def paint(self, p, opt, idx):
        kind = self.parent().kind
        profile = kind == "profile"
        selected = opt.state & QStyle.State_Selected
        hover = opt.state & QStyle.State_MouseOver
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = opt.rect.adjusted(2, 2, -3, -8 if profile else -2)
        p.setClipRect(opt.rect)
        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        colors = ("#55202f", "#2f1b25") if selected else (
            ("#2f2f39", "#272731") if hover else ("#27272f", "#212127") if profile else
            ("transparent", "transparent"))
        grad.setColorAt(0, QColor(colors[0]))
        grad.setColorAt(1, QColor(colors[1]))
        border = "#ff8193" if opt.state & QStyle.State_HasFocus else (
            "#a63b52" if selected else "#373740" if profile else "transparent")
        p.setPen(QPen(QColor(border), 1))
        p.setBrush(grad)
        radius = 13 if profile else 8
        p.drawRoundedRect(QRectF(r), radius, radius)
        p.setPen(Qt.NoPen)
        font = QFont("Segoe UI")
        font.setPixelSize(16 if profile else 13)
        font.setWeight(QFont.DemiBold if profile or selected else QFont.Normal)
        p.setFont(font)
        center = r.center().y()
        right = r.right()
        text = idx.data(Qt.UserRole) or idx.data()
        if not idx.flags() & Qt.ItemIsSelectable:
            p.setPen(QColor("#a3a3b4"))
            p.drawText(r, Qt.AlignCenter, idx.data())
            p.restore()
            return
        if profile:
            slot = idx.row() % 3
            box = QRect(r.left()+15, center-22, 44, 44)
            colors = [("#fe586e", "#a10c36"), ("#9a82ee", "#42338d"), ("#3badba", "#205263")][slot]
            grad.setColorAt(0, QColor(colors[0]))
            grad.setColorAt(1, QColor(colors[1]))
            grad.setStart(box.topLeft())
            grad.setFinalStop(box.bottomRight())
            p.setBrush(grad)
            p.drawRoundedRect(box, 13, 13)
            icon(("user", "family", "home")[slot]).paint(p, box.adjusted(10, 10, -10, -10))
            p.setPen(QPen(QColor("#676773"), 1))
            p.setBrush(QColor("#fb405b") if selected else Qt.NoBrush)
            p.drawEllipse(QRect(right-64, center-9, 18, 18))
            if selected:
                icon("tick").paint(p, right-62, center-7, 14, 14)
            icon("more").paint(p, right-28, center-10, 20, 20)
            left, right = box.right()+14, right-73
        elif kind == "group":
            icon("folder", "#ff7489" if selected else "#acacb9").paint(p, r.left()+9, center-8, 16, 16)
            left = r.left()+35
            count = str(idx.data(COUNT))
            p.setPen(QColor("#c6c6d1"))
            p.drawText(r.adjusted(0, 0, -10, 0), Qt.AlignRight | Qt.AlignVCenter, count)
            right -= p.fontMetrics().horizontalAdvance(count)+22
        else:
            box = QRect(r.left()+7, center-16, 32, 32)
            p.setBrush(QColor.fromHsv(sum(map(ord, text[:14])) % 360, 125, 137))
            p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor("#ffffff"))
            initials = ''.join(w[0] for w in text.split()[:2]) or '?'
            p.drawText(box, Qt.AlignCenter, initials.upper()[:2])
            left = box.right()+10
            fav = bool(idx.data(FAVORITE))
            icon("star", "#ff647d" if fav else "#a0a0ae", fav).paint(p, right-25, center-8, 16, 16)
            right -= 33
            icon("more", "#f4f4fa" if hover or selected else "#858593").paint(
                p, right-18, center-9, 18, 18)
            right -= 24
            badge = "Unavailable" if idx.data(UNAVAILABLE) else (idx.data(BADGE) or "").strip(" []")
            if badge:
                small = QFont(font)
                small.setPixelSize(10)
                p.setFont(small)
                w = p.fontMetrics().horizontalAdvance(badge)+10
                if right-left > w+55:
                    p.setPen(QColor("#bdbecc"))
                    p.drawText(QRect(right-w, center-11, w, 22), Qt.AlignCenter, badge)
                    right -= w
                p.setFont(font)
        area = QRect(left, r.top(), max(0, right-left), r.height())
        p.setPen(QColor("#a6a6b5" if idx.data(UNAVAILABLE) else "#f4f4fa"))
        p.drawText(area, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, area.width()))
        p.restore()



class TrackCombo(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        icon("down", "#c6c6d0").paint(painter, self.width()-20, self.height()//2-7, 14, 14)


class RememberBox(QCheckBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            painter = QPainter(self)
            icon("tick").paint(painter, 1, (self.height()-15)//2, 15, 15)


class Spinner(QWidget):
    def __init__(self):
        super().__init__()
        self.angle = 0
        self.setFixedSize(46, 46)

    def advance(self):
        self.angle = (self.angle - 14) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        circle = self.rect().adjusted(4, 4, -4, -4)
        painter.setPen(QPen(QColor("#40404b"), 3))
        painter.drawEllipse(circle)
        painter.setPen(QPen(QColor("#ff4761"), 3, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(circle, self.angle*16, 100*16)

