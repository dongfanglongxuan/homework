# QCompiler C 路线完整编译链条

## 图示

```mermaid
flowchart TD
    A["qsort.ql\nQL 源程序"] --> B["qcompiler.py / Lexer\n词法分析"]
    B --> B1["outputs/tokens.txt\nToken 序列"]

    B1 --> C["qcompiler.py / SLRAnalyzer\nSLR(1) 表驱动语法校验"]
    C --> C1["outputs/slr_grammar.txt\n修剪后的 QL 文法 + SDT 动作注释"]
    C --> C2["outputs/slr_item_sets.txt\nLR(0) 项目集规范族"]
    C --> C3["outputs/slr_action_goto.csv\nACTION/GOTO 分析表"]
    C --> C4["outputs/slr_parse_trace.txt\n移进/归约/ACCEPT 轨迹"]

    B1 --> D["qcompiler.py / Parser + SDT\n语法制导翻译"]
    C1 -.约束与动作说明.-> D
    D --> D1["outputs/sdt_actions.md\n归约动作表"]
    D --> D2["outputs/sdt_trace.txt\n符号安装与 QTAC emit 轨迹"]
    D --> D3["outputs/symbol_table.txt\n全局、函数、局部变量、临时变量符号表"]
    D --> E["outputs/qsort.qtac\n未优化 QTAC 中间代码"]

    E --> F["qcompiler.py / optimize_program\n复制传播 + 死代码删除"]
    F --> F1["outputs/qsort_opt.qtac\n优化后 QTAC"]

    E --> G["qcompiler.py / ArmGenerator\nQ2ARM 模板匹配与 ARM64 生成"]
    G --> G0["outputs/q2arm_templates.md\nQ2ARM 模板库说明"]
    G --> G1["outputs/q2arm_trace.txt\n未优化 QTAC -> ARM 模板匹配轨迹"]
    G --> G2["outputs/qsort.s\n未优化 ARM64 汇编"]

    F1 --> H["qcompiler.py / ArmGenerator --opt\n叶子函数优化 + Q2ARM"]
    H --> H1["outputs/q2arm_opt_trace.txt\n优化 QTAC -> ARM 模板匹配轨迹"]
    H --> H2["outputs/qsort_opt.s\n优化后 ARM64 汇编"]

    G2 --> I["as\nARM64 汇编器"]
    H2 --> J["as\nARM64 汇编器"]
    I --> I1["outputs/qsort.o\n未优化目标文件"]
    J --> J1["outputs/qsort_opt.o\n优化目标文件"]

    I1 --> K["ld\n链接器"]
    J1 --> L["ld\n链接器"]
    K --> K1["outputs/qsort\n未优化 ARM64 可执行文件"]
    L --> L1["outputs/qsort_opt\n优化 ARM64 可执行文件"]

    K1 --> M["运行验证\n排序检查桩"]
    L1 --> M
    M --> M1["outputs/run_result.txt\n构建命令、运行结果、验证方式"]
    M --> M2["outputs/build_commands.txt\n汇编与链接命令"]
```

## ASCII 版

```text
qsort.ql
  |
  v
Lexer
  |-- outputs/tokens.txt
  v
SLRAnalyzer
  |-- outputs/slr_grammar.txt
  |-- outputs/slr_item_sets.txt
  |-- outputs/slr_action_goto.csv
  |-- outputs/slr_parse_trace.txt
  v
Parser + SDT
  |-- outputs/sdt_actions.md
  |-- outputs/sdt_trace.txt
  |-- outputs/symbol_table.txt
  v
outputs/qsort.qtac
  |                         \
  |                          \ optimize_program
  |                           v
  |                         outputs/qsort_opt.qtac
  v                           v
Q2ARM / ArmGenerator        Q2ARM / ArmGenerator --opt
  |-- outputs/q2arm_templates.md
  |-- outputs/q2arm_trace.txt       |-- outputs/q2arm_opt_trace.txt
  |-- outputs/qsort.s               |-- outputs/qsort_opt.s
  v                                 v
as                                as
  |-- outputs/qsort.o               |-- outputs/qsort_opt.o
  v                                 v
ld                                ld
  |-- outputs/qsort                 |-- outputs/qsort_opt
  \_________________________________/
                    |
                    v
             outputs/run_result.txt
```

## 阶段说明表

