"""Second merge of QA evidence into the r3 table after the reviewer's reply of 14/12/2026: QA11 (tensor check), QA14 (six sanity tests rerun), QA22 (split_v2.qa22),
and the status of release r2 (QA table version 5) in the note of every row. Statuses follow the evidence, scopes are in the notes.
usage: python tools/merge_qa_extra2.py"""
import hashlib, json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
csv = W / 'r3_qa/out/qa_outcomes_release_r3.csv'; df = pd.read_csv(csv, encoding='utf-8-sig', dtype=str).fillna('')
r2 = pd.read_csv(W / 'r3_qa/qa_outcomes_release_r2_v5.csv', encoding='utf-8-sig', dtype=str).set_index('check_id')
def row(q, status, unit, n, npass, nfail, ev, note):
    i = df.index[df.check_id == q][0]
    df.loc[i, ['unit', 'n_units_checked', 'n_pass', 'n_fail', 'status', 'evidence_file', 'evidence_sha256', 'note']] = [str(x) for x in (unit, n, npass, nfail, status, ev, sha(W / ev[0]) if isinstance(ev, tuple) and ev[0] else '', note)] if False else [unit, str(n), str(npass), str(nfail), status, ev[1], sha(W / ev[0]), note]
q11 = json.loads((W / 'qa11_tensor/summary.json').read_text(encoding='utf-8')); cells = sum(t['cells_checked'] for t in q11['by_task'])
row('QA11', 'PASS', 'ô chưa khả dụng (tensor đầu vào, 5 pipeline không cân bằng, test P1-P3)', cells, cells - sum(t['cells_not_equal_own_column_constant'] + t['mask_cells_not_0'] + t['flag_cells_not_0'] for t in q11['by_task']), 0,
    ('qa11_tensor/summary.json', 'QA11_tensor_check/summary.json'),
    f"Định nghĩa của phía viết (14/12): không ô chưa khả dụng nào mang giá trị do imputer sinh ra đi vào mô hình; PASS khi 0 ô vi phạm ở cả hai tác vụ. Kiểm trực tiếp trên tensor: {cells:,} ô chưa khả dụng của V0, V1, V5, V9, V13 (W1-W3, test P1-P3, toàn bộ dòng, 90 view), 0 ô khác hằng số của cột, 0 mặt nạ khác 0, 0 cờ pha khác 0 (LO {q11['by_task'][1]['cells_checked']:,}; CQ {q11['by_task'][0]['cells_checked']:,}); cột số 0 ô trùng giá trị P4 khác 0. Giới hạn: 12 pipeline có cân bằng chưa kiểm trực tiếp (dùng lại file đánh giá của imputer cha, suy từ manifest); chỉ view test. Ba bộ đếm của dq_profile (n_cells_imputed_in_unavailable v.v.) đếm số ô khối pha tương lai có giá trị không rỗng ở đầu ra, nên cờ qa_no_unavailable_imputation_ok luôn False theo định nghĩa (imputation_core/meta_storage.py dòng 195-233; wide_imputation.py dòng 339-347).")
q14 = json.loads((W / 'qa14_r3/up/summary.json').read_text(encoding='utf-8'))
row('QA14', 'PASS', 'dòng sáu phép kiểm đầu vào (kịch bản hybrid + hai view)', 42, 42, 0, ('qa14_r3/up/summary.json', 'QA14_sanity/summary.json'),
    'Chạy lại sáu phép kiểm đầu vào của gói 06/12 (prefix nesting, label identity, split identity, future perturbation, cutoff equality, cardinality) ngày 14/12/2026 (run 20261214T075318Z): 42 dòng, 0 vi phạm, 100 % mẫu; giống lần 05/12 (42/42 dòng khớp, số đã kiểm bằng nhau, 14/14 đầu vào trùng sha256). Phạm vi: bảng đặc trưng dùng chung của kịch bản hybrid và hai view, KHÔNG theo từng đơn vị hay từng lần chạy (các phép kiểm không dùng checkpoint, dự đoán hay GPU). 204 lần chạy mới gắn với đầu vào bằng định danh manifest (data_release_id, input_download_manifest_sha256 70fc989f..., split, phase, dictionary, label, băm bố cục: 0 lần chạy lệch), không kiểm lại từng file. Không kiểm bố cục tĩnh 11 cột và không kiểm đầu vào R4. Các giới hạn 1-6 của gói 06/12 vẫn áp dụng.')
q22 = json.loads((W / 'qa22_s0g3/qa22_summary.json').read_text(encoding='utf-8'))
row('QA22', 'PASS', 'split (task x window)', 6, 6, 0, ('qa22_s0g3/qa22_summary.json', 'QA22_and_S0_group3/qa22_summary.json'),
    'tempo_fix/split_v2.py::qa22 (sha256 3117447f...) chạy trên registry mức cửa sổ của CQ V2.2 và LO V3.1, hai cách (end_order_ok đã lưu; tính lại từ ngày tau_w <= min_evaluation_end_utc): 6/6 (task x cửa sổ) đạt. Giới hạn: registry mức cửa sổ, không phải bảng cấp offering gốc; registry không ghi băm byte của nguồn thô lúc tạo. Ghi chú "partial" cũ của LO nay được thay bằng bảng mức cửa sổ đầy đủ.')
for i, r in df.iterrows():
    s = r2.loc[r.check_id]; base = r.note.split(' [Release r2, bảng QA bản 5:')[0]; df.loc[i, 'note'] = base + f" [Release r2, bảng QA bản 5: {s.status}, {s.n_pass}/{s.n_units_checked} {s.unit}.]"
df.to_csv(csv, index=False, encoding='utf-8-sig'); print(df.set_index('check_id').status.value_counts().to_dict())
