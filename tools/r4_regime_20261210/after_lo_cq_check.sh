#!/usr/bin/env bash
# Waits until the LO R4 driver has finished, then runs the CQ code-path check (LSTM, V0, W1, seed 43, 11 static columns) on the same GPU, one run at a time.
set -u
until grep -q "ALL LO DONE" /root/r4log/progress.log 2>/dev/null; do sleep 60; done
source /venv/main/bin/activate >/dev/null
cd /root/CD3
export TEMPO_PREDICTION_SALT="$(cat /root/.r4_salt)"
echo "$(date -u +%FT%TZ) START CHECK CQ W1 LSTM 43" >> /root/r4log/progress.log
python tools/vastai_train_shared.py --task CQ --data-root /root/data/CQ --output-root /root/r4out/check --window W1 --pipeline-id V0 --model-name LSTM --seed 43 \
  --run-purpose R4_CODE_PATH_CHECK --feature-regime CQ_RAW_EARLY --regime-definition-source PRIMARY --expect-dynamic-bases 68 --expect-static-columns 11 \
  > /root/r4log/check_CQ_LSTM_W1_V0_43.log 2>&1
echo "$(date -u +%FT%TZ) END CHECK CQ W1 LSTM 43 rc=$?" >> /root/r4log/progress.log
