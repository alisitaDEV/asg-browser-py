# ASG Browser

Browser desktop sederhana yang mengutamakan privasi, dibuat dengan Python, PyQt6, dan QtWebEngine.

**Dibuat oleh M Ali Muhsinin.**

## Fitur

### Privasi
- Riwayat penjelajahan tidak disimpan.
- Secara bawaan cookie, localStorage, dan cache hilang saat aplikasi ditutup.
- Penyimpanan cookie dan localStorage bisa diaktifkan terpisah di Pengaturan.
- Cookie pihak ketiga diblokir.
- Mengirim sinyal Do Not Track dan Global Privacy Control.
- Membatasi kebocoran IP lokal lewat WebRTC.
- DNS prefetch dan hyperlink auditing dimatikan.
- Pencarian memakai DuckDuckGo.

### Pemblokir iklan dan pelacak
- Memblokir permintaan ke domain iklan dan pelacak.
- Bisa dinyalakan atau dimatikan lewat menu **Blokir iklan**.
- Daftar bawaan bisa dilengkapi lewat menu **Perbarui daftar blokir** (sumber: [StevenBlack/hosts](https://github.com/StevenBlack/hosts)).

### Tab container
Memisahkan akun antar tab, mirip Multi-Account Containers di Firefox. Tiap container punya cookie, localStorage, dan cache sendiri.

- Container bawaan: Pribadi, Kerja, dan Belanja.
- Bisa membuat, mengubah (nama, ikon, warna), dan menghapus container.
- Buka lewat klik kanan tombol **+** atau menu **Tab container baru**.

### Tampilan dan navigasi
- Jendela tanpa bingkai, dengan tab serta tombol minimize, maximize, dan tutup di satu baris.
- Tombol back, forward, reload, kolom URL, dan menu.
- Tab membulat dengan favicon.
- Bookmark: tambah, buka, dan hapus.
- Unduhan disimpan di folder tersembunyi `~/Downloads/.asg-browser/`.

### Pintasan keyboard

| Tombol | Fungsi |
|---|---|
| `Ctrl+T` | Tab baru |
| `Ctrl+W` | Tutup tab |
| `Ctrl+L` | Fokus ke kolom URL |
| `F5` | Muat ulang halaman |

<img width="1366" height="768" alt="Screenshot_20261231_054748" src="https://github.com/user-attachments/assets/f28b9d77-bdf7-4c8d-936f-00c2fad94c7b" />
<img width="1366" height="768" alt="Screenshot_20261231_054802" src="https://github.com/user-attachments/assets/0cc236f5-f430-4c26-bf2b-6785036f37d5" />
<img width="1366" height="768" alt="Screenshot_20261231_054845" src="https://github.com/user-attachments/assets/d450b3ca-73fe-4e30-b638-74edc7547583" />


## Instalasi

Ditujukan untuk Linux Mint, Ubuntu, atau Debian versi baru. Skrip juga menyediakan dukungan untuk Fedora dan Arch Linux.

```bash
git clone https://github.com/alisitaDEV/asg-browser-py.git
cd asg-browser
bash install.sh
```

Jalankan tanpa `sudo`. Password akan diminta saat memasang paket yang dibutuhkan.

Skrip akan memasang Python, PyQt6, dan QtWebEngine, menyalin aplikasi ke `~/Apps/asg-browser/`, lalu menambahkan **ASG Browser** ke menu aplikasi.

### Menjalankan tanpa instalasi

Setelah PyQt6 dan QtWebEngine terpasang:

```bash
python3 assets/asg-browser.py
```

### Memperbarui

```bash
git pull
bash install.sh
```

### Menghapus

```bash
rm -rf ~/Apps/asg-browser ~/.local/share/applications/asg-browser.desktop
```

Untuk ikut menghapus bookmark, pengaturan, dan data situs yang tersimpan:

```bash
rm -rf ~/.config/asg-browser
```

## Struktur proyek

```
asg-browser/
├── README.md
├── install.sh
└── assets/
    ├── asg-browser.py
    └── asg-browser.png
```

## Keterbatasan

- ASG Browser bukan alat anonimitas. ISP dan situs tetap bisa melihat alamat IP Anda. Gunakan VPN atau Tor jika perlu.
- Container memisahkan akun, tetapi tidak menyamarkan ciri perangkat.
- Pemblokir iklan bekerja per domain, sehingga iklan YouTube dan iklan dari domain situs itu sendiri masih bisa muncul.
- Folder unduhan hanya tersembunyi, tidak terenkripsi.
- Bookmark, pengaturan, dan daftar nama container tetap tersimpan di `~/.config/asg-browser/`.
