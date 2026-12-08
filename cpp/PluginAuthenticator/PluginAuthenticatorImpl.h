#pragma once
#include <pch.h>
#include <pluginauthenticator.h>
#include <winrt/Microsoft.UI.Xaml.h>
#include <winrt/Microsoft.UI.Xaml.Controls.h>
#include <vector>

static constexpr GUID facehelloplugin_guid // 47672d57-3c93-4671-ad2f-f8a7367e3925 (FaceHello Passkey)
{
    0x47672d57, 0x3c93, 0x4671, { 0xad, 0x2f, 0xf8, 0xa7, 0x36, 0x7e, 0x39, 0x25 }
};
static_assert(facehelloplugin_guid.Data1 != 0x7fa07696, "Please replace the GUID value facehelloplugin_guid above with your GUID using guidgen.exe");

static constexpr wchar_t contosoplugin_key_domain[] = L"facehello-passkey/";

namespace winrt::PasskeyManager::implementation
{
    enum class PluginOperationType
    {
        MakeCredential = 0,
        GetAssertion = 1
    };

    struct ContosoPlugin : winrt::implements<ContosoPlugin, IPluginAuthenticator>
    {
        HRESULT __stdcall MakeCredential(__RPC__in PCWEBAUTHN_PLUGIN_OPERATION_REQUEST pPluginMakeCredentialRequest, __RPC__out PWEBAUTHN_PLUGIN_OPERATION_RESPONSE response) noexcept;
        HRESULT __stdcall GetAssertion(__RPC__in PCWEBAUTHN_PLUGIN_OPERATION_REQUEST pPluginGetAssertionRequest, __RPC__out PWEBAUTHN_PLUGIN_OPERATION_RESPONSE response) noexcept;
        HRESULT __stdcall CancelOperation(__RPC__in PCWEBAUTHN_PLUGIN_CANCEL_OPERATION_REQUEST pCancelRequest);
        HRESULT __stdcall GetLockStatus(__RPC__out PLUGIN_LOCK_STATUS* lockStatus) noexcept;

        HRESULT PerformUserVerification(
            HWND hWnd,
            GUID transactionId,
            PluginOperationType operationType,
            const std::vector<BYTE>& requestBuffer,
            wil::shared_cotaskmem_string rpName,
            wil::shared_cotaskmem_string userName);

        wil::shared_event m_hPluginOpCompletedEvent;
        wil::shared_event m_hAppReadyForPluginOpEvent;
        wil::shared_event m_hPluginCancelOperationEvent;
        ContosoPlugin() = delete;
        // Contructor that takes in the event that set hPluginOpCompletedEvent
        ContosoPlugin(wil::shared_event hPluginOpCompletedEvent,
            wil::shared_event hAppReadyForPluginOpEvent,
            wil::shared_event hPluginUserCancelEvent) :
            m_hPluginOpCompletedEvent(hPluginOpCompletedEvent),
            m_hAppReadyForPluginOpEvent(hAppReadyForPluginOpEvent),
            m_hPluginCancelOperationEvent(hPluginUserCancelEvent)
        {
        }
    };

    struct ContosoPluginFactory : implements<ContosoPluginFactory, IClassFactory>
    {
        HRESULT __stdcall CreateInstance(::IUnknown* outer, GUID const& iid, void** result) noexcept;
        HRESULT __stdcall LockServer(BOOL) noexcept;
        wil::shared_event m_hPluginOpCompletedEvent;
        wil::shared_event m_hAppReadyForPluginOpEvent;
        wil::shared_event m_hPluginCancelOperationEvent;
        ContosoPluginFactory() = delete;
        ContosoPluginFactory(wil::shared_event hPluginOpCompletedEvent,
            wil::shared_event hAppReadyForPluginOpEvent,
            wil::shared_event hPluginUserCancelEvent) :
            m_hPluginOpCompletedEvent(hPluginOpCompletedEvent),
            m_hAppReadyForPluginOpEvent(hAppReadyForPluginOpEvent),
            m_hPluginCancelOperationEvent(hPluginUserCancelEvent)
        {
        }
    };
}
