Output demo/out/05-run.mp4
Source demo/scenes/_setup.tape
Hide
Type "taskfactory() { python demo/replay.py demo/out/run.log 2.5 8; }; clear"
Enter
Show
Type "# Full pipeline: propose -> shape -> novelty -> derive -> package -> nop/oracle -> mutation -> variation"
Enter
Type "# (replay of a real ~4 minute run, captured with timestamps and compressed)"
Enter
Type "taskfactory run --source seed --specs specs/click --count 5"
Enter
Sleep 30s
Sleep 6s
