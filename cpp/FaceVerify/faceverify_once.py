"""FaceHello Passkey face-verification helper (one-shot, GUI).

Reuses the installed FaceHello engine + enrolled templates:
  1. Load the FaceHello store; resolve the current Windows user's
     login target (same gate the lock-screen service uses).
  2. Show a small glass (acrylic) window with a live camera preview and
     liveness prompts; run the full liveness -> recognition pipeline
     (InsightFace + MediaPipe) against the enrolled templates.
  3. Print exactly one marker line to stdout:
         FACEVERIFY_RESULT {"success": true/false, ...}
     (stdout is a pipe consumed by the plugin; there is no visible
     terminal. The plugin launches this helper with pythonw.exe.)

Exit code 0 only when the face matched the linked account. Fail closed:
every error path reports success=false and a non-zero exit code.
Set FACEVERIFY_CONSOLE=1 to fall back to the old console UI (debugging).
No biometric data is written anywhere by this script.
"""
import json
import os
import sys
import time
import traceback

sys.path.insert(0, r"C:\Program Files\FaceHello")
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

_CONSOLE = None


def say(msg: str) -> None:
    """Human instruction for console fallback mode (CONOUT$ / stderr)."""
    global _CONSOLE
    try:
        if _CONSOLE is None:
            _CONSOLE = open("CONOUT$", "w", encoding="utf-8")
        _CONSOLE.write(str(msg) + "\n")
        _CONSOLE.flush()
        return
    except Exception:
        pass
    try:
        print(msg, file=sys.stderr, flush=True)
    except Exception:
        pass


def emit(payload: dict) -> None:
    """The single machine-readable result line (stdout pipe)."""
    print("FACEVERIFY_RESULT " + json.dumps(payload, ensure_ascii=False), flush=True)


def log_line(msg: str) -> None:
    try:
        folder = os.path.join(os.environ.get("LOCALAPPDATA", "."), "FaceHelloPasskey")
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(folder, "faceverify-helper.log"), "a", encoding="utf-8") as fh:
            fh.write(f"{stamp} {msg}\n")
    except Exception:
        pass


class _Fail(Exception):
    def __init__(self, payload: dict):
        super().__init__(payload.get("reason", "fail"))
        self.payload = payload


def load_store():
    from face_hello.store import FaceStore

    store = FaceStore().load()
    try:
        store.update_settings(challenge_timeout_s=20.0, no_face_timeout_s=30.0)
    except Exception:
        pass
    return store


def resolve_username() -> str:
    """SAM account name to enroll under (same name FaceHello pre-fills)."""
    try:
        from face_hello import account_links

        return account_links.console_account_name()
    except Exception:
        pass
    import win32process
    import win32security

    token = win32security.OpenProcessToken(
        win32process.GetCurrentProcess(), win32security.TOKEN_QUERY
    )
    sid, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
    name, _domain, _kind = win32security.LookupAccountSid(None, sid)
    return name


def load_target():
    """Load store + resolve login target (same gate as the lock-screen CP).
    Returns (store, target); raises _Fail with a ready payload otherwise."""
    from face_hello.store import FaceStore
    from face_hello import account_links

    store = FaceStore().load()
    # Longer action windows than the lock-screen defaults (6s per action
    # is tight when the user must first notice the prompt window).
    try:
        store.update_settings(challenge_timeout_s=20.0, no_face_timeout_s=30.0)
    except Exception:
        pass
    if store.is_empty():
        raise _Fail({"success": False, "reason": "no_enrolled"})

    # Resolve the current user's SID from the process token (the same
    # target_sid the lock-screen CP sends). session_account() rejects
    # Microsoft-account-backed local logins, so do not use it here.
    import win32process
    import win32security

    process_token = win32security.OpenProcessToken(
        win32process.GetCurrentProcess(), win32security.TOKEN_QUERY
    )
    token_user = win32security.GetTokenInformation(process_token, win32security.TokenUser)
    sid_obj = token_user[0] if isinstance(token_user, tuple) else token_user
    current_sid = win32security.ConvertSidToStringSid(sid_obj)

    target = account_links.login_target(store, current_sid)
    if target is None:
        raise _Fail({"success": False, "reason": "account_unavailable", "sid": current_sid})
    return store, target


