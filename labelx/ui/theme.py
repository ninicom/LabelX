"""
LabelX Dark Theme — centralised style definitions.

All colours, fonts, spacing, and the master QSS live here so that
every widget draws from a single source of truth.
"""
from __future__ import annotations

# ─── Colour Palette ──────────────────────────────────────────────────────────
class C:
    """Colour constants (hex strings)."""

    # Backgrounds
    BG_DARK      = "#0f1117"      # deepest background
    BG_BASE      = "#161822"      # main content area
    BG_SURFACE   = "#1c1f2e"      # cards, panels
    BG_ELEVATED  = "#232738"      # elevated cards, modals
    BG_HOVER     = "#2a2f45"      # hover states
    BG_ACTIVE    = "#323752"      # active / pressed

    # Sidebar
    SIDEBAR_BG   = "#11131c"
    SIDEBAR_HOVER = "#1e2236"
    SIDEBAR_ACTIVE = "#252a42"

    # Accent
    PRIMARY      = "#4ECDC4"      # teal
    PRIMARY_DIM  = "#3aada5"
    SECONDARY    = "#FF6B6B"      # coral
    ACCENT_BLUE  = "#45B7D1"
    ACCENT_GOLD  = "#FFEAA7"
    ACCENT_PURPLE = "#BB8FCE"

    # Text
    TEXT         = "#e4e6ef"       # primary text
    TEXT_DIM     = "#8b90a8"       # secondary text
    TEXT_MUTED   = "#5c6178"       # muted / disabled
    TEXT_ON_PRIMARY = "#0f1117"    # text on primary bg

    # Status
    STATUS_OK    = "#82E0AA"
    STATUS_WARN  = "#F7DC6F"
    STATUS_ERR   = "#FF6B6B"

    # Borders
    BORDER       = "#2a2e42"
    BORDER_FOCUS = "#4ECDC4"

    # Scrollbar
    SCROLL_BG    = "#161822"
    SCROLL_HANDLE = "#2a2e42"
    SCROLL_HOVER = "#3a3f58"


# ─── Spacing & Sizing ────────────────────────────────────────────────────────
SIDEBAR_WIDTH       = 220
SIDEBAR_COLLAPSED   = 56
CARD_RADIUS         = 10
BUTTON_RADIUS       = 6
INPUT_RADIUS        = 6
THUMB_SIZE          = 180      # gallery thumbnail
THUMB_SPACING       = 12


# ─── Font ────────────────────────────────────────────────────────────────────
FONT_FAMILY = "Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
FONT_SIZE   = 13
FONT_SIZE_SM = 11
FONT_SIZE_LG = 15
FONT_SIZE_H1 = 26
FONT_SIZE_H2 = 20
FONT_SIZE_H3 = 16


