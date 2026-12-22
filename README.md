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

## Catatan

- Taruh lagu sendiri di `static/song.mp3` kalau mau ada musik.
- Foto disimpan di `rooms/`. Yang lebih dari 3 hari dihapus waktu ada booth baru dibuat.
