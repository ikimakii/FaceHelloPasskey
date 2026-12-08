#pragma once
#include <windows.h>

// FaceHello Passkey: webcam face verification gate.
// Runs the FaceHello verification helper (InsightFace + MediaPipe liveness,
// enrolled templates from the FaceHello store) as a child process and
// returns S_OK only on an explicit success result. Fail closed otherwise.
namespace FaceVerify
{
    HRESULT VerifyFaceToUnlock();
}
