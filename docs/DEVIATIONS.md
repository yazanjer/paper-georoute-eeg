# Deviations from the frozen benchmark protocol

Dated record for IJIES submission 20267270, second revision. Written on 2026-12-19.

The protocol in `docs/BENCHMARK_PROTOCOL.md` was frozen in commit `60c9c6c` (2026-09-24 07:36 +03:00).
This file lists every point where the executed code differs from that text. It also says which runs each
point affects and how this revision handles it.

## D1. Order of prediction and update in the backprop-free methods

**Protocol text (Target stream).** "Euclidean alignment is computed online from past + current trials.
Online methods predict before they update."

**What the code did.** `scripts/run_tta.py::run_backpropfree` and `src/georoute/rctta.py` were committed in
`47b26bd` (2026-09-24 02:00 +03:00). That is 5 h 36 min **before** the protocol was frozen, and the code was
not changed afterwards. The blob hash of `rctta.py` is `4bbd01f8` in `47b26bd`, in `60c9c6c` and in every
benchmark job, as the table below shows. In this code:

| Method | Information used for the predictions of batch *b* (batch size 32) |
|---|---|
| EA (all methods) | reference covariance = mean of past trials **and the trials of batch *b*** (this one is stated in the protocol) |
| T3A | supports of past batches **plus the pseudo-labelled trials of batch *b*** |
| LAME | k-NN affinity graph **within batch *b*** |
| RCTTA, RCTTA+T3A | Riemannian mean and soft-EM prototypes of past trials **plus batch *b*** |
| MDM-RC (geo_src) | re-centring at the mean of past trials **plus batch *b*** |
| Tent | prediction before the gradient step; EEGNet BatchNorm uses the statistics of batch *b* (CBraMod uses LayerNorm only) |

So these methods are **batch-causal**. A prediction can depend on up to 31 later trials of the same batch. This
does not follow the protocol sentence "Online methods predict before they update". The protocol text describes
the intended design; the code that ran is the one above. Nothing was changed after any result had been seen.

**Runs affected.** Every T3A, LAME, Tent, RCTTA, RCTTA+T3A and MDM-RC number in the original manuscript and in
revision 1. That covers jobs 100–109, 120–124, 130–134 and 400–414. SHOT-IM, SHOT-IM-W and RCTTA offline are
not affected: they are transductive or warm-up-only by design, and revision 1 already labelled them that way.

**Revision 2.** `--order strict` (commit on branch `revision2-strict`) implements the protocol order exactly:

* EA aligns each batch with the reference of earlier trials only, then adds the batch. The first batch of a
  stream has no past, so it is aligned with itself. It always lies in the unscored warm-up session.
* T3A, RCTTA and MDM-RC predict the whole batch with the state left by earlier batches, then update.
* LAME becomes causal. For each trial, the graph is built on the previous 31 trials plus the trial itself, and
  only that trial's row is kept.
* Tent predicts in evaluation mode, with no current-batch BatchNorm statistics, then takes its gradient step in
  training mode as before.

`tests/test_causality.py` checks the property directly. It replaces every trial after a cut point k by noise
and requires the strict posteriors of trials 0..k to be bit-identical. They are. The original code path fails
the same test, with differences of up to 0.28 in T3A probabilities.

Jobs 500–519 re-run every affected cell with **the same source model under both orders** (`--order strict`
and `--order batch`), over 5 seeds, saving per-trial predictions and stream-order metadata. The manuscript's
online results are now the strict ones. The batch-order numbers are reported next to them as the original
analysis.

## D2. Shuffled source mini-batches vs. chronological target stream

Already clarified in revision 1. The seed changes the source model only: initialisation, validation split and
order of source mini-batches. The target stream is never reordered. Its exact order is stored per trial in
`stream_meta` (jobs 300–309, 400–414 and 500–519).

## D3. Archive status

The protocol and the first README described the Zenodo deposit as a draft. Record 10.5281/zenodo.22965131 was
published on 2026-10-15, with open access and version 1.1.0. It holds the code snapshot and the seed-0 source
models. The README now says so.

## Provenance of every reported benchmark run

`results/<job>/commit` holds the repository HEAD when the job started. The code blobs at those commits are:

| Jobs | run_tta.py | rctta.py | train.py | Note |
|---|---|---|---|---|
| 100–105 | `1cc3cfcd` | `4bbd01f8` | `491a2c4b` | frozen-protocol commit `60c9c6c` |
| 106–109, 120–124, 130–134 | `f888f7fa` | `4bbd01f8` | `491a2c4b` | `785d4b3`: MDM-RC fitted once per fold (speed-up only); backprop-free loop unchanged |
| 400–414 (revision 1) | `fd6c04c2` | `4bbd01f8` | `0ea9fe15` | revision-1 options added; default path unchanged |
| 500–519 (revision 2) | see `results/<job>/commit` | | | `--order strict` and `--order batch` |

`scripts/provenance.py` regenerates this table from `results/*/commit`.
