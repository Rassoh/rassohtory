"""Start the game's local server: python -m aegis [--port 8765]

The Aegis Quant app does this for you, through aegis/launch.py.
"""

import argparse
import os
import sys
import threading
import time

from .web import create_app

DEFAULT_PORT = 8765
IDLE_HOURS = 3   # a server started for a browser stops this long after its last window closed


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m aegis", description="Aegis Quant")
    parser.add_argument("--port", type=int, default=os.environ.get("AEGIS_PORT", DEFAULT_PORT),
                        help="port to serve on (default 8765, or the AEGIS_PORT variable)")
    parser.add_argument("--from-app", action="store_true",
                        help="started by the app for a browser: stop when no longer used")
    parser.add_argument("--in-window", action="store_true",
                        help="started by the app's own window (window.py): stop when it closes")
    args = parser.parse_args()

    options = {}
    if args.in_window:
        def stop_with_window():
            sys.stdin.read()      # ends when the window's process does, even if that crashed
            time.sleep(0.5)       # time for a last save to arrive
            os._exit(0)

        threading.Thread(target=stop_with_window, daemon=True).start()
        options = {"on_show": lambda: print("show", flush=True)}
    elif args.from_app:
        last_seen = [time.monotonic()]   # this clock pauses while the Mac sleeps

        def ping():
            last_seen[0] = time.monotonic()

        def stop_when_idle():
            while time.monotonic() - last_seen[0] < IDLE_HOURS * 3600:
                time.sleep(60)
            os._exit(0)

        def stop_soon():
            threading.Timer(0.3, os._exit, args=(0,)).start()

        threading.Thread(target=stop_when_idle, daemon=True).start()
        options = {"on_ping": ping, "on_quit": stop_soon}

    print(f"Aegis Quant: http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        create_app(**options).run(host="127.0.0.1", port=args.port, debug=False, threaded=True)
    except OSError as error:
        sys.exit(f"Could not start on port {args.port}: {error}")


if __name__ == "__main__":
    main()
