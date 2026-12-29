"""The always-on-top helper window."""

import threading
from collections.abc import Callable
from html import escape
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontDatabase,
    QGuiApplication,
    QImage,
    QPainter,
    QPaintEvent,
    QPalette,
    QPixmap,
    QResizeEvent,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__, update
from .layout import (
    LAYOUT_TEST,
    LAYOUTS,
    UnsupportedTextError,
    misread,
    normalize,
    to_strokes,
)
from .ocr import TextReader
from .platform import Backend, PlatformError, Window
from .typist import Pace, TypingStopped, type_text

DEFAULT_LAYOUT = "JP"
COUNTDOWN_SECONDS = 3
# Entries of the target list that stand for a window found when a button is pressed.
FOREMOST = "foremost"
CLICKED = "clicked"
# Low enough to see the console behind the window, high enough to read our own text.
TRANSLUCENT_OPACITY = 0.6
TEXT_BOX_LINES = 8
# Not U+21AA, which some systems draw as a color emoji.
WRAP_MARK = "↳"
SPACING = 4


class Worker(QThread):
    """Runs one function off the GUI thread and reports how it ended."""

    succeeded = Signal(object)
    failed = Signal(object)
    progressed = Signal(int)

    def __init__(self, parent: QWidget, work: Callable[["Worker"], object]):
        super().__init__(parent)
        self._work = work
        self.finished.connect(self.deleteLater)

    def run(self) -> None:
        try:
            result = self._work(self)
        except Exception as exc:
            self.failed.emit(exc)
        else:
            self.succeeded.emit(result)


class TextBox(QPlainTextEdit):
    """A small monospace editor. It grows with the window."""

    def __init__(self, placeholder: str) -> None:
        super().__init__()
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setPlaceholderText(placeholder)
        self.setMinimumHeight(self.fontMetrics().lineSpacing() * 3)

    def sizeHint(self) -> QSize:
        frame = 2 * (self.frameWidth() + round(self.document().documentMargin()))
        return QSize(240, self.fontMetrics().lineSpacing() * TEXT_BOX_LINES + frame)


class NumberedTextBox(TextBox):
    """Tells wrapped lines from separate ones, because each line break is sent as Enter.

    A margin on the left has a number where a line starts and a mark where it goes on.
    """

    def __init__(self, placeholder: str) -> None:
        super().__init__(placeholder)
        self._margin = _Margin(self)
        self.blockCountChanged.connect(self._fit_margin)
        self.updateRequest.connect(lambda *_: self._margin.update())
        self._fit_margin()

    def rows(self) -> list[tuple[int, str]]:
        """The top and the label of each row in view."""
        rows = []
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top < self.viewport().height():
            height = self.blockBoundingRect(block).height()
            layout = block.layout()
            for i in range(layout.lineCount()):
                label = WRAP_MARK if i else str(block.blockNumber() + 1)
                rows.append((round(top + layout.lineAt(i).y()), label))
            top += height
            block = block.next()
        return rows

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_margin()

    def _fit_margin(self) -> None:
        digits = max(2, len(str(self.blockCount())))
        width = self.fontMetrics().horizontalAdvance("9") * digits + 2 * SPACING
        self.setViewportMargins(width, 0, 0, 0)
        area = self.contentsRect()
        self._margin.setGeometry(area.left(), area.top(), width, area.height())


class _Margin(QWidget):
    def __init__(self, box: NumberedTextBox) -> None:
        super().__init__(box)
        self._box = box
        self.setFont(box.font())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        palette = self.palette()
        painter.fillRect(self.rect(), palette.window())
        painter.setPen(palette.color(QPalette.ColorRole.PlaceholderText))
        height = self.fontMetrics().lineSpacing()
        for top, label in self._box.rows():
            area = QRect(0, top, self.width() - SPACING, height)
            painter.drawText(
                area, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label
            )


