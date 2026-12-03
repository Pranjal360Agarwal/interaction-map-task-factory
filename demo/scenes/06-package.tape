Output demo/out/06-package.mp4
Source demo/scenes/_setup.tape
Type "# A generated Harbor 0.25 task package"
Enter
Type "find .work/demo/tasks/option-conflicts-with -type f | sort"
Enter
Sleep 5s
Type "clear && sed -n '1,30p' .work/demo/tasks/option-conflicts-with/instruction.md"
Enter
Sleep 9s
Type "clear && sed -n '1,24p' .work/demo/tasks/option-conflicts-with/task.toml"
Enter
Sleep 7s
Type "clear && cat .work/demo/tasks/option-conflicts-with/environment/Dockerfile"
Enter
Sleep 6s
Type "clear && tail -n +2 .work/demo/tasks/option-conflicts-with/solution/solve.sh && tail -n +4 .work/demo/tasks/option-conflicts-with/tests/test.sh"
Enter
Sleep 4s
Type "head -4 .work/demo/tasks/option-conflicts-with/tests/fail_to_pass.json; python demo/count_p2p.py .work/demo/tasks/option-conflicts-with"
Enter
Sleep 6s