# ─── Master QSS ─────────────────────────────────────────────────────────────
def build_stylesheet() -> str:
    return f"""
    /* ── Global ───────────────────────────────────────────── */
    * {{
        font-family: {FONT_FAMILY};
        font-size: {FONT_SIZE}px;
        color: {C.TEXT};
        outline: none;
    }}

    QMainWindow, QWidget#CentralWidget {{
        background: {C.BG_DARK};
    }}

    /* ── QLabel ───────────────────────────────────────────── */
    QLabel {{
        background: transparent;
        padding: 0;
    }}
    QLabel#PageTitle {{
        font-size: {FONT_SIZE_H1}px;
        font-weight: 700;
        color: {C.TEXT};
        padding: 0;
    }}
    QLabel#PageSubtitle {{
        font-size: {FONT_SIZE}px;
        color: {C.TEXT_DIM};
    }}
    QLabel#SectionTitle {{
        font-size: {FONT_SIZE_H3}px;
        font-weight: 600;
        color: {C.TEXT};
        padding: 4px 0;
    }}

    /* ── Cards ────────────────────────────────────────────── */
    QFrame#Card {{
        background: {C.BG_SURFACE};
        border: 1px solid {C.BORDER};
        border-radius: {CARD_RADIUS}px;
    }}
    QFrame#Card:hover {{
        border-color: {C.PRIMARY_DIM};
    }}
    QFrame#CardFlat {{
        background: {C.BG_SURFACE};
        border: none;
        border-radius: {CARD_RADIUS}px;
    }}

    /* ── Buttons ──────────────────────────────────────────── */
    QPushButton {{
        background: {C.BG_ELEVATED};
        color: {C.TEXT};
        border: 1px solid {C.BORDER};
        border-radius: {BUTTON_RADIUS}px;
        padding: 8px 18px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background: {C.BG_HOVER};
        border-color: {C.PRIMARY_DIM};
    }}
    QPushButton:pressed {{
        background: {C.BG_ACTIVE};
    }}
    QPushButton#PrimaryBtn {{
        background: {C.PRIMARY};
        color: {C.TEXT_ON_PRIMARY};
        border: none;
        font-weight: 600;
    }}
    QPushButton#PrimaryBtn:hover {{
        background: {C.PRIMARY_DIM};
    }}
    QPushButton#DangerBtn {{
        background: {C.SECONDARY};
        color: #fff;
        border: none;
        font-weight: 600;
    }}
    QPushButton#DangerBtn:hover {{
        background: #e05555;
    }}
    QPushButton#DangerBtn:pressed {{
        background: #c94444;
    }}
    QPushButton#SuccessBtn {{
        background: {C.STATUS_OK};
        color: {C.TEXT_ON_PRIMARY};
        border: none;
        font-weight: 600;
    }}
    QPushButton#SuccessBtn:hover {{
        background: #6ed199;
    }}
    QPushButton#SuccessBtn:pressed {{
        background: #5ab885;
    }}

    /* ── Line Edits / Inputs ──────────────────────────────── */
    QLineEdit {{
        background: {C.BG_DARK};
        color: {C.TEXT};
        border: 1px solid {C.BORDER};
        border-radius: {INPUT_RADIUS}px;
        padding: 8px 12px;
        selection-background-color: {C.PRIMARY_DIM};
    }}
    QLineEdit:focus {{
        border-color: {C.PRIMARY};
    }}
    QLineEdit::placeholder {{
        color: {C.TEXT_MUTED};
    }}

    /* ── ComboBox ─────────────────────────────────────────── */
    QComboBox {{
        background: {C.BG_DARK};
        color: {C.TEXT};
        border: 1px solid {C.BORDER};
        border-radius: {INPUT_RADIUS}px;
        padding: 7px 12px;
        min-width: 120px;
    }}
    QComboBox:hover {{
        border-color: {C.PRIMARY_DIM};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 28px;
    }}
    QComboBox::down-arrow {{
        image: none;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 6px solid {C.TEXT_DIM};
        margin-right: 8px;
    }}
    QComboBox QAbstractItemView {{
        background: {C.BG_ELEVATED};
        color: {C.TEXT};
        border: 1px solid {C.BORDER};
        selection-background-color: {C.BG_HOVER};
        padding: 4px;
    }}

    /* ── ScrollArea ───────────────────────────────────────── */
    QScrollArea {{
        background: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: {C.SCROLL_BG};
        width: 8px;
        margin: 0;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical {{
        background: {C.SCROLL_HANDLE};
        min-height: 30px;
        border-radius: 4px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {C.SCROLL_HOVER};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    QScrollBar:horizontal {{
        background: {C.SCROLL_BG};
        height: 8px;
        border-radius: 4px;
    }}
    QScrollBar::handle:horizontal {{
        background: {C.SCROLL_HANDLE};
        min-width: 30px;
        border-radius: 4px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {C.SCROLL_HOVER};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0;
    }}

    /* ── TabWidget (unused for now, prepared) ─────────────── */
    QTabWidget::pane {{
        background: {C.BG_BASE};
        border: none;
    }}

    /* ── CheckBox ─────────────────────────────────────────── */
    QCheckBox {{
        spacing: 8px;
        color: {C.TEXT};
    }}
    QCheckBox::indicator {{
        width: 18px;
        height: 18px;
        border: 2px solid {C.BORDER};
        border-radius: 4px;
        background: {C.BG_DARK};
    }}
    QCheckBox::indicator:checked {{
        background: {C.PRIMARY};
        border-color: {C.PRIMARY};
    }}

    /* ── ToolTip ──────────────────────────────────────────── */
    QToolTip {{
        background: {C.BG_ELEVATED};
        color: {C.TEXT};
        border: 1px solid {C.BORDER};
        padding: 6px 10px;
        border-radius: 4px;
    }}

    /* ── Splitter ─────────────────────────────────────────── */
    QSplitter::handle {{
        background: {C.BORDER};
    }}
    QSplitter::handle:horizontal {{
        width: 2px;
    }}
    QSplitter::handle:vertical {{
        height: 2px;
    }}

    /* ── GroupBox ─────────────────────────────────────────── */
    QGroupBox {{
        background: {C.BG_SURFACE};
        border: 1px solid {C.BORDER};
        border-radius: {CARD_RADIUS}px;
        margin-top: 16px;
        padding: 20px 16px 12px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        padding: 4px 12px;
        color: {C.TEXT};
    }}

    /* ── ListWidget ───────────────────────────────────────── */
    QListWidget {{
        background: {C.BG_DARK};
        border: 1px solid {C.BORDER};
        border-radius: {INPUT_RADIUS}px;
        padding: 4px;
    }}
    QListWidget::item {{
        padding: 6px 10px;
        border-radius: 4px;
    }}
    QListWidget::item:hover {{
        background: {C.BG_HOVER};
    }}
    QListWidget::item:selected {{
        background: {C.PRIMARY_DIM};
        color: {C.TEXT_ON_PRIMARY};
    }}
    """
