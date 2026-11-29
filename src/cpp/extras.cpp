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

// Steam's "call twice" pattern: ask for the size with a null buffer, then fetch.
nb::str str_buf(const std::vector<char> &b) { return swpy::to_str(b.data(), b.size()); }

void bind_two_call(nb::module_ &) {
    extend<ISteamInventory>("ISteamInventory")
        .def("GetResultItemProperty", [](ISteamInventory &self, SteamInventoryResult_t h, uint32 idx,
                                         std::optional<std::string> name) {
            const char *n = name ? name->c_str() : nullptr;
            uint32 size = 0;
            if (!self.GetResultItemProperty(h, idx, n, nullptr, &size)) return std::make_tuple(false, nb::str(""));
            std::vector<char> buf(size + 1, 0);
            uint32 cap = size;
            bool ok = self.GetResultItemProperty(h, idx, n, buf.data(), &cap);
            return std::make_tuple(ok, str_buf(buf));
        }, nb::arg("resultHandle"), nb::arg("unItemIndex"), nb::arg("pchPropertyName").none(),
           "Returns (ok, value). Pass None as the name to get the comma-separated list of property names.")
        .def("GetItemDefinitionProperty", [](ISteamInventory &self, SteamItemDef_t def, std::optional<std::string> name) {
            const char *n = name ? name->c_str() : nullptr;
            uint32 size = 0;
            if (!self.GetItemDefinitionProperty(def, n, nullptr, &size)) return std::make_tuple(false, nb::str(""));
            std::vector<char> buf(size + 1, 0);
            uint32 cap = size;
            bool ok = self.GetItemDefinitionProperty(def, n, buf.data(), &cap);
            return std::make_tuple(ok, str_buf(buf));
        }, nb::arg("iDefinition"), nb::arg("pchPropertyName").none(), "Returns (ok, value).")
        .def("GetItemDefinitionIDs", [](ISteamInventory &self) {
            uint32 n = 0;
            if (!self.GetItemDefinitionIDs(nullptr, &n)) return std::make_tuple(false, std::vector<SteamItemDef_t>());
            std::vector<SteamItemDef_t> v(n);
            bool ok = self.GetItemDefinitionIDs(v.data(), &n);
            v.resize(std::min<size_t>(n, v.size()));
            return std::make_tuple(ok, v);
        }, "Returns (ok, list of item definition IDs).")
        .def("GetEligiblePromoItemDefinitionIDs", [](ISteamInventory &self, CSteamID steamID) {
            uint32 n = 0;
            if (!self.GetEligiblePromoItemDefinitionIDs(steamID, nullptr, &n))
                return std::make_tuple(false, std::vector<SteamItemDef_t>());
            std::vector<SteamItemDef_t> v(n);
            bool ok = self.GetEligiblePromoItemDefinitionIDs(steamID, v.data(), &n);
            v.resize(std::min<size_t>(n, v.size()));
            return std::make_tuple(ok, v);
        }, nb::arg("steamID"), "Returns (ok, list of item definition IDs).")
        .def("GetResultItems", [](ISteamInventory &self, SteamInventoryResult_t h) {
            uint32 n = 0;
            if (!self.GetResultItems(h, nullptr, &n)) return std::make_tuple(false, std::vector<SteamItemDetails_t>());
            std::vector<SteamItemDetails_t> v(n);
            bool ok = self.GetResultItems(h, v.data(), &n);
            v.resize(std::min<size_t>(n, v.size()));
            return std::make_tuple(ok, v);
        }, nb::arg("resultHandle"), "Returns (ok, list of SteamItemDetails_t).")
        .def("SerializeResult", [](ISteamInventory &self, SteamInventoryResult_t h) {
            uint32 n = 0;
            if (!self.SerializeResult(h, nullptr, &n)) return std::make_tuple(false, nb::bytes("", 0));
            std::vector<uint8> buf(n, 0);
            bool ok = self.SerializeResult(h, buf.data(), &n);
            return std::make_tuple(ok, nb::bytes((const char *)buf.data(), std::min<size_t>(n, buf.size())));
        }, nb::arg("resultHandle"), "Returns (ok, bytes).")
        .def("GetItemsWithPrices", [](ISteamInventory &self, uint32 unArrayLength) {
            std::vector<SteamItemDef_t> defs(unArrayLength);
            std::vector<uint64> cur(unArrayLength), base(unArrayLength);
            bool ok = self.GetItemsWithPrices(defs.data(), cur.data(), base.data(), unArrayLength);
            return std::make_tuple(ok, defs, cur, base);
        }, nb::arg("unArrayLength"), "Returns (ok, item defs, current prices, base prices).");

    extend<ISteamVideo>("ISteamVideo")
        .def("GetOPFStringForApp", [](ISteamVideo &self, AppId_t app) {
            int32 size = 0;
            if (!self.GetOPFStringForApp(app, nullptr, &size)) return std::make_tuple(false, nb::str(""));
            std::vector<char> buf((size_t)std::max(size, 0) + 1, 0);
            int32 cap = size;
            bool ok = self.GetOPFStringForApp(app, buf.data(), &cap);
            return std::make_tuple(ok, str_buf(buf));
        }, nb::arg("unVideoAppID"), "Returns (ok, string).");

    extend<ISteamUGC>("ISteamUGC")
        .def("GetSupportedGameVersionData", [](ISteamUGC &self, UGCQueryHandle_t h, uint32 index, uint32 versionIndex,
                                               uint32 cchGameBranchSize) {
            std::vector<char> mn(cchGameBranchSize + 1, 0), mx(cchGameBranchSize + 1, 0);
            bool ok = self.GetSupportedGameVersionData(h, index, versionIndex, mn.data(), mx.data(), cchGameBranchSize);
            return std::make_tuple(ok, str_buf(mn), str_buf(mx));
        }, nb::arg("handle"), nb::arg("index"), nb::arg("versionIndex"), nb::arg("cchGameBranchSize"),
           "Returns (ok, min branch, max branch).");

    extend<ISteamParties>("ISteamParties")
        .def("GetAvailableBeaconLocations", [](ISteamParties &self, uint32 uMaxNumLocations) {
            std::vector<SteamPartyBeaconLocation_t> v(uMaxNumLocations);
            bool ok = self.GetAvailableBeaconLocations(v.data(), uMaxNumLocations);
            return std::make_tuple(ok, v);
        }, nb::arg("uMaxNumLocations"), "Returns (ok, list of SteamPartyBeaconLocation_t).");

    extend<ISteamRemotePlay>("ISteamRemotePlay")
        .def("GetInput", [](ISteamRemotePlay &self, uint32 unMaxEvents) {
            std::vector<RemotePlayInput_t> v(unMaxEvents);
            uint32 n = self.GetInput(v.data(), unMaxEvents);
            v.resize(std::min<size_t>(n, v.size()));
            return v;
        }, nb::arg("unMaxEvents"), "Returns a list of RemotePlayInput_t.");

    extend<ISteamNetworkingSockets>("ISteamNetworkingSockets")
        .def("GetConnectionRealTimeStatus", [](ISteamNetworkingSockets &self, HSteamNetConnection hConn, int nLanes) {
            SteamNetConnectionRealTimeStatus_t st{};
            std::vector<SteamNetConnectionRealTimeLaneStatus_t> lanes((size_t)std::max(nLanes, 0));
            auto r = self.GetConnectionRealTimeStatus(hConn, &st, nLanes, lanes.empty() ? nullptr : lanes.data());
            return std::make_tuple(r, st, lanes);
        }, nb::arg("hConn"), nb::arg("nLanes"), "Returns (EResult, status, list of lane statuses).")
        .def("GetCertificateRequest", [](ISteamNetworkingSockets &self) {
            int cb = 0;
            SteamNetworkingErrMsg err{};
            self.GetCertificateRequest(&cb, nullptr, err);
            std::vector<uint8> buf((size_t)std::max(cb, 0) + 1, 0);
            int cap = cb;
            SteamNetworkingErrMsg err2{};
            bool ok = self.GetCertificateRequest(&cap, buf.data(), err2);
            return std::make_tuple(ok, nb::bytes((const char *)buf.data(), (size_t)std::max(std::min(cap, cb), 0)),
                                   swpy::to_str(err2, sizeof(err2)));
        }, "Returns (ok, blob, error message).")
        .def("SetCertificate", [](ISteamNetworkingSockets &self, nb::bytes cert) {
            SteamNetworkingErrMsg err{};
            bool ok = self.SetCertificate(cert.c_str(), (int)cert.size(), err);
            return std::make_tuple(ok, swpy::to_str(err, sizeof(err)));
        }, nb::arg("pCertificate"), "Returns (ok, error message).")
        .def("CreateFakeUDPPort", [](ISteamNetworkingSockets &self, int idxFakeServerPort) {
            return self.CreateFakeUDPPort(idxFakeServerPort);
        }, nb::arg("idxFakeServerPort"), nb::rv_policy::reference);
}

void bind_fake_udp(nb::module_ &) {
    extend<ISteamNetworkingFakeUDPPort>("ISteamNetworkingFakeUDPPort")
        .def("ReceiveMessages", [](ISteamNetworkingFakeUDPPort &self, int nMaxMessages) {
            std::vector<SteamNetworkingMessage_t *> buf((size_t)std::max(nMaxMessages, 0), nullptr);
            int n = self.ReceiveMessages(buf.data(), nMaxMessages);
            return take(buf.data(), std::max(n, 0));
        }, nb::arg("nMaxMessages"), "Returns a list of SteamNetworkingMessage_t.");
}

}  // namespace

void swpy_bind_extras(nb::module_ &m) {
    bind_fake_udp(m);
    bind_two_call(m);
    bind_net_message(m);
    bind_networking(m);
    bind_html(m);
}