class ScreenView(QWidget):
    """Shows the captured window. Dragging marks the part to read."""

    region_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._pixmap = QPixmap()
        # Fractions of the image (left, top, right, bottom), so that the region still
        # fits when the window is captured again at another size.
        self._region: tuple[float, float, float, float] | None = None
        self._drag_start: QPoint | None = None
        self.setMinimumHeight(60)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def sizeHint(self) -> QSize:
        return QSize(200, 100)

    def show_image(self, image: np.ndarray) -> None:
        height, width, _ = image.shape
        data = QImage(image.tobytes(), width, height, width * 3, QImage.Format.Format_RGB888)
        self._pixmap = QPixmap.fromImage(data)
        self.update()

    def clear_region(self) -> None:
        self._region = None
        self.update()
        self.region_changed.emit()

    def has_region(self) -> bool:
        return self._region is not None

    def crop(self, image: np.ndarray) -> np.ndarray:
        if self._region is None:
            return image
        height, width, _ = image.shape
        left, top, right, bottom = self._region
        return image[
            int(top * height) : max(int(bottom * height), int(top * height) + 1),
            int(left * width) : max(int(right * width), int(left * width) + 1),
        ]

    def _image_rect(self) -> QRect:
        size = self._pixmap.deviceIndependentSize().toSize()
        size.scale(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        rect = QRect(QPoint(0, 0), size)
        rect.moveCenter(self.rect().center())
        return rect

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if self._pixmap.isNull():
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "The target window appears here after “Read screen”.\n"
                "Drag over the image to read only a part of it.",
            )
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = self._image_rect()
        painter.drawPixmap(area, self._pixmap)
        if self._region:
            left, top, right, bottom = self._region
            marked = QRect(
                area.x() + int(left * area.width()),
                area.y() + int(top * area.height()),
                int((right - left) * area.width()),
                int((bottom - top) * area.height()),
            )
            painter.setPen(QColor(255, 140, 0))
            painter.fillRect(marked, QColor(255, 140, 0, 50))
            painter.drawRect(marked)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._pixmap.isNull():
            self._drag_start = event.position().toPoint()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_start is None:
            return
        area = self._image_rect()
        dragged = QRect(self._drag_start, event.position().toPoint()).normalized() & area
        if dragged.width() < 5 or dragged.height() < 5:
            return
        self._region = (
            (dragged.left() - area.left()) / area.width(),
            (dragged.top() - area.top()) / area.height(),
            (dragged.right() - area.left()) / area.width(),
            (dragged.bottom() - area.top()) / area.height(),
        )
        self.update()

    def mouseReleaseEvent(self, _event) -> None:
        if self._drag_start is not None:
            self._drag_start = None
            if self._region:
                self.region_changed.emit()


def _tight(layout: QBoxLayout) -> QBoxLayout:
    """Drop the margins, which are wide on macOS, and use a small spacing."""
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(SPACING)
    return layout


