Output demo/out/04-generator.mp4
Source demo/scenes/_setup.tape
Type "# Stage 2: one feature per surface. The Claude generator's authoring rules:"
Enter
Type "sed -n '/^Hard rules/,/^Answer with/p' taskfactory/llm.py"
Enter
Sleep 9s
Type "clear"
Enter
Type "# Rejections are fed back to the model for repair:"
Enter
Type "grep -n -A4 'def repair' taskfactory/llm.py"
Enter
Sleep 3s
Type "# Seed spec bundles go through exactly the same gates:"
Enter
Type "ls specs/click/ && cat specs/click/option-conflicts-with/spec.toml"
Enter
Sleep 7s
