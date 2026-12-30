#!/usr/bin/env python3
"""ASG Browser: browser sederhana yang mengutamakan privasi (PyQt6 + QtWebEngine)."""
import faulthandler
import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import quote_plus
from uuid import uuid4

from PyQt6 import sip
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
from PyQt6.QtCore import QEvent, Qt, QUrl
from PyQt6.QtGui import (QColor, QIcon, QKeySequence, QPainter, QPixmap,
                         QShortcut)
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile,
                                   QWebEngineSettings, QWebEngineUrlRequestInterceptor)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                             QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMenu, QMessageBox, QPushButton, QSplitter,
                             QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget)

CONFIG_DIR = Path.home() / ".config" / "asg-browser"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
BOOKMARK_FILE = CONFIG_DIR / "bookmarks.json"
PROFILE_DIR = CONFIG_DIR / "profile"
DOWNLOAD_DIR = Path.home() / "Downloads" / ".asg-browser"
CONTAINER_FILE = CONFIG_DIR / "containers.json"
SESSION_FILE = CONFIG_DIR / "session.json"
COLORS = ["#4aa3ff", "#ff9640", "#4cd37a", "#ff6b9a", "#b388ff", "#ffd54a"]
DEFAULT_CONTAINERS = [{"id": f"c{i}", "name": name, "color": COLORS[i]}
                      for i, name in enumerate(("Pribadi", "Kerja", "Belanja"))]
ICONS = ["●", "■", "▲", "◆", "★", "♥", "♣", "♠", "⚑", "✿", "☂", "⚙"]
SEARCH_URL = "https://duckduckgo.com/?q="

STYLE = """
QWidget { background:#17212b; color:#e6edf3; font-size:13px; }
QLineEdit { background:#0f1720; border:1px solid #2d3d4d; border-radius:6px; padding:6px 10px; }
QLineEdit:focus { border-color:#3fb6a8; }
QToolButton { background:transparent; border:0; border-radius:15px; padding:0; }
QPushButton { background:transparent; border:0; border-radius:14px; padding:6px 16px; min-height:16px; }
QToolButton:hover, QPushButton:hover { background:#2d3d4d; }
QToolButton#close:hover { background:#c0392b; }
QToolButton::menu-indicator { image:none; width:0; }
QTabBar::tab { background:transparent; border:1px solid transparent; border-radius:14px; height:26px; padding:2px 8px; margin:2px 3px; }
QTabBar::tab:hover { background:#22303d; }
QTabBar::tab:selected { background:#0f1720; border:1px solid qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ff9640, stop:0.5 #c060c0, stop:1 #3fb6a8); }
QToolButton#tabclose { border-radius:9px; }
QToolButton#tabclose:hover { background:#3a4b5c; }
QToolButton#add { font-size:22px; }
QMenu::item { padding:6px 24px; } QMenu::item:selected { background:#2d3d4d; }
"""


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def wipe(settings):
    """Hapus data situs yang tidak diizinkan untuk disimpan."""
    keep_cookie, keep_storage = settings["save_cookies"], settings["save_storage"]
    if not (keep_cookie or keep_storage):
        shutil.rmtree(PROFILE_DIR, ignore_errors=True)
        return
    ids = {c["id"] for c in load_json(CONTAINER_FILE, DEFAULT_CONTAINERS)}
    for folder in PROFILE_DIR.glob("containers/*"):
        if folder.name not in ids:
            shutil.rmtree(folder, ignore_errors=True)
    for folder in [PROFILE_DIR, *PROFILE_DIR.glob("containers/*")]:
        wipe_folder(folder, keep_cookie, keep_storage)


def wipe_folder(folder, keep_cookie, keep_storage):
    names = ["Visited Links", "History", "Cache", "Network Persistent State"]
    if not keep_cookie:
        names += ["Cookies", "Cookies-journal"]
    if not keep_storage:
        names += ["Local Storage", "Session Storage", "IndexedDB", "Service Worker",
                  "databases", "File System", "WebStorage", "shared_proto_db"]
    for name in names:
        target = folder / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        else:
            target.unlink(missing_ok=True)


AD_FILE = CONFIG_DIR / "adblock_hosts.txt"
AD_LIST_URL = "https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"
# Daftar bawaan; daftar lengkap diunduh lewat menu
AD_DOMAINS = """doubleclick.net googlesyndication.com googleadservices.com
googletagservices.com google-analytics.com googletagmanager.com adservice.google.com
adnxs.com adsrvr.org amazon-adsystem.com criteo.com criteo.net taboola.com outbrain.com
pubmatic.com rubiconproject.com openx.net scorecardresearch.com quantserve.com
hotjar.com popads.net propellerads.com mgid.com adform.net""".split()