| 阶段 | 输入文件 | 输出文件 | 作用说明 |
|---|---|---|---|
| 源程序 | `qsort.ql` | - | QL 测试程序，包含全局数组、`swap`、`partition`、`qsort` 和顶层调用。 |
| 词法分析 | `qsort.ql` | `outputs/tokens.txt` | 将字符流切分为 Token，统一关键字、标识符、数字、运算符和界符。 |
| SLR(1) 文法准备 | `outputs/tokens.txt`、内置 QL 文法 | `outputs/slr_grammar.txt` | 给出修剪后的 QL 文法，并在产生式后标注对应 SDT 动作。 |
| LR(0) 项目集构造 | `outputs/slr_grammar.txt` | `outputs/slr_item_sets.txt` | 构造 SLR(1) 所需的 LR(0) 项目集规范族。当前 qsort 文法生成 123 个状态。 |
| ACTION/GOTO 表 | `outputs/slr_item_sets.txt` | `outputs/slr_action_goto.csv` | 由项目集和 FOLLOW 集生成 SLR(1) 分析表；当前冲突数为 0。 |
| 表驱动语法分析 | `outputs/tokens.txt`、`outputs/slr_action_goto.csv` | `outputs/slr_parse_trace.txt` | 记录完整 shift/reduce 过程，最终以 `ACCEPT` 结束。 |
| SDT 动作定义 | `outputs/slr_grammar.txt` | `outputs/sdt_actions.md` | 列出声明、函数、赋值、数组、条件、循环、调用等产生式对应的语义动作。 |
| SDT 实际执行 | `outputs/tokens.txt` | `outputs/sdt_trace.txt` | 记录符号安装、函数进入/退出、QTAC 指令 emit 等实际语义动作。 |
| 符号表生成 | `outputs/tokens.txt` | `outputs/symbol_table.txt` | 输出全局变量、函数、形参、局部变量和临时变量信息。 |
| QTAC 生成 | `outputs/tokens.txt`、SDT 语义动作 | `outputs/qsort.qtac` | 生成未优化三地址中间代码，包括 `LABEL`、`IF`、`PAR`、`CALL`、`RETURN`、`M[q]` 等。 |
| QTAC 优化 | `outputs/qsort.qtac` | `outputs/qsort_opt.qtac` | 执行复制传播和死代码删除，得到优化后的 QTAC。 |
| Q2ARM 模板库 | QTAC 指令集、ARM64 约定 | `outputs/q2arm_templates.md` | 说明 `<T_IF>`、`<T_AOP>`、`<T_LDR2_FUSED>`、`<T_STR2_FUSED>`、`<T_PAR_CALL>` 等模板。 |
| 未优化 Q2ARM | `outputs/qsort.qtac`、`outputs/symbol_table.txt` | `outputs/q2arm_trace.txt`、`outputs/qsort.s` | 将未优化 QTAC 通过模板匹配转换为 ARM64 汇编，并记录每条模板匹配轨迹。 |
| 优化 Q2ARM | `outputs/qsort_opt.qtac`、`outputs/symbol_table.txt` | `outputs/q2arm_opt_trace.txt`、`outputs/qsort_opt.s` | 将优化后 QTAC 转 ARM64；包含叶子函数栈帧优化和模板融合。 |
| 汇编 | `outputs/qsort.s`、`outputs/qsort_opt.s` | `outputs/qsort.o`、`outputs/qsort_opt.o` | 使用 GNU `as` 将 ARM64 汇编转换为目标文件。 |
| 链接 | `outputs/qsort.o`、`outputs/qsort_opt.o` | `outputs/qsort`、`outputs/qsort_opt` | 使用 GNU `ld` 生成 ARM64 ELF 可执行文件。 |
| 运行验证 | `outputs/qsort`、`outputs/qsort_opt` | `outputs/run_result.txt` | 在 ARM64 Ubuntu 上执行。验证桩初始化数组、调用 qsort、检查排序结果，退出码 0 表示通过。 |
| 构建命令记录 | 汇编/链接命令 | `outputs/build_commands.txt` | 保存复现构建过程所需命令。 |

## 当前核心文件清单

| 文件 | 类型 | 是否可再生成 | 说明 |
|---|---|---|---|
| `qcompiler.py` | 源码 | 否 | 编译器主体：词法、SLR、SDT、QTAC、优化、Q2ARM、ARM 生成。 |
| `qsort.ql` | 测试输入 | 否 | 实验测试源程序。 |
| `outputs/tokens.txt` | 阶段输出 | 是 | 词法分析结果。 |
| `outputs/slr_*.txt/csv` | 阶段输出 | 是 | SLR(1) 相关证据。 |
| `outputs/sdt_*.md/txt` | 阶段输出 | 是 | SDT 动作与实际 trace。 |
| `outputs/qsort.qtac` | 阶段输出 | 是 | 未优化 QTAC。 |
| `outputs/qsort_opt.qtac` | 阶段输出 | 是 | 优化后 QTAC。 |
| `outputs/q2arm_*.md/txt` | 阶段输出 | 是 | Q2ARM 模板库和匹配轨迹。 |
| `outputs/qsort.s` | 阶段输出 | 是 | 未优化 ARM64 汇编。 |
| `outputs/qsort_opt.s` | 阶段输出 | 是 | 优化后 ARM64 汇编。 |
| `outputs/qsort.o`、`outputs/qsort_opt.o` | 构建产物 | 是 | 汇编得到的目标文件。 |
| `outputs/qsort`、`outputs/qsort_opt` | 验证产物 | 是 | ARM64 ELF 可执行文件。 |
| `outputs/run_result.txt` | 验证记录 | 半可再生成 | 记录当前构建和运行验证结果。 |
