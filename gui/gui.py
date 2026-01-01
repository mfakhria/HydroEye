import cv2
import tkinter as tk
from tkinter import ttk, messagebox
from threading import Thread, Lock
from datetime import datetime
from PIL import Image, ImageTk
import time
import torch
import statistics
import os
import webbrowser
import gspread
import sys
from oauth2client.service_account import ServiceAccountCredentials

def resource_path(relative_path):
    """ Mendapatkan jalur absolut ke resource, baik di development environment atau setelah di-bundling dengan PyInstaller """
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

# Memuat model YOLOv5 dengan GPU jika tersedia
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
model = torch.hub.load(resource_path('ultralytics_yolov5_master'), 'custom', path=resource_path('best.pt'), source='local', device=device)
camera_lock = Lock()  # Kunci untuk sinkronisasi akses ke kamera

class FishSeedDetectorApp:
    def __init__(self, master):
        # Inisialisasi GUI
        self.master = master
        master.title("HydroEye")
        master.geometry("480x320")
        master.configure(bg='#3498db')
        master.resizable(False, False)

        # Variabel aplikasi
        self.running = False  # Status apakah deteksi sedang berjalan
        self.preview_running = False  # Status apakah pratinjau kamera sedang berjalan
        self.cap = None  # Objek VideoCapture untuk kamera
        self.lock = Lock()  # Kunci untuk sinkronisasi
        self.camera_locked = False  # Status apakah kamera sedang dikunci
        self.detection_buffer = []  # Buffer untuk menyimpan deteksi dari beberapa frame terakhir
        self.max_count_locked = 0  # Menyimpan jumlah tertinggi yang terkunci
        self.timestamp = None  # Waktu deteksi tertinggi

        self.create_widgets()
        master.protocol("WM_DELETE_WINDOW", self.on_close)  # Menangani event ketika jendela ditutup
        
    def preview_camera(self):
        # Fungsi untuk menampilkan pratinjau kamera
        try:
            camera_lock.acquire()  # Mengunci kamera agar tidak diakses oleh thread lain
            self.camera_locked = True
            self.cap = cv2.VideoCapture(0)  # Mengakses kamera

            if not self.cap.isOpened():
                messagebox.showerror("Error", "Tidak dapat membuka kamera.")
                self.preview_running = False
                return

            while self.preview_running:
                ret, frame = self.cap.read()  # Membaca frame dari kamera
                if not ret:
                    break

                preview_frame = cv2.resize(frame, (320, 180))  # Mengubah ukuran frame untuk pratinjau

                img = cv2.cvtColor(preview_frame, cv2.COLOR_BGR2RGB)  # Mengubah warna BGR ke RGB
                img = Image.fromarray(img)  # Mengubah array menjadi gambar
                imgtk = ImageTk.PhotoImage(image=img)  # Mengubah gambar menjadi format yang dapat ditampilkan di Tkinter
                self.camera_label.imgtk = imgtk
                self.camera_label.configure(image=imgtk)  # Menampilkan gambar di label

                time.sleep(0.05)  # Memberikan jeda waktu
        finally:
            if self.cap:
                self.cap.release()  # Melepaskan kamera
            self.cap = None
            self.preview_running = False
            if self.camera_locked:
                camera_lock.release()  # Melepaskan kunci kamera
    
    def toggle_preview(self):
        # Mengaktifkan atau menonaktifkan pratinjau kamera
        if not self.preview_running:
            self.preview_running = True
            self.preview_thread = Thread(target=self.preview_camera)  # Membuat thread untuk pratinjau kamera
            self.preview_thread.start()  # Memulai thread
            self.camera_btn.config(bg='green')  # Mengubah warna tombol kamera menjadi hijau
            self.hide_total_count()  # Menyembunyikan total jumlah benih
            self.progress.pack_forget()  # Menyembunyikan progress bar
        else:
            self.preview_running = False
            self.camera_btn.config(bg='gray')  # Mengubah warna tombol kamera menjadi abu-abu
            if self.cap:
                self.cap.release()  # Melepaskan kamera
                self.cap = None
            self.camera_label.config(image='')  # Menghapus gambar dari label kamera
            self.show_total_count()  # Menampilkan total jumlah benih
            self.progress.pack(side='bottom', pady=5)

    def hide_total_count(self):
        # Menyembunyikan label total jumlah benih
        self.total_label.pack_forget()
        self.count_label.pack_forget()

    def show_total_count(self):
        # Menampilkan kembali label total jumlah benih
        self.total_label.pack(pady=3)
        self.count_label.pack(pady=2)

    def create_widgets(self):
        # Membuat elemen-elemen GUI
        left_panel = tk.Frame(self.master, bg='#2980b9', width=120, relief="ridge", bd=2)
        left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=2, pady=2)

        logo_frame = tk.Frame(left_panel, bg='#2980b9', width=100, height=30)
        logo_frame.pack(pady=5)
        logo_img = Image.open(resource_path("img/logo_name.png"))
        logo_img = logo_img.resize((80, 30))
        self.logo_photo = ImageTk.PhotoImage(logo_img)
        tk.Label(logo_frame, image=self.logo_photo, bg='#2980b9').pack(expand=True)

        self.start_btn = tk.Button(left_panel, text="START", bg='#27ae60', fg='white', font=('comic sans ms', 9, 'bold'), relief="groove", command=self.start_detection_thread, width=10)
        self.start_btn.pack(pady=5)

        self.stop_btn = tk.Button(left_panel, text="STOP", bg='#c0392b', fg='white', font=('comic sans ms', 9, 'bold'), relief="groove", command=self.stop_detection, width=10)
        self.stop_btn.pack(pady=5)

        self.reset_btn = tk.Button(left_panel, text="RESET", bg='#f39c12', fg='white', font=('comic sans ms', 9, 'bold'), relief="groove", command=self.reset_count, width=10)
        self.reset_btn.pack(pady=5)

        self.export_excel_btn = tk.Button(left_panel, text="EXPORT", bg='#1375d6', fg='white', font=('comic sans ms', 9, 'bold'), relief="groove", command=self.export_to_google_sheets, width=10)
        self.export_excel_btn.pack(pady=5)
        
        self.share_btn = tk.Button(left_panel, text="SHARE", bg='#8e44ad', fg='white', font=('comic sans ms', 9, 'bold'), relief="groove", command=self.share_to_whatsapp, width=10)
        self.share_btn.pack(pady=5)

        eye_icon = Image.open(resource_path("img/logo_mata.png"))
        eye_icon = eye_icon.resize((30, 30))
        self.eye_icon_photo = ImageTk.PhotoImage(eye_icon)
        self.camera_btn = tk.Button(left_panel, image=self.eye_icon_photo, bg='#7f8c8d', fg='white', width=50, height=50, command=self.toggle_preview, relief="groove")
        self.camera_btn.pack(pady=10)

        self.right_panel = tk.Frame(self.master, bg='white', relief="ridge", bd=2)
        self.right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=2, pady=2)

        self.date_label = tk.Label(self.right_panel, text="", bg='white', font=('Arial', 8), fg='#34495e')
        self.date_label.pack(anchor='ne', padx=4, pady=4)
        self.update_datetime()

        self.total_label = tk.Label(self.right_panel, text="SEED COUNT", bg='white', font=('comic sans ms', 13, 'bold'), fg='black')
        self.total_label.pack(pady=3)

        self.count_label = tk.Label(self.right_panel, text="0", bg='white', font=('comic sans ms', 14, 'bold'), fg='black')
        self.count_label.pack(pady=2)

        self.camera_label = tk.Label(self.right_panel, bg='#ecf0f1', relief="ridge", bd=2)
        self.camera_label.pack(pady=5)

        self.progress = ttk.Progressbar(self.right_panel, length=300, mode='determinate', style="TProgressbar")
        self.progress.pack(side='bottom', pady=5)

    def update_datetime(self):
        # Update waktu dan tanggal saat ini
        now = datetime.now()
        self.date_label.config(text=now.strftime("%Y-%m-%d %H:%M:%S"))
        self.master.after(1000, self.update_datetime)  # Memperbarui label setiap detik

    def detect_fish_yolov5(self, frame):
        # Deteksi benih ikan menggunakan YOLOv5
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)  # Mengubah warna frame dari BGR ke RGB
        results = model(rgb_frame)  # Menggunakan model YOLOv5 untuk mendeteksi
        threshold_conf = 0.5  # Ambang batas kepercayaan 50%

        # Hasil deteksi model
        detections = results.xyxy[0]  # Mendapatkan koordinat bounding box

        # Filter manual berdasarkan confidence dan ukuran bounding box
        filtered_detections = [
            d for d in detections if d[4] > threshold_conf and (d[2]-d[0]) * (d[3]-d[1]) > 500
        ]
        number_of_fish = len(filtered_detections)  # Menghitung jumlah ikan yang terdeteksi

        # Simpan jumlah deteksi ke buffer
        self.detection_buffer.append(number_of_fish)
        if len(self.detection_buffer) > 10:  # Simpan hanya 10 frame terakhir
            self.detection_buffer.pop(0)

        # Hitung mode dari buffer deteksi (jumlah yang paling sering muncul)
        avg_number_of_fish = statistics.mode(self.detection_buffer)

        # Kunci jumlah tertinggi hanya jika number_of_fish > max_count_locked
        if number_of_fish > self.max_count_locked:
            self.max_count_locked = number_of_fish
            self.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # Simpan waktu saat deteksi tertinggi

        # Update label jumlah benih yang akan menampilkan jumlah tertinggi
        self.count_label.config(text=f"{self.max_count_locked}")  # Tampilkan jumlah tertinggi yang terkunci

        # Gambar bounding box
        for result in filtered_detections:
            x1, y1, x2, y2, conf, cls = result
            cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (255, 0, 0), 2)

        return avg_number_of_fish, frame

    def export_to_google_sheets(self):
        # Fungsi untuk mengekspor data ke Google Sheets
        creds_path = resource_path(os.path.join("credentials", "service_account_credentials.json"))# Path ke file JSON credential
        
        # Setup Google Sheets API
        scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
        creds = ServiceAccountCredentials.from_json_keyfile_name(creds_path, scope)
        client = gspread.authorize(creds)
        
        # Nama spreadsheet dan worksheet yang akan digunakan
        spreadsheet_name = "Laporan Jumlah Benih Ikan"
        worksheet_name = "Laporan"

        try:
            # Buka spreadsheet, atau buat jika tidak ada
            spreadsheet = client.open(spreadsheet_name)
        except gspread.SpreadsheetNotFound:
            # Buat spreadsheet baru jika tidak ditemukan
            spreadsheet = client.create(spreadsheet_name)
            spreadsheet.share('fakhrizon607@gmail.com', perm_type='user', role='writer')

        # Buka worksheet, atau buat jika tidak ada
        try:
            worksheet = spreadsheet.worksheet(worksheet_name)
        except gspread.exceptions.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(title=worksheet_name, rows="100", cols="4")
            worksheet.append_row(["No", "Waktu/Tanggal", "Jumlah Benih", "Rekap Harian"])

        # Cari baris berikutnya yang kosong
        next_row = len(worksheet.get_all_values()) + 1

        # Data yang akan ditambahkan
        current_date = datetime.now().strftime("%Y-%m-%d")
        time_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        number_of_fish = self.max_count_locked

        # Hitung total harian dari data yang ada
        records = worksheet.get_all_records()
        daily_total = sum([record['Jumlah Benih'] for record in records if record['Waktu/Tanggal'].startswith(current_date)]) + number_of_fish

        # Tambahkan data ke Google Sheets
        worksheet.append_row([next_row - 1, time_now, number_of_fish, daily_total])

        messagebox.showinfo("Success", "Data successfully added to Google Sheets!")
            
    def share_to_whatsapp(self):
        # Fungsi untuk membagikan tautan Google Sheets melalui WhatsApp
        google_sheets_link = "https://docs.google.com/spreadsheets/d/1onjuPili4RWphQCH6eec_3BXb5viBL9RxjzgV0HbsHs" 
        message = f"Saya ingin membagikan laporan dari aplikasi HydroEye. Anda dapat melihat laporan di sini: {google_sheets_link}"
        whatsapp_url = "https://wa.me/?text={message}"
        webbrowser.open(whatsapp_url)

    def start_detection_thread(self):
        # Memulai thread deteksi jika tidak sedang berjalan
        if not self.running:
            self.running = True
            detection_thread = Thread(target=self.start_detection)
            detection_thread.start()

    def start_detection(self):
        # Fungsi utama untuk memulai deteksi benih ikan
        try:
            with camera_lock:  # Mengunci akses ke kamera
                self.cap = cv2.VideoCapture(1)

                if not self.cap.isOpened():
                    messagebox.showerror("Error", "Tidak dapat membuka kamera.")
                    self.running = False
                    return

                self.cap.set(cv2.CAP_PROP_FPS, 30)  # Set frame rate
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

                for i in range(101):
                    self.progress['value'] = i  # Update progress bar
                    self.master.update_idletasks()
                    self.master.after(10)

                while self.running:
                    ret, frame = self.cap.read()  # Membaca frame dari kamera
                    if not ret:
                        break

                    number_of_fish, processed_frame = self.detect_fish_yolov5(frame)  # Deteksi benih ikan
                    self.count_label.config(text=f"{self.max_count_locked}")  # Tampilkan jumlah tertinggi

                    processed_frame = cv2.resize(processed_frame, (320, 180))  # Ubah ukuran frame yang diproses
                    img = cv2.cvtColor(processed_frame, cv2.COLOR_BGR2RGB)  # Mengubah warna frame ke RGB
                    img = Image.fromarray(img)
                    imgtk = ImageTk.PhotoImage(image=img)
                    self.camera_label.imgtk = imgtk
                    self.camera_label.configure(image=imgtk)
        finally:
            if self.cap:
                self.cap.release()  # Melepaskan kamera
            self.running = False

    def stop_detection(self):
        # Menghentikan proses deteksi benih ikan
        self.running = False
        self.progress['value'] = 0  # Reset progress bar
        if self.cap:
            self.cap.release()  # Melepaskan kamera
            self.cap = None

    def reset_count(self):
        # Fungsi untuk mereset hitungan jumlah benih saat ini
        self.count_label.config(text="0")  # Reset label jumlah benih
        self.max_count_locked = 0  # Reset jumlah tertinggi yang terkunci
        self.detection_buffer.clear()  # Bersihkan buffer deteksicoba

    def on_close(self):
        # Fungsi yang dijalankan ketika aplikasi ditutup
        if self.running or self.preview_running:
            self.running = False
            self.preview_running = False
            if self.cap:
                self.cap.release()  # Melepaskan kamera
                self.cap = None
        self.master.destroy()  # Menutup jendela aplikasi