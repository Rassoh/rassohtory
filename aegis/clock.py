"""Runs the player's code and stops it when its time is up. Used by the two worker files.

    with_room(main)        run main() with enough room for deep recursion
    watch(on_timeout)      on_timeout(frame) gets the line of code that was running
    set_clock(seconds)     start counting, or stop with 0

A gentle stop is only noticed between two lines of Python. One long built-in call, such
as list() on a huge range, never gets there and keeps filling memory, so the whole
process is ended if it is still working a second later.
"""

import signal
import sys
import threading
import time

WINDOWS = sys.platform == "win32"
KILLED = 86 if WINDOWS else -signal.SIGPROF      # how the process ends in that last case

if WINDOWS:     # which has no signals for this, so a thread and one of its own timers do it
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateTimerQueueTimer.argtypes = [
        ctypes.POINTER(wintypes.HANDLE), wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, wintypes.ULONG]
    kernel32.DeleteTimerQueueTimer.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE]
    EXIT_PROCESS = ctypes.cast(kernel32.ExitProcess, ctypes.c_void_p)
    IN_TIMER_THREAD, ONCE = 0x20, 0x8

    changed = threading.Condition()
    ends = None
    timer = wintypes.HANDLE()

    def with_room(main) -> None:
        # Python's first thread gets 2 MB there, against 8 MB on a Mac, and a function that
        # calls itself needs more of it. So recursion that works on a Mac would fail.
        threading.stack_size(64 * 1024 * 1024)
        player = threading.Thread(target=main)
        player.start()
        player.join()

    def watch(on_timeout) -> None:
        player = threading.get_ident()
        threading.stack_size(0)

        def wait():
            with changed:
                while True:
                    left = None if ends is None else ends - time.monotonic()
                    if left is not None and left <= 0:
                        on_timeout(sys._current_frames()[player])
                        return
                    changed.wait(left)

        threading.Thread(target=wait, daemon=True).start()

    def set_clock(seconds) -> None:
        global ends
        with changed:
            ends = time.monotonic() + seconds if seconds else None
            changed.notify()
            if timer:
                kernel32.DeleteTimerQueueTimer(None, timer, None)
                timer.value = None
            if seconds:     # calls ExitProcess(KILLED) without needing Python to respond
                kernel32.CreateTimerQueueTimer(ctypes.byref(timer), None, EXIT_PROCESS, KILLED,
                                               int((seconds + 1) * 1000), 0, IN_TIMER_THREAD | ONCE)
else:
    def with_room(main) -> None:
        main()

    def watch(on_timeout) -> None:
        signal.signal(signal.SIGALRM, lambda _number, frame: on_timeout(frame))

    def set_clock(seconds) -> None:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        signal.setitimer(signal.ITIMER_PROF, seconds and seconds + 1)
