# Adaptive planner: independent acceptance

The reference is the actual #8 guest page: at 390 and 1440 CSS pixels the first task was editing a generic diagram rather than selecting a game objective. Only synthetic/offline account facts may be used for testing.

Run `node tests/Progression2QA/scenarios.mjs` from the repository root. This checks the model contract, not UI wiring: two equipment goals gate a third; either prior goal satisfies an alternative; the same belt unlocks a quest; an observed later hive supersedes an earlier target; an observed SSA unlocks a target; two goals competing for the last ten units are not both funded; absent stock and known zero differ; cross-tree cycles are detected.

Visual acceptance requires inspecting real rendered trees, not a passing build: at 390 the player must be able to choose an actual item or target, read its next step and change it without shrinking the desktop canvas. At desktop size, the selected tree and its current dependency must be visible. Check import of two actual Builder snapshots, save/reopen, changing equipment to resume a quest, and budget edits. A model test alone does not establish these UI flows.

`W1_BROWSER=/path/to/chromium python tests/Progression2QA/mobile_acceptance.py /path/to/compiled/repo /tmp/strategy-review` exercises the real W1 guest bundle at 390px. It checks budget conflict on the entry page, marks Petal Belt completed, saves and reloads, verifies a quest is released, then records SSA via Amulets and verifies the late hive becomes ready. The hook serves only the local candidate bundle and mocked guest bootstrap.
