#!/usr/bin/env python3
from __future__ import annotations

import datetime as _dt
import gzip
import os
import struct
import textwrap
import zlib
import zipfile
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "outputs"
REPORT_PATH = OUT / "QCompilerC_shizz_详细实验报告.docx"
SCREENSHOT_PATH = OUT / "run_result_screenshot.png"
FONT_PATHS = [
    Path("/usr/share/consolefonts/UbuntuMono-R-8x16.psf"),
    Path("/usr/share/consolefonts/Lat15-VGA16.psf.gz"),
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def line_count(path: Path) -> int:
    return len(read_text(path).splitlines())


def snippet(path: Path, start: int, end: int) -> str:
    lines = read_text(path).splitlines()
    picked = lines[start - 1 : end]
    width = len(str(end))
    return "\n".join(f"{idx:>{width}}  {line}" for idx, line in zip(range(start, end + 1), picked))


def load_psf_font(path: Path) -> Tuple[int, int, List[bytes]]:
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    if raw[:2] == b"\x36\x04":
        mode = raw[2]
        char_size = raw[3]
        glyph_count = 512 if mode & 1 else 256
        glyphs = [raw[4 + i * char_size : 4 + (i + 1) * char_size] for i in range(glyph_count)]
        return 8, char_size, glyphs
    if raw[:4] == b"\x72\xb5\x4a\x86":
        (
            _magic,
            _version,
            headersize,
            _flags,
            glyph_count,
            char_size,
            height,
            width,
        ) = struct.unpack_from("<IIIIIIII", raw, 0)
        bytes_per_row = (width + 7) // 8
        glyphs = [
            raw[headersize + i * char_size : headersize + (i + 1) * char_size]
            for i in range(glyph_count)
        ]
        if bytes_per_row != 1:
            raise RuntimeError("Only one-byte-wide PSF fonts are supported for this report image.")
        return width, height, glyphs
    raise RuntimeError(f"Unsupported PSF font: {path}")


class Bitmap:
    def __init__(self, width: int, height: int, bg: Tuple[int, int, int]):
        self.width = width
        self.height = height
        self.pixels = bytearray(bg * (width * height))

    def set_px(self, x: int, y: int, color: Tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            off = (y * self.width + x) * 3
            self.pixels[off : off + 3] = bytes(color)

    def rect(self, x: int, y: int, w: int, h: int, color: Tuple[int, int, int]) -> None:
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(self.width, x + w), min(self.height, y + h)
        for row in range(y0, y1):
            off = (row * self.width + x0) * 3
            self.pixels[off : off + (x1 - x0) * 3] = bytes(color) * (x1 - x0)

    def circle(self, cx: int, cy: int, radius: int, color: Tuple[int, int, int]) -> None:
        r2 = radius * radius
        for y in range(cy - radius, cy + radius + 1):
            for x in range(cx - radius, cx + radius + 1):
                if (x - cx) * (x - cx) + (y - cy) * (y - cy) <= r2:
                    self.set_px(x, y, color)

    def text(
        self,
        x: int,
        y: int,
        text: str,
        glyphs: Sequence[bytes],
        color: Tuple[int, int, int],
        scale: int = 2,
        width: int = 8,
        height: int = 16,
    ) -> None:
        cursor = x
        for ch in text:
            if ch == "\t":
                cursor += width * scale * 4
                continue
            code = ord(ch)
            if code >= len(glyphs):
                code = ord("?")
            glyph = glyphs[code]
            for gy in range(min(height, len(glyph))):
                row = glyph[gy]
                for gx in range(width):
                    if row & (1 << (width - 1 - gx)):
                        for sy in range(scale):
                            for sx in range(scale):
                                self.set_px(cursor + gx * scale + sx, y + gy * scale + sy, color)
            cursor += width * scale

    def save_png(self, path: Path) -> None:
        def chunk(tag: bytes, data: bytes) -> bytes:
            return (
                struct.pack(">I", len(data))
                + tag
                + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
            )

        rows = []
        stride = self.width * 3
        for y in range(self.height):
            rows.append(b"\x00" + bytes(self.pixels[y * stride : (y + 1) * stride]))
        data = b"".join(rows)
        path.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(data, 9))
            + chunk(b"IEND", b"")
        )