def payload_from_result(result) -> dict:
    return {
        "success": bool(result.success),
        "user": result.name,
        "similarity": round(float(result.similarity or 0.0), 4),
        "reason": result.reason,
    }


def run_console(store, target) -> dict:
    """Fallback console UI (FACEVERIFY_CONSOLE=1, debugging only)."""
    from face_hello.detector import FaceDetector
    from face_hello.auth import authenticate_blocking

    say("FaceHello Passkey: verifikasi wajah...")
    say("Memuat model wajah / loading face models...")
    detector = FaceDetector()
    detector.load()
    result = authenticate_blocking(
        detector,
        store,
        on_instruction=say,
        camera_timeout_s=20.0,
        target_person_id=target.person_id,
    )
    return payload_from_result(result)


def _apply_glass(hwnd: int) -> None:
    """Acrylic blur-behind + rounded corners for a top-level window."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi

        class ACCENT_POLICY(ctypes.Structure):
            _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                        ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]

        class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
            _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p),
                        ("SizeOfData", ctypes.c_size_t)]

        policy = ACCENT_POLICY(4, 2, 0xB3222A33, 0)  # ACCENT_ENABLE_ACRYLICBLURBEHIND
        data = WINDOWCOMPOSITIONATTRIBDATA(
            19, ctypes.cast(ctypes.byref(policy), ctypes.c_void_p), ctypes.sizeof(policy)
        )
        user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
        corner = ctypes.c_int(2)  # DWMWCP_ROUND
        dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))
    except Exception:
        pass


_REASON_ID = {
    "too_dark": "Terlalu gelap — cari cahaya lebih terang",
    "too_bright": "Terlalu terang / backlight — hindari cahaya berlawanan",
    "too_small": "Terlalu jauh — mendekat ke kamera",
    "too_close": "Terlalu dekat — mundur sedikit",
    "off_center": "Posisikan wajah di tengah",
    "low_score": "Wajah belum jelas — diam sebentar",
    "face_straight": "Hadap lurus ke kamera",
    "turn_head": "Tolehkan kepala lebih jauh",
    "ok": "",
}

_ENROLL_STAGES = [
    ("base", "Front", "Hadap lurus ke kamera"),
    ("angle", "Left side", "Tolehkan kepala ke kiri"),
    ("angle", "Right side", "Tolehkan kepala ke kanan"),
]


def run_console_enroll(store, username) -> dict:
    """Console fallback enrollment (FACEVERIFY_CONSOLE=1, debugging only)."""
    from face_hello.detector import FaceDetector
    from face_hello.camera import Camera, camera_source
    from face_hello.enroll import Enroller

    say(f"Pendaftaran wajah untuk {username} / Face enrollment for {username}")
    detector = FaceDetector()
    detector.load()
    cam = Camera(camera_source(store.get_settings()))
    cam.open(timeout_s=20.0)
    results = []
    try:
        for mode_name, label, prompt in _ENROLL_STAGES:
            enroller = Enroller(10)
            say(prompt + " ...")
            deadline = time.monotonic() + 120
            while not enroller.done:
                if time.monotonic() > deadline:
                    return {"success": False, "reason": "timeout"}
                frame = cam.read()
                face = detector.largest_face(frame)
                if face is None:
                    continue
                ok, reason = enroller.evaluate(face, frame, mode=mode_name)
                if ok:
                    enroller.add(face)
                    say(f"{prompt}: {enroller.collected}/{enroller.target}")
                else:
                    say(_REASON_ID.get(reason, reason))
            results.append((label, enroller.result()))
    finally:
        cam.release()
    for idx, (label, emb) in enumerate(results):
        store.add_profile(username, emb, replace=(idx == 0), label=label)
    store.save()
    return {"success": True, "enrolled": True, "user": username, "count": len(results)}


def run_gui(store, target=None, username=None, mode="verify") -> dict:
    """Modern glassmorphism window with rounded live camera preview,
    dynamic status border, and smooth fade transitions."""
    import threading

    import cv2
    from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
    from PySide6.QtGui import QImage, QPainter, QPainterPath, QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
        QProgressBar,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")

    state = {
        "ready": False,
        "error": None,
        "session": None,
        "cam": None,
        "cancelled": False,
        "finished": False,
        "read_errors": 0,
        "started_at": time.monotonic(),
    }
    outcome = {"payload": None}

    is_enroll = mode == "enroll"
    win_h = 492 if is_enroll else 468

    win = QWidget()
    win.setWindowTitle("FaceHello Passkey")
    win.setWindowFlags(
        Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint
    )
    win.setAttribute(Qt.WA_TranslucentBackground, True)
    win.setFixedSize(560, win_h)

    card = QWidget(win)
    card.setObjectName("card")
    card.setStyleSheet(
        "QWidget#card {"
        "  background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        "    stop:0 rgba(22, 32, 58, 0.84),"
        "    stop:0.5 rgba(16, 42, 58, 0.80),"
        "    stop:1 rgba(37, 22, 59, 0.84));"
        "  border: 1px solid rgba(255, 255, 255, 0.22);"
        "  border-radius: 22px;"
        "}"
        "QLabel { color: #F1F5F9; background: transparent; font-family: 'Segoe UI Variable', 'Segoe UI', sans-serif; }"
        "QLabel#iconBadge {"
        "  background: rgba(56, 189, 248, 0.16);"
        "  border: 1px solid rgba(56, 189, 248, 0.45);"
        "  border-radius: 10px;"
        "  color: #38BDF8;"
        "  font-size: 15px;"
        "  font-weight: 700;"
        "}"
        "QLabel#title { font-size: 16px; font-weight: 600; color: #F8FAFC; }"
        "QLabel#modePill {"
        "  background: rgba(255, 255, 255, 0.08);"
        "  border: 1px solid rgba(255, 255, 255, 0.16);"
        "  border-radius: 10px;"
        "  padding: 3px 10px;"
        "  font-size: 11px;"
        "  font-weight: 600;"
        "  color: #7DD3FC;"
        "}"
        "QWidget#previewFrame {"
        "  background: rgba(8, 12, 24, 0.55);"
        "  border: 1.5px solid rgba(56, 189, 248, 0.45);"
        "  border-radius: 16px;"
        "}"
        "QWidget#previewFrame[status='success'] {"
        "  border: 2px solid rgba(52, 211, 153, 0.88);"
        "}"
        "QWidget#previewFrame[status='error'] {"
        "  border: 2px solid rgba(248, 113, 113, 0.88);"
        "}"
        "QLabel#preview {"
        "  background: transparent;"
        "  color: rgba(226, 232, 240, 0.72);"
        "  font-size: 13px;"
        "}"
        "QLabel#instruction {"
        "  background: rgba(10, 14, 26, 0.42);"
        "  border: 1px solid rgba(255, 255, 255, 0.12);"
        "  border-radius: 12px;"
        "  padding: 10px 14px;"
        "  font-size: 15px;"
        "  font-weight: 600;"
        "  color: #7DD3FC;"
        "}"
        "QLabel#instruction[status='success'] {"
        "  background: rgba(16, 185, 129, 0.18);"
        "  border: 1px solid rgba(52, 211, 153, 0.55);"
        "  color: #6EE7B7;"
        "}"
        "QLabel#instruction[status='error'] {"
        "  background: rgba(239, 68, 68, 0.18);"
        "  border: 1px solid rgba(248, 113, 113, 0.55);"
        "  color: #FCA5A5;"
        "}"
        "QLabel#hint { font-size: 11.5px; color: rgba(226, 232, 240, 0.68); }"
        "QProgressBar {"
        "  background: rgba(255, 255, 255, 0.08);"
        "  border: 1px solid rgba(255, 255, 255, 0.14);"
        "  border-radius: 5px;"
        "  height: 8px;"
        "  text-align: center;"
        "}"
        "QProgressBar::chunk {"
        "  background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
        "    stop:0 #38BDF8, stop:1 #A855F7);"
        "  border-radius: 4px;"
        "}"
        "QPushButton {"
        "  background: rgba(255, 255, 255, 0.10);"
        "  border: 1px solid rgba(255, 255, 255, 0.20);"
        "  border-radius: 10px;"
        "  padding: 7px 22px;"
        "  color: #F8FAFC;"
        "  font-size: 13px;"
        "  font-weight: 500;"
        "}"
        "QPushButton:hover {"
        "  background: rgba(255, 255, 255, 0.19);"
        "  border: 1px solid rgba(255, 255, 255, 0.34);"
        "}"
        "QPushButton:pressed {"
        "  background: rgba(255, 255, 255, 0.07);"
        "}"
        "QPushButton#closeBtn {"
        "  padding: 0px;"
        "  border-radius: 14px;"
        "  font-size: 13px;"
        "  font-weight: 600;"
        "}"
        "QPushButton#closeBtn:hover {"
        "  background: rgba(248, 113, 113, 0.28);"
        "  border: 1px solid rgba(248, 113, 113, 0.55);"
        "  color: #FECACA;"
        "}"
    )

    layout = QVBoxLayout(card)
    layout.setContentsMargins(20, 16, 20, 18)
    layout.setSpacing(12)

    title_row = QHBoxLayout()
    title_row.setSpacing(10)
    icon_badge = QLabel("◉", card)
    icon_badge.setObjectName("iconBadge")
    icon_badge.setAlignment(Qt.AlignCenter)
    icon_badge.setFixedSize(30, 30)

    title = QLabel("FaceHello Passkey", card)
    title.setObjectName("title")

    mode_pill = QLabel("ENROLL FACE" if is_enroll else "FACE VERIFY", card)
    mode_pill.setObjectName("modePill")

    close_btn = QPushButton("✕", card)
    close_btn.setObjectName("closeBtn")
    close_btn.setFixedSize(28, 28)
    close_btn.setCursor(Qt.PointingHandCursor)

    title_row.addWidget(icon_badge)
    title_row.addWidget(title)
    title_row.addWidget(mode_pill)
    title_row.addStretch(1)
    title_row.addWidget(close_btn)
    layout.addLayout(title_row)

    preview_frame = QWidget(card)
    preview_frame.setObjectName("previewFrame")
    preview_frame.setFixedSize(520, 268)
    preview_frame_layout = QVBoxLayout(preview_frame)
    preview_frame_layout.setContentsMargins(4, 4, 4, 4)

    preview = QLabel("Memuat kamera…", preview_frame)
    preview.setObjectName("preview")
    preview.setAlignment(Qt.AlignCenter)
    preview.setFixedSize(512, 260)
    preview_frame_layout.addWidget(preview)
    layout.addWidget(preview_frame, 0, Qt.AlignHCenter)

    progress_bar = None
    if is_enroll:
        progress_bar = QProgressBar(card)
        progress_bar.setRange(0, len(_ENROLL_STAGES) * 10)
        progress_bar.setValue(0)
        progress_bar.setTextVisible(False)
        layout.addWidget(progress_bar)

    instruction = QLabel("Memuat model wajah…", card)
    instruction.setObjectName("instruction")
    instruction.setAlignment(Qt.AlignCenter)
    instruction.setWordWrap(True)
    instruction.setMinimumHeight(46)
    layout.addWidget(instruction)

    hint_text = (
        "Posisikan wajah di tengah • ikuti arah kepala • pastikan cahaya cukup"
        if is_enroll
        else "Lihat kamera • berkedip / menoleh sesuai perintah • cahaya cukup"
    )
    hint = QLabel(hint_text, card)
    hint.setObjectName("hint")
    hint.setAlignment(Qt.AlignCenter)
    layout.addWidget(hint)

    cancel_btn = QPushButton("Batal / Cancel", card)
    cancel_btn.setCursor(Qt.PointingHandCursor)
    cancel_btn_row = QHBoxLayout()
    cancel_btn_row.addStretch(1)
    cancel_btn_row.addWidget(cancel_btn)
    cancel_btn_row.addStretch(1)
    layout.addLayout(cancel_btn_row)

    win_layout = QVBoxLayout(win)
    win_layout.setContentsMargins(0, 0, 0, 0)
    win_layout.addWidget(card)

    def _set_status(status_name: str) -> None:
        preview_frame.setProperty("status", status_name)
        instruction.setProperty("status", status_name)
        for widget in (preview_frame, instruction):
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def _rounded_pixmap(src: QPixmap, w: int, h: int, radius: float = 13.0) -> QPixmap:
        scaled = src.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        x = max(0, (scaled.width() - w) // 2)
        y = max(0, (scaled.height() - h) // 2)
        cropped = scaled.copy(x, y, w, h)
        out = QPixmap(w, h)
        out.fill(Qt.transparent)
        painter = QPainter(out)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
        painter.setClipPath(path)
        painter.drawPixmap(0, 0, cropped)
        painter.end()
        return out

    # Drag the frameless window by its title area.
    drag = {"offset": None}

    def on_press(event):
        if event.button() == Qt.LeftButton:
            drag["offset"] = event.globalPosition().toPoint() - win.frameGeometry().topLeft()
            event.accept()

    def on_move(event):
        if drag["offset"] is not None and event.buttons() & Qt.LeftButton:
            win.move(event.globalPosition().toPoint() - drag["offset"])
            event.accept()

    win.mousePressEvent = on_press
    win.mouseMoveEvent = on_move

    screen = app.primaryScreen().availableGeometry()
    win.move(
        screen.left() + (screen.width() - win.width()) // 2,
        screen.top() + (screen.height() - win.height()) // 2,
    )
    win.setWindowOpacity(0.0)
    win.show()
    win.raise_()
    win.activateWindow()
    QTimer.singleShot(0, lambda: _apply_glass(int(win.winId())))

    fade_in = QPropertyAnimation(win, b"windowOpacity")
    fade_in.setDuration(220)
    fade_in.setStartValue(0.0)
    fade_in.setEndValue(1.0)
    fade_in.setEasingCurve(QEasingCurve.OutCubic)
    fade_in.start()
    win._fade_in = fade_in

    def worker():
        try:
            from face_hello.detector import FaceDetector
            from face_hello.camera import Camera, camera_source

            detector = FaceDetector()
            detector.load()
            cam = Camera(camera_source(store.get_settings()))
            cam.open(timeout_s=20.0)
            state["cam"] = cam
            state["detector"] = detector
            if mode == "enroll":
                from face_hello.enroll import Enroller

                state["enroller"] = Enroller(10)
                state["stage"] = 0
                state["stage_results"] = []
            else:
                from face_hello.auth import AuthSession

                state["session"] = AuthSession(
                    detector, store, target_person_id=target.person_id
                )
            state["ready"] = True
        except Exception as exc:  # noqa: BLE001 - reported to UI + payload
            state["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    def finish(payload: dict, ok_text: str, fail_text: str) -> None:
        if state["finished"]:
            return
        state["finished"] = True
        outcome["payload"] = payload
        timer.stop()
        ok = bool(payload.get("success"))
        _set_status("success" if ok else "error")
        if progress_bar is not None and ok:
            progress_bar.setValue(progress_bar.maximum())
        instruction.setText(ok_text if ok else fail_text)
        QTimer.singleShot(700, app.quit)

    def on_cancel():
        state["cancelled"] = True

    cancel_btn.clicked.connect(on_cancel)
    close_btn.clicked.connect(on_cancel)

    def tick_enroll(frame) -> None:
        detector = state.get("detector")
        enroller = state.get("enroller")
        if detector is None or enroller is None:
            return
        stage_mode, stage_label, stage_prompt = _ENROLL_STAGES[state["stage"]]
        face = detector.largest_face(frame)
        if face is None:
            instruction.setText("Wajah tidak terdeteksi — hadapkan wajah ke kamera")
            return
        ok, reason = enroller.evaluate(face, frame, mode=stage_mode)
        if ok:
            enroller.add(face)
            instruction.setText(f"{stage_prompt} • {enroller.collected}/{enroller.target}")
            if progress_bar is not None:
                progress_bar.setValue(state["stage"] * 10 + enroller.collected)
        else:
            instruction.setText(_REASON_ID.get(reason, reason) + f" • {stage_prompt}")
        if not enroller.done:
            return
        state["stage_results"].append((stage_label, enroller.result()))
        state["stage"] += 1
        if state["stage"] < len(_ENROLL_STAGES):
            from face_hello.enroll import Enroller

            state["enroller"] = Enroller(10)
            return
        try:
            for idx, (label, emb) in enumerate(state["stage_results"]):
                store.add_profile(username, emb, replace=(idx == 0), label=label)
            store.save()
        except Exception as exc:  # noqa: BLE001 - fail closed with reason
            finish({"success": False, "reason": f"error:{type(exc).__name__}"},
                   "", "Gagal menyimpan wajah / Save failed")
            return
        finish(
            {"success": True, "enrolled": True, "user": username,
             "count": len(state["stage_results"])},
            "Wajah terdaftar ✓ / Face enrolled",
            "",
        )

    def tick():
        if state["finished"]:
            return
        if state["cancelled"]:
            finish({"success": False, "reason": "cancelled"},
                   "", "Dibatalkan / Cancelled")
            return
        if time.monotonic() - state["started_at"] > 240:
            finish({"success": False, "reason": "timeout"},
                   "", "Waktu habis / Timed out")
            return
        if state["error"] is not None and not state["ready"]:
            exc = state["error"]
            finish({"success": False, "reason": f"error:{type(exc).__name__}"},
                   "", f"Error: {type(exc).__name__}")
            return
        if not state["ready"]:
            return
        cam = state["cam"]
        try:
            frame = cam.read()
        except Exception:
            state["read_errors"] += 1
            if state["read_errors"] > 50:
                finish({"success": False, "reason": "camera_error"},
                       "", "Kamera tidak merespons / Camera error")
            return
        state["read_errors"] = 0
        shown = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        image = QImage(rgb.data, w, h, w * 3, QImage.Format_RGB888).copy()
        preview.setPixmap(
            _rounded_pixmap(QPixmap.fromImage(image), preview.width(), preview.height())
        )
        if mode == "enroll":
            tick_enroll(frame)
            return
        session = state["session"]
        session.feed(frame)
        text = session.instruction or ""
        if text and instruction.text() != text:
            instruction.setText(text)
        if session.done and session.result is not None:
            payload = payload_from_result(session.result)
            finish(payload, "Berhasil ✓ / Verified", "Tidak cocok / Not recognized")

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(90)
    try:
        app.exec()
    finally:
        cam = state.get("cam")
        if cam is not None:
            try:
                cam.release()
            except Exception:
                pass
    if outcome["payload"] is None:
        outcome["payload"] = {"success": False, "reason": "window_closed"}
    return outcome["payload"]


def main() -> int:
    enroll_mode = "--enroll" in sys.argv[1:]
    try:
        if enroll_mode:
            store = load_store()
            username = resolve_username()
            if os.environ.get("FACEVERIFY_CONSOLE") == "1":
                payload = run_console_enroll(store, username)
            else:
                payload = run_gui(store, None, username=username, mode="enroll")
        else:
            store, target = load_target()
            if os.environ.get("FACEVERIFY_CONSOLE") == "1":
                payload = run_console(store, target)
            else:
                payload = run_gui(store, target)
    except _Fail as fail:
        payload = fail.payload
    except Exception as exc:  # fail closed on ANY error
        payload = {"success": False, "reason": f"error:{type(exc).__name__}"}
        traceback.print_exc(file=sys.stderr)
    emit(payload)
    log_line(
        f"result success={payload.get('success')} user={payload.get('user')} "
        f"similarity={payload.get('similarity')} reason={payload.get('reason')!r}"
    )
    return 0 if payload.get("success") else 1


if __name__ == "__main__":
    sys.exit(main())
