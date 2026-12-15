# Evals

Twenty golden questions over a tiny fixture index (the seed companies, not a
live EDGAR pull). CI runs the production agent in `ANSWER_MODE=deterministic`
and scores four RAGAS metrics with a lexical judge:

| Metric | What it measures here |
| --- | --- |
| faithfulness | Answer sentences whose terms appear in the retrieved context |
| answer_relevancy | Question terms that appear in the answer |
| context_precision | Retrieved source ids that were labeled relevant |
| context_recall | Relevant source ids that were retrieved |

`thresholds.json` is the regression bar. A drop fails `pytest`.

This path does not call a paid model. To score the same questions with the
RAGAS library and a judge model against a populated database, install `ragas`
and point `LITELLM_BASE_URL` at a running gateway. The lexical metrics stay the
CI gate so a missing API key cannot turn the job green by skipping it.
