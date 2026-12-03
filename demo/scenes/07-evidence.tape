Output demo/out/07-evidence.mp4
Source demo/scenes/_setup.tape
Type "# Validation evidence written by the run"
Enter
Type "sed -n '5,30p' .work/demo/evidence/SUMMARY.md"
Enter
Sleep 12s
Type "clear"
Enter
Type "# Mutation testing: mutants come only from lines the solution adds"
Enter
Type "python demo/show_mutants.py .work/demo/evidence/envvar-file-secrets/validation.json"
Enter
Sleep 10s
