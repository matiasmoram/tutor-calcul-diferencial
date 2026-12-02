import json


def quoted(text: str) -> str:
    """Student text as a JSON string: quotes and line breaks escaped (Unicode ones too), and "</" written "<\\/" (the
    same string in JSON) so it cannot close the tag it sits in. It cannot leave its quotes nor its line."""
    out = json.dumps(text, ensure_ascii=False).replace("</", "<\\/")
    for c in "\u0085\u2028\u2029":
        out = out.replace(c, f"\\u{ord(c):04x}")
    return out
