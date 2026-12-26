# Audio benchmark archive

Scores collected for [issue #16](https://github.com/shaktisinghr/antimax/issues/16), focused on text-to-speech and directed voiceover. The CSVs are fixed research snapshots, not live feeds. They contain scores and evaluation metadata only: no audio, transcripts, instructions, or listener identifiers.

| Snapshot | What it measures | Coverage | License |
| --- | --- | --- | --- |
| [TTSDS2 listening test](ttsds2-listening-test.csv) | Human ratings of naturalness and speaker similarity | 20 systems across four English speech domains; 11,282 ratings | [MIT](#mit-notice-for-the-ttsds2-snapshots) |
| [TTSDS2 multilingual](ttsds2-multilingual.csv) | Objective speech distribution similarity | 20 systems across 14 languages; 69 system-language rows and 14 reference rows | [MIT](#mit-notice-for-the-ttsds2-snapshots) |
| [InstructTTSEval human study](instructttseval-human-en.csv) | Human ratings of adherence to voice and style instructions | 4 models, 2 controls, 20 English utterances; 1,800 ratings | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| [EmergentTTS-Eval v1](emergenttts-eval-v1.csv) | Model-judged win rate on expressive and linguistic challenges, plus word error rate | 18 voice/prompting configurations for 13 model labels, including the baseline | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

## Sources and transformations

### TTSDS2 listening test

Credit: Christoph Minixhofer, Ondrej Klejch, and Peter Bell, [*TTSDS2: Resources and Benchmark for Evaluating Human-Quality Text to Speech Systems*](https://arxiv.org/html/2506.19441v2#S3.SS2). The [MIT-licensed dataset card](https://huggingface.co/datasets/ttsds/listening_test/blob/4d4d98f452b17155d8bf9b44a62754407e21dd96/README.md) accompanies [the pinned source CSV](https://huggingface.co/datasets/ttsds/listening_test/resolve/4d4d98f452b17155d8bf9b44a62754407e21dd96/subjective_results.csv).

Group every public rating by `system`, `dataset`, and `rating_type`; count ratings and take the arithmetic mean of `value`, rounded to six decimal places. The archive pivots the three rating types into count/mean pairs, giving 80 rows. MOS rates naturalness on 1–5; CMOS rates naturalness relative to real speech on −3 to +3; SMOS rates speaker similarity on 1–5. Higher is better for all three. Clean, Kids, Noisy, and Wild are separate test domains. These are raw-rating means per domain, not the paper's across-domain means.

### TTSDS2 multilingual

Credit: Minixhofer, Klejch, and Bell; see their [multilingual methodology](https://arxiv.org/html/2506.19441v2#S4). The [MIT-licensed dataset card](https://huggingface.co/datasets/ttsds/leaderboard_data/blob/09ee7f1fb4cb32bb1ae187dfb4f6b7606e0ede69/README.md) accompanies the [pinned score directory](https://huggingface.co/datasets/ttsds/leaderboard_data/tree/09ee7f1fb4cb32bb1ae187dfb4f6b7606e0ede69/ttsds).

Use all 14 `<language>_aggregated_multilingual.csv` files from that directory, not the per-feature or database exports. Add the language from the filename, retain `dataset` as `system`, and pivot `score_mean` by `benchmark_category` without rounding. The four factors and `overall` are higher-is-better scores from 0–100, measuring similarity to real speech relative to noise. They are not listener ratings or direct measurements of script accuracy. `Ground Truth B <language>` rows are human-reference controls; absent system-language pairs are not scored.

### InstructTTSEval human study

Credit: MIT-SLS, [*SLS: Structured Local Supervision for Fine-Grained Speech-Text Alignment*](https://arxiv.org/html/2612.34272v1#S5). The [pinned dataset card](https://huggingface.co/datasets/MIT-SLS/InstructTTSEval-en-20-human/blob/f0c2f7b68572cd1582f4b130186464238af9b73d/README.md) licenses the human annotations and compilation under CC BY 4.0. The grant does not cover synthesized speech.

Use the 280 rows in the [pinned Parquet release](https://huggingface.co/datasets/MIT-SLS/InstructTTSEval-en-20-human/resolve/f0c2f7b68572cd1582f4b130186464238af9b73d/data/test.parquet). This snapshot read the Dataset Viewer `rows` response in three pages and checked that every `x-revision` header matched the pinned commit and that score fields were complete. Group nonempty rating lists by `tts` (saved as `condition`) and task. Count recordings and listener responses separately. Take the arithmetic mean of the individual ratings, rounded to six decimal places; for APS, divide the number of checked attributes by 12 for each response. APS (acoustic-parameter specification) uses 0–1, while DSD (descriptive-style directives) and RP (role-play) use 1–5. Higher is better. The result is 18 condition/task rows, each with 20 recordings and 98 APS, 100 DSD, or 102 RP ratings. The reference and uninstructed control each reuse the same recordings across tasks.

| Condition | System |
| --- | --- |
| `gemini` | Gemini 3.1 Flash TTS Preview |
| `hume` | Hume Octave v1 |
| `moss` | MOSS-VoiceGenerator |
| `qwen3` | Qwen3-TTS VoiceDesign 1.7B |
| `gemini_none` | Gemini 3.1 Flash TTS Preview without instructions (control) |
| `ref` | Human reference speech (control) |

### EmergentTTS-Eval v1

Credit: Ruskin Raj Manku, Yuzhi Tang, Xingjian Shi, Mu Li, and Alex Smola, [*EmergentTTS-Eval* v1, Table 1](https://arxiv.org/html/2505.23009v1#S4.T1), from the [CC BY 4.0 paper](https://arxiv.org/abs/2505.23009v1). Transcribed all rows into CSV, split the baseline and strong-prompting markers into `condition`, removed percent signs without rescaling, and left missing values blank.

`*_wer_pct` is word error rate (lower is better); `*_win_pct` is Gemini 2.5 Pro's judged win rate against `gpt-4o-mini-tts` with the Alloy voice, with ties counting as half a win (higher is better). `predicted_mos` is an automatic quality estimate, not a human opinion score. The table includes both dedicated TTS systems and audio language models run on speech-generation tasks. Keep voices and prompting conditions distinct; the paper's results are not interchangeable with the [later repository leaderboard](https://github.com/boson-ai/EmergentTTS-Eval-public/blob/fe02c5d27f2d87751a66e32631aaa73a92d9cbbb/README.md#leaderboard).

## Other public sources

| Link | Why the scores are not archived here |
| --- | --- |
| [TTS Arena v2](https://tts-agi-tts-arena-v2.hf.space/) | Blind human preference is relevant, but its [terms](https://tts-agi-tts-arena-v2.hf.space/terms) limit automated access to authorized interfaces. The app's code license is not a license for its live rankings. |
| [Artificial Analysis Provider Voice](https://artificialanalysis.ai/text-to-speech/leaderboard/provider-voice) and [Controlled Voice](https://artificialanalysis.ai/text-to-speech/leaderboard/controlled-voice) | Good commercial model coverage, but no permissive score export was verified. The two voice protocols should not be pooled. |
| [MINT-Bench English score JSON](https://github.com/ASLP-lab/MINT-Bench-Demo/blob/f5de6475e57b24b26b88917d642caee0a28893ac/assets/demos/inst_follow/metadatas/detailed_leaderboard_en.json) | Directed speech is relevant, but no explicit score-data license was verified. The raw subscores are not the reported WER-penalized metric. |
| [VoiceHub native comparison CSV](https://huggingface.co/datasets/VoiceHub/voicehub-arena-seed-tts-eval/blob/main/experiments/native-ada-full-20260916/native-comparison.csv) | Useful for script fidelity, but no explicit score-data license was verified. Eight-target pilots are not comparable with full 1,088-target English runs. |
| [Original TTSDS results CSV](https://huggingface.co/datasets/ttsds/results/blob/111ccecaa50aec4ca1247c5f5d95c2058f6f2946/results.csv) | Available under MIT. Legacy per-feature results include controls and older system labels; they are not independent coverage of the TTSDS2 cohort. |

## Challenges for a ranked Audio category

- **Public access is not permission to republish.** Check the license on the exact score artifact and the terms for fetching it. A public CSV or JSON file is not necessarily licensed, and a permissive license on the harness does not cover a live leaderboard. Score and media rights can also differ: MIT-SLS licenses its annotations, not the synthesized clips. This archive keeps the required credits, excludes media, and links to sources with unverified score rights rather than seeking separate licensing deals.
- **Model overlap matters more than the number of entries.** InstructTTSEval has four distinct models, not six; the reference and no-instruction Gemini are controls. The two TTSDS2 snapshots share 20 upstream system IDs, but are related results from one study. Across independent studies, `HumeAI` and `Hume Octave v1` are not a verified version match. Adding more one-off systems or counting languages and submetrics as separate benchmarks does not improve coverage.
- **The evaluation setup changes what a score means.** Blind listener preference measures perceived quality; instruction adherence measures whether the delivery follows a brief; WER estimates script fidelity using a recognizer. Predicted MOS is not a human opinion score. Even within one benchmark, [voice choice](https://arxiv.org/html/2505.23009v1#S4.SS4), prompting, or the comparison baseline can change the result. Putting each metric on a 0–100 scale does not make these protocols interchangeable.
- **An archive is easier to reproduce than a rolling feed.** A paper table is a useful fixed reference, not an automated source of new evaluations. A licensed dataset can still be impractical to refresh if a small set of scores ships only with hundreds of megabytes of audio. Prefer a compact, versioned export with a documented schema, exact model versions, and new evaluations added by the benchmark maintainer. Review feeds that have not added evaluations in six months.

Keep Audio out of the scoring pipeline until independent, reusable sources cover enough of the same current model versions to pass the [benchmark selection gates](../lld.md#3-benchmark-selection-criteria). A model on a multi-benchmark board needs both [80% weighted coverage and observations on at least two benchmarks](../lld.md#51-inclusion-and-eligibility-criteria). Missing results are not measured scores. This archive is for speech generation; transcription, conversational assistants, music, and sound effects are out of scope.

## MIT notice for the TTSDS2 snapshots

The TTSDS2 dataset cards specify the MIT license without a separate copyright line. Upstream credit: Christoph Minixhofer, Ondrej Klejch, and Peter Bell. The MIT permission notice is reproduced below for the two TTSDS2 CSVs.

```text
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```
