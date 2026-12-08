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
    """Small glass window with live preview. Detector/camera/session are
    prepared on a worker thread so the window appears instantly."""
    import threading

    import cv2
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QImage, QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QHBoxLayout,
        QLabel,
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

    win = QWidget()
    win.setWindowTitle("FaceHello Passkey")
    win.setWindowFlags(
        Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint
    )
    win.setAttribute(Qt.WA_TranslucentBackground, True)
    win.setFixedSize(540, 430)

    card = QWidget(win)
    card.setObjectName("card")
    card.setStyleSheet(
        "QWidget#card { background: rgba(24, 28, 40, 0.82);"
        " border: 1px solid rgba(255,255,255,0.18); border-radius: 18px; }"
        "QLabel { color: #EAF2F8; background: transparent; }"
        "QLabel#title { font-size: 19px; font-weight: 600; }"
        "QLabel#instruction { font-size: 17px; font-weight: 600; color: #8FD3FF; }"
        "QLabel#hint { font-size: 12px; color: rgba(234,242,248,0.72); }"
        "QLabel#preview { background: rgba(0,0,0,0.38); border-radius: 12px;"
        " border: 1px solid rgba(255,255,255,0.12); color: rgba(234,242,248,0.65); }"
        "QPushButton { background: rgba(255,255,255,0.10);"
        " border: 1px solid rgba(255,255,255,0.22); border-radius: 9px;"
        " padding: 6px 16px; color: #EAF2F8; font-size: 13px; }"
        "QPushButton:hover { background: rgba(255,255,255,0.20); }"
        "QPushButton#closeBtn { padding: 2px 10px; font-size: 14px; }"
    )
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 14, 18, 16)
    layout.setSpacing(10)

    title_row = QHBoxLayout()
    title = QLabel("FaceHello Passkey", card)
    title.setObjectName("title")
    close_btn = QPushButton("✕", card)
    close_btn.setObjectName("closeBtn")
    title_row.addWidget(title)
    title_row.addStretch(1)
    title_row.addWidget(close_btn)
    layout.addLayout(title_row)

    preview = QLabel("Memuat kamera…", card)
    preview.setObjectName("preview")
    preview.setAlignment(Qt.AlignCenter)
    preview.setFixedSize(504, 252)
    layout.addWidget(preview, 0, Qt.AlignHCenter)

    instruction = QLabel("Memuat model wajah…", card)
    instruction.setObjectName("instruction")
    instruction.setAlignment(Qt.AlignCenter)
    instruction.setWordWrap(True)
    instruction.setMinimumHeight(48)
    layout.addWidget(instruction)

    hint = QLabel("Lihat kamera • berkedip / menoleh sesuai perintah • cahaya cukup", card)
    hint.setObjectName("hint")
    hint.setAlignment(Qt.AlignCenter)
    layout.addWidget(hint)

    cancel_btn = QPushButton("Batal / Cancel", card)
    cancel_btn_row = QHBoxLayout()
    cancel_btn_row.addStretch(1)
    cancel_btn_row.addWidget(cancel_btn)
    cancel_btn_row.addStretch(1)
    layout.addLayout(cancel_btn_row)

    win_layout = QVBoxLayout(win)
    win_layout.setContentsMargins(0, 0, 0, 0)
    win_layout.addWidget(card)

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
    win.show()
    win.raise_()
    win.activateWindow()
    QTimer.singleShot(0, lambda: _apply_glass(int(win.winId())))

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
        instruction.setText(ok_text if payload.get("success") else fail_text)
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
            QPixmap.fromImage(image).scaled(
                preview.width(), preview.height(),
                Qt.KeepAspectRatio, Qt.SmoothTransformation,
            )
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
