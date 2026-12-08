"""FaceHello Passkey face-verification helper (one-shot).

Reuses the installed FaceHello engine + enrolled templates:
  1. Load the FaceHello store; resolve the current Windows user's
     login target (same gate the lock-screen service uses).
  2. Open the configured webcam and run the full liveness -> recognition
     pipeline (InsightFace + MediaPipe) against the enrolled templates.
  3. Print exactly one marker line to stdout:
         FACEVERIFY_RESULT {"success": true/false, ...}
     Human instructions (blink / turn) go to the console window (CONOUT$).

Exit code 0 only when the face matched the linked account. Fail closed:
every error path reports success=false and a non-zero exit code.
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
    """Write a human instruction to the visible console window."""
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
    """The single machine-readable result line (stdout)."""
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


def main() -> int:
    say("FaceHello Passkey: verifikasi wajah...")
    say("FaceHello Passkey: verifying your face, please look at the camera...")
    try:
        from face_hello.store import FaceStore
        from face_hello.detector import FaceDetector
        from face_hello.auth import authenticate_blocking
        from face_hello import account_links

        store = FaceStore().load()
        if store.is_empty():
            emit({"success": False, "reason": "no_enrolled"})
            log_line("fail no_enrolled")
            return 1

        # Resolve the current user's SID from the process token (the same
        # target_sid the lock-screen CP sends). session_account() rejects
        # Microsoft-account-backed local logins, so do not use it here.
        import win32process
        import win32security

        process_token = win32security.OpenProcessToken(
            win32process.GetCurrentProcess(), win32security.TOKEN_QUERY
        )
        token_user = win32security.GetTokenInformation(
            process_token, win32security.TokenUser
        )
        sid_obj = token_user[0] if isinstance(token_user, tuple) else token_user
        current_sid = win32security.ConvertSidToStringSid(sid_obj)

        target = account_links.login_target(store, current_sid)
        if target is None:
            emit({"success": False, "reason": "account_unavailable", "sid": current_sid})
            log_line(f"fail account_unavailable sid={current_sid}")
            return 1

        say("Memuat model wajah...")
        say("Loading face models...")
        detector = FaceDetector()
        detector.load()

        result = authenticate_blocking(
            detector,
            store,
            on_instruction=say,
            camera_timeout_s=20.0,
            target_person_id=target.person_id,
        )

        payload = {
            "success": bool(result.success),
            "user": result.name,
            "similarity": round(float(result.similarity or 0.0), 4),
            "reason": result.reason,
        }
        emit(payload)
        log_line(f"result success={payload['success']} user={payload['user']} "
                 f"similarity={payload['similarity']} reason={payload['reason']!r}")
        return 0 if result.success else 1
    except Exception as exc:  # fail closed on ANY error
        emit({"success": False, "reason": f"error:{type(exc).__name__}"})
        log_line(f"exception {type(exc).__name__}: {exc}")
        traceback.print_exc(file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
