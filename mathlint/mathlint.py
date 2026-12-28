"""数学の LaTeX 文書を, 執筆の指示 (math-writing-core.md, math-writing-revise.md) のうち機械的に測れる規則で検査する.

使い方:
    python mathlint.py 主ファイル.tex [...] [--only 要修正] [--max 20]

本文 (\\begin{document} 以降) と, 本文から \\input / \\include したファイルを検査する.
プリアンブルから読み込んだファイルは, \\newtheorem の収集にだけ使う.

出力は「ファイル:行: [種別] 節 内容 | 抜粋」の形である.
- 要修正: 規則に反していることが確実なもの. すべて直す.
- 確認: 違反の疑い. 一つずつ判断し, 違反なら直す.
節は math-writing-core.md と math-writing-revise.md の節番号である.
記号は, 標準記法の一覧 ../tex/mathnotation.sty と照合する (notation.py).
終了コードは, 要修正があれば 1, なければ 0.
"""
import argparse
import bisect
import io
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import notation

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

FIX, CHECK = "要修正", "確認"

# 環境の種類. \newtheorem の見出しから決め, 見つからなければ名前から決める.
DEFAULT_KINDS = {
    "theorem": "stmt", "thm": "stmt", "proposition": "stmt", "prop": "stmt",
    "lemma": "stmt", "lem": "stmt", "corollary": "stmt", "cor": "stmt",
    "claim": "stmt", "conjecture": "stmt", "conj": "stmt", "fact": "stmt",
    "definition": "def", "defn": "def", "dfn": "def", "def": "def", "construction": "def",
    "proof": "proof",
}
TITLE_KINDS = [("def", r"定義|構成"), ("proof", r"証明"),
               ("stmt", r"定理|命題|補題|系|主張|Claim|予想|目標|事実")]

