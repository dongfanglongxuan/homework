# shizz QCompiler C 实验报告

## 一、实验任务选择

本次实验选择 C 路线：SLR(1) 制导翻译。实现语言为 Python。编译流程为：

QL 源程序 -> Token 流 -> 制导翻译 -> QTAC 与符号表 -> ARM64 汇编 -> 优化后 ARM64 汇编 -> ARM64 本机汇编、链接、运行。

本路线跳过 QAST 输出，语义动作直接在语法分析过程中生成 QTAC。

## 二、实验环境

- 操作系统与架构：Ubuntu ARM64, aarch64
- 编译工具链：GNU as/ld 2.38, gcc 11.4.0
- 调试/辅助工具：gdb, poppler-utils, zip
- 项目目录：`my_lab/QCompilerC_shizz`

## 三、实现内容

### 1. 词法分析

实现文件：`qcompiler.py`

支持 QL 关键字、标识符、整数、运算符和界符，支持 `//` 与 `/* */` 注释。PDF 中可能出现的 Unicode 减号和乘号会在词法分析前归一化为普通 ASCII 符号。

输出文件：`outputs/tokens.txt`

### 2. SLR(1) 制导翻译

实现采用 C 路线，不生成 QAST。对指导书允许的文法修剪和冲突消解如下：

- `else` 绑定到最近的未匹配 `if`
- 表达式使用 SLR 常见优先级规则处理
- 函数声明不嵌套
- `arr[]` 在函数实参中按数组到指针退化处理

输出文件：

- `outputs/slr_framework.txt`
- `outputs/qsort.qtac`
- `outputs/symbol_table.txt`

### 3. QTAC 生成

QTAC 支持：

- `LABEL`, `GOTO`, `IF ... THEN ... ELSE ...`
- `PAR`, `CALL`, `RETURN`
- 三地址算术
- `M[q]` 读写数组元素
- 全局数组声明 `i80 a;`

对于 `arr[i]`，QTAC 采用素材中的抽象形式 `t = arr + i; x = M[t];`。在 ARM64 代码生成时再按 8 字节整数宽度转换为实际地址。

### 4. ARM64 代码生成

生成器遵循 AArch64 调用约定：

- 参数使用 `x0` 到 `x7`
- 返回值使用 `x0`
- 普通函数保存 `x29/x30` 并维护栈帧
- 局部变量、参数和临时变量存放在栈帧中

输出文件：

- `outputs/qsort.s`
- `outputs/qsort.o`
- `outputs/qsort`

### 5. 优化

本实验实现三类优化：

- 复制传播：在单个基本块内传播 `x = y` 的副本关系，遇到 `LABEL/IF/GOTO/CALL/RETURN/STORE` 清空传播环境，避免跨循环边界改变语义。
- 死代码删除：删除未使用临时变量的纯计算；保留函数调用、内存写、跳转、返回和源程序变量赋值。
- 叶子函数优化：对无 `CALL` 的函数省去保存与恢复 `x29/x30`，例如 `swap` 在优化版汇编中只分配局部栈空间并直接 `ret`。

输出文件：

- `outputs/qsort_opt.qtac`
- `outputs/qsort_opt.s`
- `outputs/qsort_opt.o`
- `outputs/qsort_opt`

## 四、鲲鹏/ARM64 验证

构建命令：

```bash
as -o outputs/qsort.o outputs/qsort.s
ld -o outputs/qsort outputs/qsort.o
as -o outputs/qsort_opt.o outputs/qsort_opt.s
ld -o outputs/qsort_opt outputs/qsort_opt.o
```

运行结果：

```text
./outputs/qsort      -> exit code 0
./outputs/qsort_opt  -> exit code 0
```

说明：实验素材中的 qsort 源程序没有输入输出语句。为了验证排序功能，代码生成器在 `_start` 中自动加入测试桩：先将全局数组 `a[10]` 初始化为 `9,3,7,1,8,2,6,5,4,0`，执行源程序中的 `qsort(a[], 0, 9,)` 调用，然后检查数组是否为 `0..9`。退出码 0 表示验证通过，退出码 1 表示失败。

## 五、问题与处理

1. PDF 中的 qsort 程序包含长横线形式的减号，词法分析前统一归一化。
2. QL 文法中的悬挂 `else` 和表达式优先级需要冲突消解，已在分析器中固定规则。
3. 初版复制传播曾跨越循环标签传播变量，可能改变 `while` 中的 `j` 更新语义。最终将传播限制在基本块内，保证优化不跨控制流边界。
4. 素材 qsort 没有输入输出，验证桩由 ARM 代码生成器自动插入，并在报告中明确说明。

## 六、AI 使用方式及效果

AI 辅助完成了 PDF 内容提取、实验路线选择、编译器结构设计、Python 实现、ARM64 模板落地、优化策略约束、汇编链接验证和报告整理。效果主要体现在将实验要求拆成可执行工程任务，并通过本地 ARM64 工具链反复验证，及时发现并修正优化阶段的语义风险。

## 七、收获与展望

本实验完整串联了编译器前端、QTAC 中间表示、目标代码生成和后端优化。后续可继续扩展：

- 生成真实 SLR(1) ACTION/GOTO 表并完全表驱动执行
- 支持更多 QL 类型和多维数组
- 加入 CFG 级别的数据流分析
- 实现图着色寄存器分配，减少栈访存
