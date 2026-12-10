#!/usr/bin/env bash
# R4, LO: three regimes x 4 models x 3 windows x 3 seeds = 108 runs, V0 only, one run at a time (GPU energy is sampled per device).
set -u
source /venv/main/bin/activate >/dev/null
cd /root/CD3
[ -f /root/.r4_salt ] || (python -c "import secrets;print(secrets.token_hex(32))" > /root/.r4_salt && chmod 600 /root/.r4_salt)
export TEMPO_PREDICTION_SALT="$(cat /root/.r4_salt)"
GRADE="score_sum,score_mean,score_std,score_fraction_mean,score_fraction_std,correct_problem_count,incorrect_problem_count,correct_ratio,correct_ratio_std"
VIDEO="unique_video_count,video_catalog_coverage"
COMMENT="avg_comment_day_from_enroll,avg_comment_length_chars,avg_negative_score,avg_neutral_score,avg_positive_score,comment_count,comment_day_from_enroll_std,comment_length_std_chars,commented_resource_catalog_coverage,first_comment_day_from_enroll,last_comment_day_from_enroll,max_comment_length_chars,min_comment_length_chars,negative_comment_count,negative_comment_ratio,negative_score_std,neutral_comment_count,neutral_score_std,positive_comment_count,positive_comment_ratio,positive_score_std,unique_commented_resource_count"
run() { # regime drop expect_dyn source defined_on
  for seed in 42 43 44; do for W in W1 W2 W3; do for M in RNN LSTM GRU BILSTM; do
    out=/root/r4out/$1; d=$out/LO/$W/V0/$M/seed=$seed
    [ -f $d/run_manifest.json ] && continue
    echo "$(date -u +%FT%TZ) START $1 $W $M $seed" >> /root/r4log/progress.log
    python tools/vastai_train_shared.py --task LO --data-root /root/data/LO --output-root $out --window $W --pipeline-id V0 --model-name $M --seed $seed \
      --run-purpose R4_REGIME_CONTROL --feature-regime $1 --regime-drop-bases "$2" --regime-definition-source $4 --regime-defined-on $5 \
      --expect-dynamic-bases $3 --expect-static-columns 13 > /root/r4log/$1_${W}_${M}_${seed}.log 2>&1
    echo "$(date -u +%FT%TZ) END $1 $W $M $seed rc=$?" >> /root/r4log/progress.log
  done; done; done
}
run LO_NO_CURRENT_GRADE "$GRADE" 63 LOCKED_REGISTRY 2026-10-01
run LO_NO_VIDEO_COVERAGE "$VIDEO" 70 DEFINED_2026_12_10 2026-12-10
run LO_NO_COMMENT "$COMMENT" 50 DEFINED_2026_12_10 2026-12-10
echo "$(date -u +%FT%TZ) ALL LO DONE" >> /root/r4log/progress.log
