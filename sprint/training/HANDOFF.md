# Sessions 05 and 06 handoff

The closed-set prototype workflow is under this directory. Follow [README.md](README.md) for the offline example and Colab commands. The 04A feature boundary is isolated in [features.py](features.py) and uses its public `load_training(root, dataset, split)` iterator. The numeric scoring path only needs NumPy.

Thirteen tests and both synthetic export/reload paths passed locally. The full Session 03 archive and supplied BirdNET vocabulary matched the current 04A pins. Real embeddings were unavailable, so the production fit and its metrics are pending a completed Session 04A fit cache. If 04A publishes a different cache schema, reconcile its config and row fields in the adapter before opening any other partitions.

Continue with `$grill-me` before changing the scope, `$tdd` for code changes, and `$handoff` when transferring the completed run or its blockers.
