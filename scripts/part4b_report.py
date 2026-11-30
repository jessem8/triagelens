"""Write reports/04b_supervised/README.md from the saved aggregate JSON files.

Before publication, a passing development run also writes freeze.json with the selected
recipe and LF-normalised source hashes.
"""

from scripts.prepare_guide import ROOT
from scripts.reproducibility import source_sha256
from scripts.train_supervised import read_json, write_json

REPORT_DIR = ROOT / "reports/04b_supervised"
FREEZE_SOURCES = (
    "docs/part4b_protocol.md", "scripts/part4b_experiment.py", "scripts/part4b_features.py",
    "scripts/part4b_report.py", "scripts/train_supervised.py", "scripts/preprocessing.py",
    "scripts/evaluation_data.py", "scripts/reproducibility.py", "requirements.txt",
)


def f4(value):
    return f"{value:.4f}"


def count(value):
    return f"{value:,}".replace(",", " ")


def signed(value):
    return f"{value:+.4f}"


def render(metrics):
    grade, regression = metrics["grade"], metrics["regression"]
    models, selected = grade["models"], grade["selected"]
    best, lookup, p4 = models[selected], models["detector_lookup"], models["p4_linear_svm_balanced"]
    rule = grade["stop_rule"]
    lines = [
        "## Comparaison en développement",
        "",
        f"Les {count(grade['oof_rows'])} prédictions hors pli (out-of-fold) viennent des 5 plis par organisation "
        "du jeu de développement. Le [protocole](../../docs/part4b_protocol.md) décrit le plan fixé avant les calculs.",
        "",
        "### Résultat",
        "",
        f"- Modèle choisi (macro-F1 poolée la plus haute) : **{selected}**, macro-F1 poolée {f4(best['pooled_macro_f1'])} "
        f"contre {f4(lookup['pooled_macro_f1'])} pour la référence détecteur (detector lookup).",
        f"- Il bat la référence sur **{rule['folds_beating_lookup']} plis sur 5**. Règle d'arrêt : au moins 4.",
        ("- La recette retenue figure dans [freeze.json](freeze.json)."
            if rule["passed"] else
            "- La règle des quatre plis arrête l'expérience en développement."),
        f"- Objectif initial de 0,60 en macro-F1 poolée {'atteint' if grade['selected_reaches_target'] else 'manqué'} "
        "en développement.",
        f"- Contrôle : la référence détecteur refait les mêmes scores qu'en partie 4 (écart max {grade['lookup_matches_part4_max_abs_diff']:.1e}).",
    ] + ([
        "- Le résumé a été recalculé à partir des prédictions des plis déjà sauvegardées, sans réentraînement "
        "(le premier passage s'était arrêté à la lecture parquet).",
    ] if grade.get("summary_from_saved_folds") else []) + [
        "",
        "### Grade (TP / BP / FP), par pli",
        "",
        "Macro-F1 de chaque pli. Gain = modèle moins référence détecteur.",
        "",
        "| modèle | pli 0 | pli 1 | pli 2 | pli 3 | pli 4 | moyenne des plis | poolée | plis gagnés |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    order = sorted(models, key=lambda name: (-models[name]["pooled_macro_f1"], name))
    for name in order:
        m = models[name]
        label = f"**{name}**" if name == selected else name
        wins = "-" if name == "detector_lookup" else f"{m['folds_beating_lookup']}/5"
        lines.append(f"| {label} | " + " | ".join(f4(v) for v in m["fold_macro_f1"])
                     + f" | {f4(m['mean_fold_macro_f1'])} | {f4(m['pooled_macro_f1'])} | {wins} |")
    lines += [
        "",
        f"Gain par pli du modèle choisi : " + ", ".join(signed(g) for g in best["fold_gain_vs_lookup"]) + ".",
        f"Gain par pli du SVM de la partie 4 (recalculé) : " + ", ".join(signed(g) for g in p4["fold_gain_vs_lookup"]) + ".",
        "",
        "Choisir le meilleur de 8 candidats sur les mêmes plis est un peu optimiste. Les scores servent au choix en développement, pas à une promesse sur de nouvelles organisations.",
        "",
        "### Régression (part de faux positifs par paire organisation × détecteur)",
        "",
        f"{count(regression['pooled_pairs'])} paires (au moins {regression['minimum_incidents']} incidents chacune), mesures poolées.",
        "",
        "| méthode | MAE | RMSE | R² |",
        "| --- | --- | --- | --- |",
    ]
    for name, values in regression["pooled"].items():
        lines.append(f"| {name} | {f4(values['mae'])} | {f4(values['rmse'])} | {f4(values['r2'])} |")
    lines += [
        "",
        f"Contrôle : Ridge refait les scores de la partie 4 (écart max {regression['ridge_matches_part4_max_abs_diff']:.1e}). "
        "linear_detector_rate ajoute le taux de faux positifs du détecteur, appris sur le pli d'entraînement seulement.",
        "",
        "### Refaire l'expérience de développement",
        "",
        "```sh",
        "python -m unittest discover -s tests -t .",
        "python -m scripts.part4b_experiment all",
        "python -m scripts.part4b_report",
        "```",
        "",
        "Les prédictions hors pli restent dans `data/part4b/` (ignoré par git). Tous les chiffres viennent de [metrics.json](metrics.json).",
        "",
    ]
    return "\n".join(lines)


def freeze(metrics):
    grade = metrics["grade"]
    selected = grade["selected"]
    return {
        "status": "Recipe frozen using development data only.",
        "selected": selected,
        "recipe": grade["models"][selected]["description"],
        "stop_rule": grade["stop_rule"],
        "development_pooled_macro_f1": grade["models"][selected]["pooled_macro_f1"],
        "grade_fingerprint": grade["fingerprint"],
        "development_data_sha256": metrics["provenance"]["data_sha256"],
        "hash_rule": "SHA-256 of each text source after CRLF -> LF.",
        "source_sha256": {name: source_sha256(ROOT / name) for name in FREEZE_SOURCES},
    }


def main():
    metrics = read_json(REPORT_DIR / "metrics.json")
    holdout_path = REPORT_DIR / "holdout.json"
    sections = ["# TriageLens | Partie 4b"]
    if holdout_path.is_file():
        from scripts.part4b_holdout import readme_section

        sections.append(readme_section(read_json(holdout_path)))
    elif metrics["grade"]["stop_rule"]["passed"]:
        write_json(REPORT_DIR / "freeze.json", freeze(metrics))
        print(f"Wrote {REPORT_DIR / 'freeze.json'}")
    sections.append(render(metrics))
    (REPORT_DIR / "README.md").write_text("\n\n".join(sections), encoding="utf-8", newline="\n")
    print(f"Wrote {REPORT_DIR / 'README.md'}")


if __name__ == "__main__":
    main()
