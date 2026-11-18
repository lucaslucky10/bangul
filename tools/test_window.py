"""live_check.py가 쓰는 항상 위 테스트 창."""
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

TITLE = "BangulTestWindow"

if __name__ == "__main__":
    x, y, w, h = (int(v) for v in sys.argv[1:5]) if len(sys.argv) >= 5 else (300, 400, 600, 300)
    title = sys.argv[5] if len(sys.argv) >= 6 else TITLE
    app = QApplication([])
    win = QLabel("방울이 테스트 창\n(자동 점검이 끝나면 닫힙니다)")
    win.setAlignment(Qt.AlignCenter)
    win.setWindowTitle(title)
    win.setWindowFlag(Qt.WindowStaysOnTopHint)
    win.setGeometry(x, y, w, h)
    win.show()
    win.activateWindow()
    sys.exit(app.exec())
