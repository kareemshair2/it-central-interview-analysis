# -*- coding: utf-8 -*-
import pathlib, re

root = pathlib.Path(__file__).parent.parent
pat = re.compile(r"[\u3400-\u9fff\uf900-\ufaff\u3000-\u303f]")
for base in [root / "builder", root / "output"]:
    for p in base.rglob("*"):
        if p.is_file() and p.suffix in (".py", ".html", ".md"):
            s = p.read_text(encoding="utf-8", errors="ignore")
            for m in pat.finditer(s):
                line = s[:m.start()].count("\n") + 1
                ctx = s[max(0, m.start() - 60):m.start() + 60].replace("\n", " ")
                print(p.relative_to(root), "line", line, repr(m.group()), "::", ctx)
