// FaceHello Passkey: face verification gate implementation.
// Spawns the FaceHello python helper (faceverify_once.py) as a child process,
// captures its stdout, and succeeds only when the helper reports
// "success": true AND exits with code 0. Any timeout, missing helper,
// parse failure or child failure is a hard failure (fail closed).
#include "pch.h"
#include "FaceVerify.h"

#include <string>
#include <thread>

namespace FaceVerify
{
    namespace
    {
        bool FileExists(const std::wstring& path)
        {
            DWORD attr = GetFileAttributesW(path.c_str());
            return attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY);
        }

        std::wstring GetEnvVar(const wchar_t* name)
        {
            std::wstring buffer(32768, L'\0');
            DWORD len = GetEnvironmentVariableW(name, buffer.data(), static_cast<DWORD>(buffer.size()));
            if (len == 0 || len >= buffer.size())
            {
                return {};
            }
            buffer.resize(len);
            return buffer;
        }

        std::wstring LocalAppDataFolder()
        {
            auto local = GetEnvVar(L"LOCALAPPDATA");
            if (!local.empty())
            {
                return local;
            }
            return L".";
        }

        std::wstring QuoteArg(const std::wstring& arg)
        {
            std::wstring out = L"\"";
            for (wchar_t c : arg)
            {
                if (c == L'"')
                {
                    out += L"\\\"";
                }
                else
                {
                    out += c;
                }
            }
            out += L"\"";
            return out;
        }

        void LogLine(const std::wstring& message)
        {
            std::wstring dir = LocalAppDataFolder() + L"\\FaceHelloPasskey";
            CreateDirectoryW(dir.c_str(), nullptr);
            std::wstring path = dir + L"\\faceverify-plugin.log";

            SYSTEMTIME st{};
            GetLocalTime(&st);
            char stamp[64]{};
            snprintf(stamp, sizeof(stamp), "%04d-%02d-%02d %02d:%02d:%02d ",
                st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond);

            HANDLE h = CreateFileW(path.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (h == INVALID_HANDLE_VALUE)
            {
                return;
            }
            DWORD written = 0;
            WriteFile(h, stamp, static_cast<DWORD>(strlen(stamp)), &written, nullptr);
            std::string narrow;
            narrow.reserve(message.size());
            for (wchar_t c : message)
            {
                narrow.push_back(c < 0x80 ? static_cast<char>(c) : '?');
            }
            WriteFile(h, narrow.data(), static_cast<DWORD>(narrow.size()), &written, nullptr);
            WriteFile(h, "\n", 1, &written, nullptr);
            CloseHandle(h);
        }

        std::wstring ResolvePython()
        {
            auto env = GetEnvVar(L"FACEHELLO_PYTHON");
            if (!env.empty() && FileExists(env))
            {
                return env;
            }
            // Prefer pythonw.exe: the helper shows its own glass GUI window
            // and must never open a terminal/console window.
            std::wstring bundledW = L"C:\\Program Files\\FaceHello\\python\\pythonw.exe";
            if (FileExists(bundledW))
            {
                return bundledW;
            }
            std::wstring bundled = L"C:\\Program Files\\FaceHello\\python\\python.exe";
            if (FileExists(bundled))
            {
                return bundled;
            }
            return L"pythonw.exe";
        }

        std::wstring ResolveHelperScript()
        {
            auto env = GetEnvVar(L"FACEVERIFY_HELPER");
            if (!env.empty() && FileExists(env))
            {
                return env;
            }
            std::wstring local = LocalAppDataFolder() + L"\\FaceHelloPasskey\\faceverify_once.py";
            if (FileExists(local))
            {
                return local;
            }
            std::wstring installed = L"C:\\Program Files\\FaceHello\\faceverify_once.py";
            if (FileExists(installed))
            {
                return installed;
            }
            wchar_t exePath[MAX_PATH]{};
            DWORD len = GetModuleFileNameW(nullptr, exePath, MAX_PATH);
            if (len > 0 && len < MAX_PATH)
            {
                std::wstring exe(exePath, len);
                auto pos = exe.find_last_of(L"\\/");
                if (pos != std::wstring::npos)
                {
                    std::wstring beside = exe.substr(0, pos + 1) + L"faceverify_once.py";
                    if (FileExists(beside))
                    {
                        return beside;
                    }
                    std::wstring subdir = exe.substr(0, pos + 1) + L"FaceVerify\\faceverify_once.py";
                    if (FileExists(subdir))
                    {
                        return subdir;
                    }
                }
            }
            return {};
        }
    }

