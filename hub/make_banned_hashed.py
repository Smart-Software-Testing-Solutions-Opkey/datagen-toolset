"""Hub-only: write config/banned_hashed.json from the hub's PLAIN banned list (never committed). argv: plain.json [salt]"""
import json, os, secrets, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import banned_hash as BH, kitpaths as _KP
plain = json.load(open(sys.argv[1])); salt = sys.argv[2] if len(sys.argv) > 2 else secrets.token_hex(16)
json.dump(BH.build(plain, salt), open(os.path.join(_KP.CONFIG, "banned_hashed.json"), "w"), indent=0)
print("written", os.path.join(_KP.CONFIG, "banned_hashed.json"))
