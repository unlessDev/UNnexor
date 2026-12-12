"""Héroe animado de UNnexor para el Centro de Control.

Es la versión nativa (QPainter, sin motor web) del encabezado de la página
de opciones de la extensión (``browser-extension/options.html``):

* tarjeta oscura con una rejilla tecnológica tenue que se desplaza;
* un borde de luz (cian → violeta → magenta) que gira alrededor;
* la X de UNnexor flotando con su halo;
* el logotipo «UN» + «nexor» con el degradado de la marca;
* «AI BRIDGE» y la firma «by unlessDev» con un cursor de terminal.

La animación corre solo mientras el widget está visible (no consume CPU con
el Centro de Control cerrado o en otra página).
"""

from __future__ import annotations

import math
from typing import Optional

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from .brand import AUTHOR, TAGLINE, logo_pixmap

CYAN = QColor(0, 229, 255)
BLUE = QColor(42, 75, 255)
VIOLET = QColor(122, 28, 255)
MAGENTA = QColor(242, 5, 252)
FRAME_MS = 33  # ~30 fps: suave y barato
GRID = 26.0


def _alpha(color: QColor, alpha: float) -> QColor:
    result = QColor(color)
    result.setAlphaF(max(0.0, min(1.0, alpha)))
    return result


class BrandHero(QWidget):
    """Encabezado con la identidad de UNnexor y la firma del autor."""

    def __init__(
        self,
        subtitle: str = "",
        parent: Optional[QWidget] = None,
        *,
        animated: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("brandHero")
        self.setAccessibleName(f"UNnexor {TAGLINE} by {AUTHOR}")
        self.setToolTip(f"UNnexor {TAGLINE} · by {AUTHOR}")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(360)
        self._subtitle = subtitle
        self.setFixedHeight(236 if subtitle else 212)
        self._animated = animated
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self.update)
        self._logo: Optional[QPixmap] = None
        self._logo_dpr = 0.0

    # ----------------------------------------------------------- animación
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._animated:
            self._clock.restart()
            self._timer.start()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def is_animating(self) -> bool:
        return self._timer.isActive()

    def _seconds(self) -> float:
        # Sin animación se dibuja un fotograma estable (intro terminada).
        return self._clock.elapsed() / 1000.0 if self._animated else 2.0

    def _logo_pixmap(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        if self._logo is None or self._logo_dpr != dpr:
            self._logo = logo_pixmap(66, dpr)
            self._logo_dpr = dpr
        return self._logo

    # -------------------------------------------------------------- dibujo
    def paintEvent(self, _event) -> None:
        t = self._seconds()
        intro = min(1.0, t / 0.9)  # 0 → 1 durante la entrada
        ease = 1 - (1 - intro) ** 3
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        card = QPainterPath()
        card.addRoundedRect(rect, 18, 18)

        self._paint_background(painter, rect, card)
        self._paint_grid(painter, rect, card, t)
        self._paint_border(painter, rect, card, t)

        center_x = rect.center().x()
        top = rect.top() + 18
        # --- La X (flota y entra girando) ---------------------------------
        logo = self._logo_pixmap()
        logo_w = logo.width() / max(1.0, logo.devicePixelRatio())
        logo_h = logo.height() / max(1.0, logo.devicePixelRatio())
        float_y = -3.0 * (1 - math.cos(t * 2 * math.pi / 5.0))
        tilt = -1.5 * math.sin(t * 2 * math.pi / 5.0) * 0.5 - 12 * (1 - ease)
        scale = 0.6 + 0.4 * ease
        logo_center = QPointF(center_x, top + logo_h / 2 + float_y)
        halo = QRadialGradient(logo_center, logo_w * 0.75)
        halo.setColorAt(0.0, _alpha(CYAN, 0.22 * ease))
        halo.setColorAt(0.55, _alpha(MAGENTA, 0.10 * ease))
        halo.setColorAt(1.0, _alpha(MAGENTA, 0.0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo))
        painter.drawEllipse(logo_center, logo_w * 0.75, logo_h * 0.85)
        painter.save()
        painter.setOpacity(ease)
        painter.translate(logo_center)
        painter.rotate(tilt)
        painter.scale(scale, scale)
        painter.drawPixmap(QPointF(-logo_w / 2, -logo_h / 2), logo)
        painter.restore()

        # --- «UN» + «nexor» -------------------------------------------------
        word_top = top + logo_h + 4
        rise = 14 * (1 - ease)
        self._paint_wordmark(painter, center_x, word_top + rise, t, ease)

        # --- AI BRIDGE con líneas de luz -----------------------------------
        tagline_y = word_top + 60
        self._paint_tagline(painter, center_x, tagline_y, ease)

        # --- by unlessDev + cursor ------------------------------------------
        self._paint_byline(painter, center_x, tagline_y + 26, t, ease)

        if self._subtitle:
            painter.setOpacity(ease)
            font = QFont(self.font())
            font.setPixelSize(12)
            painter.setFont(font)
            painter.setPen(QColor(138, 147, 165))
            painter.drawText(
                QRectF(rect.left() + 20, tagline_y + 40, rect.width() - 40, 22),
                Qt.AlignmentFlag.AlignCenter,
                self._subtitle,
            )
        painter.end()

    def _paint_background(self, p: QPainter, rect: QRectF, card: QPainterPath) -> None:
        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor(22, 26, 46, 245))
        base.setColorAt(1.0, QColor(7, 8, 15, 245))
        p.fillPath(card, QBrush(base))
        for center, color in (
            (QPointF(rect.left() + rect.width() * 0.15, rect.top() - 30), CYAN),
            (QPointF(rect.right() - rect.width() * 0.05, rect.top()), MAGENTA),
        ):
            glow = QRadialGradient(center, rect.width() * 0.55)
            glow.setColorAt(0.0, _alpha(color, 0.13))
            glow.setColorAt(1.0, _alpha(color, 0.0))
            p.fillPath(card, QBrush(glow))

    def _paint_grid(
        self, p: QPainter, rect: QRectF, card: QPainterPath, t: float
    ) -> None:
        # La rejilla se desvanece hacia los bordes (degradado radial en el trazo).
        fade = QRadialGradient(rect.center(), max(rect.width(), rect.height()) * 0.55)
        fade.setColorAt(0.0, QColor(58, 75, 255, 70))
        fade.setColorAt(0.45, QColor(58, 75, 255, 34))
        fade.setColorAt(1.0, QColor(58, 75, 255, 0))
        p.save()
        p.setClipPath(card)
        p.setPen(QPen(QBrush(fade), 1))
        offset = (t / 18.0 * GRID) % GRID
        x = rect.left() - GRID + offset
        while x < rect.right():
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += GRID
        y = rect.top() - GRID + offset
        while y < rect.bottom():
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += GRID
        p.restore()

    def _paint_border(
        self, p: QPainter, rect: QRectF, card: QPainterPath, t: float
    ) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 16), 1))
        p.drawPath(card)
        light = QConicalGradient(rect.center(), -(t * 60.0) % 360.0)
        light.setColorAt(0.00, _alpha(CYAN, 0.0))
        light.setColorAt(0.70, _alpha(CYAN, 0.0))
        light.setColorAt(0.78, CYAN)
        light.setColorAt(0.88, VIOLET)
        light.setColorAt(0.95, MAGENTA)
        light.setColorAt(0.98, _alpha(MAGENTA, 0.0))
        light.setColorAt(1.00, _alpha(MAGENTA, 0.0))
        p.setPen(QPen(QBrush(light), 1.8))
        p.drawPath(card)

    def _brand_gradient(self, left: float, width: float, t: float) -> QLinearGradient:
        # Brillo que recorre el degradado (background-position animado).
        shift = (math.sin(t * 2 * math.pi / 4.5) + 1) / 2 * width * 0.6
        gradient = QLinearGradient(left - shift, 0, left - shift + width * 1.6, 0)
        gradient.setColorAt(0.00, CYAN)
        gradient.setColorAt(0.35, BLUE)
        gradient.setColorAt(0.65, VIOLET)
        gradient.setColorAt(1.00, MAGENTA)
        return gradient

    def _paint_wordmark(
        self, p: QPainter, center_x: float, top: float, t: float, ease: float
    ) -> None:
        un_font = QFont("Segoe UI")
        un_font.setPixelSize(44)
        un_font.setWeight(QFont.Weight.ExtraBold)
        un_font.setItalic(True)
        un_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -1)
        nexor_font = QFont(un_font)
        nexor_font.setItalic(False)
        nexor_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1)
        un_w = QFontMetricsF(un_font).horizontalAdvance("UN")
        nexor_w = QFontMetricsF(nexor_font).horizontalAdvance("nexor")
        left = center_x - (un_w + nexor_w) / 2
        baseline = top + QFontMetricsF(un_font).ascent()
        p.save()
        p.setOpacity(ease)
        path = QPainterPath()
        path.addText(QPointF(left, baseline), un_font, "UN")
        p.fillPath(path, QColor(242, 244, 250))
        path = QPainterPath()
        path.addText(QPointF(left + un_w, baseline), nexor_font, "nexor")
        p.fillPath(path, QBrush(self._brand_gradient(left + un_w, nexor_w, t)))
        p.restore()

    def _paint_tagline(
        self, p: QPainter, center_x: float, y: float, ease: float
    ) -> None:
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 7)
        text = TAGLINE.upper()
        metrics = QFontMetricsF(font)
        width = metrics.horizontalAdvance(text)
        p.save()
        p.setOpacity(ease)
        p.setFont(font)
        p.setPen(QColor(201, 211, 255))
        p.drawText(QPointF(center_x - width / 2, y + metrics.ascent() / 2), text)
        line_y = y
        gap = 12
        for x0, x1, color, inverted in (
            (center_x - width / 2 - gap - 64, center_x - width / 2 - gap, CYAN, False),
            (
                center_x + width / 2 + gap - 7,
                center_x + width / 2 + gap + 57,
                MAGENTA,
                True,
            ),
        ):
            gradient = QLinearGradient(x0, 0, x1, 0)
            gradient.setColorAt(0.0, color if inverted else _alpha(color, 0.0))
            gradient.setColorAt(1.0, _alpha(color, 0.0) if inverted else color)
            pen = QPen(QBrush(gradient), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(x0, line_y), QPointF(x1, line_y))
        p.restore()

    def _paint_byline(
        self, p: QPainter, center_x: float, y: float, t: float, ease: float
    ) -> None:
        by_font = QFont("Segoe UI")
        by_font.setPixelSize(13)
        name_font = QFont(by_font)
        name_font.setWeight(QFont.Weight.Bold)
        name_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.4)
        by_text = "by "
        by_w = QFontMetricsF(by_font).horizontalAdvance(by_text)
        name_w = QFontMetricsF(name_font).horizontalAdvance(AUTHOR)
        cursor_w = QFontMetricsF(name_font).horizontalAdvance("▍")
        left = center_x - (by_w + name_w + cursor_w + 2) / 2
        baseline = y + QFontMetricsF(by_font).ascent() / 2
        p.save()
        p.setOpacity(ease)
        p.setFont(by_font)
        p.setPen(QColor(138, 147, 165))
        p.drawText(QPointF(left, baseline), by_text)
        # Halo violeta detrás del nombre (text-shadow).
        p.setFont(name_font)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            p.setPen(_alpha(VIOLET, 0.45))
            p.drawText(QPointF(left + by_w + dx, baseline + dy), AUTHOR)
        p.setPen(QColor(255, 255, 255))
        p.drawText(QPointF(left + by_w, baseline), AUTHOR)
        if int(t / 0.525) % 2 == 0:  # cursor que parpadea
            p.setPen(CYAN)
            p.drawText(QPointF(left + by_w + name_w + 2, baseline), "▍")
        p.restore()


__all__ = ["BrandHero"]
