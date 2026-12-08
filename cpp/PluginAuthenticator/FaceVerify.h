#pragma once
#include <windows.h>

// FaceHello Passkey: webcam face verification gate.
// Runs the FaceHello verification helper (InsightFace + MediaPipe liveness,
// enrolled templates from the FaceHello store) as a child process and
// returns S_OK only on an explicit success result. Fail closed otherwise.
namespace FaceVerify
{
    HRESULT VerifyFaceToUnlock();
    // Opens the glass enrollment window (front / left / right captures) and
    // saves the templates into the FaceHello store for the current user.
    HRESULT EnrollFace();
    // True when a FaceHello python runtime + helper script are available.
    bool EngineAvailable();
}
