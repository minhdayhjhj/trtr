# -*- coding: utf-8 -*-
# KhangDevx Facebook Share Tool - GUI Ultra Max
# Tác giả: NDK -> nâng cấp thành KhangDevx
# Yêu cầu: Python 3.x, requests
# Chức năng: Chia sẻ link lên feed thông qua Graph API với nhiều token, GUI đẹp, đa luồng, log, giới hạn tốc độ.

import os
import sys
import threading
import queue
import time
import json
import re
from datetime import datetime
from tkinter import Tk, Label, Entry, Button, Text, Scrollbar, StringVar, IntVar, END, DISABLED, NORMAL, Toplevel, Frame
from tkinter.ttk import Style, Progressbar, Combobox
try:
    import requests
except:
    os.system('pip install --upgrade pip && pip install requests')
    import requests

APP_NAME = "KhangDevx Share Tool"
TOKEN_FILE = "token.txt"
LOG_FILE = "khangdevx_share_log.txt"

ASCII_BANNER = r"""
╔═╗╔╗─╔╦╗──╔╦╗╔═╦╗─╔╦═══╦═╗─╔╦╗─╔╗   KhangDevx
╚╗╔╝║─║║╚╗╔╝║║║╔╣║─║║╔═╗║║╚╗║║║─║║   Ultra Max GUI
─║║─║─║╠╗╚╝╔╣╚╝╝║╚═╝║║─║║╔╗╚╝║╚═╝║   Multi-thread + Safe Rate
─║║─║─║║╚╗╔╝║╔╗║║╔═╗║╚═╝║║╚╗║║╔═╗║
╔╝╚╗╚═╝║─║║─║║║╚╣║─║║╔═╗║║─║║║║─║║
╚══╝╚══╝─╚╝─╚╝╚═╩╝─╚╩╝─╚╩╝─╚═╩╝─╚╝
"""

# -----------------------------
# Utilities
# -----------------------------

def is_valid_url(url: str) -> bool:
    if not url: return False
    pattern = re.compile(r'^(https?://)[^\s/$.?#].[^\s]*$', re.IGNORECASE)
    return bool(pattern.match(url))

def read_tokens(path: str) -> list:
    if not os.path.exists(path):
        open(path, "a+", encoding="utf-8").close()
        return []
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.read().splitlines()]
    # Lọc token trống
    return [t for t in lines if t]

