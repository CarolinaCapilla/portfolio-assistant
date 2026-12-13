# Portfolio assistant

Answers visitors' questions about Carolina Capilla from `sources/`. `rag_assistant.py` is what the API serves. `assistant.py` is the course baseline, kept unchanged in behaviour so every change can be measured against it.

## Changing the answering path

Treat every change to retrieval, prompts or labelling as an experiment:

1. Add tuning questions to `eval/questions.jsonl` for the failure shape, worded differently from every held-out question.
2. Run them alone (`--only`) on the current code and confirm they fail: the "before" run.
3. Fix against the tuning set.
4. Run the full tuning set three times per version, baseline included.
5. Run an unspent held-out set three times per version.
6. Read every failing answer and record the grader errors in `eval/reviews/`, one file per held-out set, in the existing format.
7. Add a round section to the README: what changed, why, and every run's raw score.

Done when the README names the change, the raw score of every run, and the held-out set the round spent.

## Held-out sets

- A held-out set is spent once its failures drive a change. Mark it spent in the README and quote held-out scores only from unspent sets. `eval/holdout7.jsonl` is the only unspent set.
- A separate subagent writes each new set and opens only `sources/`. Give it categories and counts, and keep tuning questions and prompts out of its brief. Save the brief in `eval/briefs/` with what the subagent opened.

## Grading criteria

- One or two sentences of ground truth, then "must" requirements. The judge treats "may" and "should" as requirements and fails answers that use a true fact a long criterion left out.
- Not-covered criteria accept any honest wording ("not in her CV", "I don't have that information").
- Questions that ask for a list get a check that fails added items.
- Negation goes to the judge; regexes only catch text a wrong answer alone would contain.
- Give the judge the facts it needs, including today's date for any date question.

## Sources

- `sources/` is Carolina's account of her own work. Propose wording changes to her and edit only after her OK.
- Write each line of `sources/notes.txt` to stand on its own: chunking separates a line from its heading, so a "no" belongs in the sentence.
- After changing `sources/`, start the API or the chat once to refresh `data/embeddings.json`, which is committed.
- The question sets were written for the CVs now in `sources/archive/`. `f12`, `h01` and `h06` expect Trader Floor, which the current sources do not mention, so runs today measure the live sources and do not compare with the November results.

## Paid runs

Every evaluation run calls OpenAI: `gpt-4o-mini` answers and a `gpt-4o` judge, which is the larger share of the cost. Before any batch of runs, give Carolina the number of runs, the number of graded answers and an estimated cost, and wait for her OK.

## Handing over

- Carolina commits, pushes and deploys. Leave changes uncommitted and give her a one-line commit message.
- Prose in the README and docs: UK spelling, sentence case, no em dashes.
