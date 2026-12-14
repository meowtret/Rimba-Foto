# Rimba Foto

Plugin QGIS untuk melihat **foto geotag langsung dari peta**. Arahkan kursor ke titik untuk melihat thumbnail fotonya, lalu klik untuk membuka foto dalam jendela pop-up lengkap dengan waktu, koordinat, ketinggian, dan arah bidikan.

Cocok untuk memeriksa dokumentasi lapangan (pemantauan, verifikasi, survei) tanpa bolak-balik membuka folder foto.

## Fitur

- **Pratinjau hover**: thumbnail foto muncul di samping kursor saat diarahkan ke titik.
- **Pop-up foto**: jendela yang bisa diperbesar, orientasi EXIF diikuti otomatis, dan foto bisa diputar manual.
- **Info foto**: waktu, koordinat LU/LS dan BT/BB, ketinggian (m dpl), arah bidikan (derajat dan mata angin), path file.
- **Navigasi**: tombol ◀ ▶ atau panah kiri/kanan untuk pindah foto sesuai urutan waktu. Titik yang aktif disorot di peta.
- **Mode thumbnail**: semua titik ditampilkan sebagai foto kecil di peta. Klik lagi untuk kembali ke simbol semula.
- **Aksi cepat**: zoom ke titik, salin koordinat, buka foto, buka folder foto.

## Data yang didukung

- Hasil **Processing → Vector creation → Import Geotagged Photos** bawaan QGIS (field `photo`, `timestamp`, `altitude`, `direction`).
- Layer titik lain yang punya field berisi path foto (misalnya `foto`, `path`, `image`). Field dideteksi otomatis.
- Path relatif dicari terhadap folder project, folder layer, atau field `directory`.

## Pemasangan

**Dari repositori plugin QGIS**: Plugins → Manage and Install Plugins → cari **Rimba Foto** (aktifkan "Show also experimental plugins").

**Dari ZIP**

1. Unduh ZIP dari halaman [Releases](https://github.com/meowtret/Rimba-Foto/releases), atau buat sendiri dengan men-zip folder `rimba_foto/`.
2. QGIS → **Plugins → Manage and Install Plugins → Install from ZIP**.

## Cara pakai

1. Impor foto lapangan: **Processing → Import Geotagged Photos**, pilih folder foto.
2. Klik ikon **Rimba Foto** (kamera hijau) di toolbar.
3. Arahkan kursor ke titik untuk pratinjau, klik untuk membuka jendela foto.
4. Opsional: klik ikon **thumbnail di peta** untuk menampilkan semua foto sebagai simbol.

## Kompatibilitas

QGIS 3.30 – 4.x (kode memakai enum gaya Qt6). Diuji di QGIS 3.44.

## Lisensi

GPL-2.0 atau yang lebih baru. Lihat [LICENSE](LICENSE).
