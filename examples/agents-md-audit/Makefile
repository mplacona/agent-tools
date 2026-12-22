.PHONY: test schema check

test:
	python3 -m unittest discover -s tests -q

schema:
	python3 tools/gen_schema.py

check: test
	python3 tools/gen_schema.py --check
	python3 tools/check_changelog.py
