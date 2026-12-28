"""標準記法 (mathnotation.sty) の読み取りと, 文書の記法の検査. mathlint.py から使う.

記法の一覧は mathnotation.sty だけにある. 書式はそのファイルの冒頭に書いてある.
文書の数式を, 独自マクロを展開した記号の列に直し, 「使わない形」と照合する.
"""
import re
from collections import namedtuple
from pathlib import Path

STY = Path(__file__).resolve().parent.parent / "tex" / "mathnotation.sty"
PACKAGE = "mathnotation"

Entry = namedtuple("Entry", "std meaning avoid")      # avoid: [(要修正か, 形, 記号列)]
Macro = namedtuple("Macro", "nargs opt body pos")
Tok = namedtuple("Tok", "t pos std")                  # std: 標準記法のマクロから出た記号なら, そのマクロ名と位置

DEF = re.compile(r"\\(?:re|provide)?newcommand\*?\s*|\\providecommand\*?\s*|\\DeclareMathOperator(\*?)\s*"
                 r"|\\def\s*(?=\\[A-Za-z]+\s*(?:#\d)*\s*\{)|\\let\s*(?=\\[A-Za-z]+)")
UPRIGHT = {"operatorname", "mathrm", "text", "textrm", "mathop"}
FONTS = {"mathsf", "mathbf", "mathbb", "mathcal", "mathfrak", "mathscr", "mathit", "boldsymbol", "bm", "Bbb"}
SPACING = {"\\,", "\\!", "\\;", "\\:", "\\>", "\\ ", "\\quad", "\\qquad", "\\limits", "\\nolimits",
           "\\displaystyle", "\\textstyle", "\\left", "\\right", "\\big", "\\Big", "\\bigl", "\\bigr",
           "\\Bigl", "\\Bigr", "\\biggl", "\\biggr"}
MATH_ENV = r"equation|align|gather|multline|alignat|flalign|eqnarray|math|displaymath"
MATH = re.compile(r"(?<!\\)\$\$(?P<a>.*?)(?<!\\)\$\$|(?<!\\)\$(?P<b>.*?)(?<!\\)\$|(?<!\\)\\\((?P<c>.*?)\\\)"
                  r"|(?<!\\)\\\[(?P<d>.*?)\\\]|\\begin\{(?P<e>(?:" + MATH_ENV + r")\*?)\}(?P<f>.*?)\\end\{(?P=e)\}", re.S)
TOKEN = re.compile(r"\\[A-Za-z]+|\\.|[^\s]", re.S)
HIDE = re.compile(r"\\(?:label|ref|eqref|cite|tag|url|begin|end|intertext|shortintertext)\*?(?:\[[^\]]*\])?\{[^{}]*\}")


def group_end(s, i):
    """s[i] が { のとき, 対応する } の次の位置を返す."""
    depth, j = 0, i
    while j < len(s):
        if s[j] == "\\":
            j += 2
            continue
        depth += (s[j] == "{") - (s[j] == "}")
        j += 1
        if depth == 0:
            return j
    return len(s)


def read_macros(text):
    """マクロの定義を {名前: Macro} で返す. 名前は \\ を含む."""
    out = {}
    for m in DEF.finditer(text):
        i, head = m.end(), m.group(0)
        if text[i:i + 1] == "{":
            j = group_end(text, i)
            name = text[i + 1:j - 1].strip()
        else:
            mm = re.match(r"\\(?:[A-Za-z]+|.)", text[i:])
            if not mm:
                continue
            name, j = mm.group(0), i + mm.end()
        if head.startswith("\\let"):
            mm = re.match(r"\s*=?\s*(\\[A-Za-z]+)", text[j:])
            if mm:
                out[name] = Macro(0, None, mm.group(1), m.start())
            continue
        nargs, opt = 0, None
        if head.startswith("\\def"):
            mm = re.match(r"\s*((?:#\d)*)\s*", text[j:])
            nargs, j = mm.group(1).count("#"), j + mm.end()
        else:
            mm = re.match(r"\s*(?:\[(\d)\]\s*(?:\[([^\]]*)\])?)?\s*", text[j:])
            nargs, opt, j = int(mm.group(1) or 0), mm.group(2), j + mm.end()
        if text[j:j + 1] != "{":
            continue
        body = text[j + 1:group_end(text, j) - 1]
        if "DeclareMathOperator" in head:
            body = "\\operatorname{" + body + "}"
        out[name] = Macro(nargs, opt, body, m.start())
    return out


