# How this was built

I built this with Claude Code as the coding agent, mostly on Claude Opus 5.5, between 25 November and 5 December 2026. I set the goal, supplied the facts about my work, chose between the options the agent put to me and approved each round. The agent wrote the code, the test questions, the briefs for the held-out sets and the reviews of failing answers.

The git history has a single commit because the repository was only created at the end. This log, the README and the files in `eval/` are the record. The session transcripts are not published.

## Who did what

| Part | Done by |
| --- | --- |
| Baseline (`assistant.py`) | The course's code (Ed Donner, Agentic AI on Udemy), adapted by the agent to read text sources |
| Retrieval, classification and labelling (`rag_assistant.py`) | Agent |
| API and storage (`api.py`, `storage.py`) | Agent |
| Evaluation runner and tuning questions (`eval/run_eval.py`, `eval/questions.jsonl`) | Agent |
| Held-out sets (`eval/holdout*.jsonl`) | Separate subagents, from briefs the agent wrote (`eval/briefs/`) |
| Reviews of failing answers (`eval/reviews/`) | Agent |
| README | Agent, at my request |
| Facts in `sources/` | Me. The agent wrote the wording of `sources/notes.txt` from what I told it |
| Chat panel on the portfolio | A second Claude Code session, from a brief the agent wrote and a mockup I approved |
| Decisions, repository, hosting, deployment, live checks | Me |

## Decisions

| Date | Decision | Proposed by | Decided by |
| --- | --- | --- | --- |
| 25 November | Build on the course app and keep it as a measured baseline | I asked; the agent recommended it | Me |
| 25 November | What I built alone and what I worked on with a team, as written in the notes | Me | Me |
| 26 November | Pay for OpenAI so the baseline stays on `gpt-4o-mini`, instead of free providers | Agent, with both options | Me |
| 26 November | Pinned overview, BM25 and an employer filter, after the first retrieval version scored 27 of 36 against the baseline's 33 | Agent | Agent, without asking |
| 26 November | Never fix against a held-out set; write new tuning questions and a fresh set instead | Agent | Agent; I approved the next round |
| 30 November | Each round's diagnosis and fix (rounds 2 to 7) | Agent | Me, by approving each round |
| 30 November | Rewrite the notes so each line states its own "no" | Agent | Me (round 4). The round 6 split was reported to me for confirmation |
| 1 December | Stop after one run of round 7 rather than buy more credit | Me | Me |
| 5 December | Answer from my current CV and archive the two CVs the evaluation ran on | Agent (update the sources); I chose the CV | Me |
| 5 December | Host on Vercel with Neon instead of Render | Me | Me |

## What went wrong

The README's round sections give the detail. The agent's main mistakes:

- The first retrieval version used embeddings alone and scored below the baseline.
- A check that only required terms passed answers that wrongly said the Deep Research agent uses MCP, for four days. The regex added to catch it also failed correct denials, so the check moved to the judge.
- Long grading criteria made the judge fail correct answers.
- The round 3 fix overfitted the tuning set: on held-out set 3 the course version scored higher.
- A worked example in the answering prompt matched questions in held-out sets 3 and 4.
- It never estimated the cost of the whole evaluation loop, and the credit ran out during round 7.

## Where to check

- `eval/results/`: every run, with each answer, its checks and the judge's verdict.
- `eval/briefs/`: the brief each held-out writer received, and what it opened.
- `eval/reviews/`: the agent's grader-error verdicts behind the "after review" scores.
