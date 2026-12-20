import re
RULES = [
    ("conditions", r"\b(if|else|elif|condition)"),
    ("input and output", r"\b(input|print|output)"),
    ("data types", r"\b(type|types|conversion|casting|integer|float)"),
    ("strings", r"\b(string|text)"),
    ("numbers and math", r"\b(math|number|arithmetic|operator)"),
    ("variables", r"\bvariable"),
    ("loops", r"\b(loop|while)|\bfor\b"),
    ("lists", r"\b(list|array)"),
    ("functions", r"\bfunction|\bdef\b"),
]
def canon(t):
    t = t.lower()
    for name, pat in RULES:
        if re.search(pat, t):
            return name
    return "other"
