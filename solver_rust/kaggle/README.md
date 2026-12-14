# Chạy benchmark trên Kaggle (thay GitHub Actions khi hết hạn mức)

`tools/kaggle_bench.py` đóng gói repo (binary `nest` bản glibc + bản tĩnh musl, `checker/`, `bench/run.py`, `data/`)
thành **dataset riêng tư** `<user>/fabric-nesting-bundle`, rồi đẩy K notebook CPU **riêng tư** (mỗi cái 1 shard, tối đa 12 h, 4 lõi),
mỗi notebook tự kiểm `node --test checker/` trước khi chạy `bench/run.py`. Không cần GitHub token: code không bị kéo từ GitHub.

## Cần một lần
1. Tài khoản Kaggle, đã xác minh số điện thoại (để notebook được bật Internet, phòng khi ảnh Kaggle không có sẵn `node`).
2. Kaggle → Settings → API → *Create New Token*.
3. Trong môi trường cloud `fabric-nesting` (Project settings → Cloud environment), thêm biến môi trường
   `KAGGLE_USERNAME` = tên người dùng Kaggle và `KAGGLE_API_TOKEN` = token vừa tạo. Không dán token vào chat hay commit.

## Lệnh
```bash
pip install kaggle
python3 tools/kaggle_bench.py bundle                                   # build + tải dataset (lần sau: tạo version mới)
python3 tools/kaggle_bench.py launch --set synth --time 600 --limit 40 --shards 5 --tag teacher-synth
python3 tools/kaggle_bench.py collect --tag teacher-synth --shards 5 --wait -o ai/data/teacher_synth.csv
python3 tools/kaggle_bench.py launch --set train --time 100 --shards 10 --tag k100-train   # bench đầy đủ 100 s
```
`launch` từ chối shard ước tính vượt 12 h. `collect` gộp các `<tag>.shard*.csv`, giữ n hợp lệ lớn nhất mỗi file,
và in `run_info.json` (binary nào được dùng, phiên bản node, số lõi). Thử khô toàn bộ quy trình: `python3 tools/test_kaggle_bench.py`.

Giới hạn phiên: tài khoản hiện chỉ được **1 phiên CPU batch cùng lúc** (Kaggle báo "Maximum batch CPU session count of 1 reached").
Khi đó chạy shard lần lượt: `launch ... --only 0`, chờ `status` báo `complete`, rồi `launch ... --only 1`, v.v. `launch` giờ báo lỗi nếu Kaggle từ chối một shard.
`--accelerator TpuV5E8` (hoặc `NvidiaTeslaT4`) chạy trên máy GPU/TPU nhiều lõi CPU hơn, tính vào hạn mức GPU 30 h / TPU 20 h mỗi tuần; tăng `--jobs` theo số lõi.

Lưu ý so sánh: máy Kaggle khác máy dev và runner GitHub; chỉ so các tag chạy cùng nơi.
