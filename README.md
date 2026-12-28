# math-writing

AI に日本語の数学の文書 (LaTeX) を書かせるときの指示書と, その道具です. 読者が誤解なく, 少ない労力で要点と仕組みをつかめる文章を目標にしています.

| ファイル | 内容 | 使うとき |
|---|---|---|
| [math-writing-core.md](math-writing-core.md) | 執筆の規則 (全体の流れ, 主張の書き方, 証明の丁寧さ, 書かないもの) | 書く前に読ませる |
| [math-writing-revise.md](math-writing-revise.md) | 推敲の手順と細則 (言い回し, 訳語, 図式, 式変形, 見本, チェックリスト) | 本編を書き終えてから読ませる |
| [tex/mathnotation.sty](tex/mathnotation.sty) | 標準記法の一覧を兼ねたマクロ集 | プリアンブルで読み込む |
| [mathlint/](mathlint/) | 規則のうち機械的に測れるものの検査 | コンパイルの後に実行する |
| [SKILL.md](SKILL.md) | Claude Code のスキルとしての入口 | Claude Code が自動で読む |

指示書を二つに分けているのは, 書く前に細則まで読ませると, 大きな方針が埋もれるからです. 後から一か所ずつ直せることは, 推敲の側に置いています.

## 使い方

### Claude Code

スキルのフォルダに clone します.

```
git clone https://github.com/jun2nosimobe/math-writing.git ~/.claude/skills/math-writing
```

あとは「〜についてノートを書いて」のように頼むと, スキルが使われます. `/math-writing` で明示的に呼ぶこともできます. 更新は `git pull` です.

### ほかの AI

`math-writing-core.md` を渡して書かせ, 書き終わったら `math-writing-revise.md` を渡して直させます. `mathnotation.sty` も最初に渡すと, 記号が揃います.

## 標準記法 (mathnotation.sty)

文書ごとに記号が変わるのを防ぐためのマクロ集です. 各行に, 意味と使わない形が書いてあります.

TeX から見つかる場所に置くか, 文書と同じフォルダに複製し, 他のパッケージの後で読み込みます.

```latex
\usepackage{mathnotation}
```

どのフォルダからも使えるようにするには, 次の場所に複製します (TeX Live の場合).

```
$(kpsewhich -var-value=TEXMFHOME)/tex/latex/mathnotation/mathnotation.sty
```

`.tex` を人に渡すときは, このファイルも添えてください.

## 検査 (mathlint)

Python 3 だけで動きます. 追加のパッケージは要りません.

```
python mathlint/mathlint.py 主ファイル.tex
```

- **要修正**: 規則に反していることが確実なもの.
- **確認**: 違反の疑い. 一つずつ見て判断します.

`\input` したファイルも検査します. `mathnotation` を読み込んだ文書では, 独自マクロを展開し, 出力される記号の形で標準記法と照合します.

## 自分用に変える

- **想定読者**: 既定は本体の「前提パラメータ」にあります. 自分の `CLAUDE.md` に「数学の文書の想定読者: 〜」と書けば, そちらが使われます.
- **記法**: `tex/mathnotation.sty` だけを直します. mathlint はこのファイルを読むので, 検査も一緒に変わります. 書式はファイルの冒頭にあります.
- **訳語**: `math-writing-revise.md` の 1.2 の表にあります. 脈体, カルテシアン, 冪等などは好みの分かれる選択なので, 必要なら変えてください. nerve, conservative, cartesian は `mathlint/mathlint.py` も見ているので, 変えるときは両方を直します.

## ライセンス

[0BSD](LICENSE) です. 断りなく自由に使い, 変え, 配ってかまいません.
