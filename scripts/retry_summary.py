"""In 1 dòng tóm tắt một CSV benchmark: n trung bình, số lỗi, max thời gian. Dùng: python scripts/retry_summary.py <csv> <nhãn>"""
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
n = [int(r["n"]) for r in rows]
print(f"{sys.argv[2]}: {len(rows)} đề | n tb {sum(n) / max(1, len(n)):.3f} | tổng {sum(n)} | lỗi {sum(r['valid'] != 'True' for r in rows)} | max {max(float(r['time_s']) for r in rows):.1f}s")
