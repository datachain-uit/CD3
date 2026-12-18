"""Finalize the sample-level evidence folder: SHA256SUMS.txt, README.md, summary of the checks. usage: python tools/sample_pred_finalize_20261218.py OUT_DIR"""
import hashlib, sys
from pathlib import Path
import pandas as pd
out = Path(sys.argv[1]); inv = pd.read_csv(out / 'inventory.csv'); ver = pd.read_csv(out / 'verification_slices.csv'); runs = pd.read_csv(out / 'sample_runs.csv')
failed = pd.read_csv(out / 'failed_runs.csv') if (out / 'failed_runs.csv').exists() and (out / 'failed_runs.csv').stat().st_size > 2 else pd.DataFrame()
files = sorted(p.name for p in out.glob('*.parquet')); size = sum((out / f).stat().st_size for f in files)
lines = [f"{hashlib.sha256((out / f).read_bytes()).hexdigest()}  {f}" for f in files] + [f"{hashlib.sha256((out / n).read_bytes()).hexdigest()}  {n}" for n in ('inventory.csv', 'verification_slices.csv', 'sample_runs.csv')]
open(out / 'SHA256SUMS.txt', 'w', encoding='utf8', newline='\n').write('\n'.join(lines) + '\n')
ca = ver.class_absent.sum(); am = ver.auc_match.sum(); nm = ver.n_match.sum()
rows_total = int(inv.rows.sum())
s = f'''# Bằng chứng dự đoán cấp mẫu cho ROC-AUC: mẫu 36 lần chạy (thông báo 18/12/2026, mục 3; Q-170 chọn (a))

- Số file: {len(files)} trên 288 (36 lần chạy × 8 file). Số dòng: {rows_total:,} (mẫu kỳ vọng 45.424.320). Dung lượng: {size/1e9:.2f} GB ({size/2**20:.0f} MiB) cho các file parquet.
- Cột của mỗi file: `y_true`, `y_pred`, `prob_c0`, `prob_c1`, `prob_c2`, `seen_learner`, `seen_course`. Thứ tự dòng giữ như file dự đoán gốc; kiểu dữ liệu và giá trị xác suất không đổi. Không có `enrollment_id_hash` và không có định danh người học hay khóa học.
- Tên file: `<task>_<mô hình>_<cửa sổ>_<pipeline>_seed<seed>_<split>_<pha>.parquet`.
- Năm lát của bảng dựng từ hai cột lát: ALL (mọi dòng); LEARNER SEEN (`seen_learner` = 1) và UNSEEN (= 0); COURSE SEEN (`seen_course` = 1) và UNSEEN (= 0).

## Cách dựng
Với mỗi lần chạy, đọc 8 file dự đoán (validation, test × P1 đến P4) từ gói nguồn đã dùng cho bước bổ sung độ đo (biên nhận ở `seed_metrics_recovery_20261216`); gói tải về bằng rclone và so MD5 với biên nhận (hoặc, riêng 17 lần chạy MantisV2 CQ W2, dùng tar của đợt chạy lại, đã có sha256 trong manifest). Hai cột lát lấy từ bảng cờ của phía dữ liệu (`seen_flags`) bằng cách khớp mã băm có muối của mã đăng ký với danh sách đăng ký của từng (cửa sổ, split, pha): đúng một muối trong các muối đã có phải khớp, mỗi dòng phải ghép được đúng một bản ghi (một-một), nếu không dừng lần chạy. Mã: `tools/sample_pred_evidence_20261218.py`, `tools/sample_pred_finalize_20261218.py`.

## Kiểm tra đã làm (`verification_slices.csv`, {len(ver)} lát = 36 lần chạy × 8 file × 5 lát)
- Số dòng của từng lát bằng `n_eval_samples` của dòng tương ứng trong bảng mức seed của release r3: {nm}/{len(ver)} khớp.
- ROC-AUC macro OvR của năm lát, tính lại từ file mới, so với `roc_auc_macro_ovr_after` của bảng release r3 (dung sai 1e-9; lát thiếu lớp để rỗng ở cả hai phía): {am}/{len(ver)} khớp; trong đó {ca} lát thiếu lớp (ROC-AUC rỗng).
- Lần chạy không dựng được: {len(failed)}.

## Bảng kê
`inventory.csv`: tên file, số dòng, sha256 của file mới, tên thành viên và sha256 của file dự đoán gốc, gói nguồn (đường dẫn Drive tương đối hoặc tên tar), MD5 gói nguồn. `SHA256SUMS.txt`: băm các file parquet và ba bảng kê. `sample_runs.csv`: 36 lần chạy của mẫu.

Dữ liệu cấp mẫu chỉ để ở máy tác giả; không đưa vào kho mã và không chép sang nơi khác.
'''
(out / 'README.md').write_text(s, encoding='utf8')
print(len(files), rows_total, round(size / 1e9, 2), 'GB', 'n_match', nm, 'auc_match', am, 'of', len(ver), 'class_absent', ca, 'failed', len(failed))
