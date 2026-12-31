LAB := 6
TIMEOUT ?= 30

include $(CURDIR)/../Scripts/lab.mk

# Fail-closed Lab6 submission recipe (replaces Scripts/submit.mk's `tar | :`).
# Requires user/tests/sync_lab/my_sync.c to be a regular, non-symlink, non-empty
# file, verifies the staged archive has exactly one regular member, and retains
# any previous valid archive on failure.
SYNC_SUBMIT_FILE := user/tests/sync_lab/my_sync.c
SYNC_SUBMIT_OUT  := lab$(LAB).tar.gz

submit:
	$(Q)set -eu; \
	if [ -L "$(SYNC_SUBMIT_FILE)" ] || [ ! -f "$(SYNC_SUBMIT_FILE)" ] || [ ! -s "$(SYNC_SUBMIT_FILE)" ]; then \
		echo "ERROR: $(SYNC_SUBMIT_FILE) must exist as a regular, non-symlink, non-empty file." >&2; \
		exit 1; \
	fi; \
	tmp="$(SYNC_SUBMIT_OUT).tmp.$$$$"; \
	trap 'rm -f "$$tmp"' EXIT; \
	tar -czf "$$tmp" "$(SYNC_SUBMIT_FILE)"; \
	members="$$(tar -tzf "$$tmp")"; \
	if [ "$$members" != "$(SYNC_SUBMIT_FILE)" ]; then \
		echo "ERROR: submission archive member check failed (got: $$members)" >&2; \
		exit 1; \
	fi; \
	mode="$$(tar -tvzf "$$tmp" | head -n 1 | cut -c1)"; \
	if [ "$$mode" != "-" ]; then \
		echo "ERROR: submission archive member is not a regular file (mode: $$mode)" >&2; \
		exit 1; \
	fi; \
	mv -f "$$tmp" "$(SYNC_SUBMIT_OUT)"; \
	trap - EXIT; \
	echo "  Submit Lab$(LAB)"

.PHONY: submit
