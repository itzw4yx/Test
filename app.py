import os
import re
import sys
import json
import math
import random
import socket
import urllib.parse
import subprocess
import sqlite3
import traceback
import threading
from datetime import datetime
from io import BytesIO
import requests
import numpy as np
from PIL import Image, ImageEnhance, ImageOps, ImageFilter
from PIL.ImageQt import ImageQt
from PySide6.QtCore import (
    Qt, QThread, Signal, QSize, QPropertyAnimation, QEasingCurve,
    QTimer, QVariantAnimation, QUrl, QPointF, QRectF
)
from PySide6.QtGui import (
    QPixmap, QMovie, QPainter, QPen, QColor, QImage,
    QLinearGradient, QPainterPath, QFont
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QLineEdit, QFileDialog, QSpinBox,
    QCheckBox, QScrollArea, QGridLayout, QFrame, QComboBox,
    QStackedWidget, QGraphicsOpacityEffect, QSlider, QDialog,
    QGraphicsBlurEffect
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

Image.MAX_IMAGE_PIXELS = None
IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp'}
GIF_EXTS = {'.gif'}
VIDEO_EXTS = {'.mp4', '.webm', '.mov', '.mkv'}
MAX_RESULT_LIMIT = 150
MAX_SAFE_DIM = 4096

APP_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "PhotoFounder")
CRASH_DIR = os.path.join(APP_DATA_DIR, "crash")
os.makedirs(CRASH_DIR, exist_ok=True)

DB_PATH = os.path.join(APP_DATA_DIR, "media_index.db")
SETTINGS_PATH = os.path.join(APP_DATA_DIR, "settings.json")


def get_ext(filepath):
    if not filepath or "." not in os.path.basename(filepath):
        return ""
    return "." + os.path.basename(filepath).rsplit(".", 1)[-1].lower()
def log_crash(exc_type, exc_value, exc_tb):
    try:
        err_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        log_file = os.path.join(CRASH_DIR, f"crash_{stamp}.log")
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"[{stamp}] PHOTO FOUNDER CRASH REPORT\n{'='*50}\n{err_msg}\n")
    except Exception:
        pass


sys.excepthook = log_crash
threading.excepthook = lambda args: log_crash(args.exc_type, args.exc_value, args.exc_traceback)


def check_internet():
    for host in [("8.8.8.8", 53), ("1.1.1.1", 53)]:
        try:
            socket.create_connection(host, timeout=1.2)
            return True
        except OSError:
            continue
    return False


def reveal_in_explorer(filepath):
    try:
        norm_path = os.path.normpath(filepath)
        if os.path.exists(norm_path):
            if sys.platform == "win32":
                subprocess.run(['explorer', '/select,', norm_path])
            elif sys.platform == "darwin":
                subprocess.run(['open', '-R', norm_path])
            else:
                subprocess.run(['xdg-open', os.path.dirname(norm_path)])
    except Exception:
        pass
class CustomCheckBox(QCheckBox):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            "QCheckBox { color: #FAFAFA; font-size: 12px; spacing: 10px; background: transparent; border: none; }"
            "QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #3F3F46; background-color: #141417; }"
            "QCheckBox::indicator:hover { border: 1px solid #38BDF8; }"
            "QCheckBox::indicator:checked { background-color: #38BDF8; border: 1px solid #38BDF8; }"
        )

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            pen = QPen(QColor("#09090B"), 2.0)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            y_offset = (self.height() - 16) // 2
            painter.drawLine(QPointF(4.2, y_offset + 8.2), QPointF(7.0, y_offset + 11.5))
            painter.drawLine(QPointF(7.0, y_offset + 11.5), QPointF(12.8, y_offset + 5.0))
            painter.end()


class SpinnerOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._rotate)
        self.hide()

    def start(self):
        if self.parent():
            self.setGeometry(self.parent().rect())
        self.show()
        self.raise_()
        self.timer.start()

    def stop(self):
        self.timer.stop()
        self.hide()

    def _rotate(self):
        self.angle = (self.angle + 7) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        p.fillPath(path, QColor(18, 18, 22, 145))

        cx, cy = self.width() / 2.0, self.height() / 2.0
        radius = 22.0
        ring_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)

        p.setPen(QPen(QColor(255, 255, 255, 45), 4.0))
        p.drawEllipse(ring_rect)

        arc_pen = QPen(QColor("#38BDF8"), 4.0)
        arc_pen.setCapStyle(Qt.RoundCap)
        p.setPen(arc_pen)
        p.drawArc(ring_rect, int(-self.angle * 16), int(110 * 16))
        p.end()


class PageTransitionOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self._progress = 0.0
        self._angle = 0
        self._callback = None
        self._switched = False

        self.anim = QVariantAnimation(self)
        self.anim.setDuration(700)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(2.0)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._on_tick)
        self.anim.finished.connect(self._on_done)

        self.spin_timer = QTimer(self)
        self.spin_timer.setInterval(16)
        self.spin_timer.timeout.connect(self._rot)
        self.hide()

    def _rot(self):
        self._angle = (self._angle + 10) % 360
        self.update()

    def play(self, switch_callback):
        if self.anim.state() == QVariantAnimation.Running:
            switch_callback()
            return
        self._callback = switch_callback
        self._switched = False
        self._progress = 0.0
        if self.parent():
            self.setGeometry(self.parent().rect())
        self.raise_()
        self.show()
        self.spin_timer.start()
        self.anim.start()

    def _on_tick(self, val):
        self._progress = val
        if val >= 1.0 and not self._switched:
            self._switched = True
            if self._callback:
                self._callback()
        self.update()

    def _on_done(self):
        self.spin_timer.stop()
        self.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = float(self.width()), float(self.height())

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 12, 12)
        p.setClipPath(clip)

        tiles = 5
        tile_h = h / tiles

        for i in range(tiles):
            delay = i * 0.07
            if self._progress <= 1.0:
                local_t = max(0.0, min(1.0, (self._progress - delay) / (1.0 - delay)))
                tile_w = w * local_t
                x_pos = 0.0
            else:
                out_p = self._progress - 1.0
                local_t = max(0.0, min(1.0, (out_p - delay) / (1.0 - delay)))
                tile_w = w * (1.0 - local_t)
                x_pos = w - tile_w

            if tile_w > 0.5:
                grad = QLinearGradient(x_pos, 0, x_pos + tile_w, 0)
                grad.setColorAt(0.0, QColor("#0284C7"))
                grad.setColorAt(1.0, QColor("#38BDF8"))
                p.fillRect(QRectF(x_pos, i * tile_h, tile_w + 1.0, tile_h + 1.0), grad)

        if 0.65 <= self._progress <= 1.35:
            alpha = int(255 * (1.0 - abs(self._progress - 1.0) / 0.35))
            cx, cy = w / 2.0, h / 2.0
            r = 22.0
            ring_rect = QRectF(cx - r, cy - r, r * 2, r * 2)
            p.setPen(QPen(QColor(255, 255, 255, alpha // 3), 4.0, Qt.SolidLine, Qt.RoundCap))
            p.drawEllipse(ring_rect)
            p.setPen(QPen(QColor(255, 255, 255, alpha), 4.0, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring_rect, int(-self._angle * 16), int(115 * 16))

        p.end()
class AnimatedButton(QPushButton):
    def __init__(self, text, is_accent=False, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(38)
        self.is_accent = is_accent
        self._hover_val = 0.0
        self._shine_pos = -0.3

        self._loading = False
        self._loading_label = "Processing..."
        self._fill_ratio = 0.0
        self._wave_phase = 0.0
        self._bubbles = []

        self.hover_anim = QVariantAnimation(self)
        self.hover_anim.setDuration(240)
        self.hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.hover_anim.valueChanged.connect(self._on_hover_anim)

        self.shine_anim = QVariantAnimation(self)
        self.shine_anim.setDuration(520)
        self.shine_anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.shine_anim.valueChanged.connect(self._on_shine_anim)

        self.liquid_timer = QTimer(self)
        self.liquid_timer.setInterval(24)
        self.liquid_timer.timeout.connect(self._tick_liquid)

    def _on_hover_anim(self, val):
        self._hover_val = val
        self.update()

    def _on_shine_anim(self, val):
        self._shine_pos = val
        self.update()

    def _spawn_bubbles(self, count=14):
        w = max(self.width(), 220)
        h = max(self.height(), 38)
        placed = []
        for _ in range(count * 12):
            if len(placed) >= count:
                break
            r = random.uniform(2.2, 5.0)
            x = random.uniform(r + 6, w - r - 6)
            y = random.uniform(r + 4, h - r - 4)
            if all(math.hypot(x - b["x"], y - b["y"]) >= (r + b["r"] + 3.5) for b in placed):
                placed.append({"x": x, "y": y, "r": r, "v": random.uniform(0.45, 1.15)})
        return placed

    def set_liquid_progress(self, active, ratio=0.0, label="Indexing..."):
        self._loading = active
        self._loading_label = label
        self._fill_ratio = max(0.0, min(1.0, ratio))
        if active:
            if not self._bubbles:
                self._bubbles = self._spawn_bubbles(14)
            if not self.liquid_timer.isActive():
                self.liquid_timer.start()
        else:
            self.liquid_timer.stop()
            self._bubbles.clear()
        self.update()

    def _tick_liquid(self):
        self._wave_phase += 0.16
        w = max(self.width(), 220)
        h = max(self.height(), 38)
        for i, b in enumerate(self._bubbles):
            nx = b["x"] + math.sin(self._wave_phase + i) * 0.25
            ny = b["y"] - b["v"]
            r = b["r"]
            if ny < -r:
                ny = h + r
                nx = random.uniform(r + 6, w - r - 6)
            collision = any(
                i != j and math.hypot(nx - o["x"], ny - o["y"]) < (r + o["r"] + 3.0)
                for j, o in enumerate(self._bubbles)
            )
            if not collision:
                b["x"], b["y"] = nx, ny
            else:
                b["y"] = max(ny, b["y"] - 0.15)
        self.update()

    def enterEvent(self, event):
        if self.isEnabled() and not self._loading:
            self.hover_anim.stop()
            self.hover_anim.setStartValue(self._hover_val)
            self.hover_anim.setEndValue(1.0)
            self.hover_anim.start()

            self.shine_anim.stop()
            self.shine_anim.setStartValue(-0.3)
            self.shine_anim.setEndValue(1.3)
            self.shine_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.isEnabled() and not self._loading:
            self.hover_anim.stop()
            self.hover_anim.setStartValue(self._hover_val)
            self.hover_anim.setEndValue(0.0)
            self.hover_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        w, h = rect.width(), rect.height()

        btn_clip = QPainterPath()
        btn_clip.addRoundedRect(rect, 7, 7)
        p.setClipPath(btn_clip)

        if self._loading:
            p.fillRect(rect, QColor("#121215"))
            water_top = h * (1.0 - self._fill_ratio)

            wave_path = QPainterPath()
            wave_path.moveTo(0, h + 2)
            wave_path.lineTo(0, water_top)
            for x in range(0, int(w) + 6, 4):
                y = water_top + math.sin((x * 0.045) + self._wave_phase) * 3.0
                wave_path.lineTo(x, y)
            wave_path.lineTo(w + 2, h + 2)
            wave_path.closeSubpath()

            liq_grad = QLinearGradient(0, water_top, 0, h)
            liq_grad.setColorAt(0.0, QColor("#38BDF8"))
            liq_grad.setColorAt(1.0, QColor("#0284C7"))
            p.fillPath(wave_path, liq_grad)

            water_clip = btn_clip.intersected(wave_path)
            p.setClipPath(water_clip)
            p.setPen(Qt.NoPen)
            for b in self._bubbles:
                if b["y"] - b["r"] >= water_top + 2.0:
                    p.setBrush(QColor(255, 255, 255, 115))
                    p.drawEllipse(QPointF(b["x"], b["y"]), b["r"], b["r"])

            p.setClipping(False)
            p.setPen(QPen(QColor("#38BDF8"), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(btn_clip)

            p.setPen(QColor("#FFFFFF"))
            font = self.font()
            font.setWeight(QFont.Bold)
            font.setPixelSize(12)
            p.setFont(font)
            p.drawText(rect, Qt.AlignCenter, f"{self._loading_label} {int(self._fill_ratio * 100)}%")
            p.end()
            return

        if not self.isEnabled():
            p.fillRect(rect, QColor("#121215"))
        elif self.is_accent:
            c1, c2 = QColor("#38BDF8"), QColor("#7DD3FC")
            r = int(c1.red() + (c2.red() - c1.red()) * self._hover_val)
            g = int(c1.green() + (c2.green() - c1.green()) * self._hover_val)
            b = int(c1.blue() + (c2.blue() - c1.blue()) * self._hover_val)
            p.fillRect(rect, QColor(r, g, b))
        else:
            v = int(24 + 18 * self._hover_val)
            p.fillRect(rect, QColor(v, v, v + 3))

        if self.isEnabled() and -0.2 < self._shine_pos < 1.2:
            sx = self._shine_pos * w
            shine_grad = QLinearGradient(sx - 45, 0, sx + 45, h)
            shine_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
            shine_grad.setColorAt(0.5, QColor(255, 255, 255, 65 if not self.is_accent else 110))
            shine_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(rect, shine_grad)

        p.setClipping(False)
        b_col = QColor("#1F1F23") if not self.isEnabled() else (QColor("#38BDF8") if (self.is_accent or self._hover_val > 0.3) else QColor("#27272A"))
        p.setPen(QPen(b_col, 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(btn_clip)

        txt_col = QColor("#52525B") if not self.isEnabled() else (QColor("#09090B") if self.is_accent else QColor("#FAFAFA"))
        p.setPen(txt_col)
        font = self.font()
        font.setWeight(QFont.DemiBold)
        font.setPixelSize(12)
        p.setFont(font)
        p.drawText(rect, Qt.AlignCenter, self.text())
        p.end()
class StreamResolverWorker(QThread):
    resolved = Signal(str, str, object)

    def __init__(self, yt_url):
        super().__init__()
        self.yt_url = yt_url

    def run(self):
        stream_url, title, thumb_pix = "", "YouTube Video", None
        try:
            cmd = [
                sys.executable, '-m', 'yt_dlp',
                '--extractor-args', 'youtube:player_client=android',
                '-f', '18/best[ext=mp4]/best',
                '--dump-single-json', '--no-warnings', self.yt_url
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if res.stdout.strip():
                data = json.loads(res.stdout.strip())
                stream_url = data.get("url", "")
                title = data.get("title", "YouTube Video")
                thumb_url = data.get("thumbnail", "")
                if thumb_url:
                    img_bytes = requests.get(thumb_url, timeout=6).content
                    qimg = QImage.fromData(img_bytes)
                    if not qimg.isNull():
                        thumb_pix = QPixmap.fromImage(qimg)
        except Exception:
            pass
        self.resolved.emit(stream_url, title, thumb_pix)


class VideoPlayerModal(QDialog):
    def __init__(self, video_url, is_local=False, parent=None):
        super().__init__(parent)
        self.video_url = video_url
        self.is_local = is_local
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(820, 565)
        self.drag_pos = None

        self.blur_effect = QGraphicsBlurEffect()
        self.blur_effect.setBlurRadius(12)
        if parent:
            parent.setGraphicsEffect(self.blur_effect)

        container = QFrame(self)
        container.setObjectName("VidModal")
        container.setStyleSheet(
            "QFrame#VidModal { background-color: rgba(9, 9, 11, 246); border: 1px solid #27272A; border-radius: 12px; }"
            "QLabel { color: #FAFAFA; font-family: 'Segoe UI', sans-serif; }"
        )
        main_l = QVBoxLayout(self)
        main_l.setContentsMargins(0, 0, 0, 0)
        main_l.addWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 38, 14, 14)
        layout.setSpacing(12)

        self.btn_close = QPushButton("✕", container)
        self.btn_close.setGeometry(784, 6, 30, 28)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #A1A1AA; border: none; font-size: 15px; font-weight: bold; border-radius: 6px; }"
            "QPushButton:hover { background-color: #FAFAFA; color: #09090B; }"
        )
        self.btn_close.clicked.connect(self.close)
        self.btn_close.raise_()

        self.video_wrapper = QFrame()
        self.video_wrapper.setFixedSize(792, 446)
        self.video_wrapper.setStyleSheet("QFrame { background-color: #050507; border-radius: 10px; border: 1px solid #1F1F23; }")

        self.thumb_bg = QLabel(self.video_wrapper)
        self.thumb_bg.setGeometry(0, 0, 792, 446)
        self.thumb_bg.setAlignment(Qt.AlignCenter)
        self.thumb_bg.setStyleSheet("background: transparent; border: none;")

        self.video_widget = QVideoWidget(self.video_wrapper)
        self.video_widget.setGeometry(0, 0, 792, 446)

        self.btn_center_play = QPushButton("⏸", self.video_wrapper)
        self.btn_center_play.setGeometry(364, 191, 64, 64)
        self.btn_center_play.setCursor(Qt.PointingHandCursor)
        self.btn_center_play.setStyleSheet(
            "QPushButton { background-color: rgba(9, 9, 11, 185); color: #FAFAFA; border: 1px solid rgba(56, 189, 248, 180); border-radius: 32px; font-size: 22px; }"
            "QPushButton:hover { background-color: #38BDF8; color: #09090B; }"
        )
        self.btn_center_play.clicked.connect(self.toggle_play)

        self.play_opacity = QGraphicsOpacityEffect(self.btn_center_play)
        self.play_opacity.setOpacity(0.0)
        self.btn_center_play.setGraphicsEffect(self.play_opacity)
        self.play_fade = QPropertyAnimation(self.play_opacity, b"opacity")
        self.play_fade.setDuration(220)
        self.btn_center_play.raise_()

        self.video_wrapper.installEventFilter(self)
        self.video_widget.installEventFilter(self)

        layout.addWidget(self.video_wrapper)

        controls = QHBoxLayout()
        self.lbl_title = QLabel("Loading video stream...")
        self.lbl_title.setStyleSheet("font-size: 12px; font-weight: 600; color: #FAFAFA; border: none;")
        self.lbl_title.setMaximumWidth(430)
        controls.addWidget(self.lbl_title)
        controls.addStretch()

        self.combo_qual = QComboBox()
        self.combo_qual.addItems(["Best Quality (MP4)", "1080p Full HD", "720p HD", "480p SD"])
        self.combo_qual.setStyleSheet("background-color: #121215; color: #FAFAFA; border: 1px solid #27272A; border-radius: 6px; padding: 6px;")
        controls.addWidget(self.combo_qual)

        self.btn_dl = AnimatedButton("Download Video", is_accent=True)
        self.btn_dl.clicked.connect(self.download_video)
        controls.addWidget(self.btn_dl)

        layout.addLayout(controls)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_widget)

        if is_local:
            self.lbl_title.setText(os.path.basename(video_url))
            self.combo_qual.setVisible(False)
            self.btn_dl.setText("Locate File")
            self.player.setSource(QUrl.fromLocalFile(video_url))
            self.player.play()
        else:
            self.resolver = StreamResolverWorker(video_url)
            self.resolver.resolved.connect(self.on_stream_ready)
            self.resolver.start()

    def eventFilter(self, obj, event):
        if hasattr(self, "video_widget") and obj in (self.video_wrapper, self.video_widget):
            if event.type() == event.Type.Enter:
                self.btn_center_play.raise_()
                self.play_fade.stop()
                self.play_fade.setStartValue(self.play_opacity.opacity())
                self.play_fade.setEndValue(1.0)
                self.play_fade.start()
            elif event.type() == event.Type.Leave:
                self.play_fade.stop()
                self.play_fade.setStartValue(self.play_opacity.opacity())
                self.play_fade.setEndValue(0.0)
                self.play_fade.start()
        return super().eventFilter(obj, event)

    def on_stream_ready(self, stream_url, title, thumb_pix):
        self.lbl_title.setText(title)
        if thumb_pix is not None:
            self.thumb_bg.setPixmap(thumb_pix.scaled(792, 446, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if stream_url:
            self.video_widget.show()
            self.btn_center_play.raise_()
            self.player.setSource(QUrl(stream_url))
            self.player.play()
            self.btn_center_play.setText("⏸")
        else:
            self.video_widget.hide()
            self.lbl_title.setText(f"{title} (Ready to download)")
            self.btn_center_play.setText("▶")

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.btn_center_play.setText("▶")
        else:
            self.player.play()
            self.btn_center_play.setText("⏸")

    def download_video(self):
        if self.is_local:
            reveal_in_explorer(self.video_url)
            return
        save_path, _ = QFileDialog.getSaveFileName(self, "Save Video", "youtube_video.mp4", "MP4 Video (*.mp4)")
        if not save_path:
            return
        q_idx = self.combo_qual.currentIndex()
        fmt = [
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080]",
            "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720]",
            "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480]"
        ][q_idx]
        self.lbl_title.setText("Downloading in background...")
        subprocess.Popen([sys.executable, '-m', 'yt_dlp', '-f', fmt, '--merge-output-format', 'mp4', '-o', save_path, self.video_url])

    def closeEvent(self, event):
        self.player.stop()
        if self.parent():
            self.parent().setGraphicsEffect(None)
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 38:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None
class AIEngine:
    def __init__(self):
        self.model = None
        self.init_db()

    def init_db(self):
        conn = sqlite3.connect(DB_PATH, timeout=30.0)
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS media ("
            "path TEXT PRIMARY KEY, folder TEXT, ext TEXT, "
            "width INTEGER, height INTEGER, embedding BLOB)"
        )
        conn.commit()
        conn.close()

    def load_model(self):
        if self.model is None:
            from sentence_transformers import SentenceTransformer
            if os.path.isdir("./local_model"):
                os.environ["HF_HUB_OFFLINE"] = "1"
                os.environ["TRANSFORMERS_OFFLINE"] = "1"
                self.model = SentenceTransformer('./local_model', local_files_only=True)
            else:
                self.model = SentenceTransformer('clip-ViT-B-32')

    def encode_text(self, query):
        self.load_model()
        vec = self.model.encode(query)
        return vec / np.linalg.norm(vec)


class OfflineSearchWorker(QThread):
    done = Signal(list, str)

    def __init__(self, folder, query_text, allowed_exts, min_pixels, aspect_mode, limit, engine):
        super().__init__()
        self.folder = folder
        self.query_text = query_text
        self.allowed_exts = allowed_exts
        self.min_pixels = min_pixels
        self.aspect_mode = aspect_mode
        self.limit = limit
        self.engine = engine

    def run(self):
        try:
            conn = sqlite3.connect(DB_PATH, timeout=30.0)
            cur = conn.cursor()
            cur.execute("SELECT path, ext, width, height, embedding FROM media WHERE folder = ?", (self.folder,))
            rows = cur.fetchall()
            conn.close()

            if not rows:
                self.done.emit([], "No indexed files. Click 'Quick Index' first.")
                return

            filtered = []
            for path, ext, w, h, emb in rows:
                if ext not in self.allowed_exts or not os.path.exists(path):
                    continue
                if self.min_pixels > 0 and (w * h) < self.min_pixels:
                    continue
                if self.aspect_mode == "PFP" and h > 0 and not (0.75 <= (w / h) <= 1.35):
                    continue
                if self.aspect_mode == "BANNER" and h > 0 and not ((w / h) >= 1.65):
                    continue
                filtered.append((path, w, h, emb))

            if not filtered:
                self.done.emit([], "No matching files found.")
                return

            if self.query_text:
                q_vec = self.engine.encode_text(self.query_text)
                scored = []
                for path, w, h, emb in filtered:
                    if emb is not None:
                        img_vec = np.frombuffer(emb, dtype=np.float32)
                        score = float(np.dot(q_vec, img_vec))
                        scored.append((score, path, w, h))
                scored.sort(key=lambda x: x[0], reverse=True)
                final_items = [(p, w, h) for _, p, w, h in scored[:self.limit]] if scored else [(p, w, h) for p, w, h, _ in filtered[:self.limit]]
            else:
                random.shuffle(filtered)
                final_items = [(p, w, h) for p, w, h, _ in filtered[:self.limit]]

            self.done.emit(final_items, f"{len(final_items)} results found.")
        except Exception as e:
            log_crash(*sys.exc_info())
            self.done.emit([], f"Search error: {str(e)[:40]}")

class OnlineSearchWorker(QThread):
    result_ready = Signal(list)
    error = Signal(str)

    def __init__(self, query, custom_site, limit, want_video):
        super().__init__()
        self.query = query.strip()
        self.custom_site = custom_site.strip().lower()
        self.limit = limit
        self.want_video = want_video

    def run(self):
        try:
            items = []
            q = self.query if self.query else "aesthetic dark wallpaper"
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            }
            if (
                "youtube.com" in self.custom_site
                or "youtu.be" in self.custom_site
                or self.want_video
            ):
                cmd = [
                    sys.executable,
                    "-m",
                    "yt_dlp",
                    f"ytsearch{self.limit}:{q}",
                    "--dump-json",
                    "--flat-playlist",
                    "--no-warnings",
                ]
                res = subprocess.run(
                    cmd, capture_output=True, text=True, timeout=25
                )
                for line in res.stdout.strip().splitlines():
                    try:
                        data = json.loads(line)
                        vid_id = data.get("id")
                        vid_url = (
                            f"https://www.youtube.com/watch?v={vid_id}"
                            if vid_id
                            else data.get("url")
                        )
                        thumb = (
                            f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
                            if vid_id
                            else ""
                        )
                        if vid_url and thumb:
                            img_data = requests.get(thumb, timeout=5).content
                            qimg = QImage.fromData(img_data)
                            if not qimg.isNull():
                                pix = QPixmap.fromImage(qimg)
                                items.append((vid_url, 1280, 720, pix, True))
                    except Exception:
                        continue
            else:
                clean_site = (
                    self.custom_site.replace("https://", "")
                    .replace("http://", "")
                    .strip("/")
                )
                search_q = (
                    f"site:{clean_site} {q}"
                    if (clean_site and clean_site != "google.com")
                    else q
                )
                candidate_urls = []
                try:
                    from duckduckgo_search import DDGS

                    with DDGS() as ddgs:
                        for r in ddgs.images(
                            search_q, max_results=self.limit * 2
                        ):
                            u = r.get("image")
                            if u:
                                candidate_urls.append(u)
                except Exception:
                    pass
                if not candidate_urls:
                    params = urllib.parse.urlencode(
                        {
                            "q": search_q,
                            "first": "0",
                            "count": str(self.limit * 4),
                        }
                    )
                    resp = requests.get(
                        f"https://www.bing.com/images/search?{params}",
                        headers=headers,
                        timeout=10,
                    )
                    candidate_urls = re.findall(
                        r"murl&quot;:&quot;(https?://[^&]+?\.(?:jpg|jpeg|png|webp))&quot;",
                        resp.text,
                        re.IGNORECASE,
                    )
                seen = set()
                for img_url in candidate_urls:
                    if img_url in seen:
                        continue
                    seen.add(img_url)
                    try:
                        r_img = requests.get(img_url, timeout=4, headers=headers)
                        if r_img.status_code == 200:
                            qimg = QImage.fromData(r_img.content)
                            if not qimg.isNull() and qimg.width() >= 150:
                                pix = QPixmap.fromImage(qimg)
                                items.append(
                                    (
                                        img_url,
                                        pix.width(),
                                        pix.height(),
                                        pix,
                                        False,
                                    )
                                )
                    except Exception:
                        continue
                    if len(items) >= self.limit:
                        break
            self.result_ready.emit(items)
        except Exception as e:
            log_crash(*sys.exc_info())
            self.error.emit(f"Search error: {str(e)[:45]}")

class IndexerWorker(QThread):
    progress = Signal(str, float)
    finished = Signal(int, str)

    def __init__(self, folder, engine):
        super().__init__()
        self.folder = os.path.normpath(folder)
        self.engine = engine
        self._running = True

    def run(self):
        added_count = 0
        try:
            self.progress.emit("Loading Local AI...", 0.05)
            self.engine.load_model()

            conn = sqlite3.connect(DB_PATH, timeout=30.0)
            cur = conn.cursor()
            cur.execute("SELECT path FROM media WHERE folder = ?", (self.folder,))
            existing = {row[0] for row in cur.fetchall()}

            to_process = []
            for root, _, files in os.walk(self.folder):
                for f in files:
                    ext = get_ext(f)
                    if ext in IMAGE_EXTS | GIF_EXTS | VIDEO_EXTS:
                        full_path = os.path.normpath(os.path.join(root, f))
                        if full_path not in existing:
                            to_process.append((full_path, ext))

            total = len(to_process)
            if total == 0:
                cur.execute("SELECT COUNT(*) FROM media WHERE folder = ?", (self.folder,))
                count_row = cur.fetchone()
                total_in_db = count_row[0] if count_row else 0
                conn.close()
                msg = f"Ready ({total_in_db} files indexed)." if total_in_db > 0 else "No supported media files found."
                self.finished.emit(total_in_db, msg)
                return

            batch_imgs = []
            batch_meta = []

            for idx, (path, ext) in enumerate(to_process):
                if not self._running:
                    break
                w, h = 0, 0
                img_obj = None
                if ext in IMAGE_EXTS | GIF_EXTS:
                    try:
                        with Image.open(path) as im:
                            w, h = im.size
                            thumb = im.convert("RGB")
                            thumb.thumbnail((256, 256), Image.Resampling.BILINEAR)
                            img_obj = thumb
                    except Exception:
                        continue

                if img_obj is not None:
                    batch_imgs.append(img_obj)
                    batch_meta.append((path, self.folder, ext, w, h))
                else:
                    cur.execute("INSERT OR REPLACE INTO media VALUES (?, ?, ?, ?, ?, ?)", (path, self.folder, ext, 1920, 1080, None))
                    added_count += 1

                if len(batch_imgs) >= 32 or idx == total - 1:
                    if batch_imgs:
                        vecs = self.engine.model.encode(batch_imgs)
                        for meta, vec in zip(batch_meta, vecs):
                            norm_vec = (vec / np.linalg.norm(vec)).astype(np.float32).tobytes()
                            cur.execute("INSERT OR REPLACE INTO media VALUES (?, ?, ?, ?, ?, ?)", (*meta, norm_vec))
                            added_count += 1
                        batch_imgs.clear()
                        batch_meta.clear()
                    conn.commit()
                    ratio = (idx + 1) / total
                    self.progress.emit(f"Indexing: {idx + 1} / {total}", ratio)

            conn.close()
            self.finished.emit(added_count, f"Indexed {added_count} files successfully.")
        except Exception as e:
            log_crash(*sys.exc_info())
            self.finished.emit(0, f"Index error: {str(e)[:35]}")

    def stop(self):
        self._running = False


class RemoveBgWorker(QThread):
    progress = Signal(float)
    done = Signal(object, str)

    def __init__(self, pil_img):
        super().__init__()
        self.pil_img = pil_img

    def run(self):
        try:
            self.progress.emit(0.15)
            from rembg import remove, new_session
            self.progress.emit(0.45)
            session = new_session("u2net")
            self.progress.emit(0.75)
            orig_w, orig_h = self.pil_img.size
            work_img = self.pil_img.convert("RGB")
            if max(orig_w, orig_h) > 2048:
                scale = 2048.0 / max(orig_w, orig_h)
                work_img = work_img.resize((int(orig_w * scale), int(orig_h * scale)), Image.Resampling.LANCZOS)
            out = remove(work_img, session=session).convert("RGBA")
            if out.size != (orig_w, orig_h):
                alpha = out.split()[-1].resize((orig_w, orig_h), Image.Resampling.LANCZOS)
                r, g, b = self.pil_img.convert("RGB").split()
                out = Image.merge("RGBA", (r, g, b, alpha))
            self.progress.emit(1.0)
            self.done.emit(out, "Background removed.")
        except Exception as e:
            log_crash(*sys.exc_info())
            self.done.emit(None, f"BG Remove error: {str(e)[:35]}")


class UpscaleWorker(QThread):
    done = Signal(object, int)

    def __init__(self, pil_img, factor):
        super().__init__()
        self.pil_img = pil_img
        self.factor = factor

    def run(self):
        try:
            w, h = self.pil_img.size
            new_w = min(MAX_SAFE_DIM, w * self.factor)
            new_h = min(MAX_SAFE_DIM, h * self.factor)
            upscaled = self.pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
            rgb = upscaled.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.2, percent=130, threshold=2))
            r, g, b = rgb.split()
            a = upscaled.split()[-1]
            res = Image.merge("RGBA", (r, g, b, a))
            self.done.emit(res, self.factor)
        except Exception:
            log_crash(*sys.exc_info())
            self.done.emit(None, self.factor)
class PhotoEditorPage(QWidget):
    back_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.orig_image = None
        self.current_image = None
        self.bg_worker = None
        self.up_worker = None
        self.init_ui()

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        tools = QFrame()
        tools.setFixedWidth(285)
        tools.setStyleSheet("QFrame { background-color: rgba(16, 16, 20, 210); border: 1px solid #27272A; border-radius: 8px; }")
        t_lay = QVBoxLayout(tools)
        t_lay.setContentsMargins(16, 16, 16, 16)
        t_lay.setSpacing(10)

        btn_back = AnimatedButton("← Back to Search")
        btn_back.clicked.connect(self.back_clicked.emit)
        t_lay.addWidget(btn_back)

        lbl_t = QLabel("AI & Studio Tools")
        lbl_t.setStyleSheet("font-size: 13px; font-weight: 700; color: #FAFAFA; border: none; background: transparent;")
        t_lay.addWidget(lbl_t)

        self.btn_rembg = AnimatedButton("AI Remove Background", is_accent=True)
        self.btn_rembg.clicked.connect(self.run_remove_bg)
        t_lay.addWidget(self.btn_rembg)

        up_row = QHBoxLayout()
        self.btn_up2 = AnimatedButton("Upscale 2x")
        self.btn_up2.clicked.connect(lambda: self.run_upscale(2))
        self.btn_up4 = AnimatedButton("Upscale 4x")
        self.btn_up4.clicked.connect(lambda: self.run_upscale(4))
        up_row.addWidget(self.btn_up2)
        up_row.addWidget(self.btn_up4)
        t_lay.addLayout(up_row)

        t_lay.addWidget(self.lbl("Brightness"))
        self.slider_bright = QSlider(Qt.Horizontal)
        self.slider_bright.setRange(20, 200)
        self.slider_bright.setValue(100)
        self.slider_bright.valueChanged.connect(self.apply_filters)
        t_lay.addWidget(self.slider_bright)

        t_lay.addWidget(self.lbl("Contrast"))
        self.slider_contrast = QSlider(Qt.Horizontal)
        self.slider_contrast.setRange(20, 200)
        self.slider_contrast.setValue(100)
        self.slider_contrast.valueChanged.connect(self.apply_filters)
        t_lay.addWidget(self.slider_contrast)

        row_ops = QHBoxLayout()
        btn_rot = AnimatedButton("Rotate 90°")
        btn_rot.clicked.connect(self.rotate_img)
        btn_gray = AnimatedButton("B&W")
        btn_gray.clicked.connect(self.grayscale_img)
        row_ops.addWidget(btn_rot)
        row_ops.addWidget(btn_gray)
        t_lay.addLayout(row_ops)

        btn_reset = AnimatedButton("Reset Original")
        btn_reset.clicked.connect(self.reset_img)
        t_lay.addWidget(btn_reset)

        t_lay.addStretch()

        self.lbl_dim = QLabel("Resolution: -")
        self.lbl_dim.setStyleSheet("color: #38BDF8; font-size: 11px; font-weight: 600; border: none; background: transparent;")
        t_lay.addWidget(self.lbl_dim)

        self.ed_status = QLabel("Ready to edit.")
        self.ed_status.setStyleSheet("color: #A1A1AA; font-size: 11px; border: none; background: transparent;")
        t_lay.addWidget(self.ed_status)

        btn_export = AnimatedButton("Export High Quality PNG", is_accent=True)
        btn_export.clicked.connect(self.export_img)
        t_lay.addWidget(btn_export)

        layout.addWidget(tools)

        self.canvas_box = QFrame()
        self.canvas_box.setStyleSheet("QFrame { background-color: rgba(12, 12, 15, 200); border: 1px solid #27272A; border-radius: 8px; }")
        c_lay = QVBoxLayout(self.canvas_box)
        self.canvas = QLabel()
        self.canvas.setAlignment(Qt.AlignCenter)
        self.canvas.setStyleSheet("border: none; background: transparent;")
        c_lay.addWidget(self.canvas)

        self.spinner = SpinnerOverlay(self.canvas_box)
        layout.addWidget(self.canvas_box)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.spinner.isVisible():
            self.spinner.setGeometry(self.canvas_box.rect())

    def lbl(self, txt):
        l = QLabel(txt)
        l.setStyleSheet("color: #A1A1AA; font-size: 11px; border: none; background: transparent;")
        return l

    def load_source(self, source, is_url=False):
        try:
            if is_url:
                data = requests.get(source, timeout=10).content
                self.orig_image = Image.open(BytesIO(data)).convert("RGBA")
            else:
                self.orig_image = Image.open(source).convert("RGBA")
            self.reset_img()
        except Exception:
            self.ed_status.setText("Failed to load image.")

    def reset_img(self):
        if self.orig_image:
            self.current_image = self.orig_image.copy()
            self.slider_bright.setValue(100)
            self.slider_contrast.setValue(100)
            self.update_canvas()
            self.ed_status.setText("Original loaded.")

    def run_upscale(self, factor):
        if not self.current_image:
            return
        self.btn_up2.setEnabled(False)
        self.btn_up4.setEnabled(False)
        self.ed_status.setText(f"Upscaling {factor}x...")
        self.spinner.start()
        self.up_worker = UpscaleWorker(self.current_image, factor)
        self.up_worker.done.connect(self.on_upscale_done)
        self.up_worker.start()

    def on_upscale_done(self, res, factor):
        self.spinner.stop()
        self.btn_up2.setEnabled(True)
        self.btn_up4.setEnabled(True)
        if res is not None:
            self.orig_image = res
            self.current_image = res.copy()
            self.update_canvas()
            w, h = res.size
            self.ed_status.setText(f"Upscaled {factor}x ({w}x{h})")
        else:
            self.ed_status.setText("Upscale failed.")

    def apply_filters(self):
        if not self.orig_image:
            return
        img = self.orig_image.copy()
        b_val = self.slider_bright.value() / 100.0
        c_val = self.slider_contrast.value() / 100.0
        rgb = img.convert("RGB")
        rgb = ImageEnhance.Brightness(rgb).enhance(b_val)
        rgb = ImageEnhance.Contrast(rgb).enhance(c_val)
        r, g, b = rgb.split()
        a = img.split()[-1]
        self.current_image = Image.merge("RGBA", (r, g, b, a))
        self.update_canvas()

    def rotate_img(self):
        if self.current_image:
            self.orig_image = self.orig_image.rotate(-90, expand=True)
            self.apply_filters()

    def grayscale_img(self):
        if self.current_image:
            gray = ImageOps.grayscale(self.current_image.convert("RGB")).convert("RGB")
            r, g, b = gray.split()
            a = self.current_image.split()[-1]
            self.current_image = Image.merge("RGBA", (r, g, b, a))
            self.update_canvas()

    def run_remove_bg(self):
        if not self.current_image:
            return
        self.btn_rembg.setEnabled(False)
        self.btn_rembg.set_liquid_progress(True, 0.1, "Removing BG...")
        self.ed_status.setText("AI removing background...")
        self.bg_worker = RemoveBgWorker(self.current_image)
        self.bg_worker.progress.connect(lambda r: self.btn_rembg.set_liquid_progress(True, r, "Removing BG..."))
        self.bg_worker.done.connect(self.on_bg_removed)
        self.bg_worker.start()

    def on_bg_removed(self, res, msg):
        self.btn_rembg.setEnabled(True)
        self.btn_rembg.set_liquid_progress(False, 0.0)
        if res is not None:
            self.orig_image = res
            self.current_image = res.copy()
            self.update_canvas()
        self.ed_status.setText(msg)

    def update_canvas(self):
        if not self.current_image:
            return
        w, h = self.current_image.size
        self.lbl_dim.setText(f"Resolution: {w} x {h} px")
        qim = ImageQt(self.current_image)
        pix = QPixmap.fromImage(qim)
        self.canvas.setPixmap(pix.scaled(740, 580, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def export_img(self):
        if not self.current_image:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export PNG", "edited_photo.png", "PNG Image (*.png)")
        if path:
            self.current_image.save(path, "PNG", optimize=True)
            reveal_in_explorer(path)
class MediaCard(QFrame):
    edit_requested = Signal(str, bool)
    video_requested = Signal(str, bool)

    def __init__(self, source, width, height, card_w, card_h, is_url=False, pixmap=None, is_video=False, parent=None):
        super().__init__(parent)
        self.source = source
        self.img_w = width
        self.img_h = height
        self.is_url = is_url
        self.is_video = is_video
        self.pixmap_cache = pixmap
        self.ext = get_ext(source) if not is_url else ".jpg"

        self.setFixedSize(card_w, card_h)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            "MediaCard { background-color: rgba(20, 20, 24, 210); border: 1px solid #27272A; border-radius: 8px; }"
            "MediaCard:hover { border: 1px solid #38BDF8; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background-color: #09090B; border-radius: 4px; border: none;")
        self.preview.setFixedSize(card_w - 12, card_h - 46)
        layout.addWidget(self.preview)

        info_bar = QHBoxLayout()
        info_bar.setContentsMargins(2, 0, 2, 0)
        info_bar.setSpacing(4)

        res_text = "VIDEO" if is_video else (f"{width}x{height}" if width > 0 else self.ext.upper())
        lbl_res = QLabel(res_text)
        lbl_res.setStyleSheet("color: #A1A1AA; font-size: 10px; border: none; background: transparent;")
        info_bar.addWidget(lbl_res)
        info_bar.addStretch()

        if not is_video and self.ext not in VIDEO_EXTS:
            btn_edit = QPushButton("Edit")
            btn_edit.setCursor(Qt.PointingHandCursor)
            btn_edit.setFixedSize(40, 22)
            btn_edit.setStyleSheet(
                "QPushButton { background-color: #18181B; color: #38BDF8; border: 1px solid #27272A; border-radius: 4px; font-size: 10px; font-weight: 600; }"
                "QPushButton:hover { background-color: #38BDF8; color: #09090B; }"
            )
            btn_edit.clicked.connect(lambda: self.edit_requested.emit(self.source, self.is_url))
            info_bar.addWidget(btn_edit)

        btn_open = QPushButton("Watch" if (is_video or self.ext in VIDEO_EXTS) else ("Save" if is_url else "Found"))
        btn_open.setCursor(Qt.PointingHandCursor)
        btn_open.setFixedSize(50, 22)
        btn_open.setStyleSheet(
            "QPushButton { background-color: #27272A; color: #FAFAFA; border-radius: 4px; font-size: 10px; font-weight: 600; border: none; }"
            "QPushButton:hover { background-color: #38BDF8; color: #09090B; }"
        )
        btn_open.clicked.connect(self.quick_action)
        info_bar.addWidget(btn_open)
        layout.addLayout(info_bar)
        self.load_media()

    def load_media(self):
        tw, th = self.preview.width(), self.preview.height()
        if self.is_url and self.pixmap_cache is not None:
            self.preview.setPixmap(
                self.pixmap_cache.scaled(
                    tw, th, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
        elif self.ext in IMAGE_EXTS:
            pix = QPixmap(self.source)
            if not pix.isNull():
                self.preview.setPixmap(
                    pix.scaled(
                        tw, th, Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                )
        elif self.ext in GIF_EXTS:
            self.movie = QMovie(self.source)
            self.movie.setScaledSize(QSize(tw, th))
            self.preview.setMovie(self.movie)
            self.movie.start()
        elif self.ext in VIDEO_EXTS:
            self.preview.setText(f"LOCAL VIDEO\n{self.ext.upper()}")
            self.preview.setStyleSheet(
                "background-color: #09090B; color: #38BDF8; font-weight: bold; font-size: 12px; border: none;"
            )

    def quick_action(self):
        if self.is_video or self.ext in VIDEO_EXTS:
            self.video_requested.emit(self.source, not self.is_url)
        elif self.is_url:
            save_path, _ = QFileDialog.getSaveFileName(
                self, "Save HQ Image", "image_hq.png", "PNG (*.png);;JPG (*.jpg)"
            )
            if save_path:
                try:
                    data = requests.get(self.source, timeout=10).content
                    with open(save_path, "wb") as f:
                        f.write(data)
                    reveal_in_explorer(save_path)
                except Exception:
                    pass
        else:
            reveal_in_explorer(self.source)
            
class MediaFinderApp(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Photo Founder")
        self.resize(1140, 740)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.drag_pos = None
        self.selected_folder = ""
        self.aspect_mode = "ALL"
        self.source_mode = "LOCAL"
        self.engine = AIEngine()
        self.indexer = None
        self.offline_worker = None
        self.online_worker = None
        self.init_ui()
        self.load_settings()
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self.update_network_state)
        self.net_timer.start(4000)
        self.update_network_state()

    def update_network_state(self):
        online = check_internet()
        self.btn_src_online.setEnabled(online)
        if not online and self.source_mode == "ONLINE":
            self.set_source("LOCAL")
            self.status_lbl.setText("Offline: Switched to Local AI.")

    def init_ui(self):
        self.container = QFrame()
        self.container.setObjectName("MainContainer")
        self.container.setStyleSheet(
            "QFrame#MainContainer { background-color: rgba(9, 9, 11, 218); border: 1px solid #27272A; border-radius: 12px; }"
            "QLabel { color: #FAFAFA; font-family: 'Segoe UI', sans-serif; }"
            "QLineEdit, QSpinBox, QComboBox { background-color: #121215; color: #FAFAFA; border: 1px solid #27272A; border-radius: 6px; padding: 7px; font-size: 12px; }"
            "QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid #38BDF8; }"
            "QComboBox QAbstractItemView { background-color: #121215; color: #FAFAFA; selection-background-color: #38BDF8; selection-color: #09090B; }"
        )
        self.setCentralWidget(self.container)

        root = QVBoxLayout(self.container)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        topbar = QFrame()
        topbar.setFixedHeight(42)
        topbar.setStyleSheet(
            "border-bottom: 1px solid #1F1F23; background: transparent;"
        )
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(16, 0, 12, 0)

        title = QLabel("Photo Founder")
        title.setStyleSheet(
            "font-size: 13px; font-weight: 700; letter-spacing: 0.5px; color: #FAFAFA; border: none;"
        )
        top_layout.addWidget(title)
        top_layout.addStretch()

        btn_home = QPushButton("Mode")
        btn_home.setFixedSize(54, 26)
        btn_home.setCursor(Qt.PointingHandCursor)
        btn_home.setStyleSheet(
            "QPushButton { background: #18181B; color: #FAFAFA; border: 1px solid #27272A; border-radius: 4px; font-size: 11px; } QPushButton:hover { border: 1px solid #38BDF8; }"
        )
        btn_home.clicked.connect(lambda: self.switch_page(0))
        top_layout.addWidget(btn_home)

        btn_min = QPushButton("—")
        btn_min.setFixedSize(28, 28)
        btn_min.setCursor(Qt.PointingHandCursor)
        btn_min.setStyleSheet(
            "QPushButton { background: transparent; color: #FAFAFA; border: none; } QPushButton:hover { background: #27272A; border-radius: 4px; }"
        )
        btn_min.clicked.connect(self.showMinimized)

        btn_close = QPushButton("✕")
        btn_close.setFixedSize(28, 28)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; color: #FAFAFA; border: none; } QPushButton:hover { background: #FAFAFA; color: #09090B; border-radius: 4px; }"
        )
        btn_close.clicked.connect(self.close)

        top_layout.addWidget(btn_min)
        top_layout.addWidget(btn_close)
        root.addWidget(topbar)

        self.stack = QStackedWidget()
        self.editor_page = PhotoEditorPage()
        self.editor_page.back_clicked.connect(lambda: self.switch_page(1))

        self.stack.addWidget(self.build_welcome_page())
        self.stack.addWidget(self.build_main_page())
        self.stack.addWidget(self.editor_page)
        root.addWidget(self.stack)

        self.page_transition = PageTransitionOverlay(self.container)

    def build_welcome_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(20)

        lbl_head = QLabel("Photo Founder")
        lbl_head.setAlignment(Qt.AlignCenter)
        lbl_head.setStyleSheet(
            "font-size: 28px; font-weight: 700; color: #FAFAFA; border: none;"
        )
        layout.addWidget(lbl_head)

        lbl_sub = QLabel("Select workspace mode to start")
        lbl_sub.setAlignment(Qt.AlignCenter)
        lbl_sub.setStyleSheet(
            "font-size: 13px; color: #A1A1AA; border: none;"
        )
        layout.addWidget(lbl_sub)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(18)

        modes = [
            ("Photo", "Images and GIFs", "PHOTO"),
            ("Video", "MP4, WEBM and MOV", "VIDEO"),
            ("Profile / Banner", "1:1 and Wide Formats", "PFP_BANNER"),
        ]

        for title_txt, desc_txt, code in modes:
            btn = QPushButton(f"{title_txt}\n\n{desc_txt}")
            btn.setFixedSize(210, 140)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background-color: rgba(20, 20, 24, 210); color: #FAFAFA; border: 1px solid #27272A; border-radius: 10px; font-size: 14px; font-weight: 600; }"
                "QPushButton:hover { border: 1px solid #38BDF8; background-color: rgba(28, 28, 34, 230); }"
            )
            btn.clicked.connect(lambda _, c=code: self.enter_workspace(c))
            cards_row.addWidget(btn)

        layout.addLayout(cards_row)
        return page

    def enter_workspace(self, mode_code):
        self.clear_grid()
        self.query_input.clear()
        self.site_input.clear()
        self.yt_url_input.clear()
        self.yt_direct_box.setVisible(False)
        self.combo_res.setCurrentIndex(0)
        self.status_lbl.setText("Ready.")

        if mode_code == "PHOTO":
            self.file_types_container.setVisible(True)
            self.chk_img.setChecked(True)
            self.chk_gif.setChecked(True)
            self.chk_vid.setChecked(False)
            self.aspect_container.setVisible(False)
            self.set_mode("ALL", save=False)
        elif mode_code == "VIDEO":
            self.file_types_container.setVisible(False)
            self.chk_img.setChecked(False)
            self.chk_gif.setChecked(False)
            self.chk_vid.setChecked(True)
            self.aspect_container.setVisible(False)
            self.set_mode("ALL", save=False)
        elif mode_code == "PFP_BANNER":
            self.file_types_container.setVisible(True)
            self.chk_img.setChecked(True)
            self.chk_gif.setChecked(True)
            self.chk_vid.setChecked(False)
            self.aspect_container.setVisible(True)
            self.set_mode("PFP", save=False)

        self.switch_page(1)

    def switch_page(self, index):
        if self.stack.currentIndex() == index:
            return
        self.page_transition.play(lambda: self.stack.setCurrentIndex(index))

    def build_main_page(self):
        page = QWidget()
        body = QHBoxLayout(page)
        body.setContentsMargins(14, 14, 14, 14)
        body.setSpacing(14)

        left = QFrame()
        left.setFixedWidth(300)
        left.setStyleSheet(
            "QFrame { background-color: rgba(16, 16, 20, 195); border: 1px solid #27272A; border-radius: 8px; }"
        )
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 12, 14, 12)
        left_layout.setSpacing(6)

        left_layout.addWidget(self.section_label("1. Engine Source"))
        src_row = QHBoxLayout()
        src_row.setSpacing(6)
        self.btn_src_local = self.mode_button("Local (Offline AI)", True)
        self.btn_src_online = self.mode_button("Online (Web)", False)
        self.btn_src_local.clicked.connect(lambda: self.set_source("LOCAL"))
        self.btn_src_online.clicked.connect(lambda: self.set_source("ONLINE"))
        src_row.addWidget(self.btn_src_local)
        src_row.addWidget(self.btn_src_online)
        left_layout.addLayout(src_row)

        self.local_box = QWidget(left)
        self.local_box.setStyleSheet("border: none; background: transparent;")
        local_l = QVBoxLayout(self.local_box)
        local_l.setContentsMargins(0, 2, 0, 2)
        local_l.setSpacing(6)
        self.path_input = QLineEdit()
        self.path_input.setPlaceholderText("Enter or select folder path...")
        self.path_input.textChanged.connect(self.on_path_edited)
        local_l.addWidget(self.path_input)

        folder_btns = QHBoxLayout()
        folder_btns.setSpacing(6)
        btn_browse = AnimatedButton("Select Folder")
        btn_browse.setMinimumHeight(32)
        btn_browse.clicked.connect(self.choose_folder)
        self.btn_index = AnimatedButton("Quick Index")
        self.btn_index.setMinimumHeight(32)
        self.btn_index.clicked.connect(self.start_indexing)
        folder_btns.addWidget(btn_browse)
        folder_btns.addWidget(self.btn_index)
        local_l.addLayout(folder_btns)
        left_layout.addWidget(self.local_box)

        self.online_box = QWidget(left)
        self.online_box.setStyleSheet("border: none; background: transparent;")
        online_l = QVBoxLayout(self.online_box)
        online_l.setContentsMargins(0, 2, 0, 2)
        online_l.setSpacing(6)
        online_l.addWidget(self.section_label("Custom URL Source (Optional)"))
        self.site_input = QLineEdit()
        self.site_input.setPlaceholderText("e.g. youtube.com, pinterest.com...")
        self.site_input.textChanged.connect(self.on_site_changed)
        online_l.addWidget(self.site_input)

        self.yt_direct_box = QWidget(self.online_box)
        yt_l = QVBoxLayout(self.yt_direct_box)
        yt_l.setContentsMargins(0, 2, 0, 0)
        yt_l.setSpacing(4)
        yt_l.addWidget(self.section_label("YouTube Video Link"))
        self.yt_url_input = QLineEdit()
        self.yt_url_input.setPlaceholderText("https://youtube.com/watch?v=...")
        self.yt_url_input.returnPressed.connect(self.open_direct_yt)
        yt_l.addWidget(self.yt_url_input)
        self.yt_direct_box.setVisible(False)
        online_l.addWidget(self.yt_direct_box)

        self.online_box.setVisible(False)
        left_layout.addWidget(self.online_box)

        self.lbl_prompt_sec = self.section_label("2. AI Prompt")
        left_layout.addWidget(self.lbl_prompt_sec)
        self.query_input = QLineEdit()
        self.query_input.setPlaceholderText(
            "e.g. dark aesthetic, neon car, anime..."
        )
        self.query_input.returnPressed.connect(self.search_media)
        left_layout.addWidget(self.query_input)

        left_layout.addWidget(self.section_label("3. Resolution & Limit"))
        res_count_row = QHBoxLayout()
        res_count_row.setSpacing(6)
        self.combo_res = QComboBox()
        self.combo_res.addItems(
            ["All Resolutions", "Min 720p (HD)", "Min 1080p (FHD)", "Min 2K / 4K"]
        )
        self.combo_res.currentIndexChanged.connect(self.save_settings)
        res_count_row.addWidget(self.combo_res, 2)
        self.spin_limit = QSpinBox()
        self.spin_limit.setRange(1, MAX_RESULT_LIMIT)
        self.spin_limit.setValue(16)
        self.spin_limit.valueChanged.connect(self.save_settings)
        res_count_row.addWidget(self.spin_limit, 1)
        left_layout.addLayout(res_count_row)

        self.file_types_container = QWidget(left)
        self.file_types_container.setStyleSheet(
            "border: none; background: transparent;"
        )
        ft_l = QVBoxLayout(self.file_types_container)
        ft_l.setContentsMargins(0, 2, 0, 2)
        ft_l.setSpacing(6)
        ft_l.addWidget(self.section_label("4. File Types"))
        self.chk_img = CustomCheckBox("Images (PNG / JPG / JPEG)")
        self.chk_img.setChecked(True)
        self.chk_gif = CustomCheckBox("Animated (GIF)")
        self.chk_gif.setChecked(True)
        self.chk_vid = CustomCheckBox("Videos (MP4 / WEBM / MOV)")
        self.chk_img.stateChanged.connect(self.save_settings)
        self.chk_gif.stateChanged.connect(self.save_settings)
        self.chk_vid.stateChanged.connect(self.save_settings)
        ft_l.addWidget(self.chk_img)
        ft_l.addWidget(self.chk_gif)
        ft_l.addWidget(self.chk_vid)
        left_layout.addWidget(self.file_types_container)

        self.aspect_container = QWidget(left)
        self.aspect_container.setStyleSheet(
            "border: none; background: transparent;"
        )
        asp_l = QVBoxLayout(self.aspect_container)
        asp_l.setContentsMargins(0, 2, 0, 2)
        asp_l.setSpacing(4)
        asp_l.addWidget(self.section_label("5. Aspect Format"))
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.btn_pfp = self.mode_button("Profile (1:1)", True)
        self.btn_banner = self.mode_button("Banner (Wide)", False)
        self.btn_pfp.clicked.connect(lambda: self.set_mode("PFP"))
        self.btn_banner.clicked.connect(lambda: self.set_mode("BANNER"))
        mode_row.addWidget(self.btn_pfp)
        mode_row.addWidget(self.btn_banner)
        asp_l.addLayout(mode_row)
        self.aspect_container.setVisible(False)
        left_layout.addWidget(self.aspect_container)

        left_layout.addStretch()
        self.status_lbl = QLabel("Ready.")
        self.status_lbl.setStyleSheet(
            "color: #A1A1AA; font-size: 11px; border: none; background: transparent;"
        )
        left_layout.addWidget(self.status_lbl)

        self.btn_search = AnimatedButton("Instant Search", is_accent=True)
        self.btn_search.setMinimumHeight(38)
        self.btn_search.clicked.connect(self.search_media)
        left_layout.addWidget(self.btn_search)
        body.addWidget(left)

        right = QFrame()
        right.setStyleSheet(
            "QFrame { background-color: rgba(14, 14, 18, 185); border: 1px solid #27272A; border-radius: 8px; }"
        )
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
            "QScrollBar:vertical { background: #09090B; width: 7px; border-radius: 3px; }"
            "QScrollBar::handle:vertical { background: #27272A; border-radius: 3px; }"
            "QScrollBar::handle:vertical:hover { background: #38BDF8; }"
        )
        self.grid_widget = QWidget()
        self.grid_widget.setStyleSheet("background: transparent;")
        self.grid = QGridLayout(self.grid_widget)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.scroll.setWidget(self.grid_widget)
        right_layout.addWidget(self.scroll)
        body.addWidget(right)
        return page

    def on_path_edited(self, text):
        cleaned = text.strip()
        if os.path.isdir(cleaned):
            self.selected_folder = os.path.normpath(cleaned)
            self.save_settings()

    def on_site_changed(self, text):
        is_yt = "youtube.com" in text.lower() or "youtu.be" in text.lower()
        self.yt_direct_box.setVisible(is_yt)
        self.save_settings()

    def open_direct_yt(self):
        url = self.yt_url_input.text().strip()
        if url:
            dlg = VideoPlayerModal(url, is_local=False, parent=self)
            dlg.exec()

    def set_source(self, src):
        self.source_mode = src
        self.style_mode_btn(self.btn_src_local, src == "LOCAL")
        self.style_mode_btn(self.btn_src_online, src == "ONLINE")
        self.local_box.setVisible(src == "LOCAL")
        self.online_box.setVisible(src == "ONLINE")
        self.lbl_prompt_sec.setText(
            "2. Search Prompt" if src == "ONLINE" else "2. AI Prompt"
        )
        self.status_lbl.setText(
            "Online Web Mode" if src == "ONLINE" else "Offline Local AI Mode"
        )

    def load_settings(self):
        if not os.path.exists(SETTINGS_PATH):
            return
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            folder = data.get("folder", "")
            if folder and os.path.isdir(folder):
                self.selected_folder = os.path.normpath(folder)
                self.path_input.setText(self.selected_folder)
            self.combo_res.setCurrentIndex(data.get("res_index", 0))
            self.spin_limit.setValue(data.get("limit", 16))
            self.chk_img.setChecked(data.get("chk_img", True))
            self.chk_gif.setChecked(data.get("chk_gif", True))
            self.chk_vid.setChecked(data.get("chk_vid", False))
        except Exception:
            pass

    def save_settings(self):
        data = {
            "folder": self.selected_folder,
            "res_index": self.combo_res.currentIndex(),
            "limit": self.spin_limit.value(),
            "chk_img": self.chk_img.isChecked(),
            "chk_gif": self.chk_gif.isChecked(),
            "chk_vid": self.chk_vid.isChecked(),
        }
        try:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def section_label(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "font-size: 11px; font-weight: 600; color: #A1A1AA; border: none; background: transparent; margin-top: 2px;"
        )
        return lbl

    def mode_button(self, text, active):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setFixedHeight(30)
        self.style_mode_btn(btn, active)
        return btn

    def style_mode_btn(self, btn, active):
        if active:
            btn.setStyleSheet(
                "QPushButton { background-color: #FAFAFA; color: #09090B; border: none; border-radius: 5px; font-weight: 700; font-size: 11px; }"
                "QPushButton:disabled { background-color: #18181B; color: #3F3F46; }"
            )
        else:
            btn.setStyleSheet(
                "QPushButton { background-color: #121215; color: #FAFAFA; border: 1px solid #27272A; border-radius: 5px; font-size: 11px; }"
                "QPushButton:hover { border: 1px solid #FAFAFA; }"
                "QPushButton:disabled { background-color: #0E0E11; color: #3F3F46; border: 1px solid #18181B; }"
            )

    def set_mode(self, mode, save=True):
        self.aspect_mode = mode
        self.style_mode_btn(self.btn_pfp, mode == "PFP")
        self.style_mode_btn(self.btn_banner, mode == "BANNER")
        if save:
            self.save_settings()

    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            self.selected_folder = os.path.normpath(folder)
            self.path_input.setText(self.selected_folder)
            self.save_settings()

    def start_indexing(self):
        if not self.selected_folder or not os.path.isdir(self.selected_folder):
            self.status_lbl.setText("Please enter or select a valid folder.")
            return
        self.btn_index.setEnabled(False)
        self.btn_search.setEnabled(False)
        self.btn_search.set_liquid_progress(True, 0.05, "Indexing...")
        self.indexer = IndexerWorker(self.selected_folder, self.engine)
        self.indexer.progress.connect(self.on_index_progress)
        self.indexer.finished.connect(self.on_index_finished)
        self.indexer.start()

    def on_index_progress(self, msg, ratio):
        self.status_lbl.setText(msg)
        self.btn_search.set_liquid_progress(True, ratio, "Indexing...")

    def on_index_finished(self, count, msg):
        self.btn_index.setEnabled(True)
        self.btn_search.setEnabled(True)
        self.btn_search.set_liquid_progress(False, 0.0)
        self.status_lbl.setText(msg)

    def clear_grid(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def get_layout_dimensions(self, count):
        is_banner = self.aspect_mode == "BANNER"
        if count == 1:
            return 1, 740, 480
        elif count == 2:
            return (1, 740, 290) if is_banner else (2, 365, 390)
        elif count <= 4:
            return 2, 365, (210 if is_banner else 290)
        else:
            return (2, 365, 190) if is_banner else (3, 240, 255)

    def open_in_editor(self, source, is_url):
        self.editor_page.load_source(source, is_url)
        self.switch_page(2)

    def open_video_modal(self, source, is_local):
        dlg = VideoPlayerModal(source, is_local=is_local, parent=self)
        dlg.exec()

    def search_media(self):
        query_text = self.query_input.text().strip()
        limit = self.spin_limit.value()
        if self.source_mode == "ONLINE":
            if (
                self.yt_direct_box.isVisible()
                and self.yt_url_input.text().strip()
            ):
                self.open_direct_yt()
                return
            self.clear_grid()
            self.btn_search.setEnabled(False)
            self.status_lbl.setText("Searching web...")
            want_vid = self.chk_vid.isChecked() and not self.chk_img.isChecked()
            self.online_worker = OnlineSearchWorker(
                query_text, self.site_input.text(), limit, want_vid
            )
            self.online_worker.result_ready.connect(self.on_online_results)
            self.online_worker.error.connect(self.on_online_error)
            self.online_worker.start()
            return

        if not self.selected_folder or not os.path.isdir(self.selected_folder):
            self.status_lbl.setText("Please select a valid folder.")
            return

        allowed_exts = set()
        if self.chk_img.isChecked():
            allowed_exts.update(IMAGE_EXTS)
        if self.chk_gif.isChecked():
            allowed_exts.update(GIF_EXTS)
        if self.chk_vid.isChecked():
            allowed_exts.update(VIDEO_EXTS)

        if not allowed_exts:
            self.status_lbl.setText("Select at least one file type.")
            return

        min_pixels = [0, 1280 * 720, 1920 * 1080, 2560 * 1440][
            self.combo_res.currentIndex()
        ]
        self.btn_search.setEnabled(False)
        self.status_lbl.setText("Searching local AI index...")
        self.offline_worker = OfflineSearchWorker(
            self.selected_folder,
            query_text,
            allowed_exts,
            min_pixels,
            self.aspect_mode,
            limit,
            self.engine,
        )
        self.offline_worker.done.connect(self.on_offline_results)
        self.offline_worker.start()

    def on_offline_results(self, final_items, msg):
        self.btn_search.setEnabled(True)
        self.clear_grid()
        if not final_items:
            self.status_lbl.setText(msg)
            return
        cols, card_w, card_h = self.get_layout_dimensions(len(final_items))
        for idx, (path, w, h) in enumerate(final_items):
            card = MediaCard(path, w, h, card_w, card_h)
            card.edit_requested.connect(self.open_in_editor)
            card.video_requested.connect(self.open_video_modal)
            self.grid.addWidget(card, idx // cols, idx % cols)
        self.status_lbl.setText(msg)

    def on_online_results(self, items):
        self.btn_search.setEnabled(True)
        if not items:
            self.status_lbl.setText("No web results found.")
            return
        cols, card_w, card_h = self.get_layout_dimensions(len(items))
        for idx, (url, w, h, pix, is_vid) in enumerate(items):
            card = MediaCard(
                url,
                w,
                h,
                card_w,
                card_h,
                is_url=True,
                pixmap=pix,
                is_video=is_vid,
            )
            card.edit_requested.connect(self.open_in_editor)
            card.video_requested.connect(self.open_video_modal)
            self.grid.addWidget(card, idx // cols, idx % cols)
        self.status_lbl.setText(f"{len(items)} web results loaded.")

    def on_online_error(self, msg):
        self.btn_search.setEnabled(True)
        self.status_lbl.setText(msg)

    def closeEvent(self, event):
        try:
            self.save_settings()
            if self.indexer and self.indexer.isRunning():
                self.indexer.stop()
                self.indexer.wait(1500)
            if self.online_worker and self.online_worker.isRunning():
                self.online_worker.terminate()
                self.online_worker.wait(1000)
        except Exception:
            log_crash(*sys.exc_info())
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= 42:
            self.drag_pos = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self.drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = MediaFinderApp()
    win.show()
    sys.exit(app.exec())