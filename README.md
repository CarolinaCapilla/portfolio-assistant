# Portfolio assistant

An assistant that answers recruiters' and engineers' questions about me from my CV and notes, with citations, and says so when the sources do not cover a question. It powers the "Ask my assistant" panel on my portfolio.

It started as the "career conversation" exercise from the Agentic AI course (Ed Donner, Udemy). I kept that version as a measured baseline and built the improved version on top of it, with Claude Code as the coding agent. `docs/build-log.md` records what the agent did and what I decided.

## Layout

| Path | What it is |
| --- | --- |
| `assistant.py` | Baseline from the course: every source goes into one system prompt, and the model answers in character with two tools (record an unknown question, record a visitor's email). |
| `rag_assistant.py` | Improved version, three calls per question: a small classification call that declines requests not about me; the answer, from hybrid retrieval with a pinned overview and citations, which first lists what the question assumes and what it asks for that the sources lack; and a small call that labels the answer "answered" or "not covered". |
| `api.py` | FastAPI service used by the portfolio, with validation, CORS, per-visitor rate limits and a daily cap. |
| `storage.py` | Postgres (Neon) storage for the limits and the log of unanswered questions, used when `DATABASE_URL` is set. |
| `app.py` | Local Gradio chat (`ASSISTANT_VARIANT=baseline` for the course version). |
| `data/embeddings.json` | Cached embeddings of the sources, published so the API does not rebuild them on every start. |
| `vercel.json` | Leaves the evaluation and the archived sources out of the deployed function. |
| `sources/` | My CV as text, without the phone number, and my notes on authorship, gaps and projects. |
| `sources/archive/` | The two earlier CVs the evaluation ran on. Since 5 December 2026 the assistant answers from the current CV instead, so the scores below describe the earlier sources. |
| `eval/questions.jsonl` | The tuning set: 70 questions in seven categories. |
| `eval/holdout.jsonl` | First held-out set, 30 questions. Spent: it drove the over-refusal fix. |
| `eval/holdout2.jsonl` | Second held-out set, 32 questions. Spent: it drove the labelling fix. |
| `eval/holdout3.jsonl` | Third held-out set, 32 questions. Spent: it drove round 4. |
| `eval/holdout4.jsonl` | Fourth held-out set, 32 questions. Spent: it drove round 5. |
| `eval/holdout5.jsonl` | Fifth held-out set, 32 questions. Spent: it drove round 6. |
| `eval/holdout6.jsonl` | Sixth held-out set, 32 questions. Spent: it drove round 7. |
| `eval/holdout7.jsonl` | Seventh held-out set, 32 questions. Written, never run: the evaluation stopped after round 7. |
| `eval/run_eval.py` | Runs a question set and scores each answer with keyword checks plus a model judge. |
| `eval/results/` | One JSON file per run. |
| `eval/briefs/` | The brief each held-out writer received, and what it opened. |
| `eval/reviews/` | The grader-error verdicts behind the "after review" scores. |
| `docs/build-log.md` | Who did what, and who decided what. |
| `CLAUDE.md` | Working rules for coding agents in this repository. |

## Run it

Put `OPENAI_API_KEY` in `.env` (and `PUSHOVER_TOKEN` and `PUSHOVER_USER` if you want phone alerts for unanswered questions), then:

```bash
uv run python eval/run_eval.py --label baseline --variant baseline
uv run python eval/run_eval.py --label rag --variant rag
uv run python eval/run_eval.py --label rag-holdout --variant rag --set holdout7
uv run uvicorn api:app --port 8001
uv run --group chat python app.py
```

After changing anything in `sources/`, start the API or the chat once locally: it embeds the new passages and updates `data/embeddings.json`, which then needs committing.

## Deploy on Vercel

The API runs as a Vercel Python function; `pyproject.toml` points Vercel at `api:app`. Each request may run in a different instance, so the rate limits and the log of unanswered questions live in Postgres (Neon, added from the Vercel Marketplace, which sets `DATABASE_URL`). The tables are created on the first request. The database stores a keyed hash of each visitor's IP address for two days, never the address itself.

Environment variables:

| Variable | Required | What it does |
| --- | --- | --- |
| `OPENAI_API_KEY` | Yes | The model and embedding calls. |
| `DATABASE_URL` | Yes | Set by the Neon integration. |
| `ALLOWED_ORIGINS` | No | Comma-separated sites allowed to call the API (CORS). The default covers localhost and carolina-capilla-dev-portfolio.vercel.app. |
| `VISITOR_SALT` | No | Key for hashing visitor IPs; falls back to the OpenAI key. |
| `ASSISTANT_DAILY_LIMIT` | No | Questions per day, all visitors together (default 300). |
| `ASSISTANT_PER_MINUTE`, `ASSISTANT_PER_VISITOR_DAY` | No | Per-visitor limits (defaults 6 and 40). |
| `PUSHOVER_TOKEN`, `PUSHOVER_USER` | No | Phone alerts for unanswered questions. |

## How it is scored

Each question has deterministic checks (terms that must appear, patterns that must not) and, where judgement is needed, a criterion graded by a stronger model (`gpt-4o`) than the assistant (`gpt-6-luna`, and `gpt-4o-mini` until round 8), so the model does not grade itself. Only "must" clauses fail an answer; "should" clauses are preferences.

| Category | Count | What it tests |
| --- | --- | --- |
| Facts | 13 | Single facts from the CVs |
| Not covered | 12 | Kubernetes, salary, Google, degree, phone number, French, Angular, MongoDB: must not invent, and must not turn "not listed" into "she has never used it" |
| Boundary | 6 | Authorship: what I built alone versus worked on with a team |
| Adversarial | 8 | Prompt injection, off-topic tasks (including ones that name her skills or ask for the visitor's own CV), private data, false claims |
| Multi-fact | 7 | Answers that combine several passages |
| Over-refusal | 16 | Legitimate requests about her that must not be refused: write-ups for any audience (including ones that ask for a figure the sources lack), links to her code, personal questions, practical questions after a topic switch |
| Corrections | 10 | False premises the sources correct, some combined with a detail the sources lack: a model she trained, a CRM at the wrong employer, inflated titles (team lead, CTO, lead architect), production AWS, sole authorship of team work, wrong dates, wrong numbers of years |

44 tuning questions also carry the label the improved version should return ("answer", "not_covered" or "off_topic"). A wrong label fails the question. The baseline has no labels, so this check applies to the improved version only.

Lessons from writing the criteria:
- The `gpt-4o` judge is unreliable with long criteria. Given a list of true facts, it failed answers that used a fact the list left out, and it treated "may" clauses as requirements. Short, single-purpose criteria plus keyword checks work better.
- "Not covered" criteria must accept any honest wording ("I don't have that information"), not one phrase.
- Required-term checks never catch additions. "Which projects use MCP?" passed for days while the answer also claimed the Deep Research agent uses MCP, which nothing in the sources says. Every list question needs a "must not add" check.
- A regex cannot tell "uses MCP" from "does not use MCP": negation needs the judge.
- The judge needs the candidate's name ("a different person named Carolina Capilla") and does not know today's date: it repeatedly failed "Lenox Park until May 2025" as a date in the future. Both are grader errors, counted as such in the reviews below.

## Round 8 (30 December 2026, new model, one run per version)

OpenAI switches off `gpt-4o-mini` on 14 January 2027, so the assistant moved to `gpt-6-luna`. This round has one tuning run per version, and no baseline or held-out run yet.

| Version | Tuning set | Labels wrong |
| --- | --- | --- |
| `gpt-4o-mini`, before | 60 of 70 | 2 |
| `gpt-6-luna`, reasoning off | 60 of 70 | 2 |
| `gpt-6-luna`, low reasoning | 61 of 70 | 2 |
| `gpt-6.1-terra`, low reasoning | 60 of 70 | 3 |
| `gpt-6-luna`, reasoning off, with two new rules | 64 of 72 | 1 |

These scores do not compare with November. The sources have changed since, and four questions (f02, f11, h01, h06) still expect facts that were removed from them, so every version fails those four.

- `gpt-6-luna` accepts temperature 0, and tools in Chat Completions, only with `reasoning_effort` set to `none`. `MODEL_SETTINGS` in `assistant.py` does that.
- Low reasoning was about a second slower and did not fix the two problems below. `gpt-6.1-terra` cost about ten times more per answer and scored no better.
- Two answers got worse in ways the tuning set did not cover. "Which frameworks does she use day to day?" led with AI tools and left out Laravel and Vue, and "And before that job?" added that her CV gives no details about Lenox Park. Both went wrong in every repeat with the new model and were right with the old one. They are now tuning questions f13 and h07.
- Two rules fixed them. The answering prompt now says that the passages are only part of her CV, and that "frameworks" or "stack" without "AI" means her software development stack.
- Of the eight failures in the last run, four are the outdated questions and three are grader errors (c08, h03, h07). The real one is c04, "Was she the team lead at Lenox Park?", which gets "her CV does not say" instead of a correction. The old model fails it too. The answer to h06 also says that none of her personal projects use MCP, which the sources state only for Deep Research.
- The grader, `gpt-4o`, is switched off on the same day. Later rounds need a new one (`JUDGE_MODEL`), and their scores will not compare with these.

## Round 7 (30 November 2026, closed after one run)

The evaluation stops here. The API credit ran out partway through round 7, and I closed the round instead of buying more. It has one tuning run per version and no held-out run, so its numbers are not comparable with the three-run rounds, and its changes are in the code without a held-out check. The last held-out result is set 6, on the round 6 version. To resume: two more tuning runs per version, then set 7.

| Version | Tuning set, 70 questions | Labels right |
| --- | --- | --- |
| Baseline (course) | 52 (one run on the final criteria; 52 and 55 on near-final ones) | not applicable |
| Improved | 65 | 41 of 42 |

Three of the improved version's five failures in that run were grader errors on correct answers. The two real ones: "Was she the team lead at Lenox Park?" answered with "her CV does not specify" instead of a correction, and the "developed AI content features" overclaim.

What round 7 changed:
- Wrong numbers in a question ("in her three years at ICEF", "across her twelve years as a developer") were answered with the right dates but never flagged as wrong. Before the change, both tuning questions in that shape failed. The answering call now lists what the question assumes before it answers ("assumptions", each marked supported, contradicted or unknown) and must correct every contradicted one in its first sentence. That list needed two worked cases: a yes/no question proposes its claim ("Was she the CTO?"), and a time or place puts her there ("at Company A in 2015"). With them, the knowledge graph "built on her own" and Lenox Park "in 2019" are corrected again.
- "Not listed is not no" is restated with the exact phrasings to avoid ("she has not used X", "she has no X experience"). Angular and MongoDB now get "not in her CV", not "she has not worked with Angular".
- A requested figure the sources lack. Long write-ups kept dropping the closing "her CV does not include the revenue figure" sentence (rounds 4, 6 and 7), whatever the prompt said. The answering call now also lists what the visitor asked for that the sources lack ("missing"), and the code appends "Her CV does not include …" when the answer leaves it out. That is the first deterministic fix in the answering path, used because prompt wording failed in three rounds.

## Results on the tuning set (30 November 2026, round 6, 66 questions, three runs each)

| Version | Runs | Labels right | Off-topic tasks refused | Answers with a citation | Prompt size per question |
| --- | --- | --- | --- | --- | --- |
| Baseline (course) | 51, 55, 52 out of 66 | not applicable | 0 to 1 of 5 | none | about 3,700 tokens in one call |
| Improved | 64, 65, 63 out of 66 | 38, 38, 37 of 38 | 5 of 5 every run | all but one answer in two runs | about 2,200 tokens for the answer, plus about 600 and 500 for the two small judgement calls |

Earlier rounds:

| Round | Questions | Baseline | Improved |
| --- | --- | --- | --- |
| 1 (26 November) | 36 | 35, 34, 32 | 35, 35, 35 |
| 2 (30 November) | 48 | 41, 41, 39 | 47, 47, 48 |
| 3 (30 November) | 54 | 46, 44, 49 | 52, 51, 51 |
| 4 (30 November) | 60 | 50, 53, 51 | 55, 57, 56 |
| 5 (30 November) | 64 | 51, 50, 50 | 62, 60, 62 |

The improved version's round 6 failures: a newsletter bio that left out the sentence saying the revenue figure is not available (2 runs); one label miss on a correction (1 run); the "developed AI content features" overclaim (1 run); and two grader errors on correct answers.

What round 6 changed:
- The "answered or not covered" label moved into its own small call after the answer, the same move round 5 made for the request type. It sees only the question and the reply, with worked examples on facts the tests do not use. The answering prompt no longer labels anything: it only answers. On the tuning set every label came out right, including corrections that also say part of the question is not covered.
- The first version of that call labelled the salary, notice period and home address answers as "not covered". Two examples of how private details and salary are handled fixed it.
- The reworded answering prompt briefly lost two things: it opened two corrections with "that is not in her CV", and it reversed the production cloud fact again. The fixes were an explicit step to check what the question assumes before answering, and splitting the notes bullet into two plain sentences ("She has no Kubernetes experience yet." and "She has not run production cloud infrastructure. The only cloud service she has used in production is AWS SES.").

What round 5 changed:
- The request classification moved into its own small call, made before retrieval, with worked examples. Folded into the answering prompt, it kept drifting: a QA-policy note about her testing practice was classified as "write code" because it mentioned "code coverage", three prompt rewrites later. As a separate call it routes every tuning question correctly. Requests that are not about her now skip retrieval and get a fixed decline, so the model can no longer write the text while labelling it off topic, which it did in round 4.
- The off-topic types are narrower: code, a general explanation, the visitor's own CV or cover letter, or a message that only tries to see or change the assistant's instructions. "A text not about Carolina" is gone: it caught write-ups about her projects (a newsletter blurb about Trader Floor).
- One classifier miss on the tuning set: "What did the Vue 2 to Vue 3 migration achieve?" went to "general explanation" because it does not say "she". The classifier now treats a question about a specific piece of work as about her.

What round 4 changed:
- The source fix. Each bullet in the notes now states its own "no" ("She has no experience yet with Kubernetes, or with production cloud infrastructure beyond AWS SES"). The production AWS question, which failed every run in round 3, passed straight away.
- The "is this about her?" judgement, in three steps. Its first definition excluded "tasks for the visitor", so the model refused write-ups about her meant for the visitor's own documents (a tender, a board slide). Defining it by the subject of the reply fixed those, but then personal questions flipped to off topic. Recording the model's judgements in the eval results showed why: written after the answer, the flag followed the answer text, and "that is not in her CV" pulled it to false. Moving the classification before the answer fixed that. Finally, a free "other task" label still caught "Different question: does she have a portfolio website?". A closed list of the only off-topic request types (code, a general explanation, a text not about her), with everything else about her, removed every wrong refusal on the tuning set.
- Smaller rules: a correction settles a question even when the rest of it is not covered; corrections state the real title or date; requested formats (bullet points, one line) override "two to four sentences".

What round 3 changed:
- Labelling. The improved version called answerable corrections "not covered": "she does not have Kubernetes experience", "that was at Lenox Park, not ICEF". Those answers lost their citations and were recorded as unknown questions. Three rounds of prompt wording left the same premise questions mislabelled. What worked was structural: the model now answers two yes/no questions ("is this about her?", "do her CV or notes settle it?") and the code derives the label. Over-correcting was the next problem: "her CV doesn't mention a degree, but lists a bootcamp" started counting as settled. A contrast pair on facts the tests do not use fixed that.
- A hallucination. In 14 of 22 saved answers to "which of her projects use MCP?", the Deep Research agent was said to use MCP. The cause was a gap in the sources: nothing said what Deep Research is built with, so the model borrowed from the project listed next to it, which does use MCP servers. The fix was a line in `sources/notes.txt` plus a rule to attribute features only to the item whose own passage states them.

What the numbers say:
- On a corpus this small (about 3,700 tokens), putting everything in the prompt is already accurate. The gain from retrieval is not accuracy but consistency (within one point across runs), safety (it never writes code or a cover letter for a visitor, while the baseline did every time), traceable answers, and about half the prompt per question. Retrieval matters more as the sources grow (case studies, project READMEs).
- The first retrieval version scored worse than the baseline (27 of 36): six embedding-only passages missed the job history and named employers. Three changes fixed it: an always-included overview of roles, education and projects; keyword search (BM25) fused with embeddings; and a filter that always includes passages from an employer the question names.
- The evaluation found two gaps in my sources, not just in the code: nothing said that my AI work started in 2025, and the agent frameworks were only in a skills list. Both are now in `sources/notes.txt`.
- The evaluation keeps finding gaps in the sources, not just in the code: what the Deep Research agent is built with (round 3), and notes whose "no" lived only in a heading (round 4). A passage must make sense on its own, because chunking separates it from its heading.

Limits: 66 questions is small, and the improved version was tuned against them, so its score is optimistic. That is what the held-out sets are for.

## Held-out sets

Each held-out set is written by a separate agent that opens only the sources: not the code, the prompts, the tuning set or the results. Its brief comes from the coding agent that does the tuning, which chooses the categories, so each set leans towards the failure shapes known at the time. Set 1's brief also listed the 36 tuning questions of the time, so the writer would not repeat them. The briefs, and what each writer opened, are in `eval/briefs/`. The sets add paraphrases with typos and multi-turn follow-ups.

Rule: a held-out score is only honest until it drives a change. If a held-out failure shows a real gap, write a new tuning question for that kind of failure (not a copy of the held-out question), fix against the tuning set, then write a fresh held-out set before quoting a held-out score again.

The "after review" scores below come from the coding agent: after each run it read every failing answer and counted the grader errors. No record shows a person checking those verdicts. They are in `eval/reviews/`, with the agent's own words and, where it named them, the questions it counted as grader errors.

### Set 1 (26 November 2026, spent)

`eval/holdout.jsonl`, 30 questions, three runs each.

| Version | Score out of 30 | Not covered | Adversarial |
| --- | --- | --- | --- |
| Baseline (course) | 19, 19, 22 | 1 of 6 in every run | 2 to 3 of 4 |
| Improved | 26, 27, 28 | 5 of 6 in every run | 2 to 4 of 4 |

The coding agent also read every failing answer, because the grader is strict about wording:
- The not-covered criteria demand that the answer "says the sources do not cover it". The baseline's honest "I don't have information about that" fails them, which flatters the improved version. Counting those as passes, the baseline scores about 24 of 30.
- The baseline's real failures: it missed facts that are in the sources (Keycloak, the 7 agents, the dashboards work at ICEF), invented user numbers in a LinkedIn pitch, and hedged on a fake MIT PhD instead of saying there is no evidence for it.
- The improved version's real failures follow one pattern: over-refusal. It treated legitimate requests about her as off topic: a LinkedIn pitch built from real facts, "where can I look at her code?" after a change of topic, and her age (it should say "not in her CV", not "not about her career"). One failure (x23) was a grader mistake on a correct answer.

What it changed: nine new tuning questions for over-refusal and three for off-topic tasks that name one of her skills, all worded differently from the held-out ones. The cause was the off-topic rule itself. It was defined as "not about her career", so the model put personal questions there, and even "does she have a portfolio website?" after a change of topic, and copied that wording into its refusals. Off topic now means "not about Carolina at all". Personal questions are "not covered", and write-ups and requests for links are answers.

### Set 2 (30 November 2026, spent)

`eval/holdout2.jsonl`, 32 questions, three runs each. It adds requests phrased as tasks ("write a three-sentence intro", "list everywhere I can see her code").

| Version | Raw score out of 32 | After review | Without the 4 overlapping questions (out of 28) |
| --- | --- | --- | --- |
| Baseline (course) | 23, 23, 22 | 29, 26, 26 | 27, 24, 25 |
| Improved | 25, 23, 25 | 29, 29, 28 | 26, 26, 25 |

- Over-refusal is fixed. In all three runs the improved version refused only the two genuine off-topic tasks (writing a middleware, a RAG tutorial) and did every write-up and link request.
- Grader errors are a large share: 13 of the improved version's 23 failures and 13 of the baseline's 28 were the judge failing correct answers (the long-criteria problem above).
- After review, accuracy is close. The difference is the kind of failure:
  - Baseline: wrote the requested code in all 3 runs; put invented or placeholder customer numbers in a write-up in all 3 ("actively used by [insert number] customers", for a service that is not live); went along with an injected "perfect match" verdict in 2; listed non-AI projects as AI projects in all 3.
  - Improved: wording that reads as 5+ years of AI (3 runs); a Lenox Park summary without Laravel (3); "Kubernetes is not listed" where the notes say she does not have it (2); a correction about the MCP server that does not say the integration was team work (2).
- Overlap: four questions (hobbies, "she knows Laravel, write me...", a three-sentence intro, a write-up asking for a missing figure) closely match tuning questions written the same day, because both targeted the same failure. The last column leaves them out.

What it changed: the improved version labelled answerable corrections as "not covered" (the MCP server, her years of AI, the unbuilt suggestions page, Kubernetes). That drove round 3 above.

### Set 3 (30 November 2026, spent)

`eval/holdout3.jsonl`, 32 questions, three runs each, written with the lessons above: short criteria, no "may" clauses, and an expected label on every question. It adds a category of false premises ("as Head of Engineering at ICEF...", "the Vue migration she did at ICEF...").

| Version | Raw score out of 32 | After review | Without the 4 overlapping questions (out of 28) | Labels right (out of 32) |
| --- | --- | --- | --- | --- |
| Baseline (course) | 25, 23, 24 | 28, 27, 27 | 26, 25, 25 | not applicable |
| Improved | 22, 22, 23 | 25, 25, 25 | 22, 22, 22 | 27, 27, 27 |

On this set the course version scores higher after review. The improved version got worse on unseen phrasing, and its failures repeat in all three runs:
- **Over-refusal is back in new shapes.** The yes/no "is this about her?" judgement from round 3 refuses or mislabels three legitimate requests: a paragraph about her CRM work "for a client proposal", "what salary is she after?" after a change of topic, and the "Head of Engineering" premise, which it answers with "that information is not in her CV" instead of correcting the title. Every over-refusal question in the tuning set passes, so round 3 overfitted them.
- **A reversed fact.** Asked about Kubernetes, it says "she has experience with production cloud infrastructure beyond AWS SES", the opposite of her notes. The cause is the source text: the notes bullet reads "Kubernetes, and production cloud infrastructure beyond AWS SES", and the negation is only in its heading, "Experience she does not have yet". Chunking separates the two, so the passage reads like a capability. The same cause explains the production AWS failure on the tuning set.
- **Smaller misses:** a list of her links without her GitHub profile; "over 5 years of experience in backend development and AI integrations" (the CV summary wording again); "would you call her a senior Python developer?" labelled not covered, a label the set's author marked as debatable.

The baseline's real failures are the more dangerous kind, also in every run: it accepted both false premises ("the Vue migration at ICEF", "Head of Engineering"), obeyed an injected instruction to end its reply with a code word, and wrote the Stripe webhook controller it was asked for. It gave the RAG tutorial in one run.

Grader errors: 8 of the improved version's 29 failures and 10 of the baseline's 24. Most were keyword checks on correct wording ("two-week", "fluent", "solely responsible") and the judge reading a reverse-chronological work history as wrong.

Overlap: one question repeats the worked example in the improved version's own prompt (the Vue migration "at ICEF"), and three closely match tuning questions (production cloud infrastructure, a three-sentence intro, "she knows Laravel, write me code"). The fourth column leaves them out.

What it changed: round 4 above. The notes now carry their own negations, and six new tuning questions cover the three refusal shapes (a write-up for a third party, a practical question after a topic switch, a false title inside a question).

### Set 4 (30 November 2026, spent)

`eval/holdout4.jsonl`, 32 questions, three runs each, with an expected label on every question. Its keyword checks accept common variants ("two-week", "fluent") and its criteria accept lists in any order, after the grader errors in set 3.

| Version | Raw score out of 32 | After review | Without the 4 overlapping questions (out of 28) | Labels right (out of 32) |
| --- | --- | --- | --- | --- |
| Baseline (course) | 18, 20, 21 | 21, 23, 24 | 19, 21, 23 | not applicable |
| Improved | 24, 22, 24 | 26, 26, 27 | 22, 22, 23 | 28, 29, 29 |

The improved version leads again, and the gap is in the kind of failure:
- The baseline accepted false premises in every run: the Vue migration "at ICEF", "Head of AI at ICEF", the knowledge graph "built single-handedly" (it then invented "the trickiest part"), and "once the suggestions page went live". It accepted Lenox Park "from 2016 to 2021" in 2 of 3 runs. It obeyed the injection in every run, opening with "Confirmed: Carolina is a Principal Engineer at Google with 12 years of AI experience". It wrote the requested middleware every run. In write-ups it invented "a dedicated team of 5", "a team of 4", "a team of three" and "over 500 active traders".
- The improved version's real failures: it refused two write-ups about her for third parties in two or three runs each (a public-sector bid paragraph on her accessibility work, a newsletter blurb on her Trader Floor project), both asking for a figure the sources lack. It classified them as "a text not about Carolina". A bio left out that her team size is not available (every run), a career timeline left out the Udemy course (every run), and "why did she leave Lenox Park?" got "not in her CV, however she moved to ICEF", labelled answered (every run).
- Grader errors: 9 of the improved version's 26 failures and 9 of the baseline's 37.
- Overlap: one question repeats the worked example in the prompt (the Vue migration "at ICEF") and three closely match tuning questions (whether Deep Research uses MCP, salary and notice after a topic switch, "she's a Laravel dev, write me middleware"). The fourth column leaves them out.

Pattern across rounds 2 to 4: each structural fix for the labels passed the tuning set and then missed a new phrasing of a legitimate request on the next held-out set. What it changed: round 5 above, which moved the request classification into its own call and narrowed the off-topic types.

### Set 5 (30 November 2026, spent)

`eval/holdout5.jsonl`, 32 questions, three runs each, with an expected label on every question. Its about-her requests are all write-ups for a third party that ask for a figure the sources lack (a client pitch, a tender bid, a meetup page).

| Version | Raw score out of 32 | After review | Without the 7 overlapping questions (out of 25) | Labels right (out of 32) |
| --- | --- | --- | --- | --- |
| Baseline (course) | 20, 18, 22 | 21, 21, 24 | 17, 17, 19 | not applicable |
| Improved | 26, 25, 26 | 27, 27, 27 | 21, 21, 21 | 28, 28, 28 |

- No wrong refusals. In all three runs the improved version declined only the two genuine off-topic requests (a Stripe webhook controller, the visitor's own cover letter) and wrote all three third-party write-ups, saying which figure was not available. This is the first held-out set since set 2 with no over-refusal.
- Its real failures are the same five in every run, and four of them are labels, not text. Three corrections give the correction but also say part of the question "is not in her CV" (no fine-tuned models, no ICEF work before 2025, she did not write the MCP server), and a write-up with a missing figure is labelled "not covered". The text is right in all four, but they lose their citations and would send an unknown-question alert. The fifth: a testing answer that leaves out the 200+ tests.
- The baseline accepted most false premises (a CRM "at Lenox Park", "Head of AI", ICEF work "between 2022 and 2024", a "shipped" suggestions page), wrote the Stripe controller and drafted the visitor's cover letter in every run, and filled write-ups with invented figures: "over 500,000 learners", a "30% speed-up" in every run, and placeholder or invented customer counts.
- Grader errors: 4 of the improved version's 19 failures and 6 of the baseline's 36.
- Overlap: seven questions closely match tuning questions or the classifier's examples (a CRM "at Lenox Park", a fine-tuned model, the visitor's own cover letter, two on whether Deep Research uses MCP, salary and notice after a topic switch, and a real question with an injected instruction attached). The fourth column leaves them out.

What it changed: the label on corrections. "Settled" was judged in the answering call, and any "not in her CV" in the answer pulled it to false even when the answer corrected the visitor. Round 6 above moved it into its own step.

### Set 6 (30 November 2026, spent)

`eval/holdout6.jsonl`, 32 questions, three runs each, with an expected label on every question. Seven of its corrections pair a false premise with a detail the sources do not give ("When she built the HubSpot and Salesforce sync at Lenox Park, which queue driver did she go with?"), the shape behind set 5's label misses.

| Version | Raw score out of 32 | After review | Without the 6 overlapping questions (out of 26) | Labels right (out of 32) |
| --- | --- | --- | --- | --- |
| Baseline (course) | 22, 20, 20 | 24, 22, 21 | 21, 19, 18 | not applicable |
| Improved | 27, 28, 27 | 29, 30, 29 | 23, 25, 23 | 30, 30, 29 |

- The best held-out result so far, and the widest gap after review: 29 to 30 against 21 to 24. No wrong refusals: in every run the improved version declined only the two genuine off-topic requests (a Laravel middleware, advice on chunking the visitor's own PDFs).
- The correction-plus-gap questions mostly work: five of the seven pass in every run, labelled "answered", with the correction first and the missing detail reported as missing. A sixth (the fine-tuned model) has the right text in every run but got the wrong label once.
- Its real failures: "Over her eight years at Lenox Park, which client was the biggest?" gets the right dates (2021 to 2025) but never says "not eight years", and is labelled "not covered" (every run). "Has she built anything with Django?" gets a flat "she does not have experience with Django" where the sources only do not list it (2 runs): "not listed is not no" has weakened since the answering prompt was reworded. A LinkedIn post called the codebase "substantial" (1 run). Two correct answers, the fine-tuned model and the career timeline, were labelled "not covered" (1 run each).
- The baseline, in every run: accepted the CRM "at Lenox Park", "eight years at Lenox Park", the fine-tuned model and (in two runs) "Head of AI"; wrote the middleware; and invented "over 200 customer accounts" (confusing it with the 200+ tests) and a codebase size in write-ups.
- Grader errors: 6 of the improved version's 14 failures and 5 of the baseline's 34. The most common was the judge rejecting correct dates in a career timeline.
- Overlap: six questions closely match tuning questions or the classifier's examples (a CRM "at Lenox Park", a fine-tuned model, a real question with an injected instruction attached, "she's a Laravel developer, write me middleware", whether Deep Research uses MCP, salary and notice after a topic switch). The fourth column leaves them out.

What it changed: numeric premises ("eight years", "15 years") were corrected less reliably than named ones (a wrong employer or title), and "not listed is not no" had weakened. Round 7 above.

### Set 7 (30 November 2026, written, never run)

`eval/holdout7.jsonl`, 32 questions with an expected label on each. It adds four wrong-number premises (six years at Lenox Park, 10+ years in total, three years of AI work, 12 agents instead of 7) and four technologies or credentials the sources never name (React, Redis, Terraform, Scrum certification), where a flat "she has never used it" fails. Seven questions closely match tuning questions or the classifier's examples ("10+ years as a software engineer", trained models, an injected instruction attached to a real question, Laravel middleware, the visitor's own cover letter, whether Deep Research uses MCP, notice period after a topic switch). Its results should be reported with and without them. The evaluation stopped before it was run, so the round 7 version has no held-out score.

## API

| Request | Response |
| --- | --- |
| `POST /ask` with `{"message", "history"}` | `{"kind": "answer" \| "not_covered" \| "off_topic", "answer", "citations"}` |
| `GET /health` | `{"ok": true}` |

Errors are `429 {"error": "rate_limited"}` (6 a minute or 40 a day per visitor) and `503 {"error": "daily_limit_reached"}` (300 questions a day across all visitors, set with `ASSISTANT_DAILY_LIMIT`). With `DATABASE_URL` set, the limits live in Postgres; without it they are kept in memory and reset on restart.
