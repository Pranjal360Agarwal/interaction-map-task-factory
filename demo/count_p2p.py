import json, sys
d = sys.argv[1]
print(len(json.load(open(f"{d}/tests/pass_to_pass.json"))), "pass_to_pass regression tests")
