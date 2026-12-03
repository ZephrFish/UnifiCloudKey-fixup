#!/usr/bin/env python3
# Status pages on the Cloud Key front LCD (160x60, RGB565, /dev/fb0).
import mmap, os, shutil, socket, struct, subprocess, time

W, H = 160, 60
GITEA_URL = os.environ.get("GITEA_URL", "http://localhost:3030")
GITEA_DATA = os.environ.get("GITEA_DATA", "/volume/gitea/data")

# 5x7 glyphs, one byte per column
_G = {
    ' ': [0,0,0,0,0],
    '0': [0x3E,0x51,0x49,0x45,0x3E], '1': [0x00,0x42,0x7F,0x40,0x00],
    '2': [0x42,0x61,0x51,0x49,0x46], '3': [0x21,0x41,0x45,0x4B,0x31],
    '4': [0x18,0x14,0x12,0x7F,0x10], '5': [0x27,0x45,0x45,0x45,0x39],
    '6': [0x3C,0x4A,0x49,0x49,0x30], '7': [0x01,0x71,0x09,0x05,0x03],
    '8': [0x36,0x49,0x49,0x49,0x36], '9': [0x06,0x49,0x49,0x29,0x1E],
    'A': [0x7E,0x11,0x11,0x11,0x7E], 'B': [0x7F,0x49,0x49,0x49,0x36],
    'C': [0x3E,0x41,0x41,0x41,0x22], 'D': [0x7F,0x41,0x41,0x22,0x1C],
    'E': [0x7F,0x49,0x49,0x49,0x41], 'F': [0x7F,0x09,0x09,0x09,0x01],
    'G': [0x3E,0x41,0x49,0x49,0x7A], 'H': [0x7F,0x08,0x08,0x08,0x7F],
    'I': [0x00,0x41,0x7F,0x41,0x00], 'J': [0x20,0x40,0x41,0x3F,0x01],
    'K': [0x7F,0x08,0x14,0x22,0x41], 'L': [0x7F,0x40,0x40,0x40,0x40],
    'M': [0x7F,0x02,0x0C,0x02,0x7F], 'N': [0x7F,0x04,0x08,0x10,0x7F],
    'O': [0x3E,0x41,0x41,0x41,0x3E], 'P': [0x7F,0x09,0x09,0x09,0x06],
    'Q': [0x3E,0x41,0x51,0x21,0x5E], 'R': [0x7F,0x09,0x19,0x29,0x46],
    'S': [0x46,0x49,0x49,0x49,0x31], 'T': [0x01,0x01,0x7F,0x01,0x01],
    'U': [0x3F,0x40,0x40,0x40,0x3F], 'V': [0x1F,0x20,0x40,0x20,0x1F],
    'W': [0x3F,0x40,0x38,0x40,0x3F], 'X': [0x63,0x14,0x08,0x14,0x63],
    'Y': [0x07,0x08,0x70,0x08,0x07], 'Z': [0x61,0x51,0x49,0x45,0x43],
    '.': [0x00,0x60,0x60,0x00,0x00], ':': [0x00,0x36,0x36,0x00,0x00],
    '/': [0x20,0x10,0x08,0x04,0x02], '%': [0x23,0x13,0x08,0x64,0x62],
    '-': [0x08,0x08,0x08,0x08,0x08], '+': [0x08,0x08,0x3E,0x08,0x08],
    '!': [0x00,0x00,0x5F,0x00,0x00],
}

def rgb(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)

WHITE, GREEN, CYAN = rgb(255, 255, 255), rgb(0, 220, 60), rgb(0, 180, 240)
AMBER, RED, DIM = rgb(255, 180, 0), rgb(255, 50, 50), rgb(80, 80, 80)

class Display:
    def __init__(self):
        self.fb = mmap.mmap(os.open("/dev/fb0", os.O_RDWR), W * H * 2)

    def clear(self):
        self.fb[:] = bytes(W * H * 2)

    def px(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            struct.pack_into("<H", self.fb, (y * W + x) * 2, c)

    def rect(self, x, y, w, h, c):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.px(xx, yy, c)

    def text(self, s, x, y, c=WHITE, scale=2):
        for ch in s.upper():
            for ci, col in enumerate(_G.get(ch, _G[" "])):
                for row in range(7):
                    if col >> row & 1:
                        self.rect(x + ci * scale, y + row * scale, scale, scale, c)
            x += 6 * scale

    def title(self, s):
        self.text(s, 2, 2, CYAN)
        self.rect(0, 18, W, 1, DIM)

    def usage(self, label, pct):
        c = GREEN if pct < 70 else AMBER if pct < 90 else RED
        self.text(label, 2, 22)
        self.rect(2, 42, 156, 8, DIM)
        self.rect(2, 42, 156 * min(pct, 100) // 100, 8, c)
        self.text(f"{pct}%", 68, 53, c, 1)

def sh(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, stderr=subprocess.DEVNULL, timeout=5).decode().strip()
    except Exception:
        return ""

def page_host(d):
    d.title(socket.gethostname()[:10])
    up = int(float(open("/proc/uptime").read().split()[0]))
    d.text(f"UP {up // 86400}D {up % 86400 // 3600}H", 2, 22)
    d.text(sh("docker ps -q | wc -l") + " CNTRS", 2, 42, GREEN)

def page_disk(d):
    d.title("DISK")
    u = shutil.disk_usage("/volume")
    d.usage(f"{u.used >> 30}/{u.total >> 30}G", u.used * 100 // u.total)

def page_mem(d):
    d.title("MEMORY")
    m = {k: int(v.split()[0]) for k, v in (l.split(":") for l in open("/proc/meminfo"))}
    total, used = m["MemTotal"] >> 10, (m["MemTotal"] - m["MemAvailable"]) >> 10
    d.usage(f"{used}/{total}M", used * 100 // total)

def page_gitea(d):
    d.title("GITEA")
    if sh(f"curl -sf -o /dev/null -w %{{http_code}} {GITEA_URL}/api/healthz") == "200":
        d.text("OK", 2, 22, GREEN)
    else:
        d.text("OFFLINE", 2, 22, RED)
    d.text(sh(f"ls -d {GITEA_DATA}/git/repositories/*/*.git | wc -l") + " REPOS", 2, 42, AMBER)

def page_vpn(d):
    d.title("VPN")
    ok = bool(sh("tailscale ip -4"))
    d.text("TAILSCALE", 2, 22)
    d.text("OK" if ok else "DOWN", 120 if ok else 108, 22, GREEN if ok else RED)

PAGES = [page_host, page_disk, page_mem, page_gitea, page_vpn]

def main():
    d = Display()
    while True:
        for page in PAGES:
            try:
                d.clear()
                page(d)
                d.fb.flush()
            except Exception as e:
                print(f"{page.__name__}: {e}", flush=True)
            time.sleep(60)

if __name__ == "__main__":
    main()
