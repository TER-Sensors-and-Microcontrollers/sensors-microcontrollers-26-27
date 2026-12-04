#!/usr/bin/env python3
"""Print the CAN ID and data length of every message received, grouped by ID.

Messages are collected into one list per CAN ID and the screen is redrawn once
per --interval seconds (default 1.0) instead of once per message.

Detects the operating system and picks CAN settings to match:
  Linux    -> SocketCAN on can0 (Raspberry Pi CAN HATs, most USB adapters)
  Windows  -> PEAK PCAN-USB on PCAN_USBBUS1
  other    -> no safe default (e.g. macOS): pass --interface and --channel

Override anything with options, e.g.:
  python3 can_print.py --interface slcan --channel COM3 --bitrate 500000
  python3 can_print.py --interval 2.5
"""
import argparse
import platform
import sys
import time

MAX_SHOWN = 10  # max lengths listed per ID per redraw


def default_settings(system):
    system = "Windows"
    """Return (interface, channel) defaults for an OS name from platform.system()."""
    if system == "Linux":
        return "socketcan", "can0"
    if system == "Windows":
        return "udp_multicast", "239.0.0.1"
    return None, None


def render(groups, extended, interval):
    """Build the text for one redraw. groups: {can_id: [data lengths this interval]}."""
    lines = [f"CAN IDs seen (refreshes every {interval:g} s, Ctrl+C to stop)"]
    if not groups:
        lines.append("  waiting for messages ...")
    for can_id in sorted(groups):
        lens = groups[can_id]
        width = 8 if can_id in extended else 3  # extended IDs are 29-bit
        shown = ", ".join(str(n) for n in lens[:MAX_SHOWN])
        more = f", ... +{len(lens) - MAX_SHOWN} more" if len(lens) > MAX_SHOWN else ""
        lines.append(f"ID=0x{can_id:0{width}X}  count={len(lens):<5} len=[{shown}{more}]")
    return "\n".join(lines)


def draw(text, clear):
    if clear:
        sys.stdout.write("\033[H\033[J")  # move cursor home and clear the screen
    else:
        print()  # blank line between redraws when output is piped or logged
    print(text, flush=True)


def main(argv=None):
    system = platform.system()
    interface, channel = default_settings(system)

    p = argparse.ArgumentParser(description="Print CAN ID and length of each message, grouped by ID.")
    p.add_argument("--interface", default=interface, help=f"python-can interface (default for {system}: {interface})")
    p.add_argument("--channel", default=channel, help=f"CAN channel (default for {system}: {channel})")
    p.add_argument("--bitrate", type=int, default=500000,
                   help="bitrate in bit/s (default 500000; ignored on Linux SocketCAN)")
    p.add_argument("--interval", type=float, default=1.0,
                   help="seconds between screen updates (default 1.0; larger = less frequent)")
    args = p.parse_args(argv)

    if args.interval <= 0:
        p.error("--interval must be greater than 0")
    if not args.interface or not args.channel:
        p.error(f"No default CAN settings for {system}. Give --interface and --channel "
                "(e.g. --interface slcan --channel /dev/tty.usbmodem1).")

    try:
        import can
    except ImportError:
        sys.exit("Missing python-can. Install with: pip install python-can")

    kwargs = {"interface": args.interface, "channel": args.channel}
    if args.interface == "socketcan":
        # SocketCAN takes its bitrate from the OS, not from Python:
        #   sudo ip link set can0 up type can bitrate 500000
        pass
    else:
        kwargs["bitrate"] = args.bitrate

    print(f"{system}: using {args.interface} on {args.channel}")
    clear = sys.stdout.isatty()
    groups = {}        # CAN ID -> list of data lengths received since the last redraw
    extended = set()   # IDs that arrived as extended (29-bit) frames
    with can.Bus(**kwargs) as bus:
        try:
            next_draw = time.monotonic() + args.interval
            while True:
                # Wait for a frame, but never past the next scheduled redraw.
                msg = bus.recv(timeout=max(0.0, next_draw - time.monotonic()))
                if msg is not None and not msg.is_error_frame:
                    groups.setdefault(msg.arbitration_id, []).append(msg.dlc)
                    if msg.is_extended_id:
                        extended.add(msg.arbitration_id)
                if time.monotonic() >= next_draw:
                    draw(render(groups, extended, args.interval), clear)
                    for lens in groups.values():
                        lens.clear()  # keep the ID listed, start a fresh list
                    next_draw = time.monotonic() + args.interval
        except KeyboardInterrupt:
            print("\nStopped")


if __name__ == "__main__":
    main()