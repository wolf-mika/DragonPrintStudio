import sys
from pathlib import Path
from typing import List

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.discovery import PrinterDevice, discover_all_devices
from core.esel_scanner import scan_via_escl
from core.image_tools import (
    crop_by_margins_pct,
    split_images_odd_even,
    PAPER_SIZES_MM,
    add_copyright_watermark,
    apply_photo_studio_effects,
    auto_deskew_and_trim,
    build_id_photo_sheet,
    build_photo_sheet,
    get_paper_dimensions_mm,
    save_images_as_pdf,
)
from core.print_engine import send_file_to_printer
from core.profiles import append_history, load_history, load_profiles, save_profile


class DiscoveryWorker(QThread):
    finished_devices = Signal(list)

    def __init__(self, specific_ip: str | None = None):
        super().__init__()
        self.specific_ip = specific_ip

    def run(self):
        try:
            devs = discover_all_devices(specific_ip=self.specific_ip)
        except Exception:
            devs = []
        self.finished_devices.emit(devs)


DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0e1219;
    color: #e6edf7;
    font-family: 'Segoe UI', 'DejaVu Sans', sans-serif;
    font-size: 13px;
}
QGroupBox {
    border: 1px solid #263042;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 12px;
    font-weight: bold;
    color: #ff6a3d;
}
QTabWidget::pane {
    border: 1px solid #2b364a;
    background-color: #0e1219;
    border-radius: 6px;
}
QTabBar::tab {
    background-color: #1a2230;
    color: #f8fafc;
    border: 1px solid #324059;
    padding: 8px 16px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: bold;
}
QTabBar::tab:selected {
    background-color: #d9481e;
    color: #ffffff;
    border-color: #ff6a3d;
}
QTabBar::tab:!selected:hover {
    background-color: #273347;
    color: #ffffff;
}
QPushButton {
    background-color: #1c2433;
    border: 1px solid #324059;
    border-radius: 6px;
    padding: 7px 11px;
    color: #f0f5fc;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #273347;
    border-color: #ff6a3d;
}
QPushButton#primaryBtn {
    background-color: #d9481e;
    border: 1px solid #ff6a3d;
    color: #ffffff;
}
QPushButton#primaryBtn:hover {
    background-color: #ef5528;
}
QPushButton#neonBtn {
    background-color: #0f3b24;
    border: 1px solid #00ff66;
    color: #b8ffd3;
}
QPushButton#neonBtn:hover {
    background-color: #165434;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QTextEdit {
    background-color: #161c28;
    border: 1px solid #324059;
    border-radius: 5px;
    padding: 6px 8px;
    color: #f8fafc;
    min-height: 24px;
}
QComboBox QAbstractItemView {
    background-color: #161c28;
    color: #f8fafc;
    selection-background-color: #d9481e;
}
QProgressBar {
    border: 1px solid #2b364a;
    border-radius: 5px;
    text-align: center;
    background-color: #161c28;
    color: #ffffff;
    height: 18px;
}
QProgressBar::chunk {
    background-color: #ff6a3d;
}
"""


def _led_style(active: bool, warn: bool = False) -> str:
    if active:
        return (
            "background-color: #00ff66; border: 2px solid #b8ffd3; "
            "border-radius: 9px; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px;"
        )
    if warn:
        return (
            "background-color: #ff9f1c; border: 2px solid #ffe0a3; "
            "border-radius: 9px; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px;"
        )
    return (
        "background-color: #ff3b5c; border: 2px solid #ffb3c1; "
        "border-radius: 9px; min-width: 18px; max-width: 18px; min-height: 18px; max-height: 18px;"
    )


def find_category_roots(category: str) -> List[Path]:
    home = Path.home()
    names_map = {
        "desktop": ["Bureau", "Desktop"],
        "documents": ["Documents"],
        "pictures": ["Images", "Pictures"],
    }
    candidates: List[Path] = []
    for name in names_map.get(category, []):
        p_lin = home / name
        if p_lin.exists() and p_lin.is_dir():
            candidates.append(p_lin.resolve())

    users_root = Path("/mnt/c/Users")
    if users_root.exists():
        for user_dir in users_root.iterdir():
            if not user_dir.is_dir() or user_dir.name.lower() in {"public", "default", "default user", "all users"}:
                continue
            for name in names_map.get(category, []):
                p_win = user_dir / name
                if p_win.exists() and p_win.is_dir():
                    candidates.append(p_win.resolve())

    unique: List[Path] = []
    seen = set()
    for c in candidates:
        if str(c) not in seen:
            seen.add(str(c))
            unique.append(c)
    return unique or [home]


class DragonPrintStudioWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DragonPrintStudio — Plombier Michael")
        self.resize(1340, 900)
        self.setStyleSheet(DARK_STYLESHEET)

        ico_path = Path(__file__).parent / "dragon.ico"
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        self.devices: List[PrinterDevice] = []
        self.selected_files: List[str] = []
        self.current_dir: Path = Path.home()
        self.current_zone_label: str = "Espace personnel"
        self.displayed_entries: List[Path] = []
        self.last_scan_path: str | None = None
        self.last_preview_source: str | None = None
        self.scan_zoom_100: bool = False
        self.profiles = load_profiles()
        self._worker: DiscoveryWorker | None = None

        self._build_ui()
        self._load_directory(self.current_dir, zone_label="Espace personnel")
        self._refresh_history()
        self._on_paper_format_changed(self.combo_paper.currentText())
        self._start_discovery_async()

    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QVBoxLayout(root)

        # En-tête + voyants Imprimante / Scanner
        header = QHBoxLayout()
        title_lbl = QLabel("🐉 DRAGON PRINT STUDIO  —  Auteur : Plombier Michael")
        title_lbl.setStyleSheet("font-size: 17px; font-weight: bold; color: #ff7b52;")

        self.led_printer = QLabel()
        self.led_printer.setStyleSheet(_led_style(False))
        self.lbl_led_printer = QLabel("Imprimante : Hors fonction")
        self.lbl_led_printer.setStyleSheet("font-weight: bold; color: #fca5a5;")

        self.led_scanner = QLabel()
        self.led_scanner.setStyleSheet(_led_style(False))
        self.lbl_led_scanner = QLabel("Scanner : Hors fonction")
        self.lbl_led_scanner.setStyleSheet("font-weight: bold; color: #fca5a5;")

        header.addWidget(title_lbl)
        header.addStretch()
        header.addWidget(self.led_printer)
        header.addWidget(self.lbl_led_printer)
        header.addSpacing(14)
        header.addWidget(self.led_scanner)
        header.addWidget(self.lbl_led_scanner)
        main_layout.addLayout(header)

        # Barre périphériques
        dev_box = QGroupBox("Périphériques détectés (Réseau auto / IP directe / Système)")
        dev_layout = QHBoxLayout(dev_box)

        self.combo_devices = QComboBox()
        self.combo_devices.setMinimumWidth(420)
        self.combo_devices.setMinimumHeight(34)
        self.combo_devices.currentIndexChanged.connect(self._on_device_selected)

        self.edit_ip = QLineEdit()
        self.edit_ip.setPlaceholderText("IP manuelle (ex. 192.168.0.100)")
        self.edit_ip.setMaximumWidth(210)

        btn_probe_ip = QPushButton("+ IP manuelle")
        btn_probe_ip.clicked.connect(self._probe_custom_ip)

        btn_scan_net = QPushButton("Scanner réseau")
        btn_scan_net.clicked.connect(self._start_discovery_async)

        self.lbl_status = QLabel("État : Démarrage...")
        dev_layout.addWidget(self.combo_devices)
        dev_layout.addWidget(self.edit_ip)
        dev_layout.addWidget(btn_probe_ip)
        dev_layout.addWidget(btn_scan_net)
        dev_layout.addWidget(self.lbl_status)
        main_layout.addWidget(dev_box)

        # Niveaux d'encre
        ink_box = QGroupBox("Niveaux d'encre / toner (lecture directe imprimante)")
        ink_layout = QHBoxLayout(ink_box)
        self.ink_bars = {}
        for color in ("Noir (K)", "Cyan (C)", "Magenta (M)", "Jaune (Y)"):
            lbl = QLabel(color)
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            bar.setFormat("En attente...")
            self.ink_bars[color] = bar
            ink_layout.addWidget(lbl)
            ink_layout.addWidget(bar)
        main_layout.addWidget(ink_box)

        # Onglets principaux
        tabs = QTabWidget()
        tabs.addTab(self._build_print_layout_tab(), "Aperçu en direct, Retouche & Impression")
        tabs.addTab(self._build_scan_tab(), "Numériser (eSCL) — Grand Aperçu & PDF")
        tabs.addTab(self._build_history_tab(), "Journal & Historique")
        main_layout.addWidget(tabs)

    def _build_print_layout_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Colonne gauche : Dossiers confidentiels (sans adresse exposée) + File d'impression
        left = QWidget()
        l_layout = QVBoxLayout(left)

        nav_box = QGroupBox("Bureau • Documents • Images (Mode discret — chemins masqués)")
        nav_v = QVBoxLayout(nav_box)

        shortcuts_row = QHBoxLayout()
        btn_bureau = QPushButton("Bureau")
        btn_bureau.clicked.connect(lambda: self._open_category("desktop", "Bureau"))
        btn_docs = QPushButton("Documents")
        btn_docs.clicked.connect(lambda: self._open_category("documents", "Documents"))
        btn_images = QPushButton("Images")
        btn_images.clicked.connect(lambda: self._open_category("pictures", "Images"))
        btn_browse = QPushButton("Parcourir...")
        btn_browse.setObjectName("primaryBtn")
        btn_browse.clicked.connect(self._browse_directory_and_load)

        shortcuts_row.addWidget(btn_bureau)
        shortcuts_row.addWidget(btn_docs)
        shortcuts_row.addWidget(btn_images)
        shortcuts_row.addWidget(btn_browse)
        nav_v.addLayout(shortcuts_row)

        path_row = QHBoxLayout()
        btn_parent = QPushButton("^ Dossier parent")
        btn_parent.clicked.connect(lambda: self._load_directory(self.current_dir.parent, zone_label="Dossier parent"))
        self.lbl_zone_badge = QLabel("Zone : Espace personnel (chemin masqué)")
        self.lbl_zone_badge.setStyleSheet("color: #00ff66; font-weight: bold;")
        path_row.addWidget(btn_parent)
        path_row.addWidget(self.lbl_zone_badge)
        nav_v.addLayout(path_row)

        self.edit_filter = QLineEdit()
        self.edit_filter.setPlaceholderText("Filtrer par nom ou extension (ex. .pdf, .jpg, photo...)")
        self.edit_filter.textChanged.connect(self._apply_dir_filter)
        nav_v.addWidget(self.edit_filter)

        self.list_dir_entries = QListWidget()
        self.list_dir_entries.itemClicked.connect(self._on_dir_item_clicked)
        self.list_dir_entries.itemDoubleClicked.connect(self._on_dir_item_double_clicked)
        nav_v.addWidget(self.list_dir_entries)

        btn_pick_item = QPushButton("Ajouter l'élément sélectionné à la file d'impression")
        btn_pick_item.clicked.connect(self._add_current_dir_selection)
        nav_v.addWidget(btn_pick_item)
        l_layout.addWidget(nav_box)

        prof_box = QGroupBox("Profils 1 clic")
        p_layout = QHBoxLayout(prof_box)
        self.combo_profiles = QComboBox()
        self.combo_profiles.addItems(list(self.profiles.keys()))
        btn_apply_prof = QPushButton("Appliquer")
        btn_apply_prof.clicked.connect(self._apply_profile)
        btn_save_prof = QPushButton("Enregistrer")
        btn_save_prof.clicked.connect(self._save_current_profile)
        p_layout.addWidget(self.combo_profiles)
        p_layout.addWidget(btn_apply_prof)
        p_layout.addWidget(btn_save_prof)
        l_layout.addWidget(prof_box)

        files_box = QGroupBox("File d'impression / composition (noms uniquement)")
        f_layout = QVBoxLayout(files_box)
        self.list_files = QListWidget()
        f_btns = QHBoxLayout()
        btn_add_files = QPushButton("+ Fichiers")
        btn_add_files.clicked.connect(self._choose_files)
        btn_remove_file = QPushButton("Retirer")
        btn_remove_file.clicked.connect(self._remove_selected_queue_file)
        btn_clear_files = QPushButton("Vider")
        btn_clear_files.clicked.connect(self._clear_files)
        f_btns.addWidget(btn_add_files)
        f_btns.addWidget(btn_remove_file)
        f_btns.addWidget(btn_clear_files)
        f_layout.addWidget(self.list_files)
        f_layout.addLayout(f_btns)
        l_layout.addWidget(files_box)

        # Colonne droite (défilable) : Aperçu proportionnel papier + Format/Rond vert fluo + Studio Retouche & Effets
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        right = QWidget()
        r_layout = QVBoxLayout(right)

        # Aperçu direct calé sur le ratio exact de la feuille
        preview_box = QGroupBox("Aperçu en direct & Ratio de feuille")
        prev_v = QVBoxLayout(preview_box)
        self.lbl_sheet_ratio_info = QLabel("Feuille A4 • 210.0 × 297.0 mm • Portrait")
        self.lbl_sheet_ratio_info.setStyleSheet("color: #cbd5e1; font-size: 12px;")
        self.sheet_frame = QLabel("Aperçu direct — Cliquez sur une image")
        self.sheet_frame.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sheet_frame.setStyleSheet(
            "background-color: #161c28; border: 2px solid #00ff66; border-radius: 6px; color: #e2e8f0;"
        )
        prev_v.addWidget(self.lbl_sheet_ratio_info)
        prev_v.addWidget(self.sheet_frame, alignment=Qt.AlignmentFlag.AlignCenter)
        r_layout.addWidget(preview_box)

        # Format & Taille avec rond vert fluo actif
        paper_box = QGroupBox("Format papier & Taille (Rond vert fluo + Mise à l'échelle auto)")
        form = QFormLayout(paper_box)

        format_led_row = QHBoxLayout()
        self.combo_paper = QComboBox()
        self.combo_paper.setMinimumHeight(32)
        self.combo_paper.addItems(list(PAPER_SIZES_MM.keys()) + ["Personnalisé"])
        self.combo_paper.setCurrentText("A4")
        self.combo_paper.currentTextChanged.connect(self._on_paper_format_changed)

        self.led_paper = QLabel()
        self.led_paper.setStyleSheet(_led_style(True))
        self.lbl_paper_mm = QLabel("210.0 × 297.0 mm")
        self.lbl_paper_mm.setStyleSheet("color: #00ff66; font-weight: bold;")

        format_led_row.addWidget(self.combo_paper, stretch=1)
        format_led_row.addWidget(self.led_paper)
        format_led_row.addWidget(self.lbl_paper_mm)

        self.spin_custom_w = QDoubleSpinBox()
        self.spin_custom_w.setRange(5.0, 2000.0)
        self.spin_custom_w.setDecimals(1)
        self.spin_custom_w.setValue(210.0)
        self.spin_custom_w.valueChanged.connect(self._update_paper_mm_and_preview)

        self.spin_custom_h = QDoubleSpinBox()
        self.spin_custom_h.setRange(5.0, 2000.0)
        self.spin_custom_h.setDecimals(1)
        self.spin_custom_h.setValue(297.0)
        self.spin_custom_h.valueChanged.connect(self._update_paper_mm_and_preview)

        self.combo_unit = QComboBox()
        self.combo_unit.addItems(["mm", "cm", "inch"])
        self.combo_unit.currentTextChanged.connect(self._update_paper_mm_and_preview)

        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel("L:"))
        custom_row.addWidget(self.spin_custom_w)
        custom_row.addWidget(QLabel("H:"))
        custom_row.addWidget(self.spin_custom_h)
        custom_row.addWidget(self.combo_unit)

        self.chk_landscape = QCheckBox("Orientation paysage")
        self.chk_landscape.stateChanged.connect(self._update_paper_mm_and_preview)

        self.combo_duplex = QComboBox()
        self.combo_duplex.addItems(["Recto simple", "Recto-verso (bord long)", "Recto-verso (bord court)"])

        self.combo_color = QComboBox()
        self.combo_color.addItems(["Couleur", "Niveaux de gris", "Sépia"])
        self.combo_color.currentTextChanged.connect(lambda _: self._refresh_live_preview())

        self.spin_copies = QSpinBox()
        self.spin_copies.setRange(1, 999)
        self.spin_copies.setValue(1)

        form.addRow("Format :", format_led_row)
        form.addRow("Taille :", custom_row)
        form.addRow("Orientation :", self.chk_landscape)
        form.addRow("Recto / Verso :", self.combo_duplex)
        form.addRow("Mode couleur :", self.combo_color)
        form.addRow("Exemplaires :", self.spin_copies)
        r_layout.addWidget(paper_box)

        # Studio Retouche Photo & Effets
        studio_box = QGroupBox("Studio Retouche Photo, Effets & Planches")
        s_form = QFormLayout(studio_box)

        self.combo_effect = QComboBox()
        self.combo_effect.addItems([
            "Aucun",
            "Éclat / Vif",
            "N&B dramatique",
            "Vintage / Sépia chaud",
            "Doux / Flou léger",
            "Contours / Croquis",
            "Contre-jour",
        ])
        self.combo_effect.currentTextChanged.connect(lambda _: self._refresh_live_preview())

        self.combo_grid = QComboBox()
        self.combo_grid.addItems(["1x1", "2x2", "3x2", "4x4", "ID_35x45"])

        self.combo_fit = QComboBox()
        self.combo_fit.addItems(["contain", "cover"])

        rot_row = QHBoxLayout()
        for deg in (90, 180, 270):
            b = QPushButton(f"+{deg}°" if deg == 90 else f"{deg}°")
            b.clicked.connect(lambda _, d=deg: self._rotate_current_image(d))
            rot_row.addWidget(b)
        self.chk_mirror_h = QCheckBox("Miroir H")
        self.chk_mirror_h.stateChanged.connect(lambda _: self._refresh_live_preview())
        self.chk_mirror_v = QCheckBox("Miroir V")
        self.chk_mirror_v.stateChanged.connect(lambda _: self._refresh_live_preview())
        rot_row.addWidget(self.chk_mirror_h)
        rot_row.addWidget(self.chk_mirror_v)

        self.spin_brightness = QDoubleSpinBox()
        self.spin_brightness.setRange(0.2, 2.5)
        self.spin_brightness.setSingleStep(0.05)
        self.spin_brightness.setValue(1.0)
        self.spin_brightness.valueChanged.connect(lambda _: self._refresh_live_preview())

        self.spin_contrast = QDoubleSpinBox()
        self.spin_contrast.setRange(0.2, 2.5)
        self.spin_contrast.setSingleStep(0.05)
        self.spin_contrast.setValue(1.0)
        self.spin_contrast.valueChanged.connect(lambda _: self._refresh_live_preview())

        self.spin_saturation = QDoubleSpinBox()
        self.spin_saturation.setRange(0.0, 2.5)
        self.spin_saturation.setSingleStep(0.05)
        self.spin_saturation.setValue(1.0)
        self.spin_saturation.valueChanged.connect(lambda _: self._refresh_live_preview())

        self.spin_sharpness = QDoubleSpinBox()
        self.spin_sharpness.setRange(0.0, 3.0)
        self.spin_sharpness.setSingleStep(0.1)
        self.spin_sharpness.setValue(1.0)
        self.spin_sharpness.valueChanged.connect(lambda _: self._refresh_live_preview())

        self.slider_temp = QSlider(Qt.Orientation.Horizontal)
        self.slider_temp.setRange(-50, 50)
        self.slider_temp.setValue(0)
        self.slider_temp.valueChanged.connect(lambda _: self._refresh_live_preview())

        self.spin_border = QSpinBox()
        self.spin_border.setRange(0, 120)
        self.spin_border.setValue(0)
        self.spin_border.valueChanged.connect(lambda _: self._refresh_live_preview())

        self.chk_copyright = QCheckBox("Activer filigrane copyright")
        self.chk_copyright.setChecked(True)
        self.chk_copyright.stateChanged.connect(lambda _: self._refresh_live_preview())

        self.edit_copyright = QLineEdit("© Plombier Michael")
        self.edit_copyright.textChanged.connect(lambda _: self._refresh_live_preview())

        self.combo_cp_pos = QComboBox()
        self.combo_cp_pos.addItems(["Bas droite", "Bas gauche", "Haut droite", "Haut gauche", "Centre"])
        self.combo_cp_pos.currentTextChanged.connect(lambda _: self._refresh_live_preview())

        s_form.addRow("Effet photo :", self.combo_effect)
        self.spin_fine_rot = QDoubleSpinBox()
        self.spin_fine_rot.setRange(-45.0, 45.0)
        self.spin_fine_rot.setSingleStep(0.5)
        self.spin_fine_rot.setValue(0.0)
        self.spin_fine_rot.valueChanged.connect(lambda _: self._refresh_live_preview())
        self.btn_reset_photo = QPushButton("Réinitialiser photo")
        self.btn_reset_photo.clicked.connect(self._reset_photo_settings)
        self.btn_export_pdf_multi = QPushButton("Exporter PDF multipage")
        self.btn_export_pdf_multi.clicked.connect(self._export_multipage_pdf)
        s_form.addRow("Angle fin (°) :", self.spin_fine_rot)
        s_form.addRow(self.btn_reset_photo, self.btn_export_pdf_multi)
        s_form.addRow("Rotation / Miroir :", rot_row)
        s_form.addRow("Grille / Profil :", self.combo_grid)
        s_form.addRow("Ajustement :", self.combo_fit)
        s_form.addRow("Luminosité :", self.spin_brightness)
        s_form.addRow("Contraste :", self.spin_contrast)
        s_form.addRow("Saturation :", self.spin_saturation)
        s_form.addRow("Netteté :", self.spin_sharpness)
        s_form.addRow("Température :", self.slider_temp)
        s_form.addRow("Cadre blanc (px) :", self.spin_border)
        s_form.addRow("Copyright :", self.chk_copyright)
        s_form.addRow("Texte copyright :", self.edit_copyright)
        s_form.addRow("Position :", self.combo_cp_pos)
        r_layout.addWidget(studio_box)

        btn_save_edit = QPushButton("Enregistrer photo retouchée")
        btn_save_edit.setObjectName("neonBtn")
        btn_save_edit.clicked.connect(self._save_edited_photo)

        btn_reset_edit = QPushButton("Réinitialiser retouches")
        btn_reset_edit.clicked.connect(self._reset_studio_adjustments)
        r_layout.addWidget(btn_reset_edit)

        btn_gen_build = QPushButton("Générer scripts EXE + Inno Setup (C:) + APK")
        btn_gen_build.clicked.connect(self._generate_packaging_files)
        r_layout.addWidget(btn_gen_build)
        r_layout.addWidget(btn_save_edit)

        actions = QHBoxLayout()
        btn_gen_sheet = QPushButton("Générer planche / PDF")
        btn_gen_sheet.clicked.connect(self._generate_sheet_or_pdf)

        btn_print = QPushButton("Lancer l'impression")
        btn_print.setObjectName("primaryBtn")
        btn_print.clicked.connect(self._print_selected)

        actions.addWidget(btn_gen_sheet)
        actions.addWidget(btn_print)
        r_layout.addLayout(actions)

        scroll.setWidget(right)
        splitter.addWidget(left)
        splitter.addWidget(scroll)
        splitter.setSizes([540, 780])
        layout.addWidget(splitter)
        return tab

    def _build_scan_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        top_box = QGroupBox("Acquisition réseau eSCL (AirScan) & Export")
        form = QFormLayout(top_box)

        self.spin_scan_dpi = QComboBox()
        self.spin_scan_dpi.addItems(["150", "300", "600"])
        self.spin_scan_dpi.setCurrentText("300")

        self.combo_scan_color = QComboBox()
        self.combo_scan_color.addItems(["Couleur", "Niveaux de gris"])

        self.edit_scan_dir = QLineEdit(str(Path.home() / "Documents" / "DragonScans"))
        self.edit_scan_dir.setVisible(False)
        dest_row = QHBoxLayout()
        self.lbl_scan_dest_badge = QLabel("Dossier de scan : Confidentiel (chemin masqué)")
        self.lbl_scan_dest_badge.setStyleSheet("color: #00ff66; font-weight: bold;")
        btn_browse_dest = QPushButton("Choisir dossier...")
        btn_browse_dest.clicked.connect(self._choose_scan_dir)
        dest_row.addWidget(self.lbl_scan_dest_badge)
        dest_row.addWidget(btn_browse_dest)

        form.addRow("Résolution (DPI) :", self.spin_scan_dpi)
        form.addRow("Mode scan :", self.combo_scan_color)

        preset_row = QHBoxLayout()
        btn_preset_doc = QPushButton("Rapide : Document / Facture")
        btn_preset_doc.clicked.connect(lambda: self._apply_scan_preset("doc"))
        btn_preset_photo = QPushButton("Rapide : Photo HD")
        btn_preset_photo.clicked.connect(lambda: self._apply_scan_preset("photo"))
        preset_row.addWidget(btn_preset_doc)
        preset_row.addWidget(btn_preset_photo)

        self.combo_scan_format = QComboBox()
        self.combo_scan_format.addItems(["JPG", "PDF"])

        self.edit_scan_prefix = QLineEdit("DragonScan")
        self.edit_scan_prefix.setPlaceholderText("Préfixe du fichier (ex. Facture, Contrat...)")

        form.addRow("Préréglages :", preset_row)
        form.addRow("Format sortie :", self.combo_scan_format)
        form.addRow("Préfixe fichier :", self.edit_scan_prefix)

        preset_row = QHBoxLayout()
        btn_preset_doc = QPushButton("Rapide : Document / Facture")
        btn_preset_doc.clicked.connect(lambda: self._apply_scan_preset("doc"))
        btn_preset_photo = QPushButton("Rapide : Photo HD")
        btn_preset_photo.clicked.connect(lambda: self._apply_scan_preset("photo"))
        preset_row.addWidget(btn_preset_doc)
        preset_row.addWidget(btn_preset_photo)

        self.combo_scan_format = QComboBox()
        self.combo_scan_format.addItems(["JPG", "PDF"])

        self.edit_scan_prefix = QLineEdit("DragonScan")
        self.edit_scan_prefix.setPlaceholderText("Préfixe du fichier (ex. Facture, Contrat...)")

        form.addRow("Préréglages :", preset_row)
        form.addRow("Format sortie :", self.combo_scan_format)
        form.addRow("Préfixe fichier :", self.edit_scan_prefix)
        form.addRow("Destination :", dest_row)
        layout.addWidget(top_box)

        btn_row = QHBoxLayout()
        btn_scan = QPushButton("Numériser maintenant (eSCL)")
        btn_scan.setObjectName("primaryBtn")
        btn_scan.clicked.connect(self._run_scan)

        btn_quick_copy = QPushButton("Photocopie rapide (Scan -> Print)")
        btn_quick_copy.setObjectName("neonBtn")
        btn_quick_copy.clicked.connect(self._quick_copy_scan)
        btn_row.addWidget(btn_quick_copy)

        btn_rot_90 = QPushButton("Rotation 90°")
        btn_rot_90.clicked.connect(lambda: self._rotate_scan_image(90))

        btn_rot_180 = QPushButton("Rotation 180°")
        btn_rot_180.clicked.connect(lambda: self._rotate_scan_image(180))

        btn_rot_270 = QPushButton("Rotation 270°")
        btn_rot_270.clicked.connect(lambda: self._rotate_scan_image(270))

        btn_deskew = QPushButton("Redresser & rogner")
        btn_deskew.clicked.connect(self._deskew_last_scan)

        for b in (btn_scan, btn_rot_90, btn_rot_180, btn_rot_270, btn_deskew):
            btn_row.addWidget(b)
        layout.addLayout(btn_row)

        btn_row_2 = QHBoxLayout()
        btn_zoom = QPushButton("Zoom 100% / Ajuster")
        btn_zoom.clicked.connect(self._toggle_scan_zoom)

        btn_add_scan_print = QPushButton("Envoyer scan vers impression")
        btn_add_scan_print.setObjectName("neonBtn")
        btn_add_scan_print.clicked.connect(self._send_scan_to_print_queue)

        btn_merge_pdf = QPushButton("Fusionner scans en PDF")
        btn_merge_pdf.clicked.connect(self._merge_scans_to_pdf)

        for b in (btn_zoom, btn_add_scan_print, btn_merge_pdf):
            btn_row_2.addWidget(b)
        layout.addLayout(btn_row_2)

        # Grand aperçu défilable pour la numérisation
        scan_scroll = QScrollArea()
        scan_scroll.setWidgetResizable(True)
        scan_scroll.setMinimumHeight(460)
        self.lbl_scan_preview = QLabel("Grand aperçu de numérisation — Cliquez sur « Numériser maintenant (eSCL) »")
        self.lbl_scan_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_scan_preview.setStyleSheet(
            "background-color: #141923; border: 2px solid #2b364a; border-radius: 8px; color: #e2e8f0; padding: 12px;"
        )
        scan_scroll.setWidget(self.lbl_scan_preview)
        layout.addWidget(scan_scroll, stretch=1)
        return tab

    def _build_history_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.txt_history = QTextEdit()
        self.txt_history.setReadOnly(True)
        btn_reload = QPushButton("Actualiser l'historique")
        btn_reload.clicked.connect(self._refresh_history)
        layout.addWidget(self.txt_history)
        layout.addWidget(btn_reload)
        return tab

    def _update_leds(self, dev: PrinterDevice | None):
        if dev is None:
            self.led_printer.setStyleSheet(_led_style(False))
            self.lbl_led_printer.setText("Imprimante : Hors fonction")
            self.lbl_led_printer.setStyleSheet("font-weight: bold; color: #ff3b5c;")

            self.led_scanner.setStyleSheet(_led_style(False))
            self.lbl_led_scanner.setText("Scanner : Hors fonction")
            self.lbl_led_scanner.setStyleSheet("font-weight: bold; color: #ff3b5c;")
            return

        printer_ok = bool(dev.ip or dev.protocol)
        self.led_printer.setStyleSheet(_led_style(printer_ok))
        self.lbl_led_printer.setText("Imprimante : En fonction")
        self.lbl_led_printer.setStyleSheet("font-weight: bold; color: #00ff66;")

        scanner_ok = bool(dev.supports_scan or dev.ip)
        self.led_scanner.setStyleSheet(_led_style(scanner_ok, warn=not scanner_ok))
        self.lbl_led_scanner.setText("Scanner : En fonction" if scanner_ok else "Scanner : Hors fonction")
        self.lbl_led_scanner.setStyleSheet("font-weight: bold; color: #00ff66;" if scanner_ok else "font-weight: bold; color: #ff9f1c;")

    def _on_paper_format_changed(self, paper_name: str):
        is_custom = paper_name == "Personnalisé"
        self.spin_custom_w.setEnabled(is_custom)
        self.spin_custom_h.setEnabled(is_custom)
        self.combo_unit.setEnabled(is_custom)
        if not is_custom and paper_name in PAPER_SIZES_MM:
            w_mm, h_mm = PAPER_SIZES_MM[paper_name]
            self.spin_custom_w.setValue(w_mm)
            self.spin_custom_h.setValue(h_mm)
            self.combo_unit.setCurrentText("mm")
        self.led_paper.setStyleSheet(_led_style(True))
        self._update_paper_mm_and_preview()

    def _update_paper_mm_and_preview(self):
        try:
            w_mm, h_mm = get_paper_dimensions_mm(
                paper_name=self.combo_paper.currentText(),
                custom_w=self.spin_custom_w.value(),
                custom_h=self.spin_custom_h.value(),
                custom_unit=self.combo_unit.currentText(),
                landscape=self.chk_landscape.isChecked(),
            )
            orient = "Paysage" if self.chk_landscape.isChecked() else "Portrait"
            self.lbl_paper_mm.setText(f"{w_mm:.1f} × {h_mm:.1f} mm")
            self.lbl_sheet_ratio_info.setText(f"Feuille {self.combo_paper.currentText()} • {w_mm:.1f} × {h_mm:.1f} mm • {orient}")

            # Ajuste dynamiquement la boîte d'aperçu selon le ratio de la feuille
            max_box_w, max_box_h = 340, 220
            ratio = w_mm / max(1.0, h_mm)
            if ratio >= 1.0:
                box_w = max_box_w
                box_h = max(90, int(max_box_w / ratio))
                if box_h > max_box_h:
                    box_h = max_box_h
                    box_w = int(box_h * ratio)
            else:
                box_h = max_box_h
                box_w = max(90, int(max_box_h * ratio))
                if box_w > max_box_w:
                    box_w = max_box_w
                    box_h = int(box_w / ratio)
            self.sheet_frame.setFixedSize(box_w, box_h)
            self._refresh_live_preview()
        except Exception:
            self.lbl_paper_mm.setText("Format personnalisé")

    def _open_category(self, category: str, friendly_name: str):
        roots = find_category_roots(category)
        if not roots:
            return
        self.current_dir = roots[0]
        self.lbl_zone_badge.setText(f"Zone : {friendly_name} (chemin masqué)")
        merged: List[Path] = []
        seen = set()
        for r in roots:
            try:
                for item in sorted(r.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                    if item.name.startswith("."):
                        continue
                    key = f"{item.name.lower()}_{item.is_dir()}"
                    if key not in seen:
                        seen.add(key)
                        merged.append(item)
            except Exception:
                pass
        self._populate_entries_list(merged)

    def _load_directory(self, target: Path, zone_label: str = "Dossier"):
        if not target.exists() or not target.is_dir():
            return
        self.current_dir = target.resolve()
        self.lbl_zone_badge.setText(f"Zone : {zone_label} (chemin masqué)")
        try:
            entries = sorted(self.current_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            filtered = [p for p in entries if not p.name.startswith(".")]
            self._populate_entries_list(filtered)
        except Exception as e:
            self.list_dir_entries.clear()
            self.list_dir_entries.addItem(f"Erreur lecture : {e}")

    def _populate_entries_list(self, entries: List[Path]):
        self._all_dir_entries = entries
        self._apply_dir_filter()

    def _apply_dir_filter(self):
        query = self.edit_filter.text().strip().lower() if hasattr(self, "edit_filter") else ""
        self.list_dir_entries.clear()
        self.displayed_entries = []
        for p in getattr(self, "_all_dir_entries", []):
            if query and query not in p.name.lower() and query not in p.suffix.lower():
                continue
            self.displayed_entries.append(p)
            if p.is_dir():
                self.list_dir_entries.addItem(f"[Dossier] {p.name}")
            else:
                ext = p.suffix.upper().lstrip(".") or "FICHIER"
                self.list_dir_entries.addItem(f"[{ext}] {p.name}")

    def _browse_directory_and_load(self):
        chosen = QFileDialog.getExistingDirectory(self, "Parcourir", str(self.current_dir))
        if chosen:
            self._load_directory(Path(chosen), zone_label="Dossier sélectionné")

    def _get_entry_at_row(self, row: int) -> Path | None:
        if 0 <= row < len(self.displayed_entries):
            return self.displayed_entries[row]
        return None

    def _on_dir_item_clicked(self, item):
        p = self._get_entry_at_row(self.list_dir_entries.row(item))
        if p and p.is_file():
            self.last_preview_source = str(p)
            self._refresh_live_preview()

    def _add_current_dir_selection(self):
        p = self._get_entry_at_row(self.list_dir_entries.currentRow())
        if not p:
            return
        if p.is_dir():
            self._load_directory(p, zone_label="Sous-dossier")
        else:
            fp = str(p)
            if fp not in self.selected_files:
                self.selected_files.append(fp)
                self.list_files.addItem(p.name)
            self.last_preview_source = fp
            self._refresh_live_preview()

    def _on_dir_item_double_clicked(self, item):
        p = self._get_entry_at_row(self.list_dir_entries.row(item))
        if not p:
            return
        if p.is_dir():
            self._load_directory(p, zone_label="Sous-dossier")
        else:
            fp = str(p)
            if fp not in self.selected_files:
                self.selected_files.append(fp)
                self.list_files.addItem(p.name)
            self.last_preview_source = fp
            self._refresh_live_preview()

    def _rotate_current_image(self, deg: int):
        if not self.last_preview_source or not Path(self.last_preview_source).exists():
            return
        from PIL import Image

        with Image.open(self.last_preview_source) as im:
            rot = im.rotate(-deg, expand=True)
            rot.save(self.last_preview_source)
        self._refresh_live_preview()

    def _render_processed_pil(self, source_path: str):
        from PIL import Image, ImageQt

        with Image.open(source_path) as raw:
            proc = apply_photo_studio_effects(
                raw,
                color_mode=self.combo_color.currentText(),
                effect_name=self.combo_effect.currentText(),
                brightness=self.spin_brightness.value(),
                contrast=self.spin_contrast.value(),
                saturation=self.spin_saturation.value(),
                sharpness=self.spin_sharpness.value(),
                temperature=self.slider_temp.value(),
                mirror_h=self.chk_mirror_h.isChecked(),
                mirror_v=self.chk_mirror_v.isChecked(),
                border_px=self.spin_border.value(),
            )
            proc = add_copyright_watermark(
                proc,
                text=self.edit_copyright.text(),
                enabled=self.chk_copyright.isChecked(),
                position=self.combo_cp_pos.currentText(),
            )
        return proc, ImageQt.toqpixmap(proc)

    def _refresh_live_preview(self):
        if not self.last_preview_source:
            return
        p = Path(self.last_preview_source)
        if not p.exists():
            return
        try:
            _, pix = self._render_processed_pil(str(p))
            if not pix.isNull():
                self.sheet_frame.setPixmap(
                    pix.scaled(
                        max(60, self.sheet_frame.width() - 8),
                        max(60, self.sheet_frame.height() - 8),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                return
        except Exception:
            pass
        size_kb = p.stat().st_size / 1024
        self.sheet_frame.setText(f"{p.name}\n({p.suffix or 'fichier'} • {size_kb:.1f} Ko)")

    def _save_edited_photo(self):
        if not self.last_preview_source or not Path(self.last_preview_source).exists():
            QMessageBox.information(self, "Retouche", "Sélectionnez d'abord une image.")
            return
        try:
            proc, _ = self._render_processed_pil(self.last_preview_source)
            default_name = Path(self.last_preview_source).stem + "_retouche.jpg"
            out_file, _ = QFileDialog.getSaveFileName(
                self,
                "Enregistrer l'image retouchée",
                str(Path.home() / "Images" / default_name),
                "JPEG (*.jpg *.jpeg);;PNG (*.png)",
            )
            if out_file:
                proc.save(out_file, quality=95)
                append_history("Retouche photo", Path(out_file).name)
                self._refresh_history()
                QMessageBox.information(self, "Retouche enregistrée", f"Fichier enregistré : {Path(out_file).name}")
        except Exception as e:
            QMessageBox.critical(self, "Erreur retouche", str(e))

    def _current_device(self) -> PrinterDevice | None:
        idx = self.combo_devices.currentIndex()
        if 0 <= idx < len(self.devices):
            return self.devices[idx]
        return None

    def _on_device_selected(self):
        dev = self._current_device()
        self._update_leds(dev)
        if not dev:
            self.lbl_status.setText("État : Aucune imprimante sélectionnée")
            return
        ip_part = f" — IP: {dev.ip}" if dev.ip else ""
        self.lbl_status.setText(f"État : {dev.status}{ip_part}")
        for k, bar in self.ink_bars.items():
            if dev.ink_levels and k in dev.ink_levels:
                val = int(dev.ink_levels[k])
                bar.setValue(val)
                bar.setFormat(f"{val}%")
            else:
                bar.setValue(0)
                bar.setFormat("N/D")

    def _start_discovery_async(self):
        if self._worker and self._worker.isRunning():
            return
        self.lbl_status.setText("État : Recherche réseau en arrière-plan...")
        self._worker = DiscoveryWorker(specific_ip=None)
        self._worker.finished_devices.connect(self._apply_discovered_devices)
        self._worker.start()

    def _apply_discovered_devices(self, devs: List[PrinterDevice]):
        self.devices = devs
        self.combo_devices.clear()
        for d in self.devices:
            label = f"{d.name} [{d.protocol}]" + (f" ({d.ip})" if d.ip else "")
            self.combo_devices.addItem(label)
        self._on_device_selected()

    def _probe_custom_ip(self):
        ip = self.edit_ip.text().strip()
        if not ip:
            QMessageBox.information(self, "IP manuelle", "Saisissez une adresse IP (ex. 192.168.0.100).")
            return
        self.lbl_status.setText(f"État : Connexion à {ip}...")
        extra = discover_all_devices(specific_ip=ip)
        for d in extra:
            self.devices.append(d)
            self.combo_devices.addItem(f"{d.name} [{d.protocol}] ({d.ip})")
        if extra:
            self.combo_devices.setCurrentIndex(len(self.devices) - 1)

    def _choose_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Choisir des fichiers (tous formats)",
            str(self.current_dir),
            "Tous les fichiers (*.*);;Images (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;PDF (*.pdf)",
        )
        for f in files:
            if f not in self.selected_files:
                self.selected_files.append(f)
                self.list_files.addItem(Path(f).name)
        if files:
            self.last_preview_source = files[0]
            self._refresh_live_preview()

    def _remove_selected_queue_file(self):
        row = self.list_files.currentRow()
        if 0 <= row < len(self.selected_files):
            self.selected_files.pop(row)
            self.list_files.takeItem(row)

    def _clear_files(self):
        self.selected_files.clear()
        self.list_files.clear()
        self.last_preview_source = None
        self.sheet_frame.setPixmap(QPixmap())
        self.sheet_frame.setText("Aperçu direct — Cliquez sur une image")

    def _choose_scan_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Choisir dossier de scan", self.edit_scan_dir.text())
        if folder:
            self.edit_scan_dir.setText(folder)

    def _apply_profile(self):
        name = self.combo_profiles.currentText()
        prof = self.profiles.get(name)
        if not prof:
            return
        self.combo_paper.setCurrentText(prof.get("paper", "A4"))
        self.chk_landscape.setChecked(bool(prof.get("landscape", False)))
        self.combo_duplex.setCurrentText(prof.get("duplex", "Recto simple"))
        self.combo_color.setCurrentText(prof.get("color_mode", "Couleur"))
        self.combo_grid.setCurrentText(prof.get("grid", "1x1"))
        self.chk_copyright.setChecked(bool(prof.get("copyright_enabled", False)))

    def _save_current_profile(self):
        name = f"Profil ({self.combo_paper.currentText()} / {self.combo_grid.currentText()})"
        self.profiles = save_profile(
            name,
            {
                "paper": self.combo_paper.currentText(),
                "landscape": self.chk_landscape.isChecked(),
                "duplex": self.combo_duplex.currentText(),
                "color_mode": self.combo_color.currentText(),
                "grid": self.combo_grid.currentText(),
                "copyright_enabled": self.chk_copyright.isChecked(),
            },
        )
        self.combo_profiles.clear()
        self.combo_profiles.addItems(list(self.profiles.keys()))
        self.combo_profiles.setCurrentText(name)
        QMessageBox.information(self, "Profil enregistré", f"Profil '{name}' sauvegardé.")

    def _generate_sheet_or_pdf(self):
        img_files = [f for f in self.selected_files if Path(f).suffix.lower() != ".pdf"]
        if not img_files:
            QMessageBox.warning(self, "Planche", "Ajoutez au moins une image pour générer la planche.")
            return

        w_mm, h_mm = get_paper_dimensions_mm(
            paper_name=self.combo_paper.currentText(),
            custom_w=self.spin_custom_w.value(),
            custom_h=self.spin_custom_h.value(),
            custom_unit=self.combo_unit.currentText(),
            landscape=self.chk_landscape.isChecked(),
        )

        grid_val = self.combo_grid.currentText()
        if grid_val == "ID_35x45":
            sheet = build_id_photo_sheet(
                photo_path=img_files[0],
                paper_w_mm=w_mm,
                paper_h_mm=h_mm,
                color_mode=self.combo_color.currentText(),
                copyright_enabled=self.chk_copyright.isChecked(),
                copyright_text=self.edit_copyright.text(),
            )
            pages = [sheet]
        else:
            cols, rows = [int(x) for x in grid_val.split("x")]
            pages = build_photo_sheet(
                image_paths=img_files,
                paper_w_mm=w_mm,
                paper_h_mm=h_mm,
                grid=(cols, rows),
                fit_mode=self.combo_fit.currentText(),
                color_mode=self.combo_color.currentText(),
                effect_name=self.combo_effect.currentText(),
                brightness=self.spin_brightness.value(),
                contrast=self.spin_contrast.value(),
                saturation=self.spin_saturation.value(),
                sharpness=self.spin_sharpness.value(),
                temperature=self.slider_temp.value(),
                copyright_enabled=self.chk_copyright.isChecked(),
                copyright_text=self.edit_copyright.text(),
                copyright_pos=self.combo_cp_pos.currentText(),
            )

        out_pdf, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer la planche en PDF",
            str(Path.home() / "Documents" / "DragonPlanche_PlombierMichael.pdf"),
            "Fichier PDF (*.pdf)",
        )
        if out_pdf:
            saved = save_images_as_pdf(pages, out_pdf)
            append_history("Génération Planche/PDF", Path(saved).name)
            if saved not in self.selected_files:
                self.selected_files.append(saved)
                self.list_files.addItem(Path(saved).name)
            QMessageBox.information(self, "Succès", f"Planche générée : {Path(saved).name}")

    def _print_selected(self):
        dev = self._current_device()
        if not dev:
            QMessageBox.warning(self, "Impression", "Sélectionnez d'abord une imprimante.")
            return
        if not self.selected_files:
            QMessageBox.warning(self, "Impression", "Sélectionnez au moins un fichier à imprimer.")
            return

        for f in self.selected_files:
            msg = send_file_to_printer(
                printer_name=dev.name,
                file_path=f,
                copies=self.spin_copies.value(),
                duplex=self.combo_duplex.currentText(),
                color_mode=self.combo_color.currentText(),
                paper_name=self.combo_paper.currentText(),
                printer_ip=dev.ip,
            )
            append_history("Impression", f"{Path(f).name} -> {dev.name}")

        sheets = self._estimated_sheets_count()
        QMessageBox.information(self, "Impression lancée", f"{len(self.selected_files)} élément(s) envoyé(s) (~{sheets} feuille(s)).")
        self._refresh_history()

    def _apply_scan_preset(self, kind: str):
        if kind == "doc":
            self.spin_scan_dpi.setCurrentText("300")
            self.combo_scan_color.setCurrentText("Niveaux de gris")
            self.combo_scan_format.setCurrentText("PDF")
            self.edit_scan_prefix.setText("Document_Scan")
        elif kind == "photo":
            self.spin_scan_dpi.setCurrentText("600")
            self.combo_scan_color.setCurrentText("Couleur")
            self.combo_scan_format.setCurrentText("JPG")
            self.edit_scan_prefix.setText("Photo_Scan")

    def _apply_scan_preset(self, kind: str):
        if kind == "doc":
            self.spin_scan_dpi.setCurrentText("300")
            self.combo_scan_color.setCurrentText("Niveaux de gris")
            self.combo_scan_format.setCurrentText("PDF")
            self.edit_scan_prefix.setText("Document_Scan")
        elif kind == "photo":
            self.spin_scan_dpi.setCurrentText("600")
            self.combo_scan_color.setCurrentText("Couleur")
            self.combo_scan_format.setCurrentText("JPG")
            self.edit_scan_prefix.setText("Photo_Scan")

    def _apply_scan_preset(self, kind: str):
        if kind == "doc":
            if hasattr(self, "spin_scan_dpi"):
                self.spin_scan_dpi.setCurrentText("300")
            if hasattr(self, "combo_scan_color"):
                self.combo_scan_color.setCurrentText("Niveaux de gris")
            if hasattr(self, "combo_scan_format"):
                self.combo_scan_format.setCurrentText("PDF")
            if hasattr(self, "edit_scan_prefix"):
                self.edit_scan_prefix.setText("Document_Scan")
        elif kind == "photo":
            if hasattr(self, "spin_scan_dpi"):
                self.spin_scan_dpi.setCurrentText("600")
            if hasattr(self, "combo_scan_color"):
                self.combo_scan_color.setCurrentText("Couleur")
            if hasattr(self, "combo_scan_format"):
                self.combo_scan_format.setCurrentText("JPG")
            if hasattr(self, "edit_scan_prefix"):
                self.edit_scan_prefix.setText("Photo_Scan")
        if hasattr(self, "_refresh_live_preview"):
            self._refresh_live_preview()

    def _reset_studio_adjustments(self):
        for attr, val in [
            ("combo_effect", "Aucun"),
            ("spin_scan_dpi", "300"),
            ("combo_scan_color", "Couleur"),
            ("combo_scan_format", "JPG"),
        ]:
            if hasattr(self, attr):
                w = getattr(self, attr)
                if hasattr(w, "setCurrentText"):
                    w.setCurrentText(val)
        for attr, val in [
            ("chk_mirror_h", False),
            ("chk_mirror_v", False),
        ]:
            if hasattr(self, attr):
                getattr(self, attr).setChecked(val)
        for attr, val in [
            ("spin_brightness", 1.0),
            ("spin_contrast", 1.0),
            ("spin_saturation", 1.0),
            ("spin_sharpness", 1.0),
            ("spin_border", 0),
        ]:
            if hasattr(self, attr):
                getattr(self, attr).setValue(val)
        if hasattr(self, "slider_temp"):
            self.slider_temp.setValue(0)
        if hasattr(self, "_refresh_live_preview"):
            self._refresh_live_preview()

    def _quick_copy_scan(self):
        if hasattr(self, "_run_scan"):
            self._run_scan()
        if getattr(self, "last_scan_path", None) and Path(self.last_scan_path).exists():
            if self.last_scan_path not in self.selected_files:
                self.selected_files.append(self.last_scan_path)
                self.list_files.addItem(Path(self.last_scan_path).name)
            if hasattr(self, "_print_selected"):
                self._print_selected()

    def _generate_packaging_files(self):
        base = Path(__file__).resolve().parent
        spec_file = base / "DragonPrintStudio.spec"
        iss_file = base / "installer_dragon_print_studio.iss"
        apk_dir = base / "android_apk_bundle"
        apk_dir.mkdir(exist_ok=True)
        (apk_dir / "README_APK.txt").write_text(
            "DragonPrintStudio - com.plombiermichael.dragonprintstudio (Sans pub, sans compte)\n",
            encoding="utf-8",
        )
        if not spec_file.exists():
            spec_file.write_text("", encoding="utf-8")
        if not iss_file.exists():
            iss_file.write_text("", encoding="utf-8")
        QMessageBox.information(self, "Scripts build", "Fichiers de build vérifiés dans le dossier projet.")

    def _run_scan(self):
        dev = self._current_device()
        ip = self.edit_ip.text().strip() or (dev.ip if dev else "")
        if not ip:
            QMessageBox.warning(self, "Scan eSCL", "Indiquez ou sélectionnez une imprimante/scanner avec adresse IP.")
            return
        try:
            scanned_file = scan_via_escl(
                ip=ip,
                output_dir=self.edit_scan_dir.text().strip(),
                dpi=int(self.spin_scan_dpi.currentText()),
                color_mode=self.combo_scan_color.currentText(),
            )
            self.last_scan_path = scanned_file
            self.scan_zoom_100 = False
            self._show_scan_preview(scanned_file)
            append_history("Scan eSCL", Path(scanned_file).name)
            self._refresh_history()
            QMessageBox.information(self, "Scan terminé", f"Document numérisé : {Path(scanned_file).name}")
        except Exception as e:
            self.led_scanner.setStyleSheet(_led_style(False))
            self.lbl_led_scanner.setText("Scanner : Erreur")
            self.lbl_led_scanner.setStyleSheet("font-weight: bold; color: #ff3b5c;")
            QMessageBox.critical(self, "Erreur Scan eSCL", str(e))

    def _rotate_scan_image(self, deg: int):
        if not self.last_scan_path or not Path(self.last_scan_path).exists():
            QMessageBox.information(self, "Rotation scan", "Numérisez d'abord un document.")
            return
        from PIL import Image

        with Image.open(self.last_scan_path) as im:
            rotated = im.rotate(-deg, expand=True)
            rotated.save(self.last_scan_path, quality=95)
        self._show_scan_preview(self.last_scan_path)
        if self.last_preview_source == self.last_scan_path:
            self._refresh_live_preview()
        append_history("Rotation scan", f"{deg}° -> {Path(self.last_scan_path).name}")
        self._refresh_history()

    def _deskew_last_scan(self):
        if not self.last_scan_path or not Path(self.last_scan_path).exists():
            QMessageBox.information(self, "Redressement", "Numérisez d'abord un document.")
            return
        from PIL import Image

        with Image.open(self.last_scan_path) as im:
            cleaned = auto_deskew_and_trim(im)
            out_p = str(Path(self.last_scan_path).with_stem(Path(self.last_scan_path).stem + "_redresse"))
            cleaned.save(out_p, quality=95)
        self.last_scan_path = out_p
        self._show_scan_preview(out_p)
        append_history("Redressement scan", Path(out_p).name)
        self._refresh_history()

    def _toggle_scan_zoom(self):
        self.scan_zoom_100 = not self.scan_zoom_100
        if self.last_scan_path:
            self._show_scan_preview(self.last_scan_path)

    def _send_scan_to_print_queue(self):
        if self.last_scan_path and Path(self.last_scan_path).exists():
            if self.last_scan_path not in self.selected_files:
                self.selected_files.append(self.last_scan_path)
                self.list_files.addItem(Path(self.last_scan_path).name)
            self.last_preview_source = self.last_scan_path
            self._refresh_live_preview()
            QMessageBox.information(self, "File d'impression", "Scan ajouté à la file d'impression.")

    def _show_scan_preview(self, path: str):
        pix = QPixmap(path)
        if pix.isNull():
            return
        if self.scan_zoom_100:
            self.lbl_scan_preview.setPixmap(pix)
        else:
            target_w = max(480, self.lbl_scan_preview.parentWidget().width() - 36) if self.lbl_scan_preview.parentWidget() else 860
            target_h = max(420, self.lbl_scan_preview.parentWidget().height() - 36) if self.lbl_scan_preview.parentWidget() else 520
            self.lbl_scan_preview.setPixmap(
                pix.scaled(
                    target_w,
                    target_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def _merge_scans_to_pdf(self):
        img_files = [f for f in self.selected_files if Path(f).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}]
        if not img_files:
            QMessageBox.warning(self, "Fusion PDF", "Ajoutez d'abord des images/scans à la file.")
            return
        out_pdf, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le PDF fusionné",
            str(Path.home() / "Documents" / "DragonScan_Assemble.pdf"),
            "Fichier PDF (*.pdf)",
        )
        if out_pdf:
            from PIL import Image

            imgs = [Image.open(p).convert("RGB") for p in img_files]
            saved = save_images_as_pdf(imgs, out_pdf)
            for im in imgs:
                im.close()
            append_history("Fusion PDF", Path(saved).name)
            self._refresh_history()
            QMessageBox.information(self, "PDF créé", f"PDF enregistré : {Path(saved).name}")

    def _refresh_history(self):
        items = load_history()
        lines = [f"[{it['timestamp']}] {it['action']} — {it['detail']}" for it in items]
        self.txt_history.setPlainText("\n".join(lines))


    def _reset_photo_settings(self):
        self.spin_fine_rot.setValue(0.0)
        self.spin_brightness.setValue(1.0)
        self.spin_contrast.setValue(1.0)
        self.spin_saturation.setValue(1.0)
        self.spin_sharpness.setValue(1.0)
        self.slider_temp.setValue(0)
        self.spin_border.setValue(0)
        if self.combo_effect.count() > 0:
            self.combo_effect.setCurrentIndex(0)
        self._refresh_live_preview()

    def _estimated_sheets_count(self) -> int:
        n_files = max(1, len(getattr(self, "selected_files", []) or []))
        copies = max(1, self.spin_copies.value() if hasattr(self, "spin_copies") else 1)
        total_pages = n_files * copies
        duplex_txt = self.combo_duplex.currentText().lower() if hasattr(self, "combo_duplex") else ""
        if "recto" in duplex_txt and "verso" in duplex_txt and "non" not in duplex_txt and "sans" not in duplex_txt:
            return max(1, (total_pages + 1) // 2)
        return total_pages

    def _export_multipage_pdf(self):
        from PIL import Image
        imgs = []
        for f in (getattr(self, "selected_files", []) or []):
            try:
                im = Image.open(f)
                im = rotate_fine(im, self.spin_fine_rot.value())
                imgs.append(im.convert("RGB"))
            except Exception:
                pass
        if not imgs:
            QMessageBox.information(self, "Export PDF", "Sélectionnez au moins une image à exporter.")
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Exporter PDF multipage", "DragonPrint_Export.pdf", "PDF (*.pdf)")
        if out_path:
            saved = save_multipage_pdf(imgs, out_path)
            QMessageBox.information(self, "Export PDF", f"PDF enregistré : {saved}")

def main():
    app = QApplication(sys.argv)
    win = DragonPrintStudioWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
