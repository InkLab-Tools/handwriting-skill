# Handwriting from PDF

A Codex skill and local Python toolkit for turning **your own vector handwriting** into reusable glyphs and composing black-and-white PDF notes with math. The demo is synthetic. No personal handwriting profile is bundled.

从保留笔画路径的手写 PDF 提取字形，统一笔画粗细，用多份样本和轻微的轮廓变化排写英文、数字和公式。可以保留原有的电子表格与插图。

![Synthetic demo of repeated letters, indices and fractions](tests/synthetic.png)

上图的所有笔画都由 [demo.py](tests/demo.py) 生成。真实使用时，每个人在自己的设备上建立笔迹库。

## Install / 安装

Use Python 3.10+ on macOS or Linux. Run the commands below in a terminal. The virtual environment can also run the tools without Codex.

~~~sh
git clone https://github.com/InkLab-Tools/handwriting-skill.git
cd handwriting-skill
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r handwriting-from-pdf/requirements.txt
~~~

To install the skill for your local Codex account, copy just the skill directory. This command skips an existing installation.

~~~sh
skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills"
if [ ! -e "$skills/handwriting-from-pdf" ]; then
  cp -R handwriting-from-pdf "$skills/"
fi
~~~

打开新的 Codex 对话，提供 Python 虚拟环境路径和自己的笔迹 PDF，试试下面的提示词。

> 用 $handwriting-from-pdf 读取我的手写 PDF，先查看笔画索引，挑出同一个字母的不同写法，检查 i 的点和 f 的横。把笔迹库保存在仓库外的本地目录里，再排一页带分数和上下标的样稿。

> Use $handwriting-from-pdf to build a local profile from my vector notes. Check the glyph sheet, then render a sample with repeated letters and equations. Keep my files outside the repository.

## Try the synthetic demo / 不用个人文件试跑

Run from the repository root with the environment active. Choose a fresh demo folder for each run. Open the generated work/demo/result.pdf and compare it to the preview.

~~~sh
python tests/demo.py work/demo
python handwriting-from-pdf/scripts/profile.py extract work/demo/sample.pdf 1 work/demo/indexed
python handwriting-from-pdf/scripts/profile.py build work/demo/labels.json work/demo/profile
python handwriting-from-pdf/scripts/render.py work/demo/profile/ink.json work/demo/layout.json work/demo/result.pdf
~~~

## How it works / 自己建库

1. **Extract** — Export a page that preserves pen paths. Inspect the numbered index.pdf and the page preview. 扫描件、照片和只有印刷字体的 PDF 不能直接提取手写笔画。
2. **Label** — Group stroke IDs into characters in labels.json. Codex can help inspect the sheet. Check every grouping. 一个字可以有多份样本。笔画编号随文件变化，示例编号只适用于示例。
3. **Build** — Normalize size and approximate pen width, then check proof.pdf. 保存 ink.json，后续排版直接复用。这个过程需要挑选和核对字形，没有自动识别整页文字。
4. **Render** — Compose lines with a small math syntax and a reproducible seed. 用 layout.json 指定每一行的位置、字号和分页。支持分数、上下标、求和、括号及 PDF 图表裁切。主要面向英文与数学符号，其他字符需自行提供样本和尺寸。

See [file formats, math syntax and examples](handwriting-from-pdf/references/workflow.md) and the [Codex workflow](handwriting-from-pdf/SKILL.md). Run the tests with `python -m unittest discover -s tests -v`.

## Privacy / 隐私

Only use handwriting you own or are authorized to use. Keep all real inputs, mapping files, profiles and output PDFs outside the Git checkout. The Python tools run locally without sending files to a service. If using a hosted AI assistant, check its data settings before providing documents. PDF clipping may embed hidden parts of the source page. Use sanitized figure files for sharing.

请把原稿、字形映射、笔迹库和生成文件保存在仓库之外。脚本本身不联网。若让云端助手查看原稿，请先确认数据设置。分享图表前应使用仅含所需图表的源文件，裁切视图可能保留原页的其他内容。

## License

[MIT](LICENSE) covers this repository's original code and synthetic demo. Third-party dependencies have their own licenses. See [PyMuPDF](https://github.com/pymupdf/PyMuPDF) for its AGPL and commercial options.
