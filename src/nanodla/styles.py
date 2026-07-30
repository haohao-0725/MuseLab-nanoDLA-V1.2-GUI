"""nanoDLA Studio 的 Qt stylesheet。"""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background: #0B1210;
    color: #D9E2DE;
    font-family: "Bahnschrift";
    font-size: 13px;
}
QFrame#topBar {
    background: #0E1815;
    border-bottom: 1px solid #20312B;
}
QLabel#brand {
    color: #F3F8F6;
    font-size: 21px;
    font-weight: 700;
    letter-spacing: 1px;
}
QLabel#brandMark {
    color: #4DE3A6;
    font-size: 12px;
    font-weight: 700;
    padding: 4px 8px;
    border: 1px solid #2C6D56;
    border-radius: 3px;
    background: #10231C;
}
QLabel#connectionPill {
    color: #81908B;
    font-size: 11px;
    font-weight: 700;
    padding: 7px 12px;
    border-radius: 4px;
    border: 1px solid #2A3934;
    background: #111B18;
}
QFrame#sidePanel {
    background: #0E1715;
    border-right: 1px solid #20312B;
}
QScrollArea#sideScroll, QWidget#sideScrollContent {
    background: #0E1715;
    border: none;
}
QScrollBar:vertical {
    background: #0B1210;
    width: 7px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2B4038;
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QFrame#actionBar {
    background: #0E1715;
    border-top: 1px solid #20312B;
}
QLabel#sectionTitle {
    color: #83918C;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
}
QLabel#hint {
    color: #65736F;
    font-size: 11px;
}
QLabel#captureInfo {
    color: #8BA89E;
    background: #101D19;
    border-left: 2px solid #3FB987;
    padding: 8px 10px;
    font-size: 11px;
}
QCheckBox {
    spacing: 10px;
    font-size: 14px;
    font-weight: 600;
    padding: 5px 0;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #3A4A45;
    border-radius: 3px;
    background: #0A100F;
}
QCheckBox::indicator:checked {
    background: #4DE3A6;
    border-color: #4DE3A6;
}
QPushButton#colorButton {
    min-width: 25px;
    max-width: 25px;
    min-height: 25px;
    max-height: 25px;
    border-radius: 4px;
}
QDoubleSpinBox, QComboBox {
    background: #09100F;
    border: 1px solid #2B3B35;
    border-radius: 4px;
    min-height: 32px;
    padding: 0 8px;
    selection-background-color: #2C6D56;
}
QDoubleSpinBox:focus, QComboBox:focus {
    border-color: #4DE3A6;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background: #101A17;
    border: 1px solid #2B3B35;
    selection-background-color: #235B47;
}
QPushButton#readButton {
    min-height: 48px;
    border-radius: 5px;
    border: 1px solid #315147;
    background: #14231E;
    color: #9AA7A2;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 1px;
}
QPushButton#readButton:hover {
    border-color: #4DE3A6;
    color: #D9E2DE;
}
QPushButton#readButton:checked {
    background: #4DE3A6;
    border-color: #4DE3A6;
    color: #07100C;
}
QPushButton#readButton:disabled {
    color: #43504C;
    background: #111815;
    border-color: #26332F;
}
QLabel#footerStatus {
    color: #71807B;
    font-size: 11px;
    padding: 0 6px;
}
QLabel#errorStatus {
    color: #FF7C86;
    font-size: 11px;
}
QLabel#recordStatus {
    color: #4DE3A6;
    font-size: 11px;
    font-weight: 700;
    padding: 0 6px;
}
QToolTip {
    background: #101A17;
    color: #E3ECE8;
    border: 1px solid #2D4039;
    padding: 5px;
}
"""