    HRESULT RunHelper(bool enroll)
    {
        std::wstring script = ResolveHelperScript();
        if (script.empty())
        {
            LogLine(L"faceverify: helper script not found (fail closed)");
            return E_FAIL;
        }

        std::wstring python = ResolvePython();
        LogLine(L"faceverify: starting python=" + python + L" script=" + script);

        SECURITY_ATTRIBUTES sa{};
        sa.nLength = sizeof(sa);
        sa.bInheritHandle = TRUE;

        HANDLE readPipe = nullptr;
        HANDLE writePipe = nullptr;
        if (!CreatePipe(&readPipe, &writePipe, &sa, 0))
        {
            LogLine(L"faceverify: CreatePipe failed (fail closed)");
            return E_FAIL;
        }
        SetHandleInformation(readPipe, HANDLE_FLAG_INHERIT, 0);

        HANDLE nulInput = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
            &sa, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);

        STARTUPINFOW si{};
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = nulInput != INVALID_HANDLE_VALUE ? nulInput : GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = writePipe;
        si.hStdError = writePipe;

        std::wstring cmdline = QuoteArg(python) + L" -u " + QuoteArg(script) + (enroll ? L" --enroll" : L"");

        PROCESS_INFORMATION pi{};
        BOOL created = CreateProcessW(python.c_str(), cmdline.data(), nullptr, nullptr, TRUE,
            0, nullptr, nullptr, &si, &pi);
        if (!created)
        {
            LogLine(L"faceverify: CreateProcess failed (fail closed)");
            CloseHandle(readPipe);
            CloseHandle(writePipe);
            if (nulInput != INVALID_HANDLE_VALUE)
            {
                CloseHandle(nulInput);
            }
            return E_FAIL;
        }

        CloseHandle(writePipe);
        writePipe = nullptr;
        if (nulInput != INVALID_HANDLE_VALUE)
        {
            CloseHandle(nulInput);
            nulInput = INVALID_HANDLE_VALUE;
        }

        // The helper shows its own small glass window (always-on-top,
        // centered) - there is no console window to position anymore.
        std::string captured;
        std::thread reader([&captured, readPipe]()
        {
            char buffer[1024]{};
            DWORD read = 0;
            while (ReadFile(readPipe, buffer, sizeof(buffer), &read, nullptr) && read > 0)
            {
                captured.append(buffer, read);
            }
        });

        DWORD wait = WaitForSingleObject(pi.hProcess, enroll ? 300000 : 120000);
        DWORD exitCode = ERROR_TIMEOUT;
        if (wait != WAIT_OBJECT_0)
        {
            LogLine(L"faceverify: timeout, terminating helper (fail closed)");
            TerminateProcess(pi.hProcess, ERROR_TIMEOUT);
            WaitForSingleObject(pi.hProcess, 5000);
        }
        else
        {
            GetExitCodeProcess(pi.hProcess, &exitCode);
        }

        CloseHandle(pi.hProcess);
        CloseHandle(pi.hThread);
        if (reader.joinable())
        {
            reader.join();
        }
        CloseHandle(readPipe);

        const std::string marker = "FACEVERIFY_RESULT ";
        auto pos = captured.rfind(marker);
        bool reportedSuccess = false;
        std::string resultLine;
        if (pos != std::string::npos)
        {
            resultLine = captured.substr(pos);
            auto nl = resultLine.find('\n');
            if (nl != std::string::npos)
            {
                resultLine = resultLine.substr(0, nl);
            }
            reportedSuccess = resultLine.find("\"success\": true") != std::string::npos ||
                              resultLine.find("\"success\":true") != std::string::npos;
        }

        LogLine(L"faceverify: exit=" + std::to_wstring(exitCode) +
            L" reportedSuccess=" + (reportedSuccess ? L"true" : L"false") +
            L" result=" + std::wstring(resultLine.begin(), resultLine.end()));

        if (reportedSuccess && exitCode == 0)
        {
            return S_OK;
        }
        return E_FAIL;
    }

    HRESULT VerifyFaceToUnlock()
    {
        return RunHelper(false);
    }

    HRESULT EnrollFace()
    {
        return RunHelper(true);
    }

    bool EngineAvailable()
    {
        return FileExists(ResolvePython()) && !ResolveHelperScript().empty();
    }
}
