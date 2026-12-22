"""Finds names a Luau script uses but never declares (typos, forgotten requires), without running it."""

import re

TOKEN = re.compile(
    r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"
    r"|0[xXbB][\w]+|\d[\w.]*(?:[eE][+-]?\d+)?|[A-Za-z_]\w*|::|\.\.\.|\.\.=?|[-+*/%^]=|//=?|[=~<>]=|->|\S",
    re.S,
)
KEYWORDS = set("and break do else elseif end false for function if in local nil not or repeat return then true until while continue const".split())
KNOWN = set(
    "_G _VERSION assert error getfenv getmetatable ipairs loadstring newproxy next pairs pcall print rawequal rawget rawlen rawset require select setfenv "
    "setmetatable tonumber tostring type typeof unpack xpcall bit32 buffer coroutine debug math os string table task utf8 vector "
    "game workspace script plugin shared Game Workspace delay elapsedTime gcinfo settings spawn stats tick time UserSettings version wait warn collectgarbage "
    "Axes BrickColor CatalogSearchParams CFrame Color3 ColorSequence ColorSequenceKeypoint Content DateTime DockWidgetPluginGuiInfo Enum Faces FloatCurveKey Font "
    "Instance NumberRange NumberSequence NumberSequenceKeypoint OverlapParams Path2DControlPoint PathWaypoint PhysicalProperties Random Ray RaycastParams Rect "
    "Region3 Region3int16 RotationCurveKey Secret SharedTable TweenInfo UDim UDim2 ValueCurveKey Vector2 Vector2int16 Vector3 Vector3int16 "
    "number boolean any unknown never thread export self integer".split()
)


def tokens(source):
    found = []
    line, at = 1, 0
    for match in TOKEN.finditer(source):
        line += source.count("\n", at, match.start())
        at = match.start()
        text = match.group()
        if text.startswith("--") or (text[0] == "[" and len(text) > 1) or text[0] in "\"'":
            if not text.startswith("--"):
                found.append(("'", line))
            continue
        if text[0] == "`":
            found.append(("'", line))
            for part in re.findall(r"(?<!\\)\{([^{}]*)\}", text):
                found.append(("(", line))
                found.extend((inner, line) for inner, _ in tokens(part))
                found.append((")", line))
            continue
        found.append((text, line))
    return found


def is_name(text):
    return (text[0].isalpha() or text[0] == "_") and text not in KEYWORDS


def undeclared(source):
    """[(line, name)], first use of every name that is declared nowhere in the script."""
    stream = tokens(source) + [("", 0)] * 4
    declared = set()
    index = 0
    while index < len(stream) - 4:
        text = stream[index][0]
        if text in ("local", "const", "for"):
            index += 1
            depth = 0
            while stream[index][0] and not (depth == 0 and stream[index][0] in ("=", "in", ";", "function") or stream[index][0] in ("local", "return", "end")):
                word = stream[index][0]
                depth += (word in "({<") - (word in ")}>") if len(word) == 1 else 0
                before = stream[index - 1][0]
                if depth == 0 and is_name(word) and before not in (",", "local", "const", "for", ":", "|", "&", ".", "->", "?") :
                    break
                if is_name(word):
                    declared.add(word)
                index += 1
            continue
        if text == "function":
            index += 1
            if is_name(stream[index][0]) and stream[index + 1][0] not in (".", ":"):
                declared.add(stream[index][0])
            while stream[index][0] not in ("(", ""):
                index += 1
            depth = 0
            while stream[index][0]:
                word = stream[index][0]
                depth += (word == "(") - (word == ")")
                if is_name(word):
                    declared.add(word)
                if depth == 0:
                    break
                index += 1
        elif text == "type" and is_name(stream[index + 1][0]) and stream[index + 2][0] in ("=", "<"):
            declared.add(stream[index + 1][0])
        index += 1
    seen, out = set(), []
    for index in range(len(stream) - 4):
        text, line = stream[index]
        if not text or not is_name(text) or text in declared or text in KNOWN or text in seen:
            continue
        before = stream[index - 1][0] if index else ""
        after, second, third = (stream[index + n][0] for n in (1, 2, 3))
        if before in (".", ":", "::", "@", "->", "|", "&", "type") or (after == "=" and before in ("{", ",", ";")):
            continue
        if after == ":" and not (second and is_name(second) and third in ("(", "{", "'")):
            continue
        if text[0].isupper() and after not in (".", "(", ":", "["):
            continue
        seen.add(text)
        out.append((line, text))
    return out
