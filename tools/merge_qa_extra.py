"""Merge the later QA evidence into the r3 and R4 QA outcome tables (QA07 on stored predictions, QA13 per-run checkpoint, QA11/QA12 partial).
Rows are replaced only where the evidence folders exist; statuses follow the evidence (PASS / PARTIAL / NOT_RUN), notes state the limits.
usage: python tools/merge_qa_extra.py"""
import hashlib, json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
q7r3 = json.loads((W / 'qa07/up_r3/QA07_summary_r3.json').read_text(encoding='utf-8')); q7r4 = json.loads((W / 'qa07/up_r4/QA07_summary_r4.json').read_text(encoding='utf-8'))
print(list(q7r3)[:12])
v = pd.read_csv(W / 'qa111213/evidence/qa13_per_run_final.csv')
v3, v4 = v[v.scope == 'r3'], v[v.scope != 'r3']
print(v.verdict.value_counts().to_dict(), len(v3), len(v4))
def row(df, q, status, unit, n, npass, nfail, ev, note):
    i = df.index[df.check_id == q][0]
    df.loc[i, ['unit', 'n_units_checked', 'n_pass', 'n_fail', 'status', 'evidence_file', 'evidence_sha256', 'note']] = [str(x) for x in (unit, n, npass, nfail, status, ev, sha(W / ev) if ev else '', note)]
for tag, qa07, folder, vs, csv, evroot in (('r3', q7r3, 'qa07/up_r3', v3, W / 'r3_qa/out/qa_outcomes_release_r3.csv', 'r3_qa/out'), ('R4', q7r4, 'qa07/up_r4', v4, W / 'r4_qa/qa_outcomes_release_r4.csv', 'r4_qa')):
    df = pd.read_csv(csv, encoding='utf-8-sig', dtype=str)
    f7 = f"{folder}/QA07_summary_{'r3' if tag == 'r3' else 'r4'}.json"
    row(df, 'QA07', 'PASS' if qa07['files_fail'] == 0 else 'FAIL', 'file dự đoán', qa07['files_checked'], qa07['files_pass'], qa07['files_fail'], f7,
        f"Định nghĩa QA07 là của đội code (lời văn gốc trong kịch bản không có trong kho; kho chỉ ghi 'Σprob = 1 và y_pred = argmax'): 7 kiểm trên từng file dự đoán (đủ cột, không NaN/inf, xác suất trong [0,1], |Σprob-1| <= 1e-4, y_pred = argmax, không trùng enrollment_id_hash, số dòng = n_eval_samples của dòng ALL trong facts). {qa07['runs_checked']} lần chạy, {qa07['rows_checked']:,} dòng; sai số Σprob lớn nhất {qa07['max_abs_sum_error']:.3g}; không có hòa, không có lệch argmax. Phạm vi: {'204 lần chạy CQ seed 42 chạy lại của r3 (các lần chạy khác của r3 đã nhận ở lượt 26-27/11)' if tag == 'r3' else '252 lần chạy R4'}.")
    ok13 = int((vs.verdict_final.astype(str).str.upper() == 'OK').sum())
    row(df, 'QA13', 'PASS' if ok13 == len(vs) else 'FAIL', 'lần chạy', len(vs), ok13, len(vs) - ok13, 'qa111213/evidence/qa13_per_run_final.csv',
        'Mỗi lần chạy: sha256 của model.pt, bố cục nhúng trong checkpoint = feature_layout.json, best_epoch trong checkpoint = giá trị đã ghi, băm bố cục khớp giá trị đã ghi. Giới hạn: tệp checkpoint không tự chứng minh dự đoán sinh ra từ nó; căn cứ "một checkpoint cho cả bốn pha" là mã (model/shared_phase.py dòng 219-227, tools/vastai_train_shared.py dòng 262, 278-281). Lưu ý: cột trung gian `verdict`/`history_selected_epoch` không dùng làm căn cứ cho 92 lần chạy LO của R4 (train_history nằm sau các file dự đoán trong run.tar.gz nên không đọc được ở lượt kiểm đầu file); kết luận dựa trên `verdict_final` (best_epoch trong checkpoint = giá trị ghi trong manifest/facts) và một lần chạy LO được đối chiếu tay với train_history (epoch 5 = epoch có (macro-F1, -CE) lớn nhất). Phạm vi: ' + ('204 lần chạy r3 mới (1.632 lần chạy còn lại: lượt 26-27/11).' if tag == 'r3' else '252 lần chạy R4.'))
    if tag == 'r3':
        row(df, 'QA12', 'PARTIAL', 'file đầu vào / manifest', 204, 0, 0, 'qa111213/evidence/qa12_r3_204_run_inputs.csv',
            'Một phần, ở mức manifest: 75 file đánh giá CQ và LO đều lấy từ IMPUTATION_ONLY của imputer cha; 204/204 manifest lần chạy r3 đọc validation/test ở thư mục của pipeline cha, 144 lần chạy cân bằng đọc balanced_train.parquet. Chưa đối chiếu băm dự đoán với tập ghi danh thật nên không ghi PASS.')
        row(df, 'QA11', 'PARTIAL', 'lần chạy S1', 15, 0, 0, 'qa111213/evidence/qa11_s1_canonical_runs.csv',
            'Một phần và có mâu thuẫn cần phía viết xác nhận: CQ 0/15 lần chạy S1 chính thức có hồ sơ chất lượng trên Modal; LO có 15/15 nhưng n_cells_imputed_in_unavailable ở TEST > 0 và cờ QA là False (bộ đếm còn lớn hơn n_cells_imputed nên nghĩa của bộ đếm cần xác nhận). Lượt 26/11 từng ghi PASS bằng đại lượng khác (ô tương lai bị điền = 0). Không ghi PASS hay FAIL.')
    else:
        row(df, 'QA12', 'PARTIAL', 'lần chạy', 252, 0, 0, 'qa111213/evidence/qa12_manifest_sources.csv', 'R4 chỉ có pipeline V0 nên không có mẫu tổng hợp; bằng chứng ở mức manifest (đánh giá lấy từ thư mục của imputer cha). Chưa đối chiếu băm dự đoán với tập ghi danh thật.')
    df.to_csv(csv, index=False, encoding='utf-8-sig'); print(tag, df[['check_id', 'status']].set_index('check_id').status.to_dict())
