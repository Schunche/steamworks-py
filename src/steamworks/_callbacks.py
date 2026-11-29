"""Synchronous callbacks and call results, modelled on the C++ helpers.

C++                                    Python
-------------------------------------  ---------------------------------------------
STEAM_CALLBACK(..., GameOverlayActivated_t, m_cb)
                                       cb = CCallback(GameOverlayActivated_t, on_overlay)
CCallResult<C, EncryptedAppTicketResponse_t> m_cr;
m_cr.Set(hCall, this, &C::OnTicket)    cr = CCallResult(EncryptedAppTicketResponse_t)
                                       cr.Set(hCall, on_ticket)   # on_ticket(param, bIOFailure)

Handlers run inside SteamAPI_RunCallbacks(), on the calling thread. No asyncio.
"""

from __future__ import annotations

import atexit
from collections.abc import Callable
from typing import Any

from . import _steamworks

_callbacks: dict[int, list["CCallback"]] = {}
_call_results: dict[int, "CCallResult"] = {}


def _on_callback(param: Any) -> None:
    for cb in list(_callbacks.get(type(param).k_iCallback, ())):
        if cb._func is not None:
            cb._func(param)


def _on_call_result(hAPICall: int, param: Any, bIOFailure: bool) -> None:
    cr = _call_results.pop(hAPICall, None)
    if cr is None:
        return
    cr._hAPICall = 0
    func, cr._func = cr._func, None
    if func is not None:
        func(param, bIOFailure)


_steamworks._set_dispatchers(_on_callback, _on_call_result)
atexit.register(_steamworks._clear_dispatchers)


class CCallback:
    """Calls ``func(param)`` every time a callback of ``callback_type`` arrives.

    Registered on creation when ``func`` is given; call ``Unregister()`` to stop.
    """

    def __init__(self, callback_type: type, func: Callable[[Any], None] | None = None) -> None:
        if not hasattr(callback_type, "k_iCallback"):
            raise TypeError(f"{callback_type!r} is not a Steam callback struct (no k_iCallback)")
        self.callback_type = callback_type
        self._func: Callable[[Any], None] | None = None
        if func is not None:
            self.Register(func)

    def Register(self, func: Callable[[Any], None]) -> None:
        self._func = func
        lst = _callbacks.setdefault(self.callback_type.k_iCallback, [])
        if self not in lst:
            lst.append(self)

    def Unregister(self) -> None:
        lst = _callbacks.get(self.callback_type.k_iCallback, [])
        if self in lst:
            lst.remove(self)
        self._func = None

    def IsRegistered(self) -> bool:
        return self in _callbacks.get(self.callback_type.k_iCallback, [])

    def __repr__(self) -> str:
        return f"CCallback({self.callback_type.__name__}, registered={self.IsRegistered()})"


class CCallResult:
    """Calls ``func(param, bIOFailure)`` once, when the async call ``hAPICall`` completes.

    ``param`` is None if the result could not be read (then bIOFailure is True).
    """

    def __init__(self, callback_type: type | None = None,
                 func: Callable[[Any, bool], None] | None = None) -> None:
        self.callback_type = callback_type
        self._func = func
        self._hAPICall = 0

    def Set(self, hAPICall: int, func: Callable[[Any, bool], None] | None = None) -> None:
        if self._hAPICall:
            self.Cancel()
        if func is not None:
            self._func = func
        if self._func is None:
            raise TypeError("CCallResult.Set needs a handler function")
        if not hAPICall:  # k_uAPICallInvalid
            return
        self._hAPICall = int(hAPICall)
        _call_results[self._hAPICall] = self

    def IsActive(self) -> bool:
        return self._hAPICall != 0

    def Cancel(self) -> None:
        if self._hAPICall:
            _call_results.pop(self._hAPICall, None)
            self._hAPICall = 0

    def __repr__(self) -> str:
        name = self.callback_type.__name__ if self.callback_type else "?"
        return f"CCallResult({name}, active={self.IsActive()})"
