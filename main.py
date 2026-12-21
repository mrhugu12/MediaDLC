import os
import re
import json
import shutil
import threading
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox
from collections import deque
from datetime import datetime

import customtkinter as ctk


APP_NAME = "MediaDLC 4.1"
AUTHOR = "Vitek + MediaOpen"

DOWNLOAD_DIR = os.path.expanduser(
    subprocess.run(
        ["xdg-user-dir", "DOWNLOAD"],
        capture_output=True,
        text=True
    ).stdout.strip() or "~/Downloads"
)

DATA_DIR = os.path.expanduser("~/.local/share/mediadlc")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")

MEDIA_EXTENSIONS = {
    ".mp4", ".mkv", ".webm", ".avi", ".mov",
    ".mp3", ".wav", ".flac", ".m4a", ".ogg",
    ".opus", ".aac", ".wmv", ".mpeg", ".mpg"
}


class MediaDLC(ctk.CTk):

    def __init__(self):
        super().__init__()

        self.title(APP_NAME)
        self.geometry("1000x720")
        self.minsize(850, 600)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)

        self.queue = deque()
        self.history = self.load_history()

        self.worker_running = False
        self.stop_requested = False
        self.active_process = None
        self.busy_lock = threading.Lock()

        self.create_interface()
        self.refresh_queue()
        self.refresh_history()

    # --------------------------------------------------
    # INTERFACE
    # --------------------------------------------------

    def create_interface(self):

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=APP_NAME,
            font=ctk.CTkFont(size=27, weight="bold")
        ).grid(row=0, column=0, padx=20, pady=(15, 2), sticky="w")

        ctk.CTkLabel(
            header,
            text=f"Media downloader and converter | {AUTHOR}",
            text_color="gray"
        ).grid(row=1, column=0, padx=22, pady=(0, 15), sticky="w")

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, padx=15, pady=15, sticky="nsew")

        self.download_tab = self.tabs.add("Downloads")
        self.queue_tab = self.tabs.add("Queue")
        self.history_tab = self.tabs.add("History")
        self.converter_tab = self.tabs.add("Converter")

        self.create_download_tab()
        self.create_queue_tab()
        self.create_history_tab()
        self.create_converter_tab()

        self.status = ctk.CTkLabel(
            self,
            text="Ready",
            anchor="w"
        )
        self.status.grid(row=2, column=0, padx=20, pady=(0, 10), sticky="ew")

    # --------------------------------------------------
    # DOWNLOAD TAB
    # --------------------------------------------------

    def create_download_tab(self):

        tab = self.download_tab
        tab.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tab,
            text="Download media",
            font=ctk.CTkFont(size=21, weight="bold")
        ).grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

        self.url_entry = ctk.CTkEntry(
            tab,
            placeholder_text="Paste video URL here...",
            height=42
        )
        self.url_entry.grid(
            row=1, column=0, padx=20, pady=10, sticky="ew"
        )

        options = ctk.CTkFrame(tab)
        options.grid(row=2, column=0, padx=20, pady=10, sticky="ew")

        ctk.CTkLabel(
            options,
            text="Source:"
        ).pack(side="left", padx=10, pady=12)

        self.source_menu = ctk.CTkOptionMenu(
            options,
            values=["Automatic", "YouTube", "Instagram"]
        )
        self.source_menu.pack(side="left", padx=10)

        ctk.CTkLabel(
            options,
            text="Quality:"
        ).pack(side="left", padx=(25, 10))

        self.quality_menu = ctk.CTkOptionMenu(
            options,
            values=[
                "Best",
                "1080p",
                "720p",
                "480p",
                "360p",
                "Audio MP3"
            ]
        )
        self.quality_menu.pack(side="left", padx=10)

        self.download_button = ctk.CTkButton(
            tab,
            text="Add to queue",
            height=42,
            command=self.add_download
        )
        self.download_button.grid(
            row=3, column=0, padx=20, pady=15, sticky="ew"
        )

        self.progress = ctk.CTkProgressBar(tab)
        self.progress.grid(
            row=4, column=0, padx=20, pady=10, sticky="ew"
        )
        self.progress.set(0)

        self.progress_label = ctk.CTkLabel(
            tab,
            text="Waiting for download..."
        )
        self.progress_label.grid(
            row=5, column=0, padx=20, pady=5, sticky="w"
        )

        self.stop_button = ctk.CTkButton(
            tab,
            text="Stop current download",
            fg_color="#a83232",
            hover_color="#802525",
            command=self.stop_download
        )
        self.stop_button.grid(
            row=6, column=0, padx=20, pady=15, sticky="ew"
        )

        ctk.CTkLabel(
            tab,
            text=f"Download folder: {DOWNLOAD_DIR}",
            text_color="gray",
            wraplength=800
        ).grid(row=7, column=0, padx=20, pady=10, sticky="w")

    # --------------------------------------------------
    # QUEUE TAB
    # --------------------------------------------------

    def create_queue_tab(self):

        tab = self.queue_tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            tab,
            text="Download queue",
            font=ctk.CTkFont(size=21, weight="bold")
        ).grid(row=0, column=0, padx=15, pady=15, sticky="w")

        self.queue_text = ctk.CTkTextbox(tab)
        self.queue_text.grid(
            row=1, column=0, padx=15, pady=10, sticky="nsew"
        )

        ctk.CTkButton(
            tab,
            text="Clear waiting queue",
            command=self.clear_queue
        ).grid(row=2, column=0, padx=15, pady=15, sticky="ew")

    # --------------------------------------------------
    # HISTORY TAB
    # --------------------------------------------------

    def create_history_tab(self):

        tab = self.history_tab
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            tab,
            text="Download history",
            font=ctk.CTkFont(size=21, weight="bold")
        ).grid(row=0, column=0, padx=15, pady=15, sticky="w")

        self.history_text = ctk.CTkTextbox(tab)
        self.history_text.grid(
            row=1, column=0, padx=15, pady=10, sticky="nsew"
        )

        ctk.CTkButton(
            tab,
            text="Clear history",
            command=self.clear_history
        ).grid(row=2, column=0, padx=15, pady=15, sticky="ew")

    # --------------------------------------------------
    # CONVERTER TAB
    # --------------------------------------------------

    def create_converter_tab(self):

        tab = self.converter_tab
        tab.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tab,
            text="Media converter",
            font=ctk.CTkFont(size=22, weight="bold")
        ).grid(row=0, column=0, padx=20, pady=(20, 15), sticky="w")

        self.converter_file = ctk.CTkEntry(
            tab,
            placeholder_text="Select a media file...",
            height=40
        )
        self.converter_file.grid(
            row=1, column=0, padx=20, pady=10, sticky="ew"
        )

        buttons = ctk.CTkFrame(tab)
        buttons.grid(
            row=2, column=0, padx=20, pady=5, sticky="ew"
        )

        ctk.CTkButton(
            buttons,
            text="Browse files",
            command=self.browse_file
        ).pack(side="left", padx=8, pady=10, expand=True, fill="x")

        ctk.CTkButton(
            buttons,
            text="Choose from downloads",
            command=self.choose_download
        ).pack(side="left", padx=8, pady=10, expand=True, fill="x")

        settings = ctk.CTkFrame(tab)
        settings.grid(
            row=3, column=0, padx=20, pady=15, sticky="ew"
        )

        ctk.CTkLabel(
            settings,
            text="Output format:"
        ).pack(side="left", padx=10, pady=15)

        self.output_format = ctk.CTkOptionMenu(
            settings,
            values=[
                "MP4", "WEBM", "MKV", "AVI", "MOV",
                "MP3", "WAV", "FLAC", "M4A"
            ]
        )
        self.output_format.pack(side="left", padx=10)

        ctk.CTkLabel(
            settings,
            text="Quality:"
        ).pack(side="left", padx=(20, 10))

        self.converter_quality = ctk.CTkOptionMenu(
            settings,
            values=["High", "Medium", "Low"]
        )
        self.converter_quality.pack(side="left", padx=10)

        self.convert_button = ctk.CTkButton(
            tab,
            text="Convert file",
            height=42,
            command=self.start_conversion
        )
        self.convert_button.grid(
            row=4, column=0, padx=20, pady=15, sticky="ew"
        )

        self.converter_progress = ctk.CTkProgressBar(tab)
        self.converter_progress.grid(
            row=5, column=0, padx=20, pady=10, sticky="ew"
        )
        self.converter_progress.set(0)

        self.converter_status = ctk.CTkLabel(
            tab,
            text="Ready to convert"
        )
        self.converter_status.grid(
            row=6, column=0, padx=20, pady=10, sticky="w"
        )

        ctk.CTkLabel(
            tab,
            text="Original files are never overwritten. Converted files are saved separately with _converted in the filename.",
            text_color="gray",
            wraplength=800
        ).grid(row=7, column=0, padx=20, pady=15, sticky="w")

    # --------------------------------------------------
    # DOWNLOAD LOGIC
    # --------------------------------------------------

    def add_download(self):

        url = self.url_entry.get().strip()

        if not url:
            messagebox.showwarning(
                "Missing URL",
                "Please enter a video URL."
            )
            return

        if not re.match(r"^https?://", url, re.IGNORECASE):
            messagebox.showwarning(
                "Invalid URL",
                "Please enter a valid HTTP or HTTPS URL."
            )
            return

        item = {
            "url": url,
            "quality": self.quality_menu.get(),
            "source": self.source_menu.get()
        }

        self.queue.append(item)
        self.url_entry.delete(0, "end")

        self.refresh_queue()
        self.set_status("Added to queue")

        if not self.worker_running:
            threading.Thread(
                target=self.download_worker,
                daemon=True
            ).start()

    def download_worker(self):

        if self.worker_running:
            return

        self.worker_running = True

        try:
            while self.queue:

                item = self.queue.popleft()
                self.stop_requested = False

                self.after(0, self.refresh_queue)
                self.after(
                    0,
                    lambda: self.set_status("Downloading...")
                )

                result = self.download_one(item)

                entry = {
                    "url": item["url"],
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "status": result
                }

                self.history.append(entry)
                self.save_history()

                self.after(0, self.refresh_history)

                if result == "Cancelled":
                    break

        finally:
            self.worker_running = False
            self.active_process = None
            self.after(0, self.refresh_queue)
            self.after(0, lambda: self.set_status("Ready"))

    def download_one(self, item):

        url = item["url"]
        is_tiktok_photo = (
            "tiktok.com/" in url.lower()
            and "/photo/" in url.lower()
        )

        if is_tiktok_photo:
            command = [
                "gallery-dl",
                "--dest", DOWNLOAD_DIR,
                url
            ]
        else:
            command = [
                "yt-dlp",
                "--newline",
                "--no-playlist",
                "-P", DOWNLOAD_DIR,
                "-o", "%(title).200B.%(ext)s"
            ]

            quality = item["quality"]

            if quality == "Best":
                command += ["-f", "bv*+ba/b"]

            elif quality == "Audio MP3":
                command += [
                    "-x",
                    "--audio-format", "mp3",
                    "--audio-quality", "0"
                ]

            else:
                height = quality.replace("p", "")
                command += [
                    "-f",
                    f"bv*[height<={height}]+ba/b[height<={height}]"
                ]

            if (
                item["source"] == "Instagram"
                or "instagram.com" in url.lower()
            ):
                command += [
                    "--cookies-from-browser",
                    "firefox"
                ]

            command.append(url)

        try:
            self.active_process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )

            for line in self.active_process.stdout:
                if self.stop_requested:
                    self.active_process.terminate()
                    break

                match = re.search(r"(\\d+(?:\\.\\d+)?)%", line)

                if match:
                    percent = float(match.group(1))
                    self.after(
                        0,
                        lambda p=percent: self.update_download_progress(p)
                    )

                self.after(
                    0,
                    lambda text=line.strip(): self.update_download_text(text)
                )

            self.active_process.wait()

            if self.stop_requested:
                return "Cancelled"

            if self.active_process.returncode == 0:
                return "Completed"

            return "Failed"

        except Exception as error:
            print("Download error:", error)
            return "Failed"

    def update_download_progress(self, percent):

        self.progress.set(percent / 100)
        self.progress_label.configure(
            text=f"Downloading: {percent:.1f}%"
        )

    def update_download_text(self, text):

        if text:
            self.progress_label.configure(
                text=text[:120]
            )

    def stop_download(self):

        self.stop_requested = True

        if self.active_process:
            try:
                self.active_process.terminate()
            except Exception:
                pass

        self.set_status("Stopping download...")

    # --------------------------------------------------
    # QUEUE AND HISTORY
    # --------------------------------------------------

    def refresh_queue(self):

        if not hasattr(self, "queue_text"):
            return

        self.queue_text.delete("1.0", "end")

        if not self.queue:
            self.queue_text.insert("end", "Queue is empty.")
            return

        for index, item in enumerate(self.queue, start=1):
            self.queue_text.insert(
                "end",
                f"{index}. {item['url']}\n"
                f"   Quality: {item['quality']}\n\n"
            )

    def clear_queue(self):

        if self.worker_running:
            messagebox.showwarning(
                "Queue running",
                "Stop the current download before clearing the queue."
            )
            return

        self.queue.clear()
        self.refresh_queue()

    def load_history(self):

        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as file:
                return json.load(file)
        except (OSError, ValueError):
            return []

    def save_history(self):

        try:
            temporary = HISTORY_FILE + ".tmp"

            with open(temporary, "w", encoding="utf-8") as file:
                json.dump(
                    self.history,
                    file,
                    indent=2,
                    ensure_ascii=False
                )

            os.replace(temporary, HISTORY_FILE)

        except OSError as error:
            print("History save error:", error)

    def refresh_history(self):

        if not hasattr(self, "history_text"):
            return

        self.history_text.delete("1.0", "end")

        if not self.history:
            self.history_text.insert("end", "No download history yet.")
            return

        for item in reversed(self.history):
            self.history_text.insert(
                "end",
                f"Date: {item.get('date', '')}\n"
                f"URL: {item.get('url', '')}\n"
                f"Status: {item.get('status', '')}\n"
                f"{'-' * 55}\n"
            )

    def clear_history(self):

        if not messagebox.askyesno(
            "Clear history",
            "Are you sure you want to clear download history?"
        ):
            return

        self.history.clear()
        self.save_history()
        self.refresh_history()

    # --------------------------------------------------
    # CONVERTER FILE SELECTION
    # --------------------------------------------------

    def browse_file(self):

        path = filedialog.askopenfilename(
            title="Select media file",
            filetypes=[
                ("Media files", "*.mp4 *.mkv *.webm *.avi *.mov *.mp3 *.wav *.flac *.m4a *.ogg *.opus *.aac"),
                ("All files", "*.*")
            ]
        )

        if path:
            self.converter_file.delete(0, "end")
            self.converter_file.insert(0, path)

    def choose_download(self):

        files = []

        try:
            for name in os.listdir(DOWNLOAD_DIR):
                path = os.path.join(DOWNLOAD_DIR, name)

                if (
                    os.path.isfile(path)
                    and os.path.splitext(name)[1].lower() in MEDIA_EXTENSIONS
                ):
                    files.append(path)

        except OSError as error:
            messagebox.showerror("Error", str(error))
            return

        if not files:
            messagebox.showinfo(
                "No media files",
                "No supported media files were found in the download folder."
            )
            return

        window = ctk.CTkToplevel(self)
        window.title("Choose downloaded file")
        window.geometry("650x450")
        window.transient(self)
        window.grab_set()

        ctk.CTkLabel(
            window,
            text="Choose a downloaded media file",
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(padx=15, pady=15)

        listing = ctk.CTkScrollableFrame(window)
        listing.pack(fill="both", expand=True, padx=15, pady=10)

        def select_file(path):
            self.converter_file.delete(0, "end")
            self.converter_file.insert(0, path)
            window.destroy()

        for path in files:
            name = os.path.basename(path)

            ctk.CTkButton(
                listing,
                text=name,
                anchor="w",
                command=lambda p=path: select_file(p)
            ).pack(fill="x", padx=5, pady=4)

    # --------------------------------------------------
    # CONVERSION
    # --------------------------------------------------

    def start_conversion(self):

        source = self.converter_file.get().strip()

        if not source or not os.path.isfile(source):
            messagebox.showwarning(
                "Missing file",
                "Please select a valid media file."
            )
            return

        if not shutil.which("ffmpeg"):
            messagebox.showerror(
                "FFmpeg not found",
                "Please install FFmpeg before converting files."
            )
            return

        if self.worker_running:
            messagebox.showwarning(
                "Downloader busy",
                "Wait until the current download queue is finished."
            )
            return

        if not self.busy_lock.acquire(blocking=False):
            messagebox.showwarning(
                "Converter busy",
                "A conversion is already running."
            )
            return

        output_format = self.output_format.get().lower()
        quality = self.converter_quality.get()

        base, _ = os.path.splitext(source)
        output = base + "_converted." + output_format

        if os.path.exists(output):
            self.busy_lock.release()
            messagebox.showwarning(
                "File already exists",
                f"The output file already exists:\n{output}"
            )
            return

        self.convert_button.configure(state="disabled")
        self.converter_progress.set(0)
        self.converter_status.configure(text="Preparing conversion...")

        threading.Thread(
            target=self.convert_worker,
            args=(source, output, output_format, quality),
            daemon=True
        ).start()

    def convert_worker(self, source, output, fmt, quality):

        try:

            command = ["ffmpeg", "-y", "-i", source]

            audio_formats = ["mp3", "wav", "flac", "m4a"]

            if fmt in audio_formats:

                command += ["-vn"]

                if fmt == "mp3":
                    bitrate = {
                        "High": "320k",
                        "Medium": "192k",
                        "Low": "128k"
                    }[quality]

                    command += [
                        "-c:a", "libmp3lame",
                        "-b:a", bitrate
                    ]

                elif fmt == "wav":
                    command += ["-c:a", "pcm_s16le"]

                elif fmt == "flac":
                    level = {
                        "High": "8",
                        "Medium": "5",
                        "Low": "2"
                    }[quality]

                    command += ["-c:a", "flac", "-compression_level", level]

                elif fmt == "m4a":
                    bitrate = {
                        "High": "256k",
                        "Medium": "192k",
                        "Low": "128k"
                    }[quality]

                    command += [
                        "-c:a", "aac",
                        "-b:a", bitrate
                    ]

            else:

                command += ["-map", "0:v?", "-map", "0:a?"]

                if fmt == "webm":
                    crf = {
                        "High": "24",
                        "Medium": "32",
                        "Low": "40"
                    }[quality]

                    command += [
                        "-c:v", "libvpx-vp9",
                        "-crf", crf,
                        "-b:v", "0",
                        "-c:a", "libopus"
                    ]

                elif fmt == "avi":
                    bitrate = {
                        "High": "5000k",
                        "Medium": "2500k",
                        "Low": "1000k"
                    }[quality]

                    command += [
                        "-c:v", "mpeg4",
                        "-b:v", bitrate,
                        "-c:a", "libmp3lame"
                    ]

                else:
                    crf = {
                        "High": "18",
                        "Medium": "24",
                        "Low": "30"
                    }[quality]

                    encoder = self.get_video_encoder()

                    command += [
                        "-c:v", encoder,
                        "-crf", crf,
                        "-c:a", "aac"
                    ]

            command += ["-progress", "pipe:1", "-nostats", output]

            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )

            for line in process.stdout:

                match = re.search(r"out_time_ms=(\d+)", line)

                if match:
                    value = int(match.group(1))
                    self.after(
                        0,
                        lambda v=value: self.converter_status.configure(
                            text=f"Converting... {v / 1000000:.1f} seconds processed"
                        )
                    )

            process.wait()

            if process.returncode == 0 and os.path.isfile(output):

                self.after(
                    0,
                    lambda: self.converter_progress.set(1)
                )

                self.after(
                    0,
                    lambda: self.converter_status.configure(
                        text=f"Conversion completed: {os.path.basename(output)}"
                    )
                )

            else:

                self.after(
                    0,
                    lambda: self.converter_status.configure(
                        text="Conversion failed. Check FFmpeg support."
                    )
                )

                if os.path.exists(output):
                    os.remove(output)

        except Exception as error:

            print("Conversion error:", error)

            self.after(
                0,
                lambda: self.converter_status.configure(
                    text=f"Conversion error: {error}"
                )
            )

        finally:

            self.busy_lock.release()

            self.after(
                0,
                lambda: self.convert_button.configure(state="normal")
            )

    def get_video_encoder(self):

        try:
            result = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"],
                capture_output=True,
                text=True
            )

            encoders = result.stdout + result.stderr

            if "libx264" in encoders:
                return "libx264"

            if "libopenh264" in encoders:
                return "libopenh264"

        except Exception:
            pass

        return "mpeg4"

    # --------------------------------------------------
    # STATUS
    # --------------------------------------------------

    def set_status(self, text):
        self.status.configure(text=text)


if __name__ == "__main__":
    app = MediaDLC()
    app.mainloop()
