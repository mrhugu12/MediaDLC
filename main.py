import customtkinter as ctk
from tkinter import messagebox, filedialog
import subprocess
import threading
import os
import re
import json
from datetime import datetime
from collections import deque

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class MediaOpensourceDL(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title("MediaOpensourceDL 3.0")
        self.geometry("950x760")
        self.minsize(760, 650)

        self.folder = os.path.expanduser("~/Downloads")
        self.data_folder = os.path.expanduser(
            "~/.local/share/MediaOpensourceDL"
        )
        os.makedirs(self.data_folder, exist_ok=True)

        self.history_file = os.path.join(
            self.data_folder, "history.json"
        )

        self.pending = deque()
        self.history = self.load_history()

        self.lock = threading.Lock()
        self.active_process = None
        self.stop_requested = False
        self.worker_running = False

        self.build_ui()
        self.refresh_queue()
        self.refresh_history()

    # ---------------- UI ----------------

    def build_ui(self):

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self, corner_radius=15)
        header.grid(
            row=0, column=0, padx=20, pady=20, sticky="ew"
        )

        ctk.CTkLabel(
            header,
            text="⬇ MediaOpensourceDL",
            font=("Arial", 28, "bold")
        ).pack(side="left", padx=20, pady=18)

        ctk.CTkLabel(
            header,
            text="VERSION 3.0",
            text_color="#62A5FF"
        ).pack(side="right", padx=20)

        # URL input

        input_frame = ctk.CTkFrame(self, corner_radius=15)
        input_frame.grid(
            row=1, column=0, padx=20, pady=5, sticky="ew"
        )
        input_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            input_frame,
            text="Přidat odkaz ke stažení",
            font=("Arial", 17, "bold")
        ).grid(row=0, column=0, padx=20, pady=(15, 5), sticky="w")

        self.url_entry = ctk.CTkEntry(
            input_frame,
            placeholder_text="https://...",
            height=42
        )
        self.url_entry.grid(
            row=1, column=0, padx=20, pady=10, sticky="ew"
        )

        options = ctk.CTkFrame(
            input_frame, fg_color="transparent"
        )
        options.grid(
            row=2, column=0, padx=15, pady=5, sticky="ew"
        )
        options.grid_columnconfigure((0, 1), weight=1)

        self.source = ctk.CTkOptionMenu(
            options,
            values=["Automaticky", "YouTube", "Instagram"]
        )
        self.source.grid(row=0, column=0, padx=5, sticky="ew")

        self.quality = ctk.CTkOptionMenu(
            options,
            values=[
                "Nejlepší", "1080p", "720p",
                "480p", "360p", "Audio MP3"
            ]
        )
        self.quality.grid(row=0, column=1, padx=5, sticky="ew")

        buttons = ctk.CTkFrame(
            input_frame, fg_color="transparent"
        )
        buttons.grid(
            row=3, column=0, padx=15, pady=10, sticky="ew"
        )

        self.add_button = ctk.CTkButton(
            buttons,
            text="+ Přidat do fronty",
            command=self.add_to_queue
        )
        self.add_button.pack(
            side="left", padx=5, expand=True, fill="x"
        )

        self.folder_button = ctk.CTkButton(
            buttons,
            text="Vybrat složku",
            command=self.choose_folder
        )
        self.folder_button.pack(
            side="left", padx=5, expand=True, fill="x"
        )

        self.folder_label = ctk.CTkLabel(
            input_frame,
            text=f"Ukládání: {self.folder}",
            anchor="w"
        )
        self.folder_label.grid(
            row=4, column=0, padx=20, pady=(0, 15), sticky="ew"
        )

        # Main tabs

        self.tabs = ctk.CTkTabview(self, corner_radius=15)
        self.tabs.grid(
            row=2, column=0, padx=20, pady=15, sticky="nsew"
        )

        self.tabs.add("Stahování")
        self.tabs.add("Fronta")
        self.tabs.add("Historie")

        self.build_download_tab()
        self.build_queue_tab()
        self.build_history_tab()

        # Footer

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(
            row=3, column=0, padx=20, pady=(0, 20), sticky="ew"
        )
        footer.grid_columnconfigure((0, 1), weight=1)

        self.start_button = ctk.CTkButton(
            footer,
            text="▶  SPUSTIT FRONTU",
            height=48,
            font=("Arial", 15, "bold"),
            command=self.start_queue
        )
        self.start_button.grid(
            row=0, column=0, padx=5, sticky="ew"
        )

        self.stop_button = ctk.CTkButton(
            footer,
            text="■  STOP",
            height=48,
            fg_color="#B83232",
            hover_color="#8F2525",
            font=("Arial", 15, "bold"),
            command=self.stop_current
        )
        self.stop_button.grid(
            row=0, column=1, padx=5, sticky="ew"
        )

    def build_download_tab(self):

        tab = self.tabs.tab("Stahování")

        ctk.CTkLabel(
            tab,
            text="Aktuální stahování",
            font=("Arial", 20, "bold")
        ).pack(pady=(25, 15))

        self.current_label = ctk.CTkLabel(
            tab,
            text="Zatím nic nestahuji."
        )
        self.current_label.pack(pady=10)

        self.progress = ctk.CTkProgressBar(tab)
        self.progress.pack(fill="x", padx=30, pady=15)
        self.progress.set(0)

        self.progress_label = ctk.CTkLabel(
            tab, text="0 %"
        )
        self.progress_label.pack()

        self.details_label = ctk.CTkLabel(
            tab, text="", text_color="gray"
        )
        self.details_label.pack(pady=5)

        ctk.CTkLabel(
            tab,
            text="Výpis stahování",
            font=("Arial", 16, "bold")
        ).pack(pady=(20, 5))

        self.log = ctk.CTkTextbox(tab, height=180)
        self.log.pack(
            fill="both", expand=True, padx=15, pady=10
        )
        self.log.insert("end", "MediaOpensourceDL 3.0 připraven.\n")
        self.log.configure(state="disabled")

    def build_queue_tab(self):

        tab = self.tabs.tab("Fronta")

        ctk.CTkLabel(
            tab,
            text="Čekající stahování",
            font=("Arial", 20, "bold")
        ).pack(pady=15)

        self.queue_box = ctk.CTkTextbox(tab)
        self.queue_box.pack(
            fill="both", expand=True, padx=15, pady=10
        )
        self.queue_box.configure(state="disabled")

        ctk.CTkButton(
            tab,
            text="Vymazat čekající frontu",
            command=self.clear_queue,
            fg_color="#8F4444"
        ).pack(pady=10)

    def build_history_tab(self):

        tab = self.tabs.tab("Historie")

        ctk.CTkLabel(
            tab,
            text="Historie stahování",
            font=("Arial", 20, "bold")
        ).pack(pady=15)

        self.history_box = ctk.CTkTextbox(tab)
        self.history_box.pack(
            fill="both", expand=True, padx=15, pady=10
        )
        self.history_box.configure(state="disabled")

        ctk.CTkButton(
            tab,
            text="Vymazat historii",
            command=self.clear_history,
            fg_color="#8F4444"
        ).pack(pady=10)

    # ---------------- DATA ----------------

    def load_history(self):
        try:
            with open(self.history_file, "r", encoding="utf-8") as file:
                data = json.load(file)
                return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def save_history(self):
        try:
            with open(self.history_file, "w", encoding="utf-8") as file:
                json.dump(
                    self.history[-200:],
                    file,
                    ensure_ascii=False,
                    indent=2
                )
        except OSError as error:
            self.after(
                0,
                lambda: self.add_log(
                    f"Chyba ukládání historie: {error}"
                )
            )

    # ---------------- QUEUE ----------------

    def add_to_queue(self):

        url = self.url_entry.get().strip()

        if not url.startswith(("https://", "http://")):
            messagebox.showerror(
                "Chyba", "Zadej platnou URL adresu."
            )
            return

        job = {
            "url": url,
            "quality": self.quality.get(),
            "source": self.source.get(),
            "folder": self.folder
        }

        with self.lock:
            self.pending.append(job)

        self.url_entry.delete(0, "end")
        self.add_log(f"Přidáno do fronty: {url}")
        self.refresh_queue()

    def refresh_queue(self):

        with self.lock:
            jobs = list(self.pending)

        self.queue_box.configure(state="normal")
        self.queue_box.delete("1.0", "end")

        if not jobs:
            self.queue_box.insert("end", "Fronta je prázdná.\n")
        else:
            for index, job in enumerate(jobs, 1):
                self.queue_box.insert(
                    "end",
                    f"{index}. [{job['source']}] "
                    f"{job['url']}\n"
                    f"   Kvalita: {job['quality']}\n"
                    f"   Složka: {job['folder']}\n\n"
                )

        self.queue_box.configure(state="disabled")

    def clear_queue(self):

        with self.lock:
            if self.worker_running:
                messagebox.showwarning(
                    "Fronta běží",
                    "Počkej na dokončení aktuálního stahování."
                )
                return

            self.pending.clear()

        self.refresh_queue()
        self.add_log("Čekající fronta byla vymazána.")

    def start_queue(self):

        with self.lock:
            if self.worker_running:
                return

            if not self.pending:
                messagebox.showinfo(
                    "Fronta", "Ve frontě nejsou žádné odkazy."
                )
                return

            self.worker_running = True

        self.start_button.configure(state="disabled")
        threading.Thread(
            target=self.queue_worker,
            daemon=True
        ).start()

    def queue_worker(self):

        while True:
            with self.lock:
                if not self.pending:
                    self.worker_running = False
                    break

                job = self.pending.popleft()
                self.stop_requested = False

            self.after(0, self.refresh_queue)
            self.after(
                0,
                lambda j=job: self.current_label.configure(
                    text=f"Stahuji: {j['url']}"
                )
            )
            self.after(
                0,
                lambda: self.progress.set(0)
            )
            self.after(
                0,
                lambda: self.progress_label.configure(text="0 %")
            )

            status = self.download_job(job)

            record = {
                "url": job["url"],
                "quality": job["quality"],
                "source": job["source"],
                "date": datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
                "status": status
            }

            self.history.insert(0, record)
            self.history = self.history[:200]
            self.save_history()

            self.after(0, self.refresh_history)

            if status == "Dokončeno":
                self.after(
                    0,
                    lambda: self.add_log("Stahování dokončeno.")
                )
            elif status == "Zrušeno":
                self.after(
                    0,
                    lambda: self.add_log("Aktuální stahování zastaveno.")
                )
            else:
                self.after(
                    0,
                    lambda: self.add_log("Stahování selhalo.")
                )

        self.after(0, self.queue_finished)

    # ---------------- DOWNLOADING ----------------

    def download_job(self, job):

        command = [
            "yt-dlp",
            "--newline",
            "--no-playlist",
            "-P", job["folder"],
            "-o", "%(title)s.%(ext)s"
        ]

        quality = job["quality"]

        if quality == "Audio MP3":
            command += ["-x", "--audio-format", "mp3"]

        elif quality == "Nejlepší":
            command += ["-f", "bv*+ba/b"]

        else:
            height = quality.replace("p", "")
            command += [
                "-f",
                f"bv*[height<={height}]+ba/b[height<={height}]"
            ]

        command.append(job["url"])

        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )

            with self.lock:
                self.active_process = process

            for line in process.stdout:
                line = line.strip()

                match = re.search(r"(\d+(?:\.\d+)?)%", line)

                if match:
                    percent = float(match.group(1))
                    details = line

                    self.after(
                        0,
                        lambda p=percent: self.update_progress(p)
                    )
                    self.after(
                        0,
                        lambda d=details: self.details_label.configure(
                            text=d[-110:]
                        )
                    )

                self.after(
                    0,
                    lambda t=line: self.add_log(t[-250:])
                )

            return_code = process.wait()

            with self.lock:
                was_stopped = self.stop_requested
                self.active_process = None

            if was_stopped:
                return "Zrušeno"

            if return_code == 0:
                return "Dokončeno"

            return "Chyba"

        except Exception as error:
            with self.lock:
                was_stopped = self.stop_requested
                self.active_process = None

            self.after(
                0,
                lambda e=str(error): self.add_log(e)
            )

            return "Zrušeno" if was_stopped else "Chyba"

    def update_progress(self, percent):
        self.progress.set(max(0, min(percent / 100, 1)))
        self.progress_label.configure(
            text=f"{percent:.1f} %"
        )

    # ---------------- STOP ----------------

    def stop_current(self):

        with self.lock:
            process = self.active_process

            if process is None:
                messagebox.showinfo(
                    "STOP",
                    "Momentálně nic nestahuji."
                )
                return

            self.stop_requested = True

        self.add_log("Zastavuji aktuální stahování...")

        try:
            process.terminate()
        except OSError:
            pass

    # ---------------- HISTORY ----------------

    def refresh_history(self):

        self.history_box.configure(state="normal")
        self.history_box.delete("1.0", "end")

        if not self.history:
            self.history_box.insert("end", "Historie je prázdná.\n")
        else:
            for index, item in enumerate(self.history, 1):
                self.history_box.insert(
                    "end",
                    f"{index}. {item['status']}\n"
                    f"   {item['url']}\n"
                    f"   Zdroj: {item['source']}\n"
                    f"   Kvalita: {item['quality']}\n"
                    f"   Datum: {item['date']}\n\n"
                )

        self.history_box.configure(state="disabled")

    def clear_history(self):

        if not messagebox.askyesno(
            "Historie",
            "Opravdu chceš vymazat celou historii?"
        ):
            return

        self.history.clear()
        self.save_history()
        self.refresh_history()

    # ---------------- OTHER ----------------

    def choose_folder(self):

        folder = filedialog.askdirectory()

        if folder:
            self.folder = folder
            self.folder_label.configure(
                text=f"Ukládání: {folder}"
            )

    def add_log(self, text):

        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def queue_finished(self):

        self.start_button.configure(state="normal")
        self.current_label.configure(
            text="Fronta dokončena. Připraveno."
        )
        self.progress_label.configure(text="Hotovo")
        self.add_log("Fronta stahování dokončena.")
        self.refresh_queue()


if __name__ == "__main__":
    app = MediaOpensourceDL()
    app.mainloop()