def parse_hosts(text):
    found = set()
    for line in text.splitlines():
        parts = line.split("#")[0].split()
        if len(parts) >= 2 and parts[0] == "0.0.0.0" and parts[1] != "0.0.0.0":
            found.add(parts[1].lower())
    return found


class AdBlock:
    def __init__(self):
        self.enabled = True
        self.domains = set(AD_DOMAINS)

    def load(self):
        try:
            self.domains |= parse_hosts(AD_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def blocks(self, host):
        parts = host.lower().split(".")
        return self.enabled and any(".".join(parts[i:]) in self.domains
                                    for i in range(len(parts) - 1))


ADBLOCK = AdBlock()


class Privacy(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        # Halaman yang sengaja dibuka tidak diblokir, hanya isinya
        main = info.ResourceType.ResourceTypeMainFrame
        if info.resourceType() != main and ADBLOCK.blocks(info.requestUrl().host()):
            info.block(True)
            return
        info.setHttpHeader(b"DNT", b"1")
        info.setHttpHeader(b"Sec-GPC", b"1")


def make_profile(settings, parent, container_id=None):
    keep = settings["save_cookies"] or settings["save_storage"]
    # Profil tanpa nama = off-the-record (semua data hanya di memori)
    name = f"asg-{container_id}" if container_id else "asg"
    folder = PROFILE_DIR / "containers" / container_id if container_id else PROFILE_DIR
    profile = QWebEngineProfile(name, parent) if keep else QWebEngineProfile(parent)
    if keep:
        profile.setPersistentStoragePath(str(folder))
        profile.setCachePath(str(folder / "Cache"))
        policy = QWebEngineProfile.PersistentCookiesPolicy
        profile.setPersistentCookiesPolicy(
            policy.ForcePersistentCookies if settings["save_cookies"]
            else policy.NoPersistentCookies)
    profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
    if hasattr(profile, "setPersistentPermissionsPolicy"):  # Qt 6.8+
        profile.setPersistentPermissionsPolicy(
            QWebEngineProfile.PersistentPermissionsPolicy.StoreInMemory)
    profile.cookieStore().setCookieFilter(lambda request: not request.thirdParty)
    profile.interceptor = Privacy(profile)
    profile.setUrlRequestInterceptor(profile.interceptor)
    attr = QWebEngineSettings.WebAttribute
    for name, value in ((attr.WebRTCPublicInterfacesOnly, True),
                        (attr.DnsPrefetchEnabled, False),
                        (attr.HyperlinkAuditingEnabled, False)):
        profile.settings().setAttribute(name, value)
    return profile


class View(QWebEngineView):
    def __init__(self, browser, container=None):
        super().__init__()
        self.browser, self.container = browser, container
        self.devtools, self.devtools_open = None, False
        self.page().settings().setAttribute(
            QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        self.page().fullScreenRequested.connect(browser.page_fullscreen)
        self.page().findTextFinished.connect(
            lambda result: browser.find_result(self, result))
        self.printRequested.connect(lambda: browser.print_page(self))
        self.printFinished.connect(browser.print_done)
        self.setPage(QWebEnginePage(browser.profile_for(container), self))

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        link = QUrl(self.lastContextMenuRequest().linkUrl())
        if not link.isEmpty():
            action = QWebEnginePage.WebAction
            for unused in (action.Back, action.Forward, action.Reload):
                menu.removeAction(self.pageAction(unused))
            menu.addSeparator()
            self.browser.add_targets(
                menu.addMenu("Buka link di container"),
                lambda container: self.browser.add_tab(link, container))
        menu.removeAction(self.pageAction(QWebEnginePage.WebAction.InspectElement))
        if not self.url().isEmpty():
            menu.addSeparator()
            menu.addAction("Inspek elemen (F12)", lambda *_: self.inspect())
        menu.exec(event.globalPos())
        menu.deleteLater()

    def show_devtools(self):
        if self.devtools is None:
            self.devtools = QWebEngineView()
            self.devtools.setPage(QWebEnginePage(self.page().profile(), self.devtools))
            self.devtools.page().windowCloseRequested.connect(self.hide_devtools)
            self.page().setDevToolsPage(self.devtools.page())
            self.browser.devstack.addWidget(self.devtools)
        self.devtools_open = True
        self.browser.sync_devtools()

    def hide_devtools(self):
        self.devtools_open = False
        self.browser.sync_devtools()

    def inspect(self):  # langsung menyorot elemen yang diklik kanan
        self.show_devtools()
        self.triggerPageAction(QWebEnginePage.WebAction.InspectElement)

    def toggle_devtools(self):
        if self.devtools_open:
            self.hide_devtools()
        elif not self.url().isEmpty():
            self.show_devtools()

    def createWindow(self, _type):  # link target=_blank dibuka di tab baru
        return self.browser.add_tab(container=self.container)


class TabBar(QTabBar):
    """Lebar tab menyusut saat tab makin banyak, seperti Firefox."""
    MIN_WIDTH, MAX_WIDTH = 76, 200

    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        available = self.parentWidget().width() - 190  # sisakan + dan tombol jendela
        width = available // max(self.count(), 1)
        size.setWidth(max(self.MIN_WIDTH, min(width, self.MAX_WIDTH)))
        return size

    def minimumTabSizeHint(self, index):
        return self.tabSizeHint(index)

    def refit(self):
        self.setElideMode(Qt.TextElideMode.ElideRight)  # memaksa hitung ulang
        self.updateGeometry()


class TitleBar(QWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.findChild(TabBar).refit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, event):
        self.window().toggle_max()


def button(text, slot, tip):
    b = QToolButton()
    b.setText(text)
    b.setFixedSize(30, 30)  # persegi + radius 15px = bulat
    b.setToolTip(tip)
    b.clicked.connect(lambda _=False: slot())
    return b


def container_icon(item):
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    font = painter.font()
    font.setPixelSize(28)
    painter.setFont(font)
    painter.setPen(QColor(item["color"]))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, item.get("icon", ICONS[0]))
    painter.end()
    return QIcon(pixmap)


def edit_container(parent, item):
    """Dialog nama, ikon, dan warna. Mengembalikan data baru, atau None jika batal."""
    dialog = QDialog(parent)
    dialog.setWindowTitle("Container")
    name = QLineEdit(item["name"], placeholderText="Nama container")
    icons = QComboBox()
    color = [item["color"]]
    pick = QPushButton("Pilih warna")

    def refresh():
        for i in range(icons.count()):
            icons.setItemIcon(i, container_icon({"icon": icons.itemText(i), "color": color[0]}))
        pick.setIcon(container_icon({"icon": "■", "color": color[0]}))

    def choose():
        chosen = QColorDialog.getColor(QColor(color[0]), dialog, "Warna container")
        if chosen.isValid():
            color[0] = chosen.name()
            refresh()

    icons.addItems(ICONS)
    icons.setCurrentText(item.get("icon", ICONS[0]))
    pick.clicked.connect(choose)
    refresh()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                               | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    for widget in (name, icons, pick, buttons):
        layout.addWidget(widget)
    if dialog.exec() and name.text().strip():
        return {**item, "name": name.text().strip(),
                "icon": icons.currentText(), "color": color[0]}
    return None


class Browser(QWidget):
    def __init__(self, profile, settings):
        super().__init__()
        self.profile, self.settings = profile, settings
        self.profiles = {}  # satu profil terpisah per container
        self.containers = load_json(CONTAINER_FILE, DEFAULT_CONTAINERS)
        self.setWindowTitle("ASG Browser")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.resize(1100, 720)
        profile.downloadRequested.connect(self.download)

        self.tabs = TabBar(expanding=False, drawBase=False)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self.switch)
        self.tabs.setMovable(True)
        self.tabs.tabMoved.connect(self.tab_moved)
        self.tabs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.tab_menu)
        self.stack = QStackedWidget()
        self.devstack = QStackedWidget()
        self.devstack.hide()
        self.fullscreen = self.before_video = self.was_maximized = False
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.stack)
        split.addWidget(self.devstack)
        split.setSizes([650, 450])

        self.top = top = TitleBar()
        row1 = QHBoxLayout(top)
        row1.setContentsMargins(2, 0, 0, 0)
        row1.addWidget(self.tabs)
        add = button("+", self.add_tab, "Tab baru (Ctrl+T)")
        add.setObjectName("add")
        add.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        add.customContextMenuRequested.connect(
            lambda pos: self.container_menu.exec(add.mapToGlobal(pos)))
        add.setToolTip("Tab baru (Ctrl+T), klik kanan untuk container")
        row1.addWidget(add)
        row1.addStretch(1)
        row1.addWidget(button("—", self.showMinimized, "Minimize"))
        row1.addWidget(button("□", self.toggle_max, "Maksimalkan"))
        close = button("✕", self.close, "Tutup")
        close.setObjectName("close")
        row1.addWidget(close)

        self.url = QLineEdit(placeholderText="Cari atau ketik alamat")
        self.url.returnPressed.connect(self.navigate)
        self.navbar = QWidget()
        row2 = QHBoxLayout(self.navbar)
        row2.addWidget(button("←", lambda: self.view().back(), "Kembali"))
        row2.addWidget(button("→", lambda: self.view().forward(), "Maju"))
        row2.addWidget(button("⟳", lambda: self.view().reload(), "Muat ulang"))
        row2.addWidget(self.url, 1)
        menu_btn = button("☰", lambda: None, "Menu")
        menu = QMenu(self)
        self.container_menu = menu.addMenu("Tab container baru")
        self.container_menu.aboutToShow.connect(self.fill_containers)
        self.fill_containers()
        menu.addAction("Tambah ke bookmark", self.add_bookmark)
        menu.addAction("Daftar bookmark", self.show_bookmarks)
        blocker = menu.addAction("Blokir iklan")
        blocker.setCheckable(True)
        blocker.setChecked(ADBLOCK.enabled)
        blocker.toggled.connect(self.set_adblock)
        menu.addAction("Perbarui daftar blokir", lambda *_: self.update_adblock())
        menu.addAction("Cari di halaman (Ctrl+F)", lambda *_: self.open_find())
        menu.addAction("Cetak (Ctrl+P)", lambda *_: self.print_page())
        menu.addAction("Pengaturan", self.show_settings)
        menu.addAction("Tentang", self.about)
        menu_btn.setMenu(menu)
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        row2.addWidget(menu_btn)

        self.find_view = self.printer = self.print_view = None
        self.findbar = QWidget()
        find_row = QHBoxLayout(self.findbar)
        find_row.addStretch(1)
        self.find_input = QLineEdit(placeholderText="Cari di halaman")
        self.find_input.setFixedWidth(260)
        self.find_input.textChanged.connect(lambda _: self.find())
        self.find_input.returnPressed.connect(lambda: self.find(
            bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)))
        self.find_count = QLabel()
        find_row.addWidget(self.find_input)
        find_row.addWidget(self.find_count)
        find_row.addWidget(button("↑", lambda: self.find(True), "Sebelumnya (Shift+Enter)"))
        find_row.addWidget(button("↓", self.find, "Berikutnya (Enter)"))
        find_row.addWidget(button("✕", self.close_find, "Tutup (Esc)"))
        self.findbar.hide()
        self.status = QLabel()
        self.status.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)  # tepi untuk ubah ukuran
        layout.addWidget(top)
        layout.addWidget(self.navbar)
        layout.addWidget(self.findbar)
        layout.addWidget(split, 1)
        layout.addWidget(self.status)

        for keys, slot in (("Ctrl+T", self.add_tab),
                           ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())),
                           ("Ctrl+L", self.focus_url), ("Ctrl+F", self.open_find),
                            ("Ctrl+P", lambda: self.print_page()), ("F12", lambda: self.view().toggle_devtools()), ("F5", lambda: self.view().reload())):
            QShortcut(QKeySequence(keys), self, slot)
        QShortcut(QKeySequence("F11"), self,
                  lambda: self.set_fullscreen(not self.fullscreen))
        self.escape = QShortcut(QKeySequence("Escape"), self,
                                self.on_escape)
        self.escape.setEnabled(False)  # Esc hanya diambil bila dibutuhkan
        self.restore_session()

    # --- sesi tab ---
    def restore_session(self):
        session = load_json(SESSION_FILE, {}) if self.settings["restore_tabs"] else {}
        containers = {c["id"]: c for c in self.containers}
        for tab in session.get("tabs", []):
            self.add_tab(tab["url"] or None, containers.get(tab["container"]))
        if self.tabs.count():
            self.tabs.setCurrentIndex(session.get("current", 0))
        else:
            self.add_tab()

    def save_session(self):
        current = {**self.settings, **load_json(SETTINGS_FILE, {})}
        if not current["restore_tabs"]:
            SESSION_FILE.unlink(missing_ok=True)
            return
        tabs = []
        for index in range(self.stack.count()):
            view = self.stack.widget(index)
            url = view.url() if not view.url().isEmpty() else view.page().requestedUrl()
            tabs.append({"url": url.toString(),
                         "container": view.container["id"] if view.container else None})
        save_json(SESSION_FILE, {"tabs": tabs, "current": self.tabs.currentIndex()})

    def closeEvent(self, event):
        self.save_session()
        # Proses yang macet setelah ditutup mengunci localStorage sesi berikutnya,
        # jadi paksa berhenti bila 15 detik kemudian masih hidup
        faulthandler.dump_traceback_later(15, exit=True)
        super().closeEvent(event)

    # --- cari di halaman & cetak ---
    def update_escape(self):
        self.escape.setEnabled(self.fullscreen or not self.findbar.isHidden())

    def on_escape(self):
        if self.findbar.isHidden():
            self.set_fullscreen(False)
        else:
            self.close_find()

    def open_find(self):
        self.findbar.show()
        self.update_escape()
        self.find_input.setFocus()
        self.find_input.selectAll()
        self.find()

    def find(self, backward=False):
        if self.findbar.isHidden():
            return
        self.find_view = self.view()
        flags = QWebEnginePage.FindFlag(0)
        if backward:
            flags = QWebEnginePage.FindFlag.FindBackward
        text = self.find_input.text()
        self.find_view.findText(text, flags)
        if not text:
            self.find_count.clear()

    def find_result(self, view, result):
        if view is self.find_view and self.find_input.text():
            self.find_count.setText(f"{result.activeMatch()}/{result.numberOfMatches()}")

    def close_find(self):
        if self.findbar.isHidden():
            return
        if self.find_view and not sip.isdeleted(self.find_view):
            self.find_view.findText("")  # hapus sorotan
            self.find_view.setFocus()
        self.find_view = None
        self.find_count.clear()
        self.findbar.hide()
        self.update_escape()

    def print_page(self, view=None):
        view = view or self.view()
        if self.printer or view.url().isEmpty():
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if QPrintDialog(printer, self).exec():
            self.printer, self.print_view = printer, view
            self.notify("Mencetak...")
            view.print(printer)

    def print_done(self, success):
        self.printer = self.print_view = None
        self.notify("Cetak selesai" if success else "Gagal mencetak")

    # --- layar penuh ---
    def set_fullscreen(self, on):
        if on == self.fullscreen:
            return
        self.fullscreen = on
        self.top.setVisible(not on)
        self.navbar.setVisible(not on)
        self.update_escape()
        if on:
            self.was_maximized = self.isMaximized()
            self.showFullScreen()
        else:
            self.before_video = False
            self.view().triggerPageAction(QWebEnginePage.WebAction.ExitFullScreen)
            self.showMaximized() if self.was_maximized else self.showNormal()

    def page_fullscreen(self, request):  # tombol layar penuh pada video, dll.
        request.accept()
        if request.toggleOn():
            self.before_video = self.fullscreen
            self.set_fullscreen(True)
        else:
            self.set_fullscreen(self.before_video)

    # --- tab & navigasi ---
    def view(self):
        return self.stack.currentWidget()

    def profile_for(self, container):
        if not container:
            return self.profile
        cid = container["id"]
        if cid not in self.profiles:
            self.profiles[cid] = make_profile(self.settings, QApplication.instance(), cid)
            self.profiles[cid].downloadRequested.connect(self.download)
        return self.profiles[cid]

    def fill_containers(self):
        self.container_menu.clear()
        for item in self.containers:
            self.container_menu.addAction(
                container_icon(item), item["name"],
                lambda *_, c=item: self.add_tab(container=c))
        self.container_menu.addSeparator()
        self.container_menu.addAction("Buat container...", lambda *_: self.new_container())
        self.container_menu.addAction("Kelola container...", lambda *_: self.manage_containers())

    def new_container(self):
        item = edit_container(self, {"id": uuid4().hex[:8], "name": "", "icon": ICONS[0],
                                     "color": COLORS[len(self.containers) % len(COLORS)]})
        if item:
            self.containers.append(item)
            save_json(CONTAINER_FILE, self.containers)
            self.add_tab(container=item)

    def manage_containers(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Kelola container")
        dialog.resize(360, 300)
        items = QListWidget()

        def fill():
            items.clear()
            for c in self.containers:
                items.addItem(QListWidgetItem(container_icon(c), c["name"]))

        def edit():
            row = items.currentRow()
            if row < 0:
                return
            new = edit_container(dialog, self.containers[row])
            if new:
                self.containers[row].update(new)  # tab terbuka memakai data yang sama
                save_json(CONTAINER_FILE, self.containers)
                for index in range(self.stack.count()):
                    view = self.stack.widget(index)
                    if view.container is self.containers[row]:
                        self.mark_tab(index, view.container)
                        self.set_title(view, view.title())
                fill()

        def delete():
            row = items.currentRow()
            if row < 0:
                return
            item = self.containers[row]
            answer = QMessageBox.question(
                dialog, "Hapus container",
                f"Hapus {item['name']}? Tab dan data login-nya ikut dihapus.")
            if answer != QMessageBox.StandardButton.Yes:
                return
            for index in reversed(range(self.stack.count())):
                if self.stack.widget(index).container is item:
                    self.close_tab(index)
            if item["id"] in self.profiles:
                self.profiles[item["id"]].cookieStore().deleteAllCookies()
            self.containers.pop(row)
            save_json(CONTAINER_FILE, self.containers)
            fill()

        layout = QVBoxLayout(dialog)
        layout.addWidget(items)
        for text, slot in (("Ubah...", edit), ("Hapus", delete)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=slot: f())
            layout.addWidget(b)
        items.itemDoubleClicked.connect(lambda _: edit())
        fill()
        dialog.exec()

    def mark_tab(self, index, container):
        mark = QLabel()
        mark.setPixmap(container_icon(container).pixmap(14, 14))
        mark.setStyleSheet("background:transparent;")
        mark.setToolTip(f"Container: {container['name']}")
        self.tabs.setTabButton(index, QTabBar.ButtonPosition.LeftSide, mark)

    def add_targets(self, menu, action, skip=False):
        """Isi menu dengan pilihan container. skip = container yang tidak ditampilkan."""
        if skip is not None:
            menu.addAction("Tanpa container", lambda *_: action(None))
        for item in self.containers:
            if item is not skip:
                menu.addAction(container_icon(item), item["name"],
                               lambda *_, c=item: action(c))

    def tab_menu(self, pos):
        index = self.tabs.tabAt(pos)
        if index < 0:
            return
        view = self.stack.widget(index)
        current = view.container
        label = current["name"] if current else "tanpa container"
        menu = QMenu(self)
        menu.addAction(f"Tab baru ({label})",
                       lambda *_: self.add_tab(container=current))
        self.add_targets(menu.addMenu("Pindah ke container"),
                         lambda c: self.move_tab(view, c), skip=current)
        menu.addSeparator()
        menu.addAction("Tutup tab",
                       lambda *_: self.close_tab(self.stack.indexOf(view)))
        menu.exec(self.tabs.mapToGlobal(pos))
        menu.deleteLater()

    def move_tab(self, view, container):
        # Halaman dimuat ulang dengan profil container tujuan
        index = self.stack.indexOf(view)
        url = view.url()
        self.add_tab(None if url.isEmpty() else url, container, index)
        self.close_tab(index + 1)

    def add_tab(self, url=None, container=None, index=None):
        view = View(self, container)
        index = self.stack.count() if index is None else index
        self.stack.insertWidget(index, view)
        self.tabs.insertTab(index, "Tab baru")
        close = button("✕", lambda: self.close_tab(self.stack.indexOf(view)), "Tutup tab (Ctrl+W)")
        close.setObjectName("tabclose")
        close.setFixedSize(18, 18)
        holder = QWidget()  # memberi jarak dari tepi kanan tab
        holder.setStyleSheet("QWidget { background:transparent; }"
                             "QToolButton:hover { background:#3a4b5c; }")
        box = QHBoxLayout(holder)
        box.setContentsMargins(0, 0, 6, 0)
        box.addWidget(close)
        self.tabs.setTabButton(index, QTabBar.ButtonPosition.RightSide, holder)
        if container:
            self.mark_tab(index, container)
        view.iconChanged.connect(
            lambda icon, v=view: self.tabs.setTabIcon(self.stack.indexOf(v), icon))
        view.titleChanged.connect(lambda title, v=view: self.set_title(v, title))
        view.urlChanged.connect(lambda u, v=view: self.set_url(v, u))
        self.tabs.setCurrentIndex(index)
        self.switch(index)
        if url:
            view.setUrl(QUrl(url))
        else:
            self.focus_url()
        return view

    def set_title(self, view, title):
        index = self.stack.indexOf(view)
        self.tabs.setTabText(index, title or "Tab baru")
        name = view.container["name"] + ": " if view.container else ""
        self.tabs.setTabToolTip(index, name + title)

    def set_url(self, view, url):
        if view is self.view():
            self.url.setText("" if url.toString() == "about:blank" else url.toString())

    def switch(self, index):
        if 0 <= index < self.stack.count():
            self.close_find()
            self.stack.setCurrentIndex(index)
            self.set_url(self.view(), self.view().url())
            self.sync_devtools()

    def tab_moved(self, old, new):
        # Urutan halaman harus selalu sama dengan urutan tab
        view = self.stack.widget(old)
        self.stack.removeWidget(view)
        self.stack.insertWidget(new, view)
        self.stack.setCurrentIndex(self.tabs.currentIndex())

    def sync_devtools(self):
        view = self.view()
        if view and view.devtools_open:
            self.devstack.setCurrentWidget(view.devtools)
            self.devstack.show()
        else:
            self.devstack.hide()

    def close_tab(self, index):
        if self.tabs.count() == 1:
            self.add_tab()
        view = self.stack.widget(index)
        if view is self.print_view:
            self.printer = self.print_view = None
        self.stack.removeWidget(view)
        self.tabs.removeTab(index)
        if view.devtools:
            self.devstack.removeWidget(view.devtools)
            view.devtools.deleteLater()
        view.deleteLater()
        self.switch(self.tabs.currentIndex())

    def focus_url(self):
        self.url.setFocus()
        self.url.selectAll()

    def navigate(self):
        text = self.url.text().strip()
        if not text:
            return
        host = text.split("/")[0]
        if "://" in text:
            target = QUrl(text)
        elif " " not in text and ("." in host or host.startswith("localhost")):
            scheme = "http://" if host.startswith("localhost") else "https://"
            target = QUrl(scheme + text)
        else:
            target = QUrl(SEARCH_URL + quote_plus(text))
        self.view().setUrl(target)
        self.view().setFocus()

    # --- unduhan ---
    def download(self, item):
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":  # di Windows, titik saja tidak menyembunyikan folder
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(DOWNLOAD_DIR), 0x02)
        original = Path(os.path.basename(item.downloadFileName()) or "unduhan")
        name, number = original.name, 1
        while (DOWNLOAD_DIR / name).exists():
            name = f"{original.stem} ({number}){original.suffix}"
            number += 1
        item.setDownloadDirectory(str(DOWNLOAD_DIR))
        item.setDownloadFileName(name)
        item.isFinishedChanged.connect(lambda: self.notify(
            f"Unduhan {'selesai' if item.state() == item.DownloadState.DownloadCompleted else 'gagal'}: {name}"))
        item.accept()
        self.notify(f"Mengunduh: {name}")

    def notify(self, message):
        self.status.setText(message)
        self.status.show()

    # --- pemblokir iklan ---
    def set_adblock(self, enabled):
        ADBLOCK.enabled = enabled
        save_json(SETTINGS_FILE, {**load_json(SETTINGS_FILE, {}), "adblock": enabled})
        self.view().reload()

    def update_adblock(self):
        self.notify("Mengunduh daftar blokir...")
        self.network = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(AD_LIST_URL))
        request.setTransferTimeout(120000)
        reply = self.network.get(request)

        def done():
            text = bytes(reply.readAll()).decode("utf-8", "ignore")
            found = parse_hosts(text)
            if reply.error() == reply.NetworkError.NoError and len(found) > 1000:
                AD_FILE.write_text(text, encoding="utf-8")
                ADBLOCK.domains = set(AD_DOMAINS) | found
                self.notify(f"Daftar blokir diperbarui: {len(ADBLOCK.domains)} domain")
            else:
                self.notify("Gagal mengunduh daftar blokir, coba lagi nanti")
            reply.deleteLater()

        reply.finished.connect(done)

    # --- menu ---
    def add_bookmark(self):
        url = self.view().url().toString()
        marks = load_json(BOOKMARK_FILE, [])
        if url in ("", "about:blank") or any(m["url"] == url for m in marks):
            return
        marks.append({"title": self.view().title() or url, "url": url})
        save_json(BOOKMARK_FILE, marks)
        self.notify("Bookmark ditambahkan")

    def show_bookmarks(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Daftar bookmark")
        dialog.resize(520, 360)
        items = QListWidget()
        for mark in load_json(BOOKMARK_FILE, []):
            entry = QListWidgetItem(f"{mark['title']}\n{mark['url']}")
            entry.setData(Qt.ItemDataRole.UserRole, mark)
            items.addItem(entry)

        def open_mark(entry):
            self.view().setUrl(QUrl(entry.data(Qt.ItemDataRole.UserRole)["url"]))
            dialog.accept()

        def delete_mark():
            if items.currentRow() >= 0:
                items.takeItem(items.currentRow())
                save_json(BOOKMARK_FILE, [items.item(i).data(Qt.ItemDataRole.UserRole)
                                          for i in range(items.count())])

        items.itemDoubleClicked.connect(open_mark)
        delete = QPushButton("Hapus bookmark terpilih")
        delete.clicked.connect(delete_mark)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Klik dua kali untuk membuka"))
        layout.addWidget(items)
        layout.addWidget(delete)
        dialog.exec()

    def show_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Pengaturan")
        cookies = QCheckBox("Simpan cookie setelah aplikasi ditutup")
        storage = QCheckBox("Simpan localStorage dan data situs")
        current = {**self.settings, **load_json(SETTINGS_FILE, {})}
        cookies.setChecked(current["save_cookies"])
        storage.setChecked(current["save_storage"])
        restore = QCheckBox("Buka kembali tab terakhir saat aplikasi dibuka")
        restore.setChecked(current["restore_tabs"])
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        full = QPushButton("Layar penuh (F11)")
        full.clicked.connect(lambda _=False: dialog.done(2))
        for widget in (full, restore, cookies, storage, QLabel(f"Unduhan: {DOWNLOAD_DIR}"), buttons):
            layout.addWidget(widget)
        result = dialog.exec()
        if result == 2:
            self.set_fullscreen(True)
        elif result:
            # self.settings tetap dipakai sampai ditutup; yang baru berlaku saat dibuka lagi
            save_json(SETTINGS_FILE, {**load_json(SETTINGS_FILE, {}),
                                      "save_cookies": cookies.isChecked(),
                                      "save_storage": storage.isChecked(),
                                      "restore_tabs": restore.isChecked()})
            if not restore.isChecked():
                SESSION_FILE.unlink(missing_ok=True)
            QMessageBox.information(self, "Pengaturan",
                                    "Tutup lalu buka lagi ASG Browser untuk menerapkan.")

    def about(self):
        QMessageBox.about(self, "Tentang", "ASG Browser 1.0\nBrowser sederhana tanpa "
                          "riwayat tersimpan.\nDibuat dengan Python dan QtWebEngine.")

    # --- jendela ---
    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and self.layout():
            margin = 0 if self.isMaximized() or self.isFullScreen() else 4
            self.layout().setContentsMargins(margin, margin, margin, margin)
        super().changeEvent(event)

    def mousePressEvent(self, event):
        pos, edges = event.position(), Qt.Edge(0)
        if pos.x() <= 5:
            edges |= Qt.Edge.LeftEdge
        if pos.x() >= self.width() - 5:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= 5:
            edges |= Qt.Edge.TopEdge
        if pos.y() >= self.height() - 5:
            edges |= Qt.Edge.BottomEdge
        if edges and not (self.isMaximized() or self.isFullScreen()):
            self.windowHandle().startSystemResize(edges)


def main():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    settings = {"save_cookies": False, "save_storage": False, "adblock": True, "restore_tabs": False,
                **load_json(SETTINGS_FILE, {})}
    ADBLOCK.enabled = settings["adblock"]
    ADBLOCK.load()
    wipe(settings)  # bersihkan sisa sesi sebelumnya (termasuk jika sempat crash)
    app = QApplication(sys.argv)
    app.setDesktopFileName("asg-browser")  # agar ikon taskbar cocok dengan menu
    app.setStyleSheet(STYLE)
    profile = make_profile(settings, app)
    window = Browser(profile, settings)
    window.show()
    code = app.exec()
    window_profiles = list(window.profiles.values())
    sip.delete(window)   # halaman harus dihapus sebelum profil
    for extra in window_profiles:
        sip.delete(extra)
    sip.delete(profile)
    # Pakai pengaturan terbaru, jadi data yang baru dimatikan langsung dihapus
    wipe({**settings, **load_json(SETTINGS_FILE, {})})
    sys.exit(code)


if __name__ == "__main__":
    main()
