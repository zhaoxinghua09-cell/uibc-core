import io, re, sys
sys.path.insert(0, "tools")
import check_doc_facts as c

facts = c.measure()
n = facts["modules"]
p = "paper/paper.md"
txt = io.open(p, encoding="utf-8").read()
new = re.sub(r"implemented across \d+ modules", "implemented across %d modules" % n, txt)
io.open(p, "w", encoding="utf-8", newline="\n").write(new)
print("modules", n, "changed", new != txt)
print(c.check(c.measure()))