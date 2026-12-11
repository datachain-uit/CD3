#!/usr/bin/env bash
# R4, CQ (after the 108 LO runs on this GPU): three drop regimes and CQ_ONLY_LABEL_PROXIES, 4 models x 3 windows x 3 seeds each
# (this GPU: CQ_NO_ASSESSMENT_SCORE and CQ_NO_CATALOG_COVERAGE, 72 runs; the other two regimes run on the second L4), V0 only, 11 static columns for the drop regimes, one run at a time. Runner: tools/vastai_train_shared_v2.py
# (adds --regime-keep-bases/--regime-keep-static; same code path otherwise).
set -u
until grep -q "ALL LO DONE" /root/r4log/progress.log 2>/dev/null; do sleep 60; done
source /venv/main/bin/activate >/dev/null
cd /root/CD3
export TEMPO_PREDICTION_SALT="$(cat /root/.r4_salt)"
SCORE="score_sum,score_mean,score_std,correct_problem_count,incorrect_problem_count,problem_score_catalog_coverage"
CATALOG="video_catalog_coverage,unique_video_count,problem_catalog_coverage,problem_count"
COMMENT="avg_comment_day_from_enroll,avg_comment_length_chars,avg_negative_score,avg_neutral_score,avg_positive_score,comment_count,comment_day_from_enroll_std,comment_length_std_chars,commented_resource_catalog_coverage,first_comment_day_from_enroll,last_comment_day_from_enroll,max_comment_length_chars,min_comment_length_chars,negative_comment_count,negative_comment_ratio,negative_score_std,neutral_comment_count,neutral_score_std,positive_comment_count,positive_comment_ratio,positive_score_std,unique_commented_resource_count"
KEEP="score_fraction_mean,score_fraction_std,correct_ratio,correct_ratio_std,video_catalog_coverage,problem_catalog_coverage,problem_score_catalog_coverage"
KEEP_STATIC="teacher_bio_coverage,school_bio_coverage,school_motto_coverage"
run() { # regime data_root expect_dyn expect_static regime-args...
  R=$1; DATA=$2; ED=$3; ES=$4; shift 4
  for seed in 42 43 44; do for W in W1 W2 W3; do for M in RNN LSTM GRU BILSTM; do
    out=/root/r4out/$R; d=$out/CQ/$W/V0/$M/seed=$seed
    [ -f $d/run_manifest.json ] && continue
    echo "$(date -u +%FT%TZ) START $R $W $M $seed" >> /root/r4log/progress.log
    python tools/vastai_train_shared_v2.py --task CQ --data-root $DATA --output-root $out --window $W --pipeline-id V0 --model-name $M --seed $seed \
      --run-purpose R4_REGIME_CONTROL --feature-regime $R --regime-definition-source DEFINED_2026_12_10 --regime-defined-on 2026-12-10 \
      --expect-dynamic-bases $ED --expect-static-columns $ES "$@" > /root/r4log/${R}_${W}_${M}_${seed}.log 2>&1
    echo "$(date -u +%FT%TZ) END $R $W $M $seed rc=$?" >> /root/r4log/progress.log
  done; done; done
}
run CQ_NO_ASSESSMENT_SCORE /root/data/CQ 62 11 --regime-drop-bases "$SCORE"
run CQ_NO_CATALOG_COVERAGE /root/data/CQ 64 11 --regime-drop-bases "$CATALOG"
echo "$(date -u +%FT%TZ) ALL R4 DONE" >> /root/r4log/progress.log
