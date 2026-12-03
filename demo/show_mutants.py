import json, sys
d = json.load(open(sys.argv[1]))
for m in d["mutation"]["mutants"]:
    print(m["status"].ljust(9), m["operator"].ljust(14), m["original"][:80])
