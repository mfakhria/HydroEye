# Menggunakan base image Python
FROM python:3.10

# Set direktori kerja di dalam container
WORKDIR /app

# Salin file requirements.txt dan install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Salin seluruh kode aplikasi ke dalam container
COPY . .

# Tentukan port yang akan digunakan
EXPOSE 5000

# Perintah untuk menjalankan aplikasi
CMD ["python", "app.py"]
