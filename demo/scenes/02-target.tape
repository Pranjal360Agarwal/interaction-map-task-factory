Output demo/out/02-target.mp4
Source demo/scenes/_setup.tape
Type "# Target: pallets/click at release 8.5.1 - a real, stable commit"
Enter
Type "git -C .work/repos/click log -1 --format='%H  %ad  %s' 8.5.1"
Enter
Sleep 2s
Type "# Its own test suite must be green at that commit:"
Enter
Type "(cd .work/ws-cf19179e8e2f && ../venv-cf19179e8e2f/bin/python -m pytest -q -p no:cacheprovider | tail -1)"
Enter
Wait+Screen@120s /passed/
Sleep 4s
