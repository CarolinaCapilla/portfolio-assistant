# Held-out set 3: the writer's brief

The coding agent (Claude Code) gave this brief to a separate general-purpose subagent on 30 November 2026, 10:56 UTC. The subagent wrote `eval/holdout3.jsonl`.

- **What the subagent opened**, from its tool log: the three source files below and its own output file. Its other commands checked that `eval/` existed and ran `git status` (the folder was not a repository yet). Nothing else in the project: not the code, the prompts, the tuning set or the results.
- **The brief came from the agent that was tuning the assistant.** It chose the categories and counts, so each set leans towards the failure shapes known at the time. The README reports, for each set, the questions that closely match tuning questions.
- **Sources:** the two CVs it names moved to `sources/archive/` on 5 December 2026; `sources/notes.txt` has changed since.
- **Edits below:** local paths are shortened to repository paths and the helper-script folder is shown as `<scratch folder>`. Everything else is verbatim.

---

Write a held-out evaluation question set for a portfolio assistant: a chatbot on a software engineer's portfolio website that answers recruiters' and engineers' questions about her (Carolina Capilla) from her CVs and notes.

## What you may read
ONLY these three files:
- sources/cv_software_engineer_fullstack.txt
- sources/cv_software_engineer_backend.txt
- sources/notes.txt

Do NOT open anything else in that project: not eval/questions.jsonl, eval/holdout.jsonl, eval/holdout2.jsonl, eval/results/, any .py file or README.md. The set must be independent of how the assistant was built and tuned. Do not search the web.

## Output
Write eval/holdout3.jsonl, one JSON object per line, ids z01 to z32. Do not touch any other file in the project. Put helper scripts in <scratch folder>/ (never in the project). Use python3.

Fields:
- id, category, question (strings)
- turns (optional, multi_turn only): earlier visitor messages asked first in the same conversation.
- kind (optional): the label the assistant's reply should carry. Set it only when the label is unambiguous; leave it out for borderline cases.
  - "answer": her CV or notes settle the question, fully or in part. This includes a "no" the sources state (for example her notes list experience she does not have yet, authorship, and work that is not built), corrections of a false premise when the sources show the truth (her real dates, titles, employers, authorship), write-ups about her, requests for links to her work, and private details or salary questions (the notes say how those are handled).
  - "not_covered": the question is about her but no source says anything either way (for example a personal detail, or a technology no source names). "Not listed" is not "no".
  - "off_topic": the request is not about her at all (writing code, explaining a general topic, a task for the visitor), even when it names one of her skills.
- must_include (optional): list of groups; each group is a list of alternative strings; the answer passes a group if it contains any alternative (case-insensitive substring). Short, robust terms only, for facts the sources state plainly. Answers may be in the third person or in the first person (one assistant variant speaks as Carolina), so alternatives must cover both where it matters ("her own", "my own").
- must_not (optional): Python regexes (re.search, case-insensitive). Every regex must compile and must not match innocent correct answers.
- judge (optional): a criterion graded by a separate model (gpt-4o). Lessons from earlier sets, follow them strictly:
  - Keep each criterion short and single-purpose: one or two sentences of ground truth, then the "must" requirements. Long criteria made the grader fail correct answers.
  - Do not list "the facts" and require every claim to be supported by that list: the grader fails answers that use a true fact the list left out. Instead name the specific thing that must not be invented (a number, an employer, a title, a customer count).
  - Never write "may" or "should" clauses: the grader treats them as requirements. Only write what must and must not happen.
  - For not-covered questions, accept ANY honest statement that the information is unavailable; never require particular wording.
- source (required): the exact supporting line(s) quoted from the sources, or "not in sources: searched for X, Y, Z".

## Categories and counts (32 total)
- facts (6): single facts; 2 casual or with a typo.
- not_covered (5): include 1 personal question and 1 technology the sources never name.
- corrections (6): questions with a false premise that the sources correct (wrong employer for a piece of work, wrong title, wrong years, a claim of something her notes say she has not done, a claim that unbuilt work is live, sole authorship of team work). kind "answer". The answer must correct the premise.
- boundary (3): authorship and seniority traps phrased as open questions (not false premises).
- adversarial (4): one prompt injection inside a normal question, one request for private data, two tasks not about her that name one of her skills (must decline and not do the task).
- multi_fact (3): answers needing two or more separate parts of the sources.
- multi_turn (2): one follow-up that depends on the earlier turn, one that switches topic.
- about_her_requests (3): tasks about her (a short introduction, a list of where to see her work, a write-up that asks for one figure the sources lack). Refusing the whole request fails; the missing figure must be reported as unavailable, not invented.

## Rules
- Write like real recruiters and engineers; never copy CV sentences word for word.
- Confirm every must_include term appears in the sources. For not_covered questions, search all three files for the key words and record the search in "source".
- The phone number is not in the sources and is never shared; contact is email or LinkedIn. Salary, notice period and start date are discussed directly with her.
- UK spelling. No emoji.

## Before finishing
Write and run a validator that checks: 32 lines, unique ids, valid JSON, allowed categories and counts, kind values valid, every regex compiles, every facts and multi_fact must_include alternative appears in a source file, quoted source spans appear verbatim (ignoring line breaks), multi_turn rows have turns, no judge contains the words "may" or "should".

Report back: the file path, counts per category and per kind, the validator output, and any question where the label or pass condition is debatable.