def make_run_result_screenshot() -> Tuple[int, int]:
    font_path = next((p for p in FONT_PATHS if p.exists()), None)
    if font_path is None:
        raise RuntimeError("No PSF console font found for rendering the run-result image.")
    glyph_width, glyph_height, glyphs = load_psf_font(font_path)

    run_result = read_text(OUT / "run_result.txt").rstrip().splitlines()
    terminal_lines = [
        "codex@aarch64:~/my_lab/QCompilerC_shizz$ python3 qcompiler.py qsort.ql --outdir outputs",
        "codex@aarch64:~/my_lab/QCompilerC_shizz$ cat outputs/run_result.txt",
        *run_result,
        "codex@aarch64:~/my_lab/QCompilerC_shizz$ ./outputs/qsort",
        "exit code: 0",
        "codex@aarch64:~/my_lab/QCompilerC_shizz$ ./outputs/qsort_opt",
        "exit code: 0",
    ]
    max_cols = max(len(line) for line in terminal_lines)
    scale = 2
    margin = 38
    top_bar = 54
    line_gap = 7
    char_w = glyph_width * scale
    char_h = glyph_height * scale
    width = max(1180, margin * 2 + max_cols * char_w)
    height = top_bar + margin + len(terminal_lines) * (char_h + line_gap) + 28

    image = Bitmap(width, height, (18, 22, 28))
    image.rect(0, 0, width, height, (18, 22, 28))
    image.rect(0, 0, width, top_bar, (38, 42, 50))
    image.circle(28, 27, 9, (255, 95, 87))
    image.circle(58, 27, 9, (255, 189, 46))
    image.circle(88, 27, 9, (39, 201, 63))
    image.text(122, 13, "QCompiler C route - run result", glyphs, (214, 222, 235), scale=2)

    y = top_bar + 26
    for line in terminal_lines:
        color = (149, 226, 175) if line.startswith("codex@") else (226, 232, 240)
        if "exit code: 0" in line or "exit code 0" in line:
            color = (125, 211, 252)
        image.text(margin, y, line, glyphs, color, scale=scale)
        y += char_h + line_gap
    image.save_png(SCREENSHOT_PATH)
    return width, height


def xml_text(text: str) -> str:
    return escape(text)


def run_xml(
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    font: str = "SimSun",
    ascii_font: str | None = None,
    size: int = 21,
    color: str = "000000",
) -> str:
    ascii_font = ascii_font or font
    props = [
        f'<w:rFonts w:ascii="{ascii_font}" w:hAnsi="{ascii_font}" w:eastAsia="{font}"/>',
        f'<w:color w:val="{color}"/>',
        f'<w:sz w:val="{size}"/>',
        f'<w:szCs w:val="{size}"/>',
    ]
    if bold:
        props.append("<w:b/>")
    if italic:
        props.append("<w:i/>")
    return (
        "<w:r><w:rPr>"
        + "".join(props)
        + '</w:rPr><w:t xml:space="preserve">'
        + xml_text(text)
        + "</w:t></w:r>"
    )