def append_log(text: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {text}\n")

def short_token(tok: str) -> str:
    if len(tok) <= 10: return tok
    return tok[:5] + "..." + tok[-5:]

# -----------------------------
# Worker
# -----------------------------

class ShareWorker(threading.Thread):
    def __init__(self, task_queue, result_callback, stop_event, delay_s=0.8, user_agent=None):
        super().__init__(daemon=True)
        self.task_queue = task_queue
        self.result_callback = result_callback
        self.stop_event = stop_event
        self.delay_s = delay_s
        self.user_agent = user_agent or "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

    def run(self):
        while not self.stop_event.is_set():
            try:
                token, link = self.task_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                headers = {
                    "User-Agent": self.user_agent,
                    "Accept": "application/json",
                }
                # published=0 -> tạo story chưa xuất bản; cân nhắc đổi sang published=1 tùy mục tiêu
                params = {
                    "link": link,
                    "published": "0",
                    "access_token": token
                }
                resp = requests.post("https://graph.facebook.com/me/feed", headers=headers, params=params, timeout=10)
                data = {}
                ok = False
                try:
                    data = resp.json()
                except Exception:
                    pass

                if resp.status_code == 200 and "id" in data:
                    msg = f"OK: token={short_token(token)} id={data.get('id')}"
                    ok = True
                else:
                    # Thu thập lỗi chi tiết
                    err = data.get("error", {})
                    err_msg = err.get("message", f"HTTP {resp.status_code}")
                    err_code = err.get("code", "")
                    subcode = err.get("error_subcode", "")
                    msg = f"FAIL: token={short_token(token)} message={err_msg} code={err_code} subcode={subcode}"

                self.result_callback(msg, ok)
                append_log(msg)

                # Giới hạn tốc độ
                time.sleep(self.delay_s)
            except Exception as e:
                msg = f"ERROR: token={short_token(token)} exception={str(e)}"
                self.result_callback(msg, False)
                append_log(msg)
            finally:
                self.task_queue.task_done()

# -----------------------------
# GUI App
# -----------------------------

class KhangDevxApp:
    def __init__(self, master: Tk):
        self.master = master
        self.master.title(APP_NAME)
        self.master.geometry("900x600")
        self.master.configure(bg="#0f0f13")

        self.style = Style()
        try:
            self.style.theme_use("clam")
        except:
            pass

        # State
        self.tokens = []
        self.running = False
        self.stop_event = threading.Event()
        self.task_queue = queue.Queue()
        self.workers = []
        self.success_count = 0
        self.fail_count = 0

        self.url_var = StringVar()
        self.delay_var = StringVar(value="0.8")
        self.threads_var = IntVar(value=5)

        # Header / Banner
        self.banner = Text(master, height=7, bg="#0f0f13", fg="#ff3b3b", bd=0, font=("Consolas", 11))
        self.banner.insert(END, ASCII_BANNER)
        self.banner.configure(state=DISABLED)
        self.banner.pack(fill="x", padx=10, pady=6)

        # Controls Frame
        controls = Frame(master, bg="#0f0f13")
        controls.pack(fill="x", padx=10, pady=6)

        Label(controls, text="Link cần chia sẻ:", bg="#0f0f13", fg="#e6e6e6").grid(row=0, column=0, sticky="w", padx=5, pady=3)
        self.url_entry = Entry(controls, textvariable=self.url_var, width=60, bg="#1a1a20", fg="#e6e6e6", insertbackground="#e6e6e6")
        self.url_entry.grid(row=0, column=1, sticky="w", padx=5, pady=3)

        Label(controls, text="Delay (giây):", bg="#0f0f13", fg="#e6e6e6").grid(row=0, column=2, sticky="w", padx=5, pady=3)
        self.delay_entry = Entry(controls, textvariable=self.delay_var, width=10, bg="#1a1a20", fg="#e6e6e6", insertbackground="#e6e6e6")
        self.delay_entry.grid(row=0, column=3, sticky="w", padx=5, pady=3)

        Label(controls, text="Số luồng:", bg="#0f0f13", fg="#e6e6e6").grid(row=0, column=4, sticky="w", padx=5, pady=3)
        self.threads_combo = Combobox(controls, textvariable=self.threads_var, values=[1,2,3,4,5,6,8,10,12,15,20], width=5)
        self.threads_combo.grid(row=0, column=5, sticky="w", padx=5, pady=3)

        self.load_btn = Button(controls, text="Nạp token", command=self.load_tokens, bg="#1f6feb", fg="#ffffff")
        self.load_btn.grid(row=0, column=6, padx=8)

        self.start_btn = Button(controls, text="Bắt đầu", command=self.start, bg="#22c55e", fg="#0b0f10")
        self.start_btn.grid(row=0, column=7, padx=8)

        self.stop_btn = Button(controls, text="Dừng", command=self.stop, bg="#ef4444", fg="#ffffff")
        self.stop_btn.grid(row=0, column=8, padx=8)

        # Status Frame
        status = Frame(master, bg="#0f0f13")
        status.pack(fill="x", padx=10, pady=6)

        self.token_label = Label(status, text="Token: 0", bg="#0f0f13", fg="#a3a3a3")
        self.token_label.pack(side="left", padx=5)

        self.success_label = Label(status, text="Thành công: 0", bg="#0f0f13", fg="#22c55e")
        self.success_label.pack(side="left", padx=15)

        self.fail_label = Label(status, text="Thất bại: 0", bg="#0f0f13", fg="#ef4444")
        self.fail_label.pack(side="left", padx=15)

        # Progress
        self.progress = Progressbar(master, mode="determinate")
        self.progress.pack(fill="x", padx=10, pady=6)

        # Log Area
        log_frame = Frame(master, bg="#0f0f13")
        log_frame.pack(fill="both", expand=True, padx=10, pady=6)
        self.log_text = Text(log_frame, bg="#0f0f13", fg="#e6e6e6", insertbackground="#e6e6e6")
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = Scrollbar(log_frame, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=scroll.set)

        self.log("Chào Minh 👋. Chuẩn bị nạp token và nhập link để bắt đầu.")
        self.log(f"Tập tin token: {TOKEN_FILE}. Mỗi dòng một token.")

    # -------------------------
    # GUI Helpers
    # -------------------------

    def log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(END, f"[{ts}] {message}\n")
        self.log_text.see(END)

    def set_running_state(self, running: bool):
        self.running = running
        self.start_btn.config(state=DISABLED if running else NORMAL)
        self.stop_btn.config(state=NORMAL if running else DISABLED)
        self.load_btn.config(state=DISABLED if running else NORMAL)
        self.url_entry.config(state=DISABLED if running else NORMAL)
        self.delay_entry.config(state=DISABLED if running else NORMAL)
        self.threads_combo.config(state=DISABLED if running else NORMAL)

    # -------------------------
    # Actions
    # -------------------------

    def load_tokens(self):
        self.tokens = read_tokens(TOKEN_FILE)
        self.token_label.config(text=f"Token: {len(self.tokens)}")
        if not self.tokens:
            self.log("Không tìm thấy token. Vui lòng thêm vào token.txt rồi nhấn 'Nạp token'.")
        else:
            self.log(f"Đã nạp {len(self.tokens)} token.")

    def start(self):
        link = self.url_var.get().strip()
        if not is_valid_url(link):
            self.log("Link không hợp lệ. Hãy nhập link bắt đầu bằng http:// hoặc https://")
            return

        if not self.tokens:
            self.log("Chưa có token. Nhấn 'Nạp token' sau khi thêm token vào token.txt.")
            return

        try:
            delay_s = float(self.delay_var.get())
            if delay_s < 0: delay_s = 0.0
        except:
            delay_s = 0.8
            self.delay_var.set("0.8")

        threads_num = int(self.threads_var.get())
        self.success_count = 0
        self.fail_count = 0
        self.progress.config(maximum=len(self.tokens), value=0)

        # chuẩn bị hàng đợi
        while not self.task_queue.empty():
            try:
                self.task_queue.get_nowait()
                self.task_queue.task_done()
            except:
                break
        for tok in self.tokens:
            self.task_queue.put((tok, link))

        # start workers
        self.stop_event.clear()
        self.workers = []
        for _ in range(threads_num):
            w = ShareWorker(
                task_queue=self.task_queue,
                result_callback=self.on_result,
                stop_event=self.stop_event,
                delay_s=delay_s
            )
            w.start()
            self.workers.append(w)

        self.set_running_state(True)
        self.log(f"Bắt đầu chia sẻ link với {threads_num} luồng, delay {delay_s}s.")
        threading.Thread(target=self.monitor_completion, daemon=True).start()

    def on_result(self, message: str, ok: bool):
        self.log(message)
        if ok:
            self.success_count += 1
            self.success_label.config(text=f"Thành công: {self.success_count}")
        else:
            self.fail_count += 1
            self.fail_label.config(text=f"Thất bại: {self.fail_count}")
        # update progress
        done = self.success_count + self.fail_count
        self.progress.config(value=done)

    def monitor_completion(self):
        # Chờ hàng đợi hoàn tất
        self.task_queue.join()
        self.stop_event.set()
        self.set_running_state(False)
        self.log("Hoàn tất tác vụ. Nhật ký đã lưu vào khangdevx_share_log.txt.")

    def stop(self):
        if not self.running:
            return
        self.stop_event.set()
        self.set_running_state(False)
        self.log("Đã yêu cầu dừng. Đợi các luồng kết thúc an toàn...")

# -----------------------------
# Main
# -----------------------------

def main():
    root = Tk()
    app = KhangDevxApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()
