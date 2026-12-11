"""Replace the bundled winapp2.ini and record its hash in getclean/rules.py.

Usage: python tools/update_winapp2.py path\\to\\Winapp2.ini
Take the base flavor from https://github.com/MoscaDotTo/Winapp2 (Non-CCleaner/Winapp2.ini).
"""
from pathlib import Path
import hashlib
import re
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from getclean.rules import DATABASES, parse, decode  # noqa: E402

source = Path(sys.argv[1])
raw = source.read_bytes()
entries, version = parse(decode(raw), "winapp2")
if len(entries) < 1000:
    raise SystemExit(f"{source} does not look like Winapp2.ini ({len(entries)} entries)")
(root / "getclean" / "databases" / DATABASES["winapp2"].filename).write_bytes(raw)
rules = root / "getclean" / "rules.py"
digest = hashlib.sha256(raw).hexdigest()
text, count = re.subn(r'(BUNDLED_SHA256 = \{"winapp2": ")[0-9a-f]{64}(")', rf"\g<1>{digest}\g<2>", rules.read_text(encoding="utf-8"))
if count != 1:
    raise SystemExit("BUNDLED_SHA256 not found in getclean/rules.py")
rules.write_text(text, encoding="utf-8")
print(f"winapp2.ini {version}: {len(entries)} entries, sha256 {digest}")
