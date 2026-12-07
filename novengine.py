import os
import sys
import traceback
import importlib
from PySide6.QtCore import QFileSystemWatcher, QTimer
from PySide6.QtWidgets import QApplication, QMainWindow, QLabel, QVBoxLayout, QWidget

import ui_editor
import components.items.base_item as base_item_mod
import components.items.scene_item as scene_item_mod
import components.items.panel_item as panel_item_mod
import components.items.text_item as text_item_mod
import components.functions.add_item as add_item_mod
import components.panels.hierarchy_panel as hierarchy_mod
import components.panels.folder_panel as folder_mod
import components.panels.inspector_panel as inspector_mod
import components.canvas.scene_viewport as viewport_mod


class HotReloadRunner:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.window = None
        self.is_frozen = getattr(sys, "frozen", False)

        if not self.is_frozen:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))
            self.watcher = QFileSystemWatcher()
            self._register_watch_paths()
            self.watcher.fileChanged.connect(self._on_change_detected)
            self.watcher.directoryChanged.connect(self._on_directory_changed)

            self.reload_timer = QTimer()
            self.reload_timer.setSingleShot(True)
            self.reload_timer.timeout.connect(self.reload_ui)

        self.reload_ui(initial=True)

    def _register_watch_paths(self):
        """Mendaftarkan ui_editor.py, seluruh file .py di components/ & img/, serta foldernya ke watcher."""
        top_files = [
            os.path.join(self.base_dir, "ui_editor.py"),
        ]
        for fpath in top_files:
            if os.path.isfile(fpath) and fpath not in self.watcher.files():
                self.watcher.addPath(fpath)

        watch_roots = [
            os.path.join(self.base_dir, "components"),
            os.path.join(self.base_dir, "img"),
        ]
        for root_dir in watch_roots:
            if not os.path.isdir(root_dir):
                continue
            for current_root, dirs, files in os.walk(root_dir):
                # Abaikan folder __pycache__
                dirs[:] = [d for d in dirs if d != "__pycache__"]

                if current_root not in self.watcher.directories():
                    self.watcher.addPath(current_root)

                for fname in files:
                    if fname.endswith((".py", ".png", ".svg", ".ico", ".webp")):
                        full_path = os.path.join(current_root, fname)
                        if full_path not in self.watcher.files():
                            self.watcher.addPath(full_path)

    def _on_directory_changed(self, dir_path: str):
        # Daftarkan file/subfolder baru jika ada penambahan file di folder proyek
        self._register_watch_paths()
        self.reload_timer.start(150)

    def _on_change_detected(self, path: str):
        # Re-add path karena beberapa editor (VS Code/dll) melakukan atomic save (replace file)
        if path not in self.watcher.files() and os.path.exists(path):
            self.watcher.addPath(path)
        self.reload_timer.start(150)

    def _reload_all_local_modules(self):
        """
        Memuat ulang seluruh modul lokal di bawah direktori proyek (termasuk img.icons.scripticon.*)
        dari level terdalam (child) ke level terluar (parent) sebelum ui_editor di-reload.
        """
        local_prefixes = ("components", "img")
        target_names = sorted(
            [
                name for name, mod in list(sys.modules.items())
                if mod is not None
                and getattr(mod, "__file__", None)
                and os.path.abspath(mod.__file__).startswith(self.base_dir)
                and name.startswith(local_prefixes)
            ],
            key=lambda n: n.count("."),
            reverse=True,
        )

        for mod_name in target_names:
            mod = sys.modules.get(mod_name)
            if mod is not None:
                importlib.reload(mod)

        # Pastikan referensi modul utama tetap terbarui
        importlib.reload(base_item_mod)
        importlib.reload(scene_item_mod)
        importlib.reload(panel_item_mod)
        importlib.reload(text_item_mod)
        importlib.reload(add_item_mod)
        importlib.reload(hierarchy_mod)
        importlib.reload(folder_mod)
        importlib.reload(inspector_mod)
        importlib.reload(viewport_mod)
        importlib.reload(ui_editor)

    def reload_ui(self, initial: bool = False):
        old_geometry = self.window.geometry() if self.window else None
        was_maximized = self.window.isMaximized() if self.window else False

        try:
            if not initial and not self.is_frozen:
                self._reload_all_local_modules()

            self.app.setStyleSheet(ui_editor.DARK_STYLESHEET)
            new_window = ui_editor.NovEngineEditor()

            if old_geometry:
                new_window.setGeometry(old_geometry)
            if was_maximized:
                new_window.showMaximized()
            else:
                new_window.show()

            if self.window:
                self.window.close()
                self.window.deleteLater()

            self.window = new_window
            if not initial:
                print("[HOT-RELOAD] Semua modul item, ikon & komponen berhasil dimuat ulang!")

        except Exception:
            err_msg = traceback.format_exc()
            print("[HOT-RELOAD ERROR]\n", err_msg)
            self._show_error_window(err_msg, old_geometry)

    def _show_error_window(self, err_msg: str, old_geometry):
        err_win = QMainWindow()
        err_win.setWindowTitle("NOV Engine - Error")
        err_win.setStyleSheet("background-color: #1e1e1e; color: #ff6b6b;")

        container = QWidget()
        layout = QVBoxLayout(container)
        lbl = QLabel(f"Error saat memuat ulang komponen (perbaiki lalu Ctrl+S):\n\n{err_msg}")
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-family: Consolas, monospace; font-size: 12px; padding: 16px;")
        layout.addWidget(lbl)
        err_win.setCentralWidget(container)

        if old_geometry:
            err_win.setGeometry(old_geometry)
        else:
            err_win.resize(900, 500)
        err_win.show()

        if self.window:
            self.window.close()
            self.window.deleteLater()
        self.window = err_win

    def run(self):
        sys.exit(self.app.exec())


if __name__ == "__main__":
    runner = HotReloadRunner()
    runner.run()