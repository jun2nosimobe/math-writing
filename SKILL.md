---
name: math-writing
description: 日本語の数学の LaTeX 文書 (ノート, 解説, 論文の草稿, PDF にする文章) を書く・書き直す・推敲するときに使う. 執筆の規則, 標準記法のマクロ, 機械的な検査 (mathlint) からなる.
---

# 数学の文書を書く

ファイルはすべて, この SKILL.md と同じフォルダにある.

1. 書き始める前に `math-writing-core.md` (本体) を全部読み, それに従う. 推敲のファイルはまだ読まない.
2. 新しい文書では `tex/mathnotation.sty` も読み, プリアンブルで読み込む. 使う環境の TeX から見つからなければ (`kpsewhich mathnotation.sty` が何も返さなければ), 文書と同じフォルダに複製する.
3. 本編を書く.
4. 書き終えたら `math-writing-revise.md` (推敲) を全部読み, その手順で直す. 途中で `mathlint/mathlint.py` を実行する.

想定読者, 出力形式, 文体は, 利用者の指示や CLAUDE.md に指定があればそれを使う. なければ本体の既定に従う.
