"""Opt-in spoken commands applied to final text only, before dictionary rules."""

from __future__ import annotations

import re
import unicodedata

# Aliases are matched as whole phrases, longest first. Unknown languages pass
# through untouched, including an unresolved auto-detection result.
_COMMANDS = {
    "en": {
        "new paragraph": "\n\n", "question mark": "?",
        "exclamation point": "!", "exclamation mark": "!", "comma": ",",
        "full stop": ".", "period": ".", "colon": ":", "semicolon": ";",
        "open bracket": "(", "close bracket": ")", "open parenthesis": "(",
        "close parenthesis": ")", "open parentheses": "(", "close parentheses": ")",
    },
    "hi": {
        "नया पैराग्राफ": "\n\n",
        "नया अनुच्छेद": "\n\n", "प्रश्न चिह्न": "?", "प्रश्न चिन्ह": "?",
        "पूर्ण विराम": "।", "अल्पविराम": ",", "विस्मयादिबोधक चिह्न": "!",
        "कोष्ठक खोलें": "(", "कोष्ठक बंद करें": ")",
    },
    "es": {
        "nuevo párrafo": "\n\n", "punto y aparte": "\n\n",
        "signo de interrogación": "?", "signo de exclamación": "!", "coma": ",",
        "punto final": ".", "abrir paréntesis": "(", "cerrar paréntesis": ")",
    },
}
_PATTERNS = {
    lang: re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sorted(words, key=len, reverse=True)))
                     + r")(?!\w)[.,!?।]?", re.IGNORECASE)
    for lang, words in _COMMANDS.items()
}
# TinyASR can already have converted some spoken dots to literal periods.
_DOT = r"(?: dot |\.)"
_EMAIL = re.compile(
    rf"(?<![\w@])([\w+-]+(?:{_DOT}[\w+-]+)*) at "
    rf"((?:[\w-]+{_DOT})+[a-z]{{2,}})\b",
    re.IGNORECASE,
)


def _email(match: re.Match) -> str:
    return "@".join(part.lower().replace(" dot ", ".") for part in match.groups())


def format_spoken(text: str, language: str) -> str:
    lang = language.split("-")[0]
    if not text or lang not in _COMMANDS:
        return text
    if "\n" in text:
        # Keep native line and paragraph boundaries intact around spoken commands.
        return "\n".join(format_spoken(line, lang) for line in text.split("\n"))
    if lang == "en":
        text = _EMAIL.sub(_email, text)
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.", text):
            return text[:-1]
    commands = _COMMANDS[lang]
    pieces = []
    end = 0
    for match in _PATTERNS[lang].finditer(text):
        command = match[1].lower()
        if command == "period" and re.match(r"\s+of\b", text[match.end():], re.I):
            continue
        part = text[end:match.start()].rstrip()
        if pieces:
            part = part.lstrip()
        symbol = commands[command]
        if symbol.startswith("\n"):
            part = part.rstrip(",")
        elif symbol != "(":
            part = part.rstrip(".,!?।")
        pieces.extend((part, symbol))
        end = match.end()
    if not pieces:
        return text
    pieces.append(text[end:].lstrip())
    result = ""
    for part in pieces:
        if not part:
            continue
        if part == "\n\n" and result and unicodedata.category(result[-1])[0] in "LMN":
            result += "।" if lang == "hi" else "."
        if result and not result.endswith(("(", "\n")) and part[0] not in ".,!?।:;)\n":
            result += " "
        if lang != "hi" and (not result or result.rstrip(" ").endswith((".", "!", "?", "\n"))):
            if "@" not in part.split(" ", 1)[0]:
                part = part[0].upper() + part[1:]
        result += part
    # Add a question mark only for clear interrogative openings on a new line.
    if lang == "en":
        result = re.sub(
            r"(?i)(^|\n)((?:who|what|when|where|why|how) (?:is|are|was|were|do|does|did|can|will) [^\n.!?]+)\.?(?=\n|$)",
            r"\1\2?", result,
        )
    return result
