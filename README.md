# Photobooth jarak jauh

Photobooth 4 pose buat dua orang di kota berbeda. Masing-masing ngisi setengah
strip dari browser, lalu Python (Flask + Pillow) nyusun jadi satu strip hitam putih.

## Jalanin

```
pip install -r requirements.txt
python app.py
```

Buka http://localhost:5000.

## Main sama temen di kota lain

Kamera di browser butuh https, jadi pakai tunnel:

```
cloudflared tunnel --url http://localhost:5000
```

Buka booth dari alamat `https://….trycloudflare.com` yang muncul, lalu kirim link booth-nya.

## Deploy ke Render

1. Di Render pilih **New > Blueprint**, lalu sambungin repo ini. Setelannya dibaca dari `render.yaml`.
2. Buka alamat `https://….onrender.com` yang dikasih Render.

Di paket gratis, server tidur kalau lama nggak dipakai dan foto di `rooms/` hilang
tiap server tidur, restart, atau deploy ulang. Simpan strip begitu jadi.

## Catatan

- Taruh lagu sendiri di `static/song.mp3` kalau mau ada musik.
- Foto disimpan di `rooms/`. Yang lebih dari 3 hari dihapus waktu ada booth baru dibuat.
