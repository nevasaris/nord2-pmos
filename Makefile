PYTHON ?= python3
BUILD_FLAGS = $(if $(DIRTY),--dirty,) $(if $(BASE),--base $(BASE),) $(if $(BUILD),--build $(BUILD),)
PY = $(PYTHON) -u

.PHONY: help bootstrap doctor check checksums plan device firmware linux packages \
	image full kernel dtb module bench builds verify test

help:
	@$(PY) tools/build.py help

bootstrap:
	@$(PY) tools/build.py bootstrap

doctor:
	@$(PY) tools/build.py doctor

check:
	@$(PY) tools/build.py check

checksums:
	@$(PY) tools/build.py checksums

plan:
	@$(PY) tools/build.py plan $(if $(DIRTY),--dirty,) $(if $(FORCE),--force,)

device firmware linux packages:
	@$(PY) tools/build.py $@ $(if $(DIRTY),--dirty,)

image full:
	@$(PY) tools/build.py $@ $(if $(DIRTY),--dirty,)

kernel dtb bench:
	@$(PY) tools/build.py $@ $(if $(DIRTY),--dirty,)

module:
	@$(PY) tools/build.py module --base "$(BASE)" $(if $(DIRTY),--dirty,)

builds:
	@$(PY) tools/build.py builds

verify:
	@$(PY) tools/build.py verify --build "$(BUILD)"

test:
	@$(PY) -m unittest discover -s tests -v
