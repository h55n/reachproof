PY ?= /downloads/venv/bin/python

.PHONY: eval eval-test eval-train node demo setup clean

eval:            ## rebuild every number in the submission (train + test)
	./eval.sh all

eval-test:       ## only the held-out apps
	./eval.sh test

eval-train:      ## only the training apps
	./eval.sh train

setup:           ## install the pinned SelfGraph commit and apply the two resolver guards
	./scripts/setup-selfgraph.sh

node:            ## start a local HydraDB graph-node on a fresh store
	ROOT=/tmp/hydra-node ./scripts/run-node.sh

demo:            ## one app, end to end, printing the paths
	./eval.sh test && cat results/table.md

clean:
	rm -rf data results