HEADING = re.compile(r"\\(part|chapter|section|subsection|subsubsection)\*?(?:\[[^\]]*\])?\{([^}]*)\}")
LEVEL = {"part": -1, "chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3}


class Source:
    def __init__(self, path, text, lint):
        self.path = path
        self.raw = text
        self.text = mask_verbatim(strip_comments(text))
        self.lint = lint  # [(start, end)] 検査する範囲
        self.line_starts = [0] + [m.end() for m in re.finditer(r"\n", self.text)]

    def line_of(self, pos):
        return bisect.bisect_right(self.line_starts, pos)

    def line_text(self, line):
        lines = self.raw.splitlines()
        return lines[line - 1] if 0 < line <= len(lines) else ""

    def in_lint(self, pos):
        return any(a <= pos < b for a, b in self.lint)


def strip_comments(s):
    return re.sub(r"(?<!\\)%[^\n]*", "", s)


def blank(m):
    return re.sub(r"[^\n]", " ", m.group(0))


def mask_verbatim(s):
    return re.sub(r"\\begin\{(verbatim|lstlisting|minted)\*?\}.*?\\end\{\1\*?\}", blank, s, flags=re.S)


def load(main):
    """主ファイルから \\input / \\include を辿って Source の列を返す."""
    sources, seen = [], set()

    def visit(path, in_body):
        path = path.resolve()
        if path in seen or not path.exists():
            return
        seen.add(path)
        text = path.read_text(encoding="utf-8", errors="replace")
        nc = strip_comments(text)
        b = nc.find("\\begin{document}")
        if b >= 0:
            e = nc.find("\\end{document}")
            lint = [(b, e if e >= 0 else len(nc))]
        else:
            lint = [(0, len(nc))] if in_body else []
        src = Source(path, text, lint)
        sources.append(src)
        for m in re.finditer(r"\\(?:input|include|subfile)\{([^}]+)\}", src.text):
            child = (path.parent / m.group(1).strip())
            if child.suffix != ".tex":
                child = child.with_name(child.name + ".tex")
            if not child.exists():
                child = main.parent / m.group(1).strip()
                if child.suffix != ".tex":
                    child = child.with_name(child.name + ".tex")
            visit(child, src.in_lint(m.start()))

    visit(main, True)
    return sources


def env_kinds(sources):
    kinds = dict(DEFAULT_KINDS)
    for src in sources:
        for m in re.finditer(r"\\newtheorem\*?\{([^}]+)\}(?:\[[^\]]*\])?\{([^}]*)\}", src.text):
            name, title = m.group(1).strip(), m.group(2)
            for kind, pat in TITLE_KINDS:
                if re.search(pat, title):
                    kinds[name] = kind
                    break
            else:
                kinds.setdefault(name, "other")
    return kinds


def environments(src, names):
    """名前が names に入る環境を (名前, 本体の開始, 終了) で返す."""
    out = []
    if not names:
        return out
    pat = re.compile(r"\\begin\{(" + "|".join(re.escape(n) for n in names) + r")\}(?:\[[^\]]*\])?")
    for m in pat.finditer(src.text):
        name = m.group(1)
        e = src.text.find("\\end{" + name + "}", m.end())
        if e < 0:
            continue
        out.append((name, m.end(), e))
    return out


class Report:
    def __init__(self):
        self.items = []

    def add(self, src, pos, sev, sec, msg, preamble=False):
        if not (preamble or src.in_lint(pos)):
            return
        line = src.line_of(pos)
        col = pos - src.line_starts[line - 1]
        text = src.line_text(line)
        a = max(0, col - 25)
        excerpt = text[a:a + 70].strip()
        self.items.append((str(src.path), line, sev, sec, msg, excerpt))


def find(rep, src, pattern, sev, sec, msg, flags=0, region=None, once_per_line=True):
    text = src.text
    a, b = region if region else (0, len(text))
    lines_done = set()
    for m in re.finditer(pattern, text[a:b], flags):
        pos = a + m.start()
        line = src.line_of(pos)
        if once_per_line and line in lines_done:
            continue
        lines_done.add(line)
        rep.add(src, pos, sev, sec, msg)


def check_source(rep, src, kinds, all_refs):
    t = src.text
    stmt_envs = [n for n, k in kinds.items() if k == "stmt"]
    def_envs = [n for n, k in kinds.items() if k == "def"]
    proof_envs = [n for n, k in kinds.items() if k == "proof"]

    # 文体と日本語 (前提パラメータ, 1.2)
    find(rep, src, r"[、。]", FIX, "文体", "句読点は「,」「.」にする")
    find(rep, src, r"我々|とせよ|ところの", FIX, "1.2", "直訳調. 「〜が成り立つ」「〜とする」「〜で定まる」に直す")
    # 「(1)$\Rightarrow$(2)」のような項目間の含意の見出しは除く
    find(rep, src, r"(?<![)）}\]])\s*\$\s*\\(?:Rightarrow|Longrightarrow|implies|therefore|because|iff|Leftrightarrow|Longleftrightarrow)\s*\$(?!\s*[(（\\])",
         FIX, "1.2", "記号を地の文の接続詞に使っている. 「よって」「したがって」などで書く")
    find(rep, src, r"神経", FIX, "1.2", "nerve の訳語は脈体")
    find(rep, src, r"保守的", FIX, "1.2", "conservative は英語のまま書く")
    find(rep, src, r"デカルト(?!閉|積|座標|圏|モノイダル)", FIX, "1.2",
         "引き戻しの意味の cartesian はカルテシアン (デカルトは閉・積だけ)")

    # 1.3 理由のない「明らか」
    for m in re.finditer(r"明らか(?:である|だ|に成り立つ|に従う|に定まる)?\s*[.．]", t):
        prev = t[max(0, m.start() - 150):m.start()]
        sent = re.split(r"[.．]\s", prev)[-1]
        if not re.search(r"より|から|ので|ため|によ|\\ref|\\eqref|を使|の定義", sent):
            rep.add(src, m.start(), CHECK, "1.3", "「明らか」に確認すべき事実が添えられていない")

    # 第2部: 主張と定義の中
    for name, a, b in environments(src, stmt_envs):
        body = t[a:b]
        for m in re.finditer(r"(上の|この|以上の|前節の|前述の|上述の|同じ|先の|これまでの)(設定|状況)", body):
            rep.add(src, a + m.start(), FIX, "2.1", "主張の状況設定を他の箇所に預けている. 対象の型と仮定を主張に書く")
        for m in re.finditer(r"の(設定|状況)のもと", body):
            if not re.match(r"(上の|この|以上の|前節の|前述の|上述の|同じ|先の|これまでの)",
                            body[max(0, m.start() - 6):m.start()][-6:]):
                rep.add(src, a + m.start(), CHECK, "2.1", "設定を参照している. 補題以外なら仮定を主張に書く")
        for m in re.finditer(r"成り立たない|存在しない|破綻|失敗する", body):
            rep.add(src, a + m.start(), CHECK, "4.3", "「〜は成り立たない」型の主張. 拡張先で成り立つ置き換えを示せないか")
    for name, a, b in environments(src, stmt_envs + def_envs):
        body = t[a:b]
        done = set()
        for m in re.finditer(r"(上の|前節の|前の|先の|上で定めた|先に定めた|上述の|前述の)\s*(\$|\\\(|(写像|作用素|対象|束|空間|関手|射|元|記号))", body):
            if m.group(1) in ("上の", "前の", "先の"):
                prev = body[:m.start()].rstrip()
                # 「$M$ 上の」「多様体上の」は「〜の上の」の意味なので除く
                if prev and prev[-1] not in ",.、。(（「:;はをでともて":
                    continue
            line = src.line_of(a + m.start())
            if line not in done:
                done.add(line)
                rep.add(src, a + m.start(), FIX, "2.5", "名前のない参照. 型と場所 (\\ref) を添えて書く")

        # 「$W$, $\rho$ を \S\ref{sec:...} のとおりとする」. 節の参照だけを見る (定義や補題の参照は意味が添えられることが多い)
        for m in re.finditer(r"\\ref\{(?:sec|subsec|ssec|ch|chap|app)[^}]*\}\s*(?:節|章)?\s*(?:の)?(?:とおり|通り)", body):
            rep.add(src, a + m.start(), CHECK, "2.5", "節を指すだけで記号の意味がない. 「$W$ を Weyl 群」のように一句で書く")

    # 記号・規約・設定の節
    heads = [(m.start(), LEVEL[m.group(1)], m.group(2)) for m in HEADING.finditer(t)]
    def_ranges = [(a, b) for _, a, b in environments(src, def_envs)]
    def_lines = set()
    for i, (pos, lev, title) in enumerate(heads):
        if not re.search(r"記号|規約|設定|前提|Notation|Convention", title):
            continue
        end = next((p for p, l, _ in heads[i + 1:] if l <= lev), len(t))
        n_chars = len(re.sub(r"\s", "", t[pos:end]))
        if n_chars > 1500:
            rep.add(src, pos, CHECK, "0.5", f"記号・前提の節が {n_chars} 字ある (目安は半ページ). 文書全体で使うものだけを残し, 他は使う章へ移す")
        if not re.search(r"記号|規約|設定|Notation|Convention", title):
            continue  # 前提だけの節は長さだけを見る
        for m in re.finditer(r"\\(?:textbf|emph)\{|とは[^.]{0,80}?(?:をいう|という)|を[^.]{0,40}?と呼ぶ", t[pos:end]):
            p = pos + m.start()
            if any(a <= p < b for a, b in def_ranges) or src.line_of(p) in def_lines:
                continue
            if re.match(r"\\textbf\{[^{}]*[.．:]\s*\}", t[p:p + 80]):
                continue  # 「\textbf{等質空間.}」のような段落見出し
            def_lines.add(src.line_of(p))
            rep.add(src, p, FIX, "2.2", "記号・設定の節に術語の定義がある. 定義環境に移す")

    # 2.4 地の文の長い状況設定
    outside = re.sub(r"\\begin\{(\w+\*?)\}.*?\\end\{\1\}", blank, t, flags=re.S)
    for m in re.finditer(r"(?:[^\n]*\S[^\n]*\n?)+", outside):
        para = m.group(0)
        if para.count("\n") >= 5 and len(re.findall(r"とする|とし[,，]|をとる|を固定", para)) >= 3:
            rep.add(src, m.start(), CHECK, "2.4", "地の文の長い状況設定. 動機を分け, 後で参照するものは定義環境に移す")

    # 3.3 証明
    for name, a, b in environments(src, proof_envs):
        body = t[a:b]
        lines = body.split("\n")
        if len(lines) >= 15 and not re.search(
                r"方針|帰着|帰納法|背理法|Step|ステップ|Claim|段階|示せば(?:よい|十分)|による\.|に分け|まず", body[:500]):
            rep.add(src, a, CHECK, "3.3", f"{len(lines)} 行の証明の冒頭に方針が見当たらない")
        off = a
        for i, ln in enumerate(lines):
            if i > 0 and re.match(r"\s*(?:\(\s*\d+\s*\)|\(\s*[ivx]+\s*\)|\(?\\(?:eq)?ref\{it:|\\textup\{\()", ln):
                prev = lines[i - 1].rstrip()
                if prev and "\\begin{" + name not in prev and re.search(r"[.．]$|\\\]$|\\end\{[^}]*\}$", prev):
                    rep.add(src, off, FIX, "3.3", "項目の証明が前の段落に続いている. 前に空行を置く")
            off += len(ln) + 1

    # 3.2 要約の表
    find(rep, src, r"\\begin\{(?:tabular|tabularx|longtable)\*?\}", CHECK, "3.2",
         "表がある. 術語・公式の要約の表なら, 性質・データ・位置づけの説明に置き換える")

    # 3.5 番号と参照
    for m in re.finditer(r"\\label\{([^}]*)\}", t):
        lab = m.group(1).strip()
        mm = re.fullmatch(r"([A-Za-z]+):(.+)", lab)
        if not mm or re.fullmatch(r"[0-9]+", mm.group(2)):
            rep.add(src, m.start(), FIX, "3.5", f"ラベル {lab}: 種類の接頭辞と内容を表す名前にする")
        elif mm.group(1) == "eq" and lab not in all_refs:
            rep.add(src, m.start(), CHECK, "3.5", f"式 {lab} は参照されていない. 番号を外す (equation* や \\notag)")
    for m in re.finditer(r"\\begin\{(equation|align|gather|multline)\}(.*?)\\end\{\1\}", t, re.S):
        if "\\label" not in m.group(2) and "\\notag" not in m.group(2) and "\\nonumber" not in m.group(2):
            rep.add(src, m.start(), CHECK, "3.5", "番号付きの式に \\label がない. 参照しないなら番号を外す")
    for m in re.finditer(r"(?<![\\{~\w])(?:定理|命題|補題|系|定義|注意|例|式|図)\s*[0-9]+(?:\.[0-9]+)+|第\s*[0-9]+\s*(?:章|節)", t):
        before, after = t[max(0, m.start() - 80):m.start()], t[m.end():m.end() + 40]
        if re.search(r"\\cite[a-z]*\[[^\]]*$|\[[^\]]*$|文献|\\cite|\][\s~]*(?:の)?[\s~]*$", before[-40:]) or re.match(r"\s*(?:of|in)?\s*\\cite", after) \
                or re.search(r"\\cite", after[:25]):
            continue
        rep.add(src, m.start(), CHECK, "3.5", "番号を手で書いている. 文書内なら \\ref で参照する (外部文献の番号ならよい)")

    # 3.3 一行に詰めた式変形
    for m in re.finditer(r"(?<!\\)\\\[(.*?)\\\]|\\begin\{equation\*?\}(.*?)\\end\{equation\*?\}|\$\$(.*?)\$\$", t, re.S):
        body = next(g for g in m.groups() if g is not None)
        n_rel = longest_chain(body)
        if n_rel >= 4:
            rep.add(src, m.start(), CHECK, "3.3", f"一行に関係記号が {n_rel} 個続いている. 途中に理由が要るなら align* で整列し, 理由を行の右端に書く")
    find(rep, src, r"(?:[一二三四五六]つ目|第[一二三四五六])の(?:等号|不等号|等式|不等式|同型|同値)(?=[はがをでも, ,])", CHECK, "3.3",
         "式変形を番号で数えて説明している. align* の行に理由を付けるか, (a), (b) の印で指す")

    # 4.3 評価語
    find(rep, src, r"重要な|重要である|美しい|強力な|驚くべき|見事な", CHECK, "4.3", "根拠のない評価語")


RELATION = re.compile(r"(?<![\\<>!:])=|\\(?:simeq|cong|equiv|leq?|geq?|leqslant|geqslant|approx)(?![A-Za-z])|(?<!\\)[<>]")


def longest_chain(body):
    """別行立ての式で, 一続きの関係記号の最大個数を返す. 複数行の式と図式は 0 とする."""
    if re.search(r"\\\\|\\begin\{", body):
        return 0
    for pat in (r"\{[^{}]*\}", r"\([^()]*\)|\[[^\[\]]*\]"):  # 添字や括弧の中の関係記号は数えない
        prev = None
        while prev != body:
            prev, body = body, re.sub(pat, " ", body)
    parts = re.split(r"\\q?quad(?![A-Za-z])|[,;，]|\\(?:Leftrightarrow|Rightarrow|iff|implies)(?![A-Za-z])", body)
    return max(len(RELATION.findall(p)) for p in parts)


def check_intro(rep, sources):
    main = sources[0]
    tops = []
    for src in sources:
        if not src.lint:
            continue
        for m in HEADING.finditer(src.text):
            if src.in_lint(m.start()):
                tops.append((LEVEL[m.group(1)], m.group(2), src, m.start()))
    if not tops:
        return
    top = min(l for l, *_ in tops if l >= 0) if any(l >= 0 for l, *_ in tops) else 1
    firsts = [x for x in tops if x[0] == top]
    if len(firsts) >= 3 and not re.search(r"序|はじめに|導入|Introduction|概要|目的", firsts[0][1]):
        _, title, src, pos = firsts[0]
        rep.add(src, pos, CHECK, "0.5", f"最初の章「{title}」が序でない. 序で要点を述べたか")
    elif len(firsts) >= 3:
        _, title, src, pos = firsts[0]
        end = firsts[1][3] if firsts[1][2] is src else len(src.text)
        n_chars = len(re.sub(r"\s", "", src.text[pos:end]))
        if n_chars > 1000:
            rep.add(src, pos, CHECK, "0.5", f"序が {n_chars} 字ある (目安は半ページ). 要点の一段落だけを残し, 他は本編へ移す")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--only", choices=[FIX, CHECK], help="この種別だけを表示する")
    ap.add_argument("--max", type=int, default=15, help="同じファイルの同じ規則について表示する上限 (既定 15)")
    args = ap.parse_args()

    total = Counter()
    for f in args.files:
        path = Path(f)
        if not path.exists():
            print(f"{f}: ファイルがない")
            continue
        sources = load(path)
        kinds = env_kinds(sources)
        refs = set()
        for src in sources:
            for m in re.finditer(r"\\(?:eqref|ref|cref|Cref|autoref|pageref|labelcref)\*?\{([^}]*)\}", src.text):
                refs.update(x.strip() for x in m.group(1).split(","))
        rep = Report()
        for src in sources:
            if src.lint:
                check_source(rep, src, kinds, refs)
        check_intro(rep, sources)
        notation.check(rep, sources, FIX, CHECK)

        shown = defaultdict(int)
        hidden = Counter()
        for path_s, line, sev, sec, msg, ex in sorted(set(rep.items), key=lambda x: (x[0], x[1])):
            total[sev] += 1
            if args.only and sev != args.only:
                continue
            key = (path_s, sec, msg.split(".")[0])
            shown[key] += 1
            if shown[key] > args.max:
                hidden[key] += 1
                continue
            try:
                shown_path = str(Path(path_s).relative_to(Path.cwd()))
            except ValueError:
                shown_path = path_s
            print(f"{shown_path}:{line}: [{sev}] {sec} {msg} | {ex}")
        for (p, sec, msg), n in hidden.items():
            print(f"{Path(p).name}: [{sec}] {msg} ... ほか {n} 件")
    print(f"\n要修正 {total[FIX]} 件, 確認 {total[CHECK]} 件")
    sys.exit(1 if total[FIX] else 0)


if __name__ == "__main__":
    main()
