#!/bin/sh
# The whole suite: the forms in a real browser in five shares, the pages, and the rest, all at the same time.
cd "$(dirname "$0")/.." || exit 1
PY=.venv/Scripts/python; [ -x "$PY" ] || PY=python
OUT=.tests/out; mkdir -p $OUT; rm -f $OUT/*
for n in 1 2 3 4 5; do "$PY" -X utf8 -m pytest -q tests/test_apply.py --part $n/5 > $OUT/apply$n.txt 2>&1 & done
"$PY" -X utf8 -m pytest -q tests/test_panel.py > $OUT/panel.txt 2>&1 &
"$PY" -X utf8 -m pytest -q tests --ignore tests/test_apply.py --ignore tests/test_panel.py > $OUT/rest.txt 2>&1 &
wait
tail -qn 1 $OUT/*.txt
! grep -lE "failed|error" $OUT/*.txt