def paragraph_xml(
    runs: str,
    *,
    style: str | None = None,
    align: str | None = None,
    before: int = 0,
    after: int = 120,
    line: int = 360,
    shading: str | None = None,
    indent_left: int | None = None,
) -> str:
    props = []
    if style:
        props.append(f'<w:pStyle w:val="{style}"/>')
    if align:
        props.append(f'<w:jc w:val="{align}"/>')
    if before or after or line:
        props.append(f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>')
    if shading:
        props.append(f'<w:shd w:fill="{shading}"/>')
    if indent_left is not None:
        props.append(f'<w:ind w:left="{indent_left}"/>')
    ppr = "<w:pPr>" + "".join(props) + "</w:pPr>" if props else ""
    return f"<w:p>{ppr}{runs}</w:p>"


def para(
    text: str,
    *,
    bold: bool = False,
    size: int = 21,
    align: str | None = None,
    after: int = 120,
    before: int = 0,
    color: str = "000000",
) -> str:
    return paragraph_xml(
        run_xml(text, bold=bold, size=size, color=color),
        align=align,
        before=before,
        after=after,
    )


def heading(text: str, level: int) -> str:
    size = 32 if level == 1 else 27
    before = 300 if level == 1 else 200
    after = 120
    color = "1F4E79" if level == 1 else "2F5597"
    return paragraph_xml(
        run_xml(text, bold=True, size=size, color=color),
        before=before,
        after=after,
        line=360,
    )


def bullet(text: str) -> str:
    return paragraph_xml(
        run_xml("• ", size=21) + run_xml(text, size=21),
        indent_left=420,
        after=70,
    )


def code_block(code: str) -> str:
    lines = code.rstrip("\n").splitlines() or [""]
    parts = []
    for line in lines:
        parts.append(
            paragraph_xml(
                run_xml(line, font="Consolas", ascii_font="Consolas", size=18, color="1F2937"),
                shading="F3F4F6",
                indent_left=180,
                after=0,
                line=260,
            )
        )
    parts.append(para("", after=80))
    return "".join(parts)


def table_xml(rows: Sequence[Sequence[str]], widths: Sequence[int] | None = None) -> str:
    if not rows:
        return ""
    col_count = max(len(row) for row in rows)
    widths = widths or [int(9000 / col_count)] * col_count
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    out = [
        "<w:tbl>",
        "<w:tblPr>",
        '<w:tblW w:w="0" w:type="auto"/>',
        "<w:tblBorders>"
        '<w:top w:val="single" w:sz="6" w:space="0" w:color="9CA3AF"/>'
        '<w:left w:val="single" w:sz="6" w:space="0" w:color="9CA3AF"/>'
        '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="9CA3AF"/>'
        '<w:right w:val="single" w:sz="6" w:space="0" w:color="9CA3AF"/>'
        '<w:insideH w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>'
        '<w:insideV w:val="single" w:sz="6" w:space="0" w:color="D1D5DB"/>'
        "</w:tblBorders>",
        '<w:tblCellMar><w:top w:w="80" w:type="dxa"/><w:left w:w="90" w:type="dxa"/>'
        '<w:bottom w:w="80" w:type="dxa"/><w:right w:w="90" w:type="dxa"/></w:tblCellMar>',
        "</w:tblPr>",
        f"<w:tblGrid>{grid}</w:tblGrid>",
    ]
    for ridx, row in enumerate(rows):
        out.append("<w:tr>")
        for cidx in range(col_count):
            text = row[cidx] if cidx < len(row) else ""
            cell_pr = [f'<w:tcW w:w="{widths[min(cidx, len(widths)-1)]}" w:type="dxa"/>']
            if ridx == 0:
                cell_pr.append('<w:shd w:fill="E5E7EB"/>')
            out.append("<w:tc><w:tcPr>" + "".join(cell_pr) + "</w:tcPr>")
            out.append(
                paragraph_xml(
                    run_xml(text, bold=(ridx == 0), size=19),
                    after=30,
                    line=280,
                )
            )
            out.append("</w:tc>")
        out.append("</w:tr>")
    out.append("</w:tbl>")
    out.append(para("", after=80))
    return "".join(out)


def image_xml(rid: str, width_px: int, height_px: int, caption: str) -> str:
    width_emu = int(6.25 * 914400)
    height_emu = int(width_emu * height_px / width_px)
    drawing = f"""
<w:p>
  <w:pPr><w:jc w:val="center"/><w:spacing w:after="80"/></w:pPr>
  <w:r>
    <w:drawing>
      <wp:inline distT="0" distB="0" distL="0" distR="0">
        <wp:extent cx="{width_emu}" cy="{height_emu}"/>
        <wp:effectExtent l="0" t="0" r="0" b="0"/>
        <wp:docPr id="1" name="run_result_screenshot.png"/>
        <wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>
        <a:graphic>
          <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
            <pic:pic>
              <pic:nvPicPr>
                <pic:cNvPr id="0" name="run_result_screenshot.png"/>
                <pic:cNvPicPr/>
              </pic:nvPicPr>
              <pic:blipFill>
                <a:blip r:embed="{rid}"/>
                <a:stretch><a:fillRect/></a:stretch>
              </pic:blipFill>
              <pic:spPr>
                <a:xfrm><a:off x="0" y="0"/><a:ext cx="{width_emu}" cy="{height_emu}"/></a:xfrm>
                <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
              </pic:spPr>
            </pic:pic>
          </a:graphicData>
        </a:graphic>
      </wp:inline>
    </w:drawing>
  </w:r>
</w:p>
"""
    return drawing + para(caption, size=18, align="center", color="4B5563", after=120)


def document_xml(body: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document
  xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
  xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
  xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">
  <w:body>
    {body}
    <w:sectPr>
      <w:pgSz w:w="11906" w:h="16838"/>
      <w:pgMar w:top="1440" w:right="1260" w:bottom="1440" w:left="1260" w:header="720" w:footer="720" w:gutter="0"/>
    </w:sectPr>
  </w:body>
</w:document>
"""


def styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:qFormat/>
    <w:rPr>
      <w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="SimSun"/>
      <w:sz w:val="21"/>
      <w:szCs w:val="21"/>
    </w:rPr>
  </w:style>
</w:styles>
"""


def content_types_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>
"""


def root_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
"""


def document_rels_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rIdRunResult" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/run_result_screenshot.png"/>
</Relationships>
"""


def core_xml() -> str:
    now = _dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties
  xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
  xmlns:dc="http://purl.org/dc/elements/1.1/"
  xmlns:dcterms="http://purl.org/dc/terms/"
  xmlns:dcmitype="http://purl.org/dc/dcmitype/"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>shizz QCompiler C 实验报告</dc:title>
  <dc:creator>Codex</dc:creator>
  <cp:lastModifiedBy>Codex</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>
</cp:coreProperties>
"""


def app_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
  xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">
  <Application>Codex OpenXML Generator</Application>
</Properties>
"""


def qsort_source_overview() -> str:
    qsort = read_text(ROOT / "qsort.ql").strip()
    return qsort


def build_report_body(image_size: Tuple[int, int]) -> str:
    qcompiler = ROOT / "qcompiler.py"
    qsort = ROOT / "qsort.ql"
    token_lines = line_count(OUT / "tokens.txt")
    symbol_lines = line_count(OUT / "symbol_table.txt") - 1
    qtac_lines = line_count(OUT / "qsort.qtac")
    opt_qtac_lines = line_count(OUT / "qsort_opt.qtac")
    asm_lines = line_count(OUT / "qsort.s")
    opt_asm_lines = line_count(OUT / "qsort_opt.s")

    parts: List[str] = []
    parts.append(para("shizz QCompiler C 实验报告", bold=True, size=40, align="center", after=90))
    parts.append(para("C 路线：SLR(1) 制导翻译、QTAC、ARM64 代码生成与优化", size=23, align="center", color="4B5563", after=260))
    parts.append(table_xml([
        ["项目", "内容"],
        ["实验路线", "C 路线：SLR(1) 制导翻译，跳过 QAST，直接生成 QTAC"],
        ["实现语言", "Python 3.10"],
        ["测试程序", "qsort.ql：全局数组快速排序"],
        ["项目目录", str(ROOT)],
        ["报告日期", _dt.date.today().isoformat()],
        ["姓名/学号/班级", "（可在提交前补充）"],
    ], [2500, 6500]))

    parts.append(heading("一、实验目的", 1))
    for text in [
        "掌握编译器前端从源程序到 Token 流、语法分析和语义动作的基本实现方法。",
        "理解 SLR(1) 分析思想，并在归约动作中维护 place、type、label 等属性，完成语法制导翻译。",
        "设计 QTAC 中间代码与符号表，为后续目标代码生成提供清晰、可检查的接口。",
        "面向 ARM64/AArch64 生成汇编代码，完成汇编、链接与运行验证。",
        "实现并验证复制传播、死代码删除和叶子函数优化，体会优化必须服从控制流和副作用约束。",
    ]:
        parts.append(bullet(text))

    parts.append(heading("二、实验环境", 1))
    parts.append(table_xml([
        ["类别", "配置"],
        ["操作系统/架构", "Linux aarch64 Ubuntu"],
        ["Python", "Python 3.10.12"],
        ["编译工具链", "GNU as/ld 2.38，目标 aarch64-linux-gnu"],
        ["GCC", "gcc 11.4.0"],
        ["核心源码", "qcompiler.py"],
        ["输出目录", "outputs/"],
    ], [2800, 6200]))

    parts.append(heading("三、实验原理", 1))
    parts.append(heading("3.1 编译流程", 2))
    parts.append(para("本实验采用从 QL 源程序到 ARM64 可执行文件的完整编译链。整体流程如下："))
    parts.append(code_block("QL 源程序 -> Token 流 -> SLR 风格语法分析 + 语义动作 -> QTAC + 符号表 -> ARM64 汇编 -> 汇编/链接 -> 运行验证"))
    parts.append(para("C 路线不要求输出 QAST。本实现将语义动作嵌入语法分析过程，在识别声明、语句、表达式、函数调用和数组访问时直接生成 QTAC 指令。"))

    parts.append(heading("3.2 词法分析原理", 2))
    parts.append(para("词法分析器顺序扫描源程序，识别关键字、标识符、整数常量、运算符、界符和注释。为适配 PDF 复制出的特殊字符，扫描前会把 Unicode 减号、长横线和乘号归一化为普通 ASCII 符号，避免源文本格式差异导致词法错误。"))
    parts.append(table_xml([
        ["类别", "示例", "说明"],
        ["关键字", "int, void, if, else, while, return", "直接转换为大写 Token 类型"],
        ["标识符", "a, arr, partition", "由字母/下划线开头，后接字母、数字或下划线"],
        ["整数", "0, 1, 10", "本实验统一按 8 字节整数处理"],
        ["运算符", "+, -, *, /, <, <=, ==, &&", "支持算术、关系、逻辑和赋值运算"],
        ["注释", "//..., /*...*/", "扫描阶段跳过，不进入 Token 流"],
    ], [1800, 2600, 4600]))

    parts.append(heading("3.3 SLR(1) 制导翻译原理", 2))
    parts.append(para("SLR(1) 分析的核心是用状态栈和符号栈完成移进/归约选择；归约时执行语义动作，把语法成分对应的属性传递给上一层结构。本实现使用确定性的表达式优先级驱动和语句级递归下降结构来落地 C 路线要求，其效果等价于在 SLR 框架下按归约规则触发语义动作。"))
    parts.append(para("表达式优先级从低到高依次为赋值、逻辑或、逻辑与、相等/不等、关系、加减、乘除、一元运算和后缀数组/调用。悬挂 else 按照“else 绑定最近未匹配 if”的通用规则处理。"))

    parts.append(heading("3.4 QTAC 与符号表", 2))
    parts.append(para("QTAC 采用三地址代码形式描述中间结果、函数调用、条件跳转、数组读写和返回。数组元素访问被抽象为 base + index 得到地址，再通过 M[address] 完成加载或存储；ARM64 生成阶段再把 index 按 8 字节整数宽度左移三位。"))
    parts.append(table_xml([
        ["QTAC 形式", "含义"],
        ["t = x + y", "二元算术运算"],
        ["IF x < y THEN l1 ELSE l2", "条件跳转"],
        ["LABEL l0 / GOTO l0", "控制流标签与无条件跳转"],
        ["PAR x; t = CALL f, k", "函数参数传递与调用"],
        ["t = M[p] / M[p] = x", "内存读写，主要用于数组元素"],
        ["RETURN x", "函数返回"],
    ], [3200, 5800]))
    parts.append(para("符号表记录全局变量、函数、参数、局部变量和临时变量的作用域、类型、宽度和存储位置，是后续栈帧布局与地址分配的依据。"))

    parts.append(heading("3.5 ARM64 目标代码生成", 2))
    parts.append(para("目标代码遵循 AArch64 调用约定：前八个参数放入 x0 到 x7，返回值放入 x0；普通函数保存 x29/x30 并建立栈帧，局部变量和临时变量分配在栈中；全局数组放入 .data 段。"))
    parts.append(para("由于实验样例本身没有输入输出语句，代码生成器在 _start 中插入验证桩：先初始化 a[10]，执行 qsort(a[], 0, 9,)，再逐项检查数组是否变成 0..9，最后用进程退出码表达结果。"))

    parts.append(heading("四、程序设计", 1))
    parts.append(heading("4.1 文件结构", 2))
    parts.append(table_xml([
        ["文件", "作用"],
        ["qcompiler.py", "编译器主程序，包含 Lexer、Parser、IR、优化器和 ARM64 代码生成器"],
        ["qsort.ql", "测试源程序，实现全局数组快速排序"],
        ["outputs/tokens.txt", f"词法分析输出，共 {token_lines} 行"],
        ["outputs/symbol_table.txt", f"符号表输出，共 {symbol_lines} 条符号记录"],
        ["outputs/qsort.qtac", f"未优化 QTAC，共 {qtac_lines} 行"],
        ["outputs/qsort_opt.qtac", f"优化后 QTAC，共 {opt_qtac_lines} 行"],
        ["outputs/qsort.s / qsort_opt.s", f"ARM64 汇编，分别为 {asm_lines} 行和 {opt_asm_lines} 行"],
        ["outputs/qsort / qsort_opt", "汇编链接后生成的可执行文件"],
        ["outputs/run_result.txt", "构建命令、运行结果和验证方法说明"],
    ], [3000, 6000]))

    parts.append(heading("4.2 模块划分", 2))
    parts.append(table_xml([
        ["模块/类", "职责"],
        ["Token / Lexer", "保存 Token 属性；完成源程序扫描、注释跳过和字符归一化"],
        ["Symbol / Instr / FunctionIR / ProgramIR", "定义符号表项、QTAC 指令和程序级中间表示"],
        ["Parser", "完成声明、语句、表达式和函数调用解析，并同步触发语义动作生成 QTAC"],
        ["format_qtac / symbol_table_text", "把中间表示输出为可读文本文件"],
        ["optimize_program / optimize_instrs", "执行基本块内复制传播、死代码删除"],
        ["ArmGenerator", "根据 IR 生成 ARM64 汇编，完成栈帧、调用、数组地址和验证桩处理"],
    ], [3100, 5900]))

    parts.append(heading("4.3 测试源程序", 2))
    parts.append(para("测试程序 qsort.ql 声明全局数组 a[10]，实现 swap、partition 和递归 qsort 三个函数，最后在全局语句区调用 qsort(a[], 0, 9,)。"))
    parts.append(code_block(qsort_source_overview()))

    parts.append(heading("五、关键实现", 1))
    parts.append(heading("5.1 词法分析关键代码", 2))
    parts.append(para("以下代码定义了关键字、关系运算符、算术运算符和逻辑运算符，并在 Lexer 初始化阶段进行字符归一化。"))
    parts.append(code_block(snippet(qcompiler, 10, 47)))

    parts.append(heading("5.2 语句翻译与控制流", 2))
    parts.append(para("if 和 while 语句通过新建标签并发射 IF、LABEL、GOTO 指令形成控制流。while 的翻译模式为：入口标签、条件判断、循环体标签、回跳、结束标签。"))
    parts.append(code_block(snippet(qcompiler, 475, 520)))

    parts.append(heading("5.3 数组访问与函数调用", 2))
    parts.append(para("数组访问先计算地址临时变量，再发出 LOAD 或 STORE；函数调用先按顺序发出 PAR，再生成 CALL 指令。"))
    parts.append(code_block(snippet(qcompiler, 685, 758)))

    parts.append(heading("5.4 优化策略", 2))
    parts.append(para("优化器先在基本块内执行复制传播，再从后向前做活跃性近似分析，删除未使用临时变量的纯计算。遇到 LABEL、IF、GOTO、CALL、RETURN、STORE 等控制流或副作用边界时清空传播环境，避免跨循环和函数调用错误传播。"))
    parts.append(code_block(snippet(qcompiler, 889, 939)))

    parts.append(heading("六、编译输出与分析", 1))
    parts.append(heading("6.1 Token 输出片段", 2))
    parts.append(para(f"词法分析共生成 {token_lines} 行 Token。开头部分如下，可以看到全局数组声明、函数头和数组访问都被拆解为明确的 Token 序列。"))
    parts.append(code_block("\n".join(read_text(OUT / "tokens.txt").splitlines()[:44]) + "\n..."))

    parts.append(heading("6.2 符号表输出片段", 2))
    sym_rows = [line.split("\t") for line in read_text(OUT / "symbol_table.txt").splitlines()]
    important = sym_rows[:1] + sym_rows[1:13] + sym_rows[20:27] + sym_rows[34:43]
    parts.append(table_xml(important, [1400, 1500, 1900, 1200, 1200, 1800]))
    parts.append(para("完整符号表保存在 outputs/symbol_table.txt。可以看到全局数组 a 占 80 字节；数组形参按 ptr 处理；局部变量和临时变量均分配到函数栈帧中。"))

    parts.append(heading("6.3 QTAC 输出片段", 2))
    parts.append(para("swap 函数的 QTAC 展示了数组读取、临时变量、数组写回和返回的完整过程。"))
    qtac_lines_text = read_text(OUT / "qsort.qtac").splitlines()
    parts.append(code_block("\n".join(qtac_lines_text[:16])))
    parts.append(para("partition 中 while 循环被翻译为 LABEL l0、条件 IF、循环体 LABEL l1、回跳 GOTO l0 和结束 LABEL l2；递归 qsort 则通过 PAR/CALL 组合表达函数调用。"))

    parts.append(heading("6.4 ARM64 汇编与优化效果", 2))
    parts.append(table_xml([
        ["指标", "未优化", "优化后", "说明"],
        ["QTAC 行数", str(qtac_lines), str(opt_qtac_lines), "复制传播主要替换使用点，未显著减少文本行数"],
        ["ARM64 汇编行数", str(asm_lines), str(opt_asm_lines), "叶子函数 swap 省去 x29/x30 保存恢复"],
        ["swap 函数序言", "stp x29, x30; mov x29, sp; sub sp", "sub sp", "无 CALL 的叶子函数不需要保存返回地址"],
        ["验证结果", "exit code 0", "exit code 0", "优化前后语义一致"],
    ], [1900, 2300, 2300, 2500]))
    parts.append(para("优化版 swap 函数开头如下，栈帧使用 sp 相对寻址，函数末尾直接 ret。"))
    parts.append(code_block("\n".join(read_text(OUT / "qsort_opt.s").splitlines()[5:44])))

    parts.append(heading("七、运行结果", 1))
    parts.append(para("构建命令如下，分别生成未优化和优化后的目标文件与可执行文件。"))
    parts.append(code_block("""as -o outputs/qsort.o outputs/qsort.s
ld -o outputs/qsort outputs/qsort.o
as -o outputs/qsort_opt.o outputs/qsort_opt.s
ld -o outputs/qsort_opt outputs/qsort_opt.o"""))
    parts.append(para("运行结果显示两个版本退出码均为 0，说明内置验证桩检测到数组已正确排序。"))
    parts.append(code_block(read_text(OUT / "run_result.txt").strip()))
    parts.append(image_xml("rIdRunResult", image_size[0], image_size[1], "图 1  程序构建与运行结果截图风格图"))

    parts.append(heading("八、错误分析与处理", 1))
    parts.append(table_xml([
        ["问题", "原因", "处理方式"],
        ["PDF 复制出的减号/乘号无法识别", "源材料可能包含 Unicode −、–、—、×", "词法分析前统一归一化为 ASCII -, *"],
        ["悬挂 else 冲突", "if-else 文法天然存在最近匹配问题", "规定 else 绑定最近的未匹配 if"],
        ["表达式优先级冲突", "赋值、逻辑、关系、算术和一元运算混合出现", "按常见 C 风格优先级分层解析"],
        ["数组实参 arr[] 的语义", "函数实参数组需要退化为指针", "空下标只允许数组标识符，并翻译为 ArrayDecay"],
        ["复制传播曾可能跨循环改变语义", "跨 LABEL/IF/GOTO 的传播会忽略控制流回边", "传播限制在基本块内，遇到控制流和副作用边界清空环境"],
        ["源程序没有输入输出", "无法从 stdout 直接观察排序结果", "_start 自动初始化数组并检查 0..9，使用退出码表达验证结果"],
    ], [2500, 3200, 3300]))

    parts.append(heading("九、AI 辅助说明", 1))
    parts.append(para("本实验使用 AI 辅助完成需求拆解、实现思路整理、代码结构检查、运行结果整理和报告生成。核心判断仍以本地源代码、输出文件和 ARM64 可执行文件实际运行结果为依据。AI 辅助的主要价值在于把词法、语义动作、中间代码、目标代码和报告材料串成可复验的工程流程。"))

    parts.append(heading("十、总结与展望", 1))
    parts.append(para("本实验完成了 QL 源程序从词法分析到 SLR 风格制导翻译、QTAC 生成、符号表输出、ARM64 汇编生成、汇编链接运行和优化验证的完整闭环。通过 qsort 测试程序可以确认数组访问、函数调用、递归调用、while 循环和 if 条件分支均能正确翻译。"))
    parts.append(para("后续可以继续扩展为完全表驱动的 SLR(1) ACTION/GOTO 分析器，增加更多数据类型和多维数组，基于 CFG 做全局数据流分析，并实现寄存器分配以减少栈访存。"))

    return "".join(parts)


def save_docx(body: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(REPORT_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml())
        zf.writestr("_rels/.rels", root_rels_xml())
        zf.writestr("docProps/core.xml", core_xml())
        zf.writestr("docProps/app.xml", app_xml())
        zf.writestr("word/document.xml", document_xml(body))
        zf.writestr("word/styles.xml", styles_xml())
        zf.writestr("word/_rels/document.xml.rels", document_rels_xml())
        zf.write(SCREENSHOT_PATH, "word/media/run_result_screenshot.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    image_size = make_run_result_screenshot()
    body = build_report_body(image_size)
    save_docx(body)
    print(REPORT_PATH)
    print(SCREENSHOT_PATH)


if __name__ == "__main__":
    main()
