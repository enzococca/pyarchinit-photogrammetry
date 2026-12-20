"""What a thread made, handed to the window that asked for it, in the interface thread.

``send = relay.sender(self._made)`` in the interface thread, ``send(*result)`` in the worker: ``self._made(*result)`` is
called when the interface has a moment, or never when its window is gone meanwhile.

One relay serves the whole program: it is never destroyed and not connected to any window. A window with a relay of its
own crashed the program when it was closed while its thread ended, in one way or another: the relay deleted by Qt while
the thread was in ``emit`` (which lets the interpreter go on), destroyed in the thread that let it go last, or still
connected to a window whose Python object was gone. A worker holds only ``send``, never the window or one of its methods
(``pool.submit(self._read)`` does hold it): who lets a window go last destroys it, and that must not be a thread."""
from __future__ import annotations

import logging
import weakref

import shiboken6
from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal, Slot

log = logging.getLogger(__name__)


class _Relay(QObject):
    ready = Signal(object, object)  # the method as a weak reference, its arguments

    def __init__(self):
        super().__init__()
        self.ready.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(object, object)
    def _deliver(self, target, args) -> None:
        method = target()
        if method is not None and shiboken6.isValid(method.__self__):
            method(*args)


_relay: _Relay | None = None


def sender(method):
    """The function a worker calls to have the bound ``method`` called in the interface thread. Asked for in the interface
    thread; the object of ``method`` is not kept."""
    global _relay
    if _relay is None or not shiboken6.isValid(_relay):
        _relay = _Relay()
        if app := QCoreApplication.instance():  # were it first asked for in a worker, nothing would ever be delivered
            _relay.moveToThread(app.thread())
    relay, target = _relay, weakref.WeakMethod(method)

    def send(*args) -> None:
        try:
            relay.ready.emit(target, args)
        except RuntimeError:  # the program is closing
            log.debug("the program was closed before a thread ended")

    return send


__all__ = ["sender"]
