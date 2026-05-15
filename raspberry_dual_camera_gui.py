import os
import time
import threading
from pathlib import Path
from datetime import datetime
from io import BytesIO

import requests
import paramiko
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk


# ==========================
# Raspberry Pi configuration
# ==========================

RASPBERRY_IP = "192.168.50.2"
RASPBERRY_USER = "user"
RASPBERRY_PASSWORD = "pavement123"

REMOTE_PROJECT_FOLDER = "/home/user/Pavement-Monitoring-System"
REMOTE_SERVER_FILE = "camera_server.py"

SERVER_URL = f"http://{RASPBERRY_IP}:5000"


# ==========================
# Laptop configuration
# ==========================

LOCAL_BASE_FOLDER = Path(__file__).resolve().parent
LOCAL_CAPTURES_FOLDER = LOCAL_BASE_FOLDER / "Captures"


# ==========================
# Interface configuration
# ==========================

CAMERA_DISPLAY_WIDTH = 520
CAMERA_DISPLAY_HEIGHT = 350


class RaspberryDualCameraApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Dual Camera Live View")
        self.root.geometry("1250x850")
        self.root.minsize(1100, 750)

        self.running = True
        self.closing = False
        self.is_busy = False

        self.image_20mp_tk = None
        self.image_108mp_tk = None

        self.streams_started = False
        self.server_lock = threading.Lock()

        self.fps_data = {
            "20MP": {
                "frames": 0,
                "last_time": time.time(),
                "fps": 0.0
            },
            "108MP": {
                "frames": 0,
                "last_time": time.time(),
                "fps": 0.0
            }
        }

        self.setup_style()
        self.setup_ui()

        self.log("Application started.")
        self.log("Checking Raspberry Pi camera server...")

        # Important:
        # Do not immediately kill/restart the server.
        # First check if it is already running.
        self.connect_or_start_server_thread()

    # ==========================
    # UI setup
    # ==========================

    def setup_style(self):
        style = ttk.Style()

        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Title.TLabel",
            font=("Segoe UI", 18, "bold")
        )

        style.configure(
            "Subtitle.TLabel",
            font=("Segoe UI", 10)
        )

        style.configure(
            "Status.TLabel",
            font=("Segoe UI", 10, "bold")
        )

        style.configure(
            "Main.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=10
        )

        style.configure(
            "Green.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=10,
            background="#28A745",
            foreground="white"
        )

        style.map(
            "Green.TButton",
            background=[
                ("active", "#218838"),
                ("pressed", "#1E7E34"),
                ("disabled", "#A5D6A7")
            ],
            foreground=[
                ("active", "white"),
                ("pressed", "white"),
                ("disabled", "white")
            ]
        )

        style.configure(
            "FPS.TLabel",
            font=("Segoe UI", 10, "bold")
        )

    def setup_ui(self):
        main_frame = ttk.Frame(self.root, padding=15)
        main_frame.pack(fill="both", expand=True)

        title_label = ttk.Label(
            main_frame,
            text="Raspberry Pi Dual Camera Live View",
            style="Title.TLabel"
        )
        title_label.pack(anchor="w")

        subtitle_label = ttk.Label(
            main_frame,
            text="Live preview from cameras connected to Raspberry Pi through Ethernet.",
            style="Subtitle.TLabel"
        )
        subtitle_label.pack(anchor="w", pady=(5, 12))

        # ==========================
        # Camera preview section
        # ==========================

        camera_container = ttk.Frame(main_frame)
        camera_container.pack(fill="both", expand=False, pady=(0, 12))

        # 20MP camera frame
        camera_frame_20mp = ttk.LabelFrame(
            camera_container,
            text="20MP Camera",
            padding=10
        )
        camera_frame_20mp.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.label_20mp = ttk.Label(
            camera_frame_20mp,
            text="Waiting for 20MP camera stream...",
            anchor="center"
        )
        self.label_20mp.pack(fill="both", expand=True)

        self.fps_label_20mp = ttk.Label(
            camera_frame_20mp,
            text="FPS: 0.00",
            style="FPS.TLabel"
        )
        self.fps_label_20mp.pack(anchor="center", pady=(8, 0))

        # 108MP camera frame
        camera_frame_108mp = ttk.LabelFrame(
            camera_container,
            text="108MP Camera",
            padding=10
        )
        camera_frame_108mp.pack(side="right", fill="both", expand=True, padx=(8, 0))

        self.label_108mp = ttk.Label(
            camera_frame_108mp,
            text="Waiting for 108MP camera stream...",
            anchor="center"
        )
        self.label_108mp.pack(fill="both", expand=True)

        self.fps_label_108mp = ttk.Label(
            camera_frame_108mp,
            text="FPS: 0.00",
            style="FPS.TLabel"
        )
        self.fps_label_108mp.pack(anchor="center", pady=(8, 0))

        # ==========================
        # Connection information
        # ==========================

        info_frame = ttk.LabelFrame(
            main_frame,
            text="Connection Information",
            padding=10
        )
        info_frame.pack(fill="x", pady=(0, 12))

        info_text = (
            f"Raspberry Pi IP: {RASPBERRY_IP}\n"
            f"Remote camera server file: {REMOTE_SERVER_FILE}\n"
            f"Server URL: {SERVER_URL}\n"
            f"Local output folder: {LOCAL_CAPTURES_FOLDER}"
        )

        self.info_label = ttk.Label(
            info_frame,
            text=info_text,
            justify="left"
        )
        self.info_label.pack(anchor="w")

        # ==========================
        # Controls
        # ==========================

        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill="x", pady=(0, 12))

        self.capture_button = ttk.Button(
            control_frame,
            text="Take Photos and Download",
            style="Green.TButton",
            command=self.capture_and_download_thread
        )
        self.capture_button.pack(side="left")

        self.open_folder_button = ttk.Button(
            control_frame,
            text="Open Captures Folder",
            command=self.open_captures_folder
        )
        self.open_folder_button.pack(side="left", padx=10)

        self.restart_server_button = ttk.Button(
            control_frame,
            text="Restart Camera Server",
            command=self.restart_server_thread
        )
        self.restart_server_button.pack(side="left", padx=10)

        self.status_label = ttk.Label(
            control_frame,
            text="Status: Starting",
            style="Status.TLabel"
        )
        self.status_label.pack(side="left", padx=20)

        self.progress = ttk.Progressbar(
            main_frame,
            mode="indeterminate"
        )
        self.progress.pack(fill="x", pady=(0, 12))

        # ==========================
        # Log section
        # ==========================

        log_frame = ttk.LabelFrame(
            main_frame,
            text="Process Log",
            padding=10
        )
        log_frame.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_frame,
            height=12,
            wrap="word",
            font=("Consolas", 10)
        )
        self.log_text.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(
            log_frame,
            command=self.log_text.yview
        )
        scrollbar.pack(side="right", fill="y")

        self.log_text.configure(yscrollcommand=scrollbar.set)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ==========================
    # Thread-safe UI helpers
    # ==========================

    def run_on_ui_thread(self, function, *args, **kwargs):
        if self.closing or not self.running:
            return

        try:
            if self.root.winfo_exists():
                self.root.after(0, lambda: function(*args, **kwargs))
        except RuntimeError:
            pass
        except tk.TclError:
            pass

    def log(self, message):
        if self.closing:
            return

        timestamp = datetime.now().strftime("%H:%M:%S")
        full_message = f"[{timestamp}] {message}\n"

        def update_log():
            if self.closing:
                return

            try:
                self.log_text.insert("end", full_message)
                self.log_text.see("end")
            except tk.TclError:
                pass

        self.run_on_ui_thread(update_log)

    def set_status(self, message):
        if self.closing:
            return

        def update_status():
            try:
                self.status_label.config(text=f"Status: {message}")
            except tk.TclError:
                pass

        self.run_on_ui_thread(update_status)

    def set_busy_state(self, busy):
        self.is_busy = busy

        def update_state():
            try:
                if busy:
                    self.capture_button.config(state="disabled")
                    self.restart_server_button.config(state="disabled")
                    self.progress.start(10)
                else:
                    self.capture_button.config(state="normal")
                    self.restart_server_button.config(state="normal")
                    self.progress.stop()
            except tk.TclError:
                pass

        self.run_on_ui_thread(update_state)

    # ==========================
    # Raspberry Pi server control
    # ==========================

    def create_ssh_client(self):
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        ssh.connect(
            hostname=RASPBERRY_IP,
            username=RASPBERRY_USER,
            password=RASPBERRY_PASSWORD,
            timeout=10
        )

        return ssh

    def connect_or_start_server_thread(self):
        thread = threading.Thread(
            target=self.connect_or_start_server,
            daemon=True
        )
        thread.start()

    def connect_or_start_server(self):
        """
        If the Raspberry Pi camera server is already running, do not restart it.
        Just connect the laptop interface to the existing streams.

        If the server is not running, start it through SSH.
        """

        try:
            self.set_status("Checking server")
            self.log("Checking if Raspberry Pi camera server is already running...")

            if self.check_server_available():
                self.set_status("Server already running")
                self.log("Raspberry Pi camera server is already running at /status.")
                self.log("Connecting to camera streams without restarting the server.")

                self.root.after(1000, self.start_stream_threads)
                return

            self.log("Server is not responding. Starting it through SSH...")

            self.start_remote_server(clean_before_start=False)

            if self.check_server_available():
                self.set_status("Live stream ready")
                self.log("Server started successfully. Connecting to camera streams.")
                self.root.after(1000, self.start_stream_threads)
            else:
                self.set_status("Server not available")
                self.log("Server could not be reached after starting.")
                self.log("Check Raspberry Pi log with:")
                self.log("tail -n 100 /home/user/Pavement-Monitoring-System/camera_server.log")

        except Exception as e:
            self.set_status("Connection error")
            self.log(f"ERROR checking or starting server: {e}")

            self.run_on_ui_thread(
                messagebox.showerror,
                "Connection Error",
                f"Could not connect to or start the Raspberry Pi camera server.\n\n{e}"
            )

    def start_remote_server(self, clean_before_start=False):
        """
        Starts the Raspberry Pi camera server through SSH.

        clean_before_start=False:
            Start the server without killing existing camera processes.

        clean_before_start=True:
            Kill old camera_server.py and ffmpeg processes first.
            This is used only by the Restart button.
        """

        with self.server_lock:
            ssh = None

            try:
                self.set_status("Connecting to Raspberry Pi")
                self.log("Connecting to Raspberry Pi through SSH...")

                ssh = self.create_ssh_client()

                self.log("SSH connection established.")

                if clean_before_start:
                    self.log("Cleaning old camera server and ffmpeg processes before starting...")

                    command = (
                        f"cd {REMOTE_PROJECT_FOLDER} && "
                        f"pkill -f {REMOTE_SERVER_FILE} || true; "
                        f"pkill -f 'ffmpeg.*v4l2' || true; "
                        f"sleep 2; "
                        f"nohup .venv/bin/python {REMOTE_SERVER_FILE} "
                        f"> camera_server.log 2>&1 &"
                    )
                else:
                    self.log("Starting remote camera server without cleaning existing camera processes...")

                    command = (
                        f"cd {REMOTE_PROJECT_FOLDER} && "
                        f"nohup .venv/bin/python {REMOTE_SERVER_FILE} "
                        f"> camera_server.log 2>&1 &"
                    )

                self.log("Starting remote camera server...")
                ssh.exec_command(command)

                self.set_status("Camera server starting")
                self.log("Camera server start command sent to Raspberry Pi.")
                self.log("Waiting for the server to become available...")

                server_ready = self.wait_for_server(timeout_seconds=25)

                if server_ready:
                    self.set_status("Live stream ready")
                    self.log("Camera server is responding correctly at /status.")
                else:
                    self.set_status("Waiting for server")
                    self.log("Camera server did not respond yet.")
                    self.log("Check Raspberry Pi log with:")
                    self.log("tail -n 100 /home/user/Pavement-Monitoring-System/camera_server.log")

            except Exception as e:
                self.set_status("Server error")
                self.log(f"ERROR starting camera server: {e}")

                self.run_on_ui_thread(
                    messagebox.showerror,
                    "Connection Error",
                    f"Could not start the Raspberry Pi camera server.\n\n{e}"
                )

            finally:
                if ssh:
                    ssh.close()
                    self.log("SSH connection closed after server start command.")

    def restart_server_thread(self):
        thread = threading.Thread(
            target=self.restart_remote_server,
            daemon=True
        )
        thread.start()

    def restart_remote_server(self):
        """
        Fully restarts the Raspberry Pi camera server.
        This is the only place where old camera processes are cleaned.
        """

        if self.is_busy:
            self.log("Restart request ignored because another process is running.")
            return

        self.set_busy_state(True)

        try:
            self.set_status("Restarting camera server")
            self.log("-" * 70)
            self.log("Restarting Raspberry Pi camera server...")

            # Stop streams from trying to reconnect during restart.
            # They will continue retrying after the server is back.
            self.stop_remote_server()
            time.sleep(2)

            self.start_remote_server(clean_before_start=True)

            if self.check_server_available():
                self.set_status("Live stream ready")
                self.log("Restart completed. Server is available at /status.")
            else:
                self.set_status("Restart finished but server not responding")
                self.log("Restart command finished, but server is not responding at /status.")

        except Exception as e:
            self.set_status("Restart error")
            self.log(f"ERROR restarting camera server: {e}")

            self.run_on_ui_thread(
                messagebox.showerror,
                "Restart Error",
                f"Could not restart the Raspberry Pi camera server.\n\n{e}"
            )

        finally:
            self.set_busy_state(False)

    def stop_remote_server(self):
        """
        Stops the Raspberry Pi camera server and any ffmpeg process using v4l2.
        """

        ssh = None

        try:
            self.set_status("Stopping camera server")
            self.log("Connecting to Raspberry Pi to stop camera server...")

            ssh = self.create_ssh_client()

            self.log("SSH connection established for shutdown.")

            command = (
                f"pkill -f {REMOTE_SERVER_FILE} || true; "
                f"pkill -f 'ffmpeg.*v4l2' || true; "
                f"sleep 1"
            )

            self.log("Stopping remote camera server and ffmpeg processes...")
            ssh.exec_command(command)

            time.sleep(2)

            self.log("Remote camera server stop command sent successfully.")
            self.set_status("Camera server stopped")

        except Exception as e:
            try:
                self.log(f"ERROR stopping remote camera server: {e}")
            except Exception:
                pass

        finally:
            if ssh:
                ssh.close()

    def check_server_available(self):
        """
        Checks the Raspberry Pi Flask server using the /status endpoint.
        """

        try:
            response = requests.get(
                f"{SERVER_URL}/status",
                timeout=5
            )
            return response.status_code == 200
        except Exception:
            return False

    def wait_for_server(self, timeout_seconds=25):
        """
        Waits until the server responds at /status or timeout is reached.
        """

        start_time = time.time()

        while time.time() - start_time < timeout_seconds:
            if not self.running or self.closing:
                return False

            if self.check_server_available():
                return True

            time.sleep(1)

        return False

    # ==========================
    # Camera streaming
    # ==========================

    def start_stream_threads(self):
        if self.streams_started:
            self.log("Stream threads are already running.")
            return

        self.streams_started = True

        self.log("Starting camera stream threads...")

        thread_20mp = threading.Thread(
            target=self.read_mjpeg_stream,
            args=(
                f"{SERVER_URL}/stream/20mp",
                self.label_20mp,
                self.fps_label_20mp,
                "20MP"
            ),
            daemon=True
        )

        thread_108mp = threading.Thread(
            target=self.read_mjpeg_stream,
            args=(
                f"{SERVER_URL}/stream/108mp",
                self.label_108mp,
                self.fps_label_108mp,
                "108MP"
            ),
            daemon=True
        )

        thread_20mp.start()
        thread_108mp.start()

    def read_mjpeg_stream(self, url, image_label, fps_label, camera_name):
        """
        Reads an MJPEG stream from the Raspberry Pi and displays it in Tkinter.
        Also calculates and displays FPS for each camera.
        """

        self.log(f"{camera_name}: Stream thread started.")

        while self.running:
            try:
                self.log(f"{camera_name}: Connecting to stream {url}")

                response = requests.get(
                    url,
                    stream=True,
                    timeout=(5, None)
                )

                if response.status_code != 200:
                    raise Exception(f"HTTP status code {response.status_code}")

                self.log(f"{camera_name}: Stream connected.")

                bytes_data = b""

                for chunk in response.iter_content(chunk_size=4096):
                    if not self.running or self.closing:
                        break

                    if not chunk:
                        continue

                    bytes_data += chunk

                    start = bytes_data.find(b"\xff\xd8")
                    end = bytes_data.find(b"\xff\xd9")

                    if start != -1 and end != -1 and end > start:
                        jpg = bytes_data[start:end + 2]
                        bytes_data = bytes_data[end + 2:]

                        try:
                            image = Image.open(BytesIO(jpg))
                            image = image.convert("RGB")
                            image = image.resize(
                                (CAMERA_DISPLAY_WIDTH, CAMERA_DISPLAY_HEIGHT)
                            )

                            # Important:
                            # Do not create ImageTk.PhotoImage in this background thread.
                            # Send the PIL image to the UI thread.
                            self.update_camera_image_from_pil(
                                image_label,
                                image,
                                camera_name
                            )

                            fps = self.update_fps(camera_name)
                            self.update_fps_label(fps_label, fps)

                        except Exception as image_error:
                            self.log(f"{camera_name}: Error decoding frame: {image_error}")

            except Exception as e:
                if not self.running or self.closing:
                    break

                self.log(f"{camera_name}: Stream unavailable. Retrying... Error: {e}")

                def update_disconnected_ui():
                    try:
                        image_label.config(
                            text=f"Waiting for {camera_name} camera stream...",
                            image=""
                        )
                        fps_label.config(text="FPS: 0.00")
                    except tk.TclError:
                        pass

                self.run_on_ui_thread(update_disconnected_ui)

                time.sleep(2)

    def update_camera_image_from_pil(self, label, pil_image, camera_name):
        """
        Creates ImageTk.PhotoImage safely in the Tkinter main thread.
        """

        def update():
            try:
                image_tk = ImageTk.PhotoImage(pil_image)

                if camera_name == "20MP":
                    self.image_20mp_tk = image_tk
                else:
                    self.image_108mp_tk = image_tk

                label.config(image=image_tk, text="")
                label.image = image_tk

            except tk.TclError:
                pass
            except Exception as e:
                try:
                    self.log(f"{camera_name}: UI image update error: {e}")
                except Exception:
                    pass

        self.run_on_ui_thread(update)

    def update_fps(self, camera_name):
        data = self.fps_data[camera_name]
        data["frames"] += 1

        current_time = time.time()
        elapsed = current_time - data["last_time"]

        if elapsed >= 1.0:
            data["fps"] = data["frames"] / elapsed
            data["frames"] = 0
            data["last_time"] = current_time

        return data["fps"]

    def update_fps_label(self, fps_label, fps):
        self.run_on_ui_thread(
            fps_label.config,
            text=f"FPS: {fps:.2f}"
        )

    # ==========================
    # Capture and download
    # ==========================

    def capture_and_download_thread(self):
        if self.is_busy:
            self.log("Capture request ignored because another process is running.")
            return

        thread = threading.Thread(
            target=self.capture_and_download,
            daemon=True
        )
        thread.start()

    def capture_and_download(self):
        """
        Sends capture command to Raspberry Pi and downloads resulting images.
        """

        try:
            self.set_busy_state(True)
            self.set_status("Capturing images")

            self.log("-" * 70)
            self.log("Starting new capture process.")
            self.log("Checking Raspberry Pi server status...")

            if not self.check_server_available():
                raise Exception("Raspberry Pi camera server is not responding at /status.")

            self.log("Server is available.")
            self.log("Sending capture request to Raspberry Pi...")

            response = requests.get(
                f"{SERVER_URL}/capture",
                timeout=180
            )

            if response.status_code != 200:
                raise Exception(
                    f"Capture endpoint returned HTTP status code {response.status_code}."
                )

            result = response.json()

            if result.get("status") != "success":
                raise Exception(result.get("message", "Unknown capture error."))

            files = result.get("files", [])

            if not files:
                raise Exception("No files were returned by the Raspberry Pi.")

            self.log(f"Raspberry Pi returned {len(files)} file(s).")

            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            local_folder = LOCAL_CAPTURES_FOLDER / f"Capture_{timestamp}"
            local_folder.mkdir(parents=True, exist_ok=True)

            self.log(f"Local folder created: {local_folder}")
            self.set_status("Downloading images")

            for filename in files:
                download_url = f"{SERVER_URL}/download/{filename}"
                local_file_path = local_folder / filename

                self.log(f"Downloading: {filename}")

                file_response = requests.get(
                    download_url,
                    timeout=120
                )

                if file_response.status_code != 200:
                    raise Exception(
                        f"Could not download {filename}. "
                        f"HTTP status code: {file_response.status_code}"
                    )

                with open(local_file_path, "wb") as file:
                    file.write(file_response.content)

                self.log(f"Saved: {local_file_path}")

            self.set_status("Completed")
            self.log("Capture and download process completed successfully.")
            self.log(f"Images saved in: {local_folder}")

            self.run_on_ui_thread(
                messagebox.showinfo,
                "Capture Completed",
                f"Images were captured and downloaded successfully.\n\nSaved in:\n{local_folder}"
            )

        except Exception as e:
            self.set_status("Error")
            self.log(f"ERROR during capture process: {e}")

            self.run_on_ui_thread(
                messagebox.showerror,
                "Capture Error",
                f"An error occurred while capturing or downloading images:\n\n{e}"
            )

        finally:
            self.set_busy_state(False)
            self.set_status("Ready")

    # ==========================
    # Folder actions
    # ==========================

    def open_captures_folder(self):
        LOCAL_CAPTURES_FOLDER.mkdir(parents=True, exist_ok=True)

        try:
            if os.name == "nt":
                os.startfile(LOCAL_CAPTURES_FOLDER)
            elif os.name == "posix":
                os.system(f'xdg-open "{LOCAL_CAPTURES_FOLDER}"')
            else:
                raise Exception("Unsupported operating system.")

            self.log(f"Opened local captures folder: {LOCAL_CAPTURES_FOLDER}")

        except Exception as e:
            self.log(f"ERROR opening captures folder: {e}")

            messagebox.showerror(
                "Error",
                f"Could not open folder:\n\n{LOCAL_CAPTURES_FOLDER}\n\n{e}"
            )

    # ==========================
    # Close app
    # ==========================

    def on_close(self):
        if self.is_busy:
            confirm = messagebox.askyesno(
                "Process Running",
                "A process is currently running. Do you want to close the application?"
            )

            if not confirm:
                return

        confirm_close = messagebox.askyesno(
            "Close Application",
            "Do you want to close the application and stop the Raspberry Pi camera server?"
        )

        if not confirm_close:
            return

        self.log("Closing application...")
        self.log("Stopping Raspberry Pi camera server before closing...")

        # Stop stream loops first.
        self.running = False

        # Stop Raspberry Pi server while logs can still be written.
        self.stop_remote_server()

        self.closing = True

        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    LOCAL_CAPTURES_FOLDER.mkdir(parents=True, exist_ok=True)

    root = tk.Tk()
    app = RaspberryDualCameraApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()