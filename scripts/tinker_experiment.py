"""Tinker experiment on GUIDE development organisations only. Run as a module."""
import argparse
import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

import duckdb
import numpy as np
from sklearn.metrics import confusion_matrix, f1_score
from transformers import AutoTokenizer

from scripts.part4b_experiment import candidate
from scripts.part4b_features import CLASSES, LABEL, fold_features

MODEL = "Qwen/Qwen3.5-4B"
REVISION = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"
DATA = Path("data/development/incidents.parquet")
PRIVATE = Path("data/tinker")
SEED = 42
BATCH = 32
LETTERS = "ABC"
TASK = ("Classify the incident snapshot. Reply with one letter only. "
        "A: BenignPositive (real but legitimate activity). "
        "B: FalsePositive (incorrect alert). "
        "C: TruePositive (confirmed attack).\n")


def select_rows(main):
    # Pilot validation uses fold 3. Fold 4 stays unseen until the main run.
    n, m = (16000, 1000) if main else (1600, 400)
    with duckdb.connect() as db:
        db.read_parquet(str(DATA)).create_view("development")
        def sample(where, count):
            return db.sql(f"""
                SELECT * FROM development WHERE {where}
                ORDER BY md5(OrgId::VARCHAR || ':' || IncidentId::VARCHAR || ':42'),
                         OrgId, IncidentId LIMIT {count}
            """).df()
        train = sample("validation_fold in (0,1,2)", n)
        valid = sample("validation_fold = 4" if main else "validation_fold = 3", m)
    if len(train) != n or len(valid) != m or set(train.OrgId) & set(valid.OrgId):
        raise ValueError("Unexpected sample sizes or organisation overlap")
    return train, valid


def serialize(row):
    duration = row.duration_seconds
    elapsed = "missing" if not np.isfinite(duration) else str(round(duration, 1))
    techniques = ",".join(row.mitre_techniques) if row.mitre_techniques is not None else ""
    return (f"category={row.dominant_category}; detector={row.dominant_detector}; "
            f"alerts={row.alert_count}; evidence={row.evidence_count}; "
            f"detectors={row.detector_count}; entity types={row.entity_type_count}; "
            f"impacted evidence={row.impacted_evidence_count}; duration seconds={elapsed}; "
            f"missing timestamps={row.missing_timestamp_count}; ATT&CK={techniques or 'none'}")


def encode(tokenizer, frame):
    result = []
    for row in frame.itertuples():
        message = [{"role": "user", "content": TASK + serialize(row)}]
        tokens = tokenizer.apply_chat_template(message, add_generation_prompt=True,
                                              enable_thinking=False, tokenize=True,
                                              return_dict=False)
        result.append(list(tokens))
    return result


def metrics(truth, guesses):
    labels = [*CLASSES, "invalid"]
    return {
        "macro_f1": float(f1_score(truth, guesses, labels=CLASSES, average="macro", zero_division=0)),
        "invalid": sum(x == "invalid" for x in guesses),
        "confusion": confusion_matrix(truth, guesses, labels=labels)[:3].tolist(),
    }


def fingerprint(frame):
    keys = frame[["OrgId", "IncidentId"]].to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(keys.encode()).hexdigest()


def prepare(main):
    train, valid = select_rows(main)
    x, y = fold_features(train, valid)
    baseline, _ = candidate("forest", threads=2)
    baseline.fit(x, train[LABEL])
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION)
    labels = [tokenizer.encode(c, add_special_tokens=False) for c in LETTERS]
    if any(len(seq) != 1 for seq in labels):
        raise ValueError("Each label must be one token")
    codes = [seq[0] for seq in labels]
    prompts = encode(tokenizer, train)
    validation = encode(tokenizer, valid)
    training_tokens = sum(map(len, prompts))
    eval_tokens = sum(map(len, validation))
    estimate = (0.737 * training_tokens + 2 * (0.10 * eval_tokens + 0.50 * len(valid))) / 1e6
    summary = {
        "stage": "main" if main else "pilot", "model": MODEL, "revision": REVISION,
        "classes": list(CLASSES), "training_rows": len(train), "evaluation_rows": len(valid),
        "training_orgs": train.OrgId.nunique(), "evaluation_orgs": valid.OrgId.nunique(),
        "overlapping_orgs": 0, "train_digest": fingerprint(train), "eval_digest": fingerprint(valid),
        "training_labels": dict(Counter(train[LABEL])), "validation_labels": dict(Counter(valid[LABEL])),
        "training_tokens": training_tokens, "evaluation_tokens_per_pass": eval_tokens,
        "estimated_token_cost_usd": round(estimate, 6),
        "forest": metrics(valid[LABEL], baseline.predict(y)),
    }
    print(json.dumps(summary), flush=True)
    targets = [codes[CLASSES.index(label)] for label in train[LABEL]]
    return summary, prompts, targets, validation, valid[LABEL].tolist(), codes

def training_datum(prompt, answer):
    from tinker import types
    return types.Datum(
        model_input=types.ModelInput.from_ints(tokens=prompt),
        loss_fn_inputs={
            "weights": [0.0] * (len(prompt) - 1) + [1.0],
            "target_tokens": prompt[1:] + [answer],
        },
    )


async def score(sampler, validation, truth, codes):
    from tinker import types
    params = types.SamplingParams(max_tokens=1, temperature=0.0, seed=SEED)
    decode = dict(zip(codes, CLASSES))
    predictions = []
    for start in range(0, len(validation), BATCH):
        results = await asyncio.gather(*[
            sampler.sample(prompt=types.ModelInput.from_ints(tokens=prompt),
                           num_samples=1, sampling_params=params)
            for prompt in validation[start:start+BATCH]
        ])
        for result in results:
            tokens = result.sequences[0].tokens
            predictions.append(decode.get(tokens[0], "invalid") if tokens else "invalid")
    return metrics(truth, predictions)


async def run(prepared, allowance):
    import tinker
    from tinker import types

    summary, prompts, targets, validation, truth, codes = prepared
    stage = summary["stage"]
    path = PRIVATE / f"{stage}.json"
    if path.exists():
        raise FileExistsError(f"Refusing to repeat a paid run. Inspect {path} first.")
    if stage == "main":
        pilot = json.loads((PRIVATE / "pilot.json").read_text())
        if not pilot["beat_zero_shot"] or pilot["model"] != MODEL:
            raise ValueError("Pilot did not qualify for the main run.")
    if not 0 < allowance <= 6 or 1.25 * summary["estimated_token_cost_usd"] > allowance:
        raise ValueError("Check the spending allowance and the current Tinker rates.")
    service = tinker.ServiceClient()
    base = await service.create_sampling_client(base_model=MODEL)
    PRIVATE.mkdir(exist_ok=True, parents=True)
    summary.update(seed=SEED, rank=8, epochs=1, batch_size=BATCH, learning_rate=0.0001)
    path.write_text(json.dumps(summary, indent=2) + "\n")
    summary["zero_shot"] = await score(base, validation, truth, codes)
    path.write_text(json.dumps(summary, indent=2) + "\n")
    print("zero-shot", summary["zero_shot"], flush=True)
    trainer = await service.create_lora_training_client(base_model=MODEL, rank=8, seed=SEED)
    order = list(range(len(prompts)))
    random.Random(SEED).shuffle(order)
    # Submit consecutive steps in order so Tinker can overlap network latency.
    pending = []
    depth = 10 if stage == "main" else 1
    for start in range(0, len(order), BATCH):
        batch = [training_datum(prompts[i], targets[i]) for i in order[start:start+BATCH]]
        loss = trainer.forward_backward(batch, "cross_entropy")
        step = trainer.optim_step(types.AdamParams(learning_rate=summary["learning_rate"]))
        pending.append((loss, step))
        if len(pending) == depth or start + BATCH >= len(order):
            for backward, update in pending:
                await backward
                await update
            pending.clear()
        if (start + BATCH) % 320 == 0:
            print("trained", start + BATCH, flush=True)
    tuned = await trainer.save_weights_and_get_sampling_client()
    summary["lora"] = await score(tuned, validation, truth, codes)
    summary["beat_zero_shot"] = summary["lora"]["macro_f1"] > summary["zero_shot"]["macro_f1"]
    path.write_text(json.dumps(summary, indent=2) + "\n")
    print("LoRA", summary["lora"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", action="store_true", help="Use the fresh evaluation fold after a successful pilot")
    parser.add_argument("--allowance", type=float, help="Run paid steps with this remaining USD allowance")
    args = parser.parse_args()
    if args.main and not (PRIVATE / "pilot.json").exists():
        parser.error("Complete the pilot first.")
    if args.main and not json.loads((PRIVATE / "pilot.json").read_text()).get("beat_zero_shot"):
        parser.error("Pilot did not beat zero-shot.")
    prepared = prepare(args.main)
    if args.allowance is not None:
        asyncio.run(run(prepared, args.allowance))