def strip_comments(s):
    return re.sub(r"(?<!\\)%[^\n]*", "", s)


class Standard:
    """mathnotation.sty の内容."""

    def __init__(self, path=STY):
        self.entries, self.errors = [], []
        text = path.read_text(encoding="utf-8")
        self.macros = read_macros(strip_comments(text))
        self.symbols = set()                # 記法のマクロ. 字体の略記は含まない
        section, names = "", {}
        for no, line in enumerate(text.splitlines(), 1):
            m = re.match(r"% -{8,}\s*(.*)", line)
            if m:
                section = m.group(1)
                continue
            if not section:
                continue
            if line.startswith("%- "):
                m = re.match(r"%- (.+?) % (.+)", line)
                std, comment = m.groups() if m else (None, "")
                if not m:
                    self.errors.append((no, "「%- 記法 % 意味」の形でない"))
                    continue
            else:
                defs = read_macros(strip_comments(line))
                if not defs:
                    continue
                std = next(iter(defs))
                if section.startswith("字体の略記"):
                    continue
                self.symbols.add(std)
                body = defs[std].body
                mm = re.fullmatch(r"\\(?:operatorname|mathrm)\{([A-Za-z]{2,})\}", body)
                if mm:
                    names[mm.group(1)] = std
                comment = line.split(" % ", 1)[1] if " % " in line else ""
                if not comment:
                    self.errors.append((no, f"{std} に意味のコメントがない"))
            meaning, _, rest = comment.partition("||")
            avoid = []
            for part in filter(None, (p.strip() for p in rest.split("||"))):
                mm = re.match(r"(直す|避ける):\s*(.+)", part)
                if not mm:
                    self.errors.append((no, "「||」の後が「直す:」「避ける:」で始まっていない"))
                    continue
                for form in mm.group(2).split(" ; "):
                    toks = [t.t for t in normalize(expand(form.strip(), 0, self.macros, set()))]
                    if not toks:
                        self.errors.append((no, f"使わない形 {form} を読めない"))
                    avoid.append((mm.group(1) == "直す", form.strip(), toks))
            self.entries.append(Entry(std, meaning.strip(), avoid))
        self.names = names                  # 立体の名前 -> マクロ


def expand(s, base, macros, symbols, only_at=None, std=None, depth=0):
    """s を記号の列に直し, 独自マクロを展開する. 位置は s の中の位置 + base (展開の中では呼び出しの位置)."""
    out, i = [], 0
    while True:
        m = TOKEN.search(s, i)
        if not m:
            return out
        t, i = m.group(0), m.end()
        pos = only_at if only_at is not None else base + m.start()
        mac = macros.get(t)
        if mac is None or depth > 12:
            out.append(Tok(t, pos, std))
            continue
        args = []
        if mac.opt is not None:
            mm = re.match(r"\s*\[([^\]]*)\]", s[i:])
            args.append(mm.group(1) if mm else mac.opt)
            i += mm.end() if mm else 0
        while len(args) < mac.nargs:
            mm = TOKEN.search(s, i)
            if not mm:
                break
            if mm.group(0) == "{":
                e = group_end(s, mm.start())
                args.append(s[mm.start() + 1:e - 1])
            else:
                e = mm.end()
                args.append(mm.group(0))
            i = e
        body = re.sub(r"#(\d)", lambda q: "{" + args[int(q.group(1)) - 1] + "}"
                      if int(q.group(1)) <= len(args) else "", mac.body)
        inner = std or ((t, pos) if t in symbols else None)
        out.extend(expand(body, 0, macros, symbols, pos, inner, depth + 1))


def close(toks, i):
    depth = 0
    for j in range(i, len(toks)):
        depth += (toks[j].t == "{") - (toks[j].t == "}")
        if depth == 0:
            return j
    return len(toks) - 1


