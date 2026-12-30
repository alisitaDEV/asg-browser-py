#!/usr/bin/env python3
"""ASG Browser: browser sederhana yang mengutamakan privasi (PyQt6 + QtWebEngine)."""
import json
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import quote_plus

from PyQt6 import sip
from PyQt6.QtCore import QEvent, Qt, QUrl
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile,
                                   QWebEngineSettings, QWebEngineUrlRequestInterceptor)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QApplication, QCheckBox, QDialog, QDialogButtonBox,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMenu, QMessageBox, QPushButton,
                             QStackedWidget, QTabBar, QToolButton, QVBoxLayout, QWidget)

CONFIG_DIR = Path.home() / ".config" / "asg-browser"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
BOOKMARK_FILE = CONFIG_DIR / "bookmarks.json"
PROFILE_DIR = CONFIG_DIR / "profile"
DOWNLOAD_DIR = Path.home() / "Downloads" / ".asg-browser"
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
QTabBar::tab { background:transparent; border:1px solid transparent; border-radius:14px; height:26px; width:190px; padding:2px 8px; margin:2px 3px; }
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
    names = ["Visited Links", "History", "Cache", "Network Persistent State"]
    if not keep_cookie:
        names += ["Cookies", "Cookies-journal"]
    if not keep_storage:
        names += ["Local Storage", "Session Storage", "IndexedDB", "Service Worker",
                  "databases", "File System", "WebStorage", "shared_proto_db"]
    for name in names:
        target = PROFILE_DIR / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        else:
            target.unlink(missing_ok=True)


class Privacy(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        info.setHttpHeader(b"DNT", b"1")
        info.setHttpHeader(b"Sec-GPC", b"1")


def make_profile(settings, parent):
    keep = settings["save_cookies"] or settings["save_storage"]
    # Profil tanpa nama = off-the-record (semua data hanya di memori)
    profile = QWebEngineProfile("asg", parent) if keep else QWebEngineProfile(parent)
    if keep:
        profile.setPersistentStoragePath(str(PROFILE_DIR))
        profile.setCachePath(str(PROFILE_DIR / "Cache"))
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
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.setPage(QWebEnginePage(browser.profile, self))

    def createWindow(self, _type):  # link target=_blank dibuka di tab baru
        return self.browser.add_tab()


class TitleBar(QWidget):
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


class Browser(QWidget):
    def __init__(self, profile, settings):
        super().__init__()
        self.profile, self.settings = profile, settings
        self.setWindowTitle("ASG Browser")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.resize(1100, 720)
        profile.downloadRequested.connect(self.download)

        self.tabs = QTabBar(expanding=False, drawBase=False)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self.switch)
        self.stack = QStackedWidget()

        top = TitleBar()
        row1 = QHBoxLayout(top)
        row1.setContentsMargins(2, 0, 0, 0)
        row1.addWidget(self.tabs)
        add = button("+", self.add_tab, "Tab baru (Ctrl+T)")
        add.setObjectName("add")
        row1.addWidget(add)
        row1.addStretch(1)
        row1.addWidget(button("—", self.showMinimized, "Minimize"))
        row1.addWidget(button("□", self.toggle_max, "Maksimalkan"))
        close = button("✕", self.close, "Tutup")
        close.setObjectName("close")
        row1.addWidget(close)

        self.url = QLineEdit(placeholderText="Cari atau ketik alamat")
        self.url.returnPressed.connect(self.navigate)
        row2 = QHBoxLayout()
        row2.addWidget(button("←", lambda: self.view().back(), "Kembali"))
        row2.addWidget(button("→", lambda: self.view().forward(), "Maju"))
        row2.addWidget(button("⟳", lambda: self.view().reload(), "Muat ulang"))
        row2.addWidget(self.url, 1)
        menu_btn = button("☰", lambda: None, "Menu")
        menu = QMenu(self)
        menu.addAction("Tambah ke bookmark", self.add_bookmark)
        menu.addAction("Daftar bookmark", self.show_bookmarks)
        menu.addAction("Pengaturan", self.show_settings)
        menu.addAction("Tentang", self.about)
        menu_btn.setMenu(menu)
        menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        row2.addWidget(menu_btn)

        self.status = QLabel()
        self.status.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)  # tepi untuk ubah ukuran
        layout.addWidget(top)
        layout.addLayout(row2)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.status)

        from PyQt6.QtGui import QKeySequence, QShortcut
        for keys, slot in (("Ctrl+T", self.add_tab),
                           ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())),
                           ("Ctrl+L", self.focus_url), ("F5", lambda: self.view().reload())):
            QShortcut(QKeySequence(keys), self, slot)
        self.add_tab()

    # --- tab & navigasi ---
    def view(self):
        return self.stack.currentWidget()

    def add_tab(self, url=None):
        view = View(self)
        self.stack.addWidget(view)
        index = self.tabs.addTab("Tab baru")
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
        self.tabs.setTabToolTip(index, title)

    def set_url(self, view, url):
        if view is self.view():
            self.url.setText("" if url.toString() == "about:blank" else url.toString())

    def switch(self, index):
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self.set_url(self.view(), self.view().url())

    def close_tab(self, index):
        if self.tabs.count() == 1:
            self.add_tab()
        view = self.stack.widget(index)
        self.stack.removeWidget(view)
        self.tabs.removeTab(index)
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
            self.add_tab(entry.data(Qt.ItemDataRole.UserRole)["url"])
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
        cookies.setChecked(self.settings["save_cookies"])
        storage.setChecked(self.settings["save_storage"])
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        for widget in (cookies, storage, QLabel(f"Unduhan: {DOWNLOAD_DIR}"), buttons):
            layout.addWidget(widget)
        if dialog.exec():
            # self.settings tetap dipakai sampai ditutup; yang baru berlaku saat dibuka lagi
            save_json(SETTINGS_FILE, {"save_cookies": cookies.isChecked(),
                                      "save_storage": storage.isChecked()})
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
            margin = 0 if self.isMaximized() else 4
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
        if edges and not self.isMaximized():
            self.windowHandle().startSystemResize(edges)


def main():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    settings = {"save_cookies": False, "save_storage": False,
                **load_json(SETTINGS_FILE, {})}
    wipe(settings)  # bersihkan sisa sesi sebelumnya (termasuk jika sempat crash)
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    profile = make_profile(settings, app)
    window = Browser(profile, settings)
    window.show()
    code = app.exec()
    sip.delete(window)   # halaman harus dihapus sebelum profil
    sip.delete(profile)
    # Pakai pengaturan terbaru, jadi data yang baru dimatikan langsung dihapus
    wipe({**settings, **load_json(SETTINGS_FILE, {})})
    sys.exit(code)


if __name__ == "__main__":
    main()