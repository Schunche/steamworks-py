// Hand-written wrappers for signatures the generator deliberately does not guess:
//   * SteamNetworkingMessage_t (owned by the caller until Release()d or sent)
//   * ISteamNetworkingMessages/Sockets receive/send, ISteamNetworkingUtils::AllocateMessage
//   * ISteamHTMLSurface nested enums and string-array parameter
// Each addition shrinks the "skipped" list in codegen_report.txt; see config.EXCLUDE_*.
#include "common.h"

namespace {

// Owning handle for a SteamNetworkingMessage_t, bound under the C++ name.
struct NetMsg {
    SteamNetworkingMessage_t *p = nullptr;
    NetMsg() = default;
    explicit NetMsg(SteamNetworkingMessage_t *msg) : p(msg) {}
    NetMsg(const NetMsg &) = delete;
    NetMsg &operator=(const NetMsg &) = delete;
    NetMsg(NetMsg &&o) noexcept : p(o.p) { o.p = nullptr; }
    NetMsg &operator=(NetMsg &&o) noexcept {
        if (this != &o) {
            release();
            p = o.p;
            o.p = nullptr;
        }
        return *this;
    }
    ~NetMsg() { release(); }
    void release() {
        if (p) {
            p->Release();
            p = nullptr;
        }
    }
    SteamNetworkingMessage_t &get() const {
        if (!p) throw nb::value_error("SteamNetworkingMessage_t was already released or sent");
        return *p;
    }
};

std::vector<NetMsg> take(SteamNetworkingMessage_t **msgs, int n) {
    std::vector<NetMsg> out;
    for (int i = 0; i < n; ++i) out.emplace_back(msgs[i]);
    return out;
}

void bind_net_message(nb::module_ &m) {
    nb::class_<NetMsg>(m, "SteamNetworkingMessage_t",
                       "A Steam networking message. Released automatically when garbage collected; "
                       "call Release() to free it sooner. Sending transfers ownership to Steam.")
        .def("Release", [](NetMsg &s) { s.release(); })
        .def("GetData", [](NetMsg &s) {
            auto &r = s.get();
            return nb::bytes((const char *)r.m_pData, (size_t)std::max(r.m_cbSize, 0));
        }, "The message payload as bytes (a copy).")
        .def("SetData", [](NetMsg &s, nb::bytes data) {
            auto &r = s.get();
            if ((int)data.size() > r.m_cbSize)
                throw nb::value_error("data is larger than the buffer given to AllocateMessage()");
            std::memcpy(r.m_pData, data.c_str(), data.size());
            r.m_cbSize = (int)data.size();
        }, nb::arg("data"), "Fill an AllocateMessage()d buffer (at most its allocated size).")
        .def_prop_ro("m_cbSize", [](NetMsg &s) { return s.get().m_cbSize; })
        .def_prop_rw("m_conn", [](NetMsg &s) { return s.get().m_conn; },
                     [](NetMsg &s, HSteamNetConnection v) { s.get().m_conn = v; })
        .def_prop_rw("m_identityPeer", [](NetMsg &s) { return s.get().m_identityPeer; },
                     [](NetMsg &s, const SteamNetworkingIdentity &v) { s.get().m_identityPeer = v; })
        .def_prop_rw("m_nConnUserData", [](NetMsg &s) { return s.get().m_nConnUserData; },
                     [](NetMsg &s, int64 v) { s.get().m_nConnUserData = v; })
        .def_prop_ro("m_usecTimeReceived", [](NetMsg &s) { return s.get().m_usecTimeReceived; })
        .def_prop_ro("m_nMessageNumber", [](NetMsg &s) { return s.get().m_nMessageNumber; })
        .def_prop_rw("m_nChannel", [](NetMsg &s) { return s.get().m_nChannel; },
                     [](NetMsg &s, int v) { s.get().m_nChannel = v; })
        .def_prop_rw("m_nFlags", [](NetMsg &s) { return s.get().m_nFlags; },
                     [](NetMsg &s, int v) { s.get().m_nFlags = v; })
        .def_prop_rw("m_nUserData", [](NetMsg &s) { return s.get().m_nUserData; },
                     [](NetMsg &s, int64 v) { s.get().m_nUserData = v; })
        .def_prop_rw("m_idxLane", [](NetMsg &s) { return s.get().m_idxLane; },
                     [](NetMsg &s, uint16 v) { s.get().m_idxLane = v; });
}

template <class Itf>
nb::class_<Itf> extend(const char *) {
    return nb::borrow<nb::class_<Itf>>(nb::type<Itf>());
}

void bind_networking(nb::module_ &) {
    extend<ISteamNetworkingMessages>("ISteamNetworkingMessages")
        .def("ReceiveMessagesOnChannel", [](ISteamNetworkingMessages &self, int nLocalChannel, int nMaxMessages) {
            std::vector<SteamNetworkingMessage_t *> buf((size_t)std::max(nMaxMessages, 0), nullptr);
            int n = self.ReceiveMessagesOnChannel(nLocalChannel, buf.data(), nMaxMessages);
            return take(buf.data(), std::max(n, 0));
        }, nb::arg("nLocalChannel"), nb::arg("nMaxMessages"), "Returns a list of SteamNetworkingMessage_t.");

    extend<ISteamNetworkingSockets>("ISteamNetworkingSockets")
        .def("ReceiveMessagesOnConnection", [](ISteamNetworkingSockets &self, HSteamNetConnection hConn, int nMaxMessages) {
            std::vector<SteamNetworkingMessage_t *> buf((size_t)std::max(nMaxMessages, 0), nullptr);
            int n = self.ReceiveMessagesOnConnection(hConn, buf.data(), nMaxMessages);
            return take(buf.data(), std::max(n, 0));
        }, nb::arg("hConn"), nb::arg("nMaxMessages"), "Returns a list of SteamNetworkingMessage_t.")
        .def("ReceiveMessagesOnPollGroup", [](ISteamNetworkingSockets &self, HSteamNetPollGroup hPollGroup, int nMaxMessages) {
            std::vector<SteamNetworkingMessage_t *> buf((size_t)std::max(nMaxMessages, 0), nullptr);
            int n = self.ReceiveMessagesOnPollGroup(hPollGroup, buf.data(), nMaxMessages);
            return take(buf.data(), std::max(n, 0));
        }, nb::arg("hPollGroup"), nb::arg("nMaxMessages"), "Returns a list of SteamNetworkingMessage_t.")
        .def("SendMessages", [](ISteamNetworkingSockets &self, std::vector<NetMsg *> messages, bool bDeleteFailedMessages) {
            std::vector<SteamNetworkingMessage_t *> ptrs;
            for (NetMsg *mm : messages) ptrs.push_back(mm->p ? &mm->get() : nullptr);
            for (auto *x : ptrs)
                if (!x) throw nb::value_error("a message was already released or sent");
            std::vector<int64> results(ptrs.size(), 0);
            self.SendMessages((int)ptrs.size(), ptrs.data(), results.data(), bDeleteFailedMessages);
            for (size_t i = 0; i < messages.size(); ++i) {
                // Queued messages now belong to Steam; failed ones stay ours unless bDeleteFailedMessages.
                if (bDeleteFailedMessages || results[i] > 0) messages[i]->p = nullptr;
            }
            return results;
        }, nb::arg("messages"), nb::arg("bDeleteFailedMessages"),
           "Returns one result per message: the message number (>0) or -EResult on failure.");

    extend<ISteamNetworkingUtils>("ISteamNetworkingUtils")
        .def("AllocateMessage", [](ISteamNetworkingUtils &self, int cbAllocateBuffer) {
            return NetMsg(self.AllocateMessage(cbAllocateBuffer));
        }, nb::arg("cbAllocateBuffer"), "Allocate a message to send; fill it with SetData().");
}

void bind_html(nb::module_ &) {
    auto cls = extend<ISteamHTMLSurface>("ISteamHTMLSurface");
    nb::enum_<ISteamHTMLSurface::EHTMLMouseButton>(cls, "EHTMLMouseButton", nb::is_arithmetic())
        .value("eHTMLMouseButton_Left", ISteamHTMLSurface::eHTMLMouseButton_Left)
        .value("eHTMLMouseButton_Right", ISteamHTMLSurface::eHTMLMouseButton_Right)
        .value("eHTMLMouseButton_Middle", ISteamHTMLSurface::eHTMLMouseButton_Middle)
        .export_values();
    nb::enum_<ISteamHTMLSurface::EHTMLKeyModifiers>(cls, "EHTMLKeyModifiers", nb::is_arithmetic())
        .value("k_eHTMLKeyModifier_None", ISteamHTMLSurface::k_eHTMLKeyModifier_None)
        .value("k_eHTMLKeyModifier_AltDown", ISteamHTMLSurface::k_eHTMLKeyModifier_AltDown)
        .value("k_eHTMLKeyModifier_CtrlDown", ISteamHTMLSurface::k_eHTMLKeyModifier_CtrlDown)
        .value("k_eHTMLKeyModifier_ShiftDown", ISteamHTMLSurface::k_eHTMLKeyModifier_ShiftDown)
        .export_values();
    using S = ISteamHTMLSurface;
    cls.def("MouseUp", [](S &s, HHTMLBrowser h, S::EHTMLMouseButton b) { s.MouseUp(h, b); },
            nb::arg("unBrowserHandle"), nb::arg("eMouseButton"))
        .def("MouseDown", [](S &s, HHTMLBrowser h, S::EHTMLMouseButton b) { s.MouseDown(h, b); },
             nb::arg("unBrowserHandle"), nb::arg("eMouseButton"))
        .def("MouseDoubleClick", [](S &s, HHTMLBrowser h, S::EHTMLMouseButton b) { s.MouseDoubleClick(h, b); },
             nb::arg("unBrowserHandle"), nb::arg("eMouseButton"))
        .def("KeyDown", [](S &s, HHTMLBrowser h, uint32 k, S::EHTMLKeyModifiers m, bool sys) { s.KeyDown(h, k, m, sys); },
             nb::arg("unBrowserHandle"), nb::arg("nNativeKeyCode"), nb::arg("eHTMLKeyModifiers"),
             nb::arg("bIsSystemKey") = false)
        .def("KeyUp", [](S &s, HHTMLBrowser h, uint32 k, S::EHTMLKeyModifiers m) { s.KeyUp(h, k, m); },
             nb::arg("unBrowserHandle"), nb::arg("nNativeKeyCode"), nb::arg("eHTMLKeyModifiers"))
        .def("KeyChar", [](S &s, HHTMLBrowser h, uint32 c, S::EHTMLKeyModifiers m) { s.KeyChar(h, c, m); },
             nb::arg("unBrowserHandle"), nb::arg("cUnicodeChar"), nb::arg("eHTMLKeyModifiers"))
        .def("FileLoadDialogResponse", [](S &s, HHTMLBrowser h, const std::vector<std::string> &files) {
            std::vector<const char *> arr;  // null-terminated array of C strings
            for (auto &f : files) arr.push_back(f.c_str());
            arr.push_back(nullptr);
            s.FileLoadDialogResponse(h, arr.data());
        }, nb::arg("unBrowserHandle"), nb::arg("pchSelectedFiles"), "pchSelectedFiles is a list of paths.");
}

}  // namespace

void swpy_bind_extras(nb::module_ &m) {
    bind_net_message(m);
    bind_networking(m);
    bind_html(m);
}
