# Artifact provenance

The private model repository is `jessem66/triagelens-artifacts` at `4ba47aa6e1e5c84f1324019492431c24983ee272`. The classifier files under `original/` match the original Part 4 hashes. The root reconstructions are unused. Across the demo population, the reconstructed grade SVM agreed on every grade but its margins differed. The reconstructed attack SVM changed five predictions.

The Part 4b forest digest starts with `acc9f147`. Only the bundle digest differed from the local manifest for `68f2ce46`. The two exports agreed on all 2,048 development probe grades and 167,951 demo grades. The largest absolute class estimate difference on the demo was below 4e-16.

The frozen Part 6 ranker digest starts with `9c5cca97`. The private dataset is `jessem66/triagelens-demo` at `1498c657f3c9acb4276d8c9b0809521fcf18443f`. Full file checksums are in app/engine.py.