class MainWindow(QWidget):
    _update_found = Signal(object)

    def __init__(self, backend: Backend):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(APP_NAME)
        self._backend = backend
        self._reader = TextReader()
        self._worker: Worker | None = None
        self._cancel = threading.Event()
        self._image: np.ndarray | None = None
        self._countdown = QTimer(self)
        self._countdown.setInterval(1000)
        self._countdown.timeout.connect(self._tick)
        self._seconds_left = 0
        self._after_countdown: Callable[[Window], None] | None = None

        # At the left end, so that it stays under the pointer when the window shrinks.
        self.fold_button = QPushButton("Unfold")
        self.fold_button.setMinimumWidth(self.fold_button.sizeHint().width())
        self.fold_button.setText("Fold")
        self.fold_button.setToolTip("Shrink this window to a button, or bring it back.")
        self.fold_button.clicked.connect(self._toggle_fold)
        self._open_size: QSize | None = None  # Set while folded.
        self._moved_to_fit: tuple[QPoint, QPoint] | None = None

        self.targets = QComboBox()
        self.targets.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.targets.currentTextChanged.connect(self.targets.setToolTip)  # Often cut off.
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh_targets)
        self.translucent_button = QPushButton("Translucent")
        self.translucent_button.setCheckable(True)
        self.translucent_button.setToolTip("See the console through this window.")
        self.translucent_button.toggled.connect(
            lambda on: self.setWindowOpacity(TRANSLUCENT_OPACITY if on else 1.0)
        )
        target_area = QWidget()
        target_row = _tight(QHBoxLayout(target_area))
        target_row.addWidget(QLabel("Target:"))
        target_row.addWidget(self.targets, 1)
        target_row.addWidget(self.refresh_button)
        target_row.addWidget(self.translucent_button)

        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.stop)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        status_area = QWidget()
        status_row = _tight(QHBoxLayout(status_area))
        status_row.addWidget(self.status, 1)
        status_row.addWidget(self.stop_button)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)  # No frame around the page.
        self.tabs.addTab(self._build_type_tab(), "Type")
        self.tabs.addTab(self._build_read_tab(), "Read")
        about_tab = self._build_about_tab()
        self.tabs.addTab(about_tab, "About")
        # In the free space next to the tabs, where it neither moves nor covers anything.
        self.update_notice = QLabel()
        self.update_notice.linkActivated.connect(lambda _: self.tabs.setCurrentWidget(about_tab))
        self.update_notice.hide()
        self.tabs.setCornerWidget(self.update_notice)
        self._update_found.connect(self._offer)

        layout = _tight(QVBoxLayout(self))
        layout.setContentsMargins(SPACING, SPACING, SPACING, SPACING)
        top_row = _tight(QHBoxLayout())
        top_row.addWidget(self.fold_button)
        top_row.addWidget(target_area, 1)
        layout.addLayout(top_row)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(status_area)
        self._foldable = (target_area, self.tabs, status_area)

        self._set_busy(False)
        self.refresh_targets()
        self.status.setText("\n".join(backend.problems()) or "Ready.")

    def _build_type_tab(self) -> QWidget:
        self.input = NumberedTextBox(
            "Text to type into the target window.\nSelect a part of it to send only that part."
        )
        self.layout_choice = QComboBox()
        self.layout_choice.addItems(LAYOUTS)
        self.layout_choice.setCurrentText(DEFAULT_LAYOUT)
        self.layout_choice.setToolTip(
            "Keyboard layout set on the remote server. Press Test layout to check it."
        )
        self.key_delay = self._delay_box(Pace.key, "Raise this if characters get lost or repeated.")
        self.line_delay = self._delay_box(Pace.line, "Extra wait after each Enter.")
        self.final_enter = QCheckBox("Enter at the end")
        self.test_button = QPushButton("Test layout")
        self.test_button.setToolTip(
            "Type a line of symbols into the target, without Enter, and tell what to look for."
        )
        self.test_button.clicked.connect(lambda: self._with_target(self._test_layout))
        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(lambda: self._with_target(self._send))

        options = _tight(QHBoxLayout())
        for label, widget in (
            ("Layout:", self.layout_choice),
            ("Key interval:", self.key_delay),
            ("After Enter:", self.line_delay),
        ):
            options.addWidget(QLabel(label))
            options.addWidget(widget)
        options.addStretch(1)
        actions = _tight(QHBoxLayout())
        actions.addWidget(self.final_enter)
        actions.addStretch(1)
        actions.addWidget(self.test_button)
        actions.addWidget(self.send_button)

        tab = QWidget()
        layout = _tight(QVBoxLayout(tab))
        layout.addWidget(self.input, 1)
        layout.addLayout(options)
        layout.addLayout(actions)
        return tab

    def _build_read_tab(self) -> QWidget:
        self.screen = ScreenView()
        self.screen.region_changed.connect(self._region_changed)
        self.output = TextBox("Recognized text. Check it before use: OCR makes mistakes.")
        self.output.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.read_button = QPushButton("Read screen")
        self.read_button.clicked.connect(lambda: self._with_target(self._read))
        self.whole_button = QPushButton("Whole window")
        self.whole_button.setToolTip("Forget the marked part and read the whole window.")
        self.whole_button.clicked.connect(self.screen.clear_region)
        self.copy_button = QPushButton("Copy")
        self.copy_button.clicked.connect(self._copy)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.screen)
        splitter.addWidget(self.output)
        actions = _tight(QHBoxLayout())
        actions.addWidget(self.read_button)
        actions.addWidget(self.whole_button)
        actions.addStretch(1)
        actions.addWidget(self.copy_button)

        tab = QWidget()
        layout = _tight(QVBoxLayout(tab))
        layout.addWidget(splitter, 1)
        layout.addLayout(actions)
        return tab

    def _build_about_tab(self) -> QWidget:
        self._release: update.Release | None = None
        self.release_notes = TextBox("What is new appears here when there is an update.")
        self.release_notes.setReadOnly(True)
        self.update_button = QPushButton("Check for updates")
        self.update_button.clicked.connect(self._check_or_update)

        actions = _tight(QHBoxLayout())
        actions.addWidget(QLabel(f"{APP_NAME} {__version__}"))
        actions.addStretch(1)
        actions.addWidget(self.update_button)

        tab = QWidget()
        layout = _tight(QVBoxLayout(tab))
        layout.addWidget(self.release_notes, 1)
        layout.addLayout(actions)
        return tab

    @staticmethod
    def _delay_box(seconds: float, tip: str) -> QSpinBox:
        box = QSpinBox()
        box.setRange(2, 5000)
        box.setSuffix(" ms")
        box.setValue(round(seconds * 1000))
        box.setToolTip(tip)
        return box

    # Folding

    def _toggle_fold(self) -> None:
        size, self._open_size = self._open_size, None if self._open_size else self.size()
        folded = self._open_size is not None
        for widget in self._foldable:
            widget.setVisible(not folded)
        self.fold_button.setText("Unfold" if folded else "Fold")
        self.layout().activate()  # Update the minimum size, which limits resize().
        self.resize(self.sizeHint() if folded else size)
        if not folded:
            self._move_onto_screen()
        elif self._moved_to_fit and self.pos() == self._moved_to_fit[1]:
            self.move(self._moved_to_fit[0])

    def _move_onto_screen(self) -> None:
        """Bring the window into view after it was unfolded near an edge of the screen."""
        area = self.windowHandle().screen().availableGeometry()
        frame = self.frameGeometry()
        before = self.pos()
        after = QPoint(
            max(area.left(), min(before.x(), area.right() + 1 - frame.width())),
            max(area.top(), min(before.y(), area.bottom() + 1 - frame.height())),
        )
        self._moved_to_fit = (before, after) if after != before else None
        if self._moved_to_fit:
            self.move(after)

    # Target window

    def refresh_targets(self) -> None:
        selected = self.targets.currentData()
        self.targets.clear()
        self.targets.addItem(f"Foremost window (except {APP_NAME})", FOREMOST)
        self.targets.addItem(f"Window I click within {COUNTDOWN_SECONDS} seconds", CLICKED)
        if selected == CLICKED:
            self.targets.setCurrentIndex(1)
        try:
            windows = self._backend.list_windows()
        except PlatformError as exc:
            self.status.setText(str(exc))
            return
        for window in windows:
            name = " — ".join(part for part in (window.title, window.app) if part)
            self.targets.addItem(name or f"Window {window.id}", window)
            if isinstance(selected, Window) and window.id == selected.id:
                self.targets.setCurrentIndex(self.targets.count() - 1)

    def _with_target(self, action: Callable[[Window], None]) -> None:
        """Call the action with the target, after a countdown if it is still to be clicked."""
        target = self.targets.currentData()
        self._cancel.clear()
        if target == CLICKED:
            self._start_countdown(action)
            return
        if target == FOREMOST:
            try:
                target = self._backend.foremost_window()
            except PlatformError as exc:
                self.status.setText(str(exc))
                return
            if target is None:
                self.status.setText("There is no other window in view.")
                return
        action(target)

    def _start_countdown(self, action: Callable[[Window], None]) -> None:
        self._after_countdown = action
        self._seconds_left = COUNTDOWN_SECONDS
        self._set_busy(True)
        self.stop_button.setEnabled(True)
        self._show_countdown()
        self._countdown.start()

    def _show_countdown(self) -> None:
        self.status.setText(f"Click into the target window now … {self._seconds_left}")

    def _tick(self) -> None:
        self._seconds_left -= 1
        if self._seconds_left > 0:
            self._show_countdown()
            return
        self._countdown.stop()
        self._set_busy(False)
        try:
            active = self._backend.active_window()
            window = next((w for w in self._backend.list_windows() if w.id == active), None)
        except PlatformError as exc:
            self.status.setText(str(exc))
            return
        if window is None:
            self.status.setText("No other window was clicked.")
            return
        self._after_countdown(window)

    # Sending keys

    def _send(self, window: Window) -> None:
        cursor = self.input.textCursor()
        if cursor.hasSelection():
            start = cursor.selectionStart()
            text = cursor.selectedText().replace("\u2029", "\n").replace("\u2028", "\n")
        else:
            start = 0
            text = self.input.toPlainText()
        text = normalize(text)
        length = len(text)
        if self.final_enter.isChecked() and not text.endswith("\n"):
            text += "\n"
        if not text:
            self.status.setText("There is no text to send.")
            return
        try:
            # Report bad characters before moving the focus.
            to_strokes(text, self.layout_choice.currentText())
        except UnsupportedTextError as exc:
            self.status.setText(f"Not sent: {exc}")
            return

        def succeeded() -> None:
            self.status.setText(f"Sent all {len(text)} characters.")

        def stopped(sent: int) -> None:
            if 0 < sent < length:
                # Leave the rest selected, so that Send continues from there.
                rest = self.input.textCursor()
                rest.setPosition(start + sent)
                rest.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
                self.input.setTextCursor(rest)

        self._type(window, text, succeeded, stopped)

    def _test_layout(self, window: Window) -> None:
        layout = self.layout_choice.currentText()

        def explain() -> None:
            lines = ["Now look at the target. It shows"]
            lines.append(f"<code>{escape(LAYOUT_TEST)}</code> if <b>{layout}</b> is right,")
            for other in LAYOUTS:
                if other != layout:
                    seen = escape(misread(LAYOUT_TEST, layout, other))
                    lines.append(f"<code>{seen}</code> if you need <b>{other}</b>.")
            self.status.setText("<br>".join(lines))

        self._type(window, LAYOUT_TEST, explain)

    def _type(
        self,
        window: Window,
        text: str,
        succeeded: Callable[[], None],
        stopped: Callable[[int], None] = lambda _: None,
    ) -> None:
        layout = self.layout_choice.currentText()
        pace = Pace(key=self.key_delay.value() / 1000, line=self.line_delay.value() / 1000)

        def work(worker: Worker) -> None:
            type_text(
                self._backend, window, text, layout, pace, self._cancel, worker.progressed.emit
            )

        def failed(exc: Exception) -> None:
            if not isinstance(exc, TypingStopped):
                self.status.setText(f"Failed: {exc}")
                return
            self.status.setText(f"{exc} Sent {exc.sent} of {len(text)} characters.")
            stopped(exc.sent)

        def progressed(sent: int) -> None:
            self.status.setText(f"Sent {sent} / {len(text)}")

        self._start(work, lambda _: succeeded(), failed, progressed)
        self.stop_button.setEnabled(True)

    # Reading the screen

    def _read(self, window: Window) -> None:
        self.status.setText("Capturing …")
        self._start(lambda _: self._backend.capture(window), self._captured, self._report)

    def _captured(self, image: np.ndarray) -> None:
        self._image = image
        self.screen.show_image(image)
        self._recognize()

    def _region_changed(self) -> None:
        self._set_busy(self._worker is not None)
        if self._image is not None and self._worker is None:
            self._recognize()

    def _recognize(self) -> None:
        image = self.screen.crop(self._image)
        self.status.setText("Recognizing text …")
        self._start(lambda _: self._reader.read(image), self._recognized, self._report)

    def _recognized(self, text: str) -> None:
        self.output.setPlainText(text)
        self.status.setText(f"Read {len(text.splitlines())} lines." if text else "No text found.")

    def _copy(self) -> None:
        text = self.output.toPlainText()
        QGuiApplication.clipboard().setText(text)
        self.status.setText(f"Copied {len(text)} characters.")

    # Updating

    def look_for_update(self) -> None:
        """Look for a newer version without disturbing the user.

        Nothing is disabled meanwhile, and a failure is not shown: working without a
        connection is normal. A daemon thread does not delay quitting either.
        """

        def look() -> None:
            try:
                release = update.find_update()
            except update.UpdateError:
                return
            if release:
                self._update_found.emit(release)

        threading.Thread(target=look, daemon=True).start()

    def _check_or_update(self) -> None:
        if self._release:
            self._update(self._release)
            return
        self.status.setText("Looking for a newer version …")
        self._start(lambda _: update.find_update(), self._checked, self._report)

    def _checked(self, release: update.Release | None) -> None:
        if release is None:
            self.status.setText("There is no newer version.")
            return
        self._offer(release)
        self.status.setText(f"Version {release.version} is available.")

    def _offer(self, release: update.Release) -> None:
        self._release = release
        self.release_notes.setPlainText(release.notes)
        self.update_button.setText(f"Update to {release.version} and restart")
        self.update_button.setToolTip("The text under Type is not kept.")
        self.update_notice.setText(f'<a href="#">Version {release.version} is available</a>')
        self.update_notice.show()

    def _update(self, release: update.Release) -> None:
        def progressed(percent: int) -> None:
            self.status.setText(
                f"Downloading … {percent} %" if percent < 100 else "Checking the new version …"
            )

        def failed(exc: Exception) -> None:
            if self._cancel.is_set():
                self.status.setText("Stopped.")
            else:
                self._report(exc)

        self._cancel.clear()
        progressed(0)
        self._start(
            lambda worker: update.prepare(release, worker.progressed.emit, self._cancel),
            self._restart,
            failed,
            progressed,
        )
        self.stop_button.setEnabled(True)

    def _restart(self, staging: Path) -> None:
        update.start_finishing(staging)
        self.close()

    def show_update_outcome(self, staging: Path) -> None:
        self.status.setText("\n".join([update.outcome(staging), *self._backend.problems()]))

    # Running work in the background

    def _start(
        self,
        work: Callable[[Worker], object],
        succeeded: Callable[[object], None],
        failed: Callable[[Exception], None],
        progressed: Callable[[int], None] | None = None,
    ) -> None:
        worker = Worker(self, work)
        self._worker = worker
        self._set_busy(True)

        def done(_) -> None:
            self._worker = None
            self._set_busy(False)

        # "done" comes first: the other handlers may start the next worker.
        worker.succeeded.connect(done)
        worker.succeeded.connect(succeeded)
        worker.failed.connect(done)
        worker.failed.connect(failed)
        if progressed:
            worker.progressed.connect(progressed)
        worker.start()

    def _report(self, exc: Exception) -> None:
        self.status.setText(f"Failed: {exc}")

    def stop(self) -> None:
        self._cancel.set()
        if self._countdown.isActive():
            self._countdown.stop()
            self._set_busy(False)
            self.status.setText("Stopped.")

    def _set_busy(self, busy: bool) -> None:
        for widget in (
            self.targets,
            self.refresh_button,
            self.test_button,
            self.send_button,
            self.read_button,
            self.update_button,
            self.screen,
        ):
            widget.setEnabled(not busy)
        self.input.setReadOnly(busy)
        self.whole_button.setEnabled(not busy and self.screen.has_region())
        self.stop_button.setEnabled(False)  # Whoever can be stopped enables it.

    def closeEvent(self, event) -> None:
        self._countdown.stop()
        self._cancel.set()
        if self._worker:
            self._worker.wait()
        super().closeEvent(event)
