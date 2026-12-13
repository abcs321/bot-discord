import subprocess
import keyboard
import sys
import os
import time
import threading

BOT_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot1.py")
SHUTDOWN_FLAG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shutdown.flag")

# Chay: python launcher.py --debug-keys  de in ra ten/scan code cua tung phim
DEBUG_KEYS = "--debug-keys" in sys.argv

# Tren nhieu layout Windows, Right Alt duoc bao la "alt gr" chu khong phai "right alt",
# nen add_hotkey("right shift+right alt") khong bao gio kich hoat.
RSHIFT_NAMES = {"right shift"}
RALT_NAMES = {"right alt", "alt gr"}

stop_event = threading.Event()
pressed = set()


def on_key(event):
    """Chay trong thread cua thu vien keyboard -> chi duoc set co, khong lam gi nang."""
    name = (event.name or "").lower()
    if DEBUG_KEYS:
        print(f"[key] {event.event_type:4} name={event.name!r} scan_code={event.scan_code}")
    if event.event_type == "down":
        pressed.add(name)
    else:
        pressed.discard(name)
    if (pressed & RSHIFT_NAMES) and (pressed & RALT_NAMES):
        stop_event.set()


def kill_tree(pid):
    """Giet bot va ca ffmpeg con cua no (process.kill() tren Windows de lai ffmpeg mo coi)."""
    subprocess.run(
        ["taskkill", "/F", "/T", "/PID", str(pid)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def shutdown_bot(process):
    print("\n[Launcher] Phat hien RShift+RAlt — dang yeu cau bot logout gracefully...")
    try:
        with open(SHUTDOWN_FLAG, "w") as f:
            f.write("shutdown")
        print("[Launcher] Da gui tin hieu shutdown, cho bot offline...")
    except Exception as e:
        print(f"[Launcher] Khong the tao flag: {e}")

    if process.poll() is None:
        try:
            process.wait(timeout=15)
            print("[Launcher] Bot da offline thanh cong.")
        except subprocess.TimeoutExpired:
            print("[Launcher] Bot khong phan hoi sau 15s, buoc tat...")
            kill_tree(process.pid)

    if os.path.exists(SHUTDOWN_FLAG):
        os.remove(SHUTDOWN_FLAG)

    for i in range(3, 0, -1):
        print(f"[Launcher] Cua so se dong sau {i} giay...", end="\r")
        time.sleep(1)


def main():
    # Flag cu con sot lai tu lan truoc se lam bot tu tat ngay khi vua khoi dong
    if os.path.exists(SHUTDOWN_FLAG):
        os.remove(SHUTDOWN_FLAG)

    print("=" * 45)
    print("  Discord Bot Launcher")
    print("  Nhan RShift + RAlt de tat chuong trinh")
    print("=" * 45)

    process = subprocess.Popen([sys.executable, BOT_SCRIPT])

    try:
        keyboard.hook(on_key)
    except Exception as e:
        print(f"[Launcher] Khong dang ky duoc hook ban phim: {e}")
        print("[Launcher] Van chay binh thuong, dung Ctrl+C de tat.")

    print(f"[Launcher] Bot da khoi dong (PID: {process.pid})")
    print("[Launcher] Nhan RShift+RAlt de tat...\n")

    try:
        # Vong lap o main thread: vua theo doi bot, vua theo doi co stop_event
        while process.poll() is None and not stop_event.is_set():
            time.sleep(0.2)
    except KeyboardInterrupt:
        stop_event.set()

    if stop_event.is_set():
        shutdown_bot(process)
    else:
        print("[Launcher] Bot da dung.")

    try:
        keyboard.unhook_all()
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
