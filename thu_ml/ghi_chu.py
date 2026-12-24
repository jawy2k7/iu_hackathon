"""Nén một file rồi in ra thành chú thích của lần chạy (mỗi chú thích khoảng 4 KB, mỗi bước 10 cái): python ghi_chu.py file nhan buoc"""
import base64, sys, zlib
f, nhan, buoc = sys.argv[1], sys.argv[2], int(sys.argv[3])
b = base64.b64encode(zlib.compress(open(f, "rb").read(), 9)).decode()
k = [b[i:i + 3900] for i in range(0, len(b), 3900)]
for i in range(10 * buoc, min(len(k), 10 * buoc + 10)):
    print(f"::notice title={nhan}-{i:03d}-{len(k):03d}::{k[i]}")
if buoc == 0 and len(k) > 40:
    print(f"::warning title=qua-dai::{nhan} cần {len(k)} chú thích, chỉ ghi được 40")
