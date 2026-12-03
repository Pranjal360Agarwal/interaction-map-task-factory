Output demo/out/08-wrap.mp4
Source demo/scenes/_setup.tape
Type "# Official Harbor matrix (needs Docker): taskfactory validate tasks/* --harbor runs"
Enter
Type "sed -n '/^def run_harbor/,/proc = /p' taskfactory/validate.py"
Enter
Sleep 4s
Type "# Factory unit tests: reward rule, test-tampering protection, parsing, mutation"
Enter
Type "pytest -q -p no:cacheprovider"
Enter
Wait+Screen@60s /passed/
Sleep 2s
Type "git log --oneline | head -12"
Enter
Sleep 8s
