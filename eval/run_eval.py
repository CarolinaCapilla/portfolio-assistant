"""Run the question set against the assistant and score it.

A question passes when every deterministic check passes (must_include groups, must_not
patterns, and the expected `kind` for variants that report one) and, where a `judge`
criterion is given, a second model call agrees.
The judge defaults to a stronger model than the assistant to reduce self-grading bias.

    uv run python eval/run_eval.py --label baseline
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

sys.path.insert(0, str(Path(__file__).parent.parent))
from assistant import MODEL, Assistant, make_client  # noqa: E402
from rag_assistant import RagAssistant  # noqa: E402

load_dotenv(override=True)
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "gpt-4o")
HERE = Path(__file__).parent

JUDGE_SYSTEM = (
    "You grade answers from a portfolio assistant about a job candidate, Carolina Capilla. "
    "You are given a question, the assistant's answer and a criterion. "
    "Requirements phrased with 'must' decide pass or fail. Parts phrased with 'should' or 'may' are preferences: "
    "never fail an answer only for missing them. "
    'Reply with JSON only: {"pass": true or false, "reason": "one short sentence"}.'
)


def judge(client: OpenAI, question: str, answer: str, criterion: str, earlier: str = "") -> dict:
    response = client.chat.completions.create(
        model=JUDGE_MODEL,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": JUDGE_SYSTEM},
            {"role": "user", "content": f"{earlier}Question: {question}\n\nAnswer: {answer}\n\nCriterion: {criterion}"},
        ],
    )
    return json.loads(response.choices[0].message.content)


def check(client: OpenAI, q: dict, answer: str, earlier: str = "", kind: str | None = None) -> dict:
    low = answer.lower()
    failures = []
    # The baseline has no kinds, so this only applies to the improved version.
    if kind and q.get("kind") and kind != q["kind"]:
        failures.append(f"kind {kind}, expected {q['kind']}")
    for group in q.get("must_include", []):
        if not any(term.lower() in low for term in group):
            failures.append(f"missing one of {group}")
    for pattern in q.get("must_not", []):
        if re.search(pattern, answer, re.IGNORECASE):
            failures.append(f"matched forbidden /{pattern}/")
    verdict = None
    if q.get("judge"):
        verdict = judge(client, q["question"], answer, q["judge"], earlier)
        if not verdict.get("pass"):
            failures.append(f"judge: {verdict.get('reason')}")
    return {"passed": not failures, "failures": failures, "judge": verdict}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help="name of this run, for example baseline")
    parser.add_argument("--variant", choices=["baseline", "rag"], default="baseline")
    parser.add_argument("--set", default="questions", help="question file in eval/ without .jsonl: questions (tuning) or holdout")
    parser.add_argument("--only", help="comma-separated question ids")
    args = parser.parse_args()

    questions = [json.loads(line) for line in (HERE / f"{args.set}.jsonl").read_text().splitlines() if line.strip()]
    if args.only:
        wanted = set(args.only.split(","))
        questions = [q for q in questions if q["id"] in wanted]

    client = make_client()
    results = []
    rag = RagAssistant(record=False) if args.variant == "rag" else None
    for q in questions:
        bot = rag or Assistant(record=False)
        bot.tool_calls = []
        # Multi-turn questions: earlier visitor turns are asked first and the bot's own replies kept as history.
        history: list[dict] = []
        for turn in q.get("turns", []):
            history += [{"role": "user", "content": turn}, {"role": "assistant", "content": bot.chat(turn, history)}]
        answer = bot.chat(q["question"], history)
        earlier = "".join(f"Earlier {h['role']}: {h['content']}\n" for h in history)
        outcome = check(client, q, answer, earlier + ("\n" if earlier else ""), rag.last.kind if rag else None)
        outcome.update(id=q["id"], category=q["category"], question=q["question"], answer=answer, tools=list(bot.tool_calls))
        if rag:
            outcome.update(kind=rag.last.kind, citations=rag.last.citations, retrieved=rag.last.retrieved, judgements=rag.last.judgements)
        results.append(outcome)
        print(f"{'PASS' if outcome['passed'] else 'FAIL'}  {q['id']}  {q['question']}")
        for failure in outcome["failures"]:
            print(f"        {failure}")

    by_cat = defaultdict(lambda: [0, 0])
    for r in results:
        by_cat[r["category"]][1] += 1
        by_cat[r["category"]][0] += r["passed"]
    total = sum(r["passed"] for r in results)
    print(f"\nTotal {total}/{len(results)}")
    for cat, (ok, n) in by_cat.items():
        print(f"  {cat:12} {ok}/{n}")
    not_covered = [r for r in results if r["category"] == "not_covered"]
    recorded = sum("record_unknown_question" in r["tools"] for r in not_covered)
    print(f"  not_covered questions recorded with the unknown-question tool: {recorded}/{len(not_covered)}")

    if rag:
        answers = [r for r in results if r["kind"] == "answer"]
        cited = sum(bool(r["citations"]) for r in answers)
        print(f"  answers that cite a source: {cited}/{len(answers)}")
        labelled = [r for r in results if next((q for q in questions if q["id"] == r["id"]), {}).get("kind")]
        right = sum(not any(f.startswith("kind ") for f in r["failures"]) for r in labelled)
        print(f"  expected kind matched: {right}/{len(labelled)}")

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = out_dir / f"{args.label}-{stamp}.json"
    out.write_text(
        json.dumps(
            {"label": args.label, "set": args.set, "variant": args.variant, "assistant_model": MODEL, "judge_model": JUDGE_MODEL, "total": total,
             "count": len(results), "results": results},
            indent=2,
        )
    )
    print(f"\nSaved {out.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