def normalize(toks):
    """字体の命令と引数を一つの記号にまとめ, 空白と, 中身が一つの { } を除く."""
    out, i = [], 0
    toks = [x for x in toks if x.t not in SPACING]
    while i < len(toks):
        x = toks[i]
        name = x.t[1:] if x.t[0] == "\\" else ""
        if name in UPRIGHT or name in FONTS:
            j = i + 1
            if j < len(toks) and toks[j].t == "*":
                j += 1
            if j >= len(toks):
                break
            e = close(toks, j) if toks[j].t == "{" else j
            inner = toks[j + 1:e] if toks[j].t == "{" else [toks[j]]
            if inner and all(re.fullmatch(r"[A-Za-z0-9]", y.t) for y in inner):
                font = "up" if name in UPRIGHT else name
                out.append(Tok(font + ":" + "".join(y.t for y in inner), x.pos, x.std))
            elif name != "text":
                out.extend(normalize(inner))
            i = e + 1
            continue
        if x.t == "{":
            e = close(toks, i)
            inner = normalize(toks[i + 1:e])
            script = bool(out) and out[-1].t in "_^"
            if script and len(inner) != 1:
                out += [Tok("{", x.pos, x.std)] + inner + [Tok("}", toks[e].pos, x.std)]
            else:
                out += inner
            i = e + 1
            continue
        if x.t != "}":
            out.append(x)
        i += 1
    return out


def match_at(toks, i, pat):
    """toks[i:] が pat に合うとき終わりの位置を返す. □ は一つの記号か {...} に合う."""
    for p in pat:
        if i >= len(toks):
            return None
        if p == "□":
            if toks[i].t == "{":
                i = close(toks, i)
        elif toks[i].t != p:
            return None
        i += 1
    return i


def math_tokens(src, macros, symbols):
    """検査する範囲の数式ごとに, 記号の列を返す."""
    for m in MATH.finditer(src.text):
        if not src.in_lint(m.start()):
            continue
        g = next(k for k in "abcdf" if m.group(k) is not None)
        s = HIDE.sub(lambda q: " " * len(q.group(0)), m.group(g))
        yield normalize(expand(s, m.start(g), macros, symbols))


def wording(ent, must, form):
    what = re.sub(r"\s*\(.*?\)", "", ent.meaning.split(".")[0])
    if must:
        return f"{form} でなく {ent.std} と書く ({what})"
    return f"{form} が「{what}」の意味なら, {ent.std} と書く"


def check(rep, sources, fix, chk):
    if not STY.exists():
        return
    main = sources[0]
    if not re.search(r"\\usepackage(?:\[[^\]]*\])?\{[^}]*\b" + PACKAGE + r"\b[^}]*\}", "".join(s.text for s in sources)):
        rep.add(main, 0, chk, "3.4", f"共通の記法 {PACKAGE}.sty を読み込んでいない. 新しく書く文書なら読み込む (既存の文書はそのままでよい)", preamble=True)
        return
    std = Standard()
    for no, msg in std.errors:
        print(f"{STY.name}:{no}: 一覧の書式の誤り: {msg}")

    macros = dict(std.macros)
    for src in sources:
        for name, mac in read_macros(src.text).items():
            if name in std.macros:
                old, new = ([t.t for t in normalize(expand(x.body, 0, std.macros, set()))] for x in (std.macros[name], mac))
                if old != new:
                    rep.add(src, mac.pos, fix, "3.4", f"共通の記法のマクロ {name} を定義し直している. 別の対象なら別の名前にする", preamble=True)
            macros[name] = mac

    index = {}
    for ent in std.entries:
        for must, form, pat in ent.avoid:
            index.setdefault(pat[0], []).append((ent, must, form, pat))
    hits = {}                               # (記法, 使わない形) -> [要修正か, Source, 位置, 個数, 文面]
    for src in sources:
        for toks in math_tokens(src, macros, std.symbols):
            i = 0
            while i < len(toks):
                x = toks[i]
                for ent, must, form, pat in index.get(x.t, ()):
                    e = match_at(toks, i, pat)
                    if e is None:
                        continue
                    if x.std and all(y.std == x.std for y in toks[i:e]):
                        continue            # 標準のマクロがそのまま出したもの (\Im など)
                    h = hits.setdefault((ent.std, form), [must, src, x.pos, 0, wording(ent, must, form)])
                    h[3] += 1
                font, _, name = x.t.partition(":")
                if name in std.names and font != "up" and not x.std:
                    h = hits.setdefault((name, font), [False, src, x.pos, 0, f"{name} は立体で {std.names[name]} と書く (\\{font}{{{name}}} を使わない)"])
                    h[3] += 1
                i += 1
    for must, src, pos, n, msg in hits.values():
        rep.add(src, pos, fix if must else chk, "3.4", msg + (f". ほか {n - 1} 箇所" if n > 1 else ""))
