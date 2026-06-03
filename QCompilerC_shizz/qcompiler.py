#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


KEYWORDS = {"int", "void", "if", "else", "while", "return"}
REL_OPS = {"<", "<=", ">", ">=", "==", "!="}
ARITH_OPS = {"+", "-", "*", "/"}
LOGIC_OPS = {"&&", "||"}


@dataclass
class Token:
    kind: str
    value: str
    line: int
    col: int

    def display(self) -> str:
        return f"({self.kind}, {self.value})"


class CompileError(RuntimeError):
    pass


class Lexer:
    def __init__(self, source: str):
        self.source = (
            source.replace("\u2212", "-")
            .replace("\u2013", "-")
            .replace("\u2014", "-")
            .replace("\u00d7", "*")
        )

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        i = 0
        line = 1
        col = 1
        two_char_ops = {"==", "!=", "<=", ">=", "&&", "||", "+="}
        one_char = set("{}[]();,+-*/=<>!")
        text = self.source
        while i < len(text):
            ch = text[i]
            if ch in " \t\r":
                i += 1
                col += 1
                continue
            if ch == "\n":
                i += 1
                line += 1
                col = 1
                continue
            if text.startswith("//", i):
                while i < len(text) and text[i] != "\n":
                    i += 1
                    col += 1
                continue
            if text.startswith("/*", i):
                i += 2
                col += 2
                while i < len(text) and not text.startswith("*/", i):
                    if text[i] == "\n":
                        line += 1
                        col = 1
                        i += 1
                    else:
                        i += 1
                        col += 1
                if i >= len(text):
                    raise CompileError("unterminated block comment")
                i += 2
                col += 2
                continue
            if ch.isdigit():
                start = i
                start_col = col
                while i < len(text) and text[i].isdigit():
                    i += 1
                    col += 1
                tokens.append(Token("NUM", text[start:i], line, start_col))
                continue
            if ch.isalpha() or ch == "_":
                start = i
                start_col = col
                while i < len(text) and (text[i].isalnum() or text[i] == "_"):
                    i += 1
                    col += 1
                value = text[start:i]
                kind = value.upper() if value in KEYWORDS else "ID"
                tokens.append(Token(kind, value, line, start_col))
                continue
            op2 = text[i : i + 2]
            if op2 in two_char_ops:
                tokens.append(Token(op2, op2, line, col))
                i += 2
                col += 2
                continue
            if ch in one_char:
                tokens.append(Token(ch, ch, line, col))
                i += 1
                col += 1
                continue
            raise CompileError(f"unexpected character {ch!r} at {line}:{col}")
        tokens.append(Token("EOF", "EOF", line, col))
        return tokens


@dataclass
class Symbol:
    name: str
    scope: str
    kind: str
    typ: str
    width: int = 8
    length: int = 1
    offset: Optional[int] = None

    @property
    def bytes(self) -> int:
        return self.width * self.length


@dataclass
class Instr:
    kind: str
    dest: Optional[str] = None
    left: Optional[str] = None
    op: Optional[str] = None
    right: Optional[str] = None
    label: Optional[str] = None
    true_label: Optional[str] = None
    false_label: Optional[str] = None
    name: Optional[str] = None
    argc: Optional[int] = None
    arg: Optional[str] = None
    addr: Optional[str] = None
    src: Optional[str] = None
    value_type: str = "int"

    def text(self) -> str:
        if self.kind == "LABEL":
            return f"LABEL {self.label};"
        if self.kind == "GOTO":
            return f"GOTO {self.label};"
        if self.kind == "IF":
            return (
                f"IF {self.left} {self.op} {self.right} "
                f"THEN {self.true_label} ELSE {self.false_label};"
            )
        if self.kind == "PAR":
            return f"PAR {self.arg};"
        if self.kind == "CALL":
            return f"{self.dest} = CALL {self.name}, {self.argc};"
        if self.kind == "RETURN":
            return f"RETURN {self.arg};"
        if self.kind == "ASSIGN":
            return f"{self.dest} = {self.src};"
        if self.kind == "BINOP":
            return f"{self.dest} = {self.left} {self.op} {self.right};"
        if self.kind == "LOAD":
            return f"{self.dest} = M[{self.addr}];"
        if self.kind == "STORE":
            return f"M[{self.addr}] = {self.src};"
        if self.kind == "NOP":
            return "NOP;"
        raise CompileError(f"unknown instruction kind {self.kind}")

    def uses(self) -> List[str]:
        if self.kind == "IF":
            return [self.left or "", self.right or ""]
        if self.kind == "PAR":
            return [self.arg or ""]
        if self.kind == "RETURN":
            return [self.arg or ""]
        if self.kind == "ASSIGN":
            return [self.src or ""]
        if self.kind == "BINOP":
            return [self.left or "", self.right or ""]
        if self.kind == "LOAD":
            return [self.addr or ""]
        if self.kind == "STORE":
            return [self.addr or "", self.src or ""]
        return []

    def defines(self) -> Optional[str]:
        if self.kind in {"ASSIGN", "BINOP", "LOAD", "CALL"}:
            return self.dest
        return None

    def replace_uses(self, repl: Dict[str, str]) -> None:
        def r(value: Optional[str]) -> Optional[str]:
            if value is None:
                return None
            seen = set()
            while value in repl and value not in seen:
                seen.add(value)
                value = repl[value]
            return value

        if self.kind == "IF":
            self.left = r(self.left)
            self.right = r(self.right)
        elif self.kind == "PAR":
            self.arg = r(self.arg)
        elif self.kind == "RETURN":
            self.arg = r(self.arg)
        elif self.kind == "ASSIGN":
            self.src = r(self.src)
        elif self.kind == "BINOP":
            self.left = r(self.left)
            self.right = r(self.right)
        elif self.kind == "LOAD":
            self.addr = r(self.addr)
        elif self.kind == "STORE":
            self.addr = r(self.addr)
            self.src = r(self.src)


@dataclass
class FunctionIR:
    name: str
    ret_type: str
    params: List[Symbol]
    locals: Dict[str, Symbol] = field(default_factory=dict)
    instrs: List[Instr] = field(default_factory=list)

    def has_call(self) -> bool:
        return any(ins.kind == "CALL" for ins in self.instrs)


@dataclass
class ProgramIR:
    globals: Dict[str, Symbol] = field(default_factory=dict)
    functions: List[FunctionIR] = field(default_factory=list)
    main_instrs: List[Instr] = field(default_factory=list)
    main_symbols: Dict[str, Symbol] = field(default_factory=dict)

    def function_map(self) -> Dict[str, FunctionIR]:
        return {fn.name: fn for fn in self.functions}


class Expr:
    pass


@dataclass
class Num(Expr):
    value: str


@dataclass
class Var(Expr):
    name: str


@dataclass
class ArrayDecay(Expr):
    name: str


@dataclass
class ArrayAccess(Expr):
    base: Expr
    index: Expr


@dataclass
class Call(Expr):
    name: str
    args: List[Expr]


@dataclass
class Unary(Expr):
    op: str
    expr: Expr


@dataclass
class Binary(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class AssignExpr(Expr):
    target: Expr
    op: str
    value: Expr


@dataclass
class Value:
    name: str
    typ: str = "int"


@dataclass(frozen=True)
class SLRProduction:
    lhs: str
    rhs: Tuple[str, ...]

    def text(self) -> str:
        return f"{self.lhs} -> {' '.join(self.rhs) if self.rhs else 'epsilon'}"


@dataclass
class SLRResult:
    productions: List[SLRProduction]
    states: List[frozenset[Tuple[int, int]]]
    action: Dict[Tuple[int, str], Tuple[str, int]]
    goto: Dict[Tuple[int, str], int]
    terminals: List[str]
    nonterminals: List[str]
    trace: List[str]
    accepted: bool
    conflicts: List[str]


def token_to_slr_terminal(token: Token) -> str:
    if token.kind == "EOF":
        return "$"
    if token.kind in {"INT", "VOID"}:
        return "TYPE"
    if token.kind == "ID":
        return "ID"
    if token.kind == "NUM":
        return "NUM"
    return token.value


def build_ql_slr_productions() -> List[SLRProduction]:
    raw: List[Tuple[str, str]] = [
        ("S'", "Program"),
        ("Program", "{ TopList }"),
        ("TopList", "TopList TopItem"),
        ("TopList", ""),
        ("TopItem", "Decl"),
        ("TopItem", "Func"),
        ("TopItem", "Stmt"),
        ("Decl", "TYPE ID ArrayDecl ;"),
        ("ArrayDecl", "[ NUM ]"),
        ("ArrayDecl", ""),
        ("Func", "TYPE ID ( ParamSeq ) Block"),
        ("ParamSeq", "Param ParamSeq"),
        ("ParamSeq", ""),
        ("Param", "TYPE ID ParamArray ;"),
        ("ParamArray", "[ ]"),
        ("ParamArray", ""),
        ("Block", "{ BlockList }"),
        ("BlockList", "BlockList BlockItem"),
        ("BlockList", ""),
        ("BlockItem", "Decl"),
        ("BlockItem", "Stmt"),
        ("Stmt", "Matched"),
        ("Stmt", "Unmatched"),
        ("Matched", ";"),
        ("Matched", "Expr ;"),
        ("Matched", "while ( Expr ) Matched"),
        ("Matched", "return Expr ;"),
        ("Matched", "Block"),
        ("Matched", "if ( Expr ) Matched else Matched"),
        ("Unmatched", "if ( Expr ) Stmt"),
        ("Unmatched", "if ( Expr ) Matched else Unmatched"),
        ("Unmatched", "while ( Expr ) Unmatched"),
        ("Expr", "Assign"),
        ("Assign", "Or AssignTail"),
        ("AssignTail", "= Assign"),
        ("AssignTail", "+= Assign"),
        ("AssignTail", ""),
        ("Or", "Or || And"),
        ("Or", "And"),
        ("And", "And && Eq"),
        ("And", "Eq"),
        ("Eq", "Eq == Rel"),
        ("Eq", "Eq != Rel"),
        ("Eq", "Rel"),
        ("Rel", "Rel < Add"),
        ("Rel", "Rel <= Add"),
        ("Rel", "Rel > Add"),
        ("Rel", "Rel >= Add"),
        ("Rel", "Add"),
        ("Add", "Add + Mul"),
        ("Add", "Add - Mul"),
        ("Add", "Mul"),
        ("Mul", "Mul * Unary"),
        ("Mul", "Mul / Unary"),
        ("Mul", "Unary"),
        ("Unary", "! Unary"),
        ("Unary", "- Unary"),
        ("Unary", "Postfix"),
        ("Postfix", "Primary PostfixTail"),
        ("PostfixTail", "[ Expr ] PostfixTail"),
        ("PostfixTail", "[ ] PostfixTail"),
        ("PostfixTail", ""),
        ("Primary", "NUM"),
        ("Primary", "ID PrimaryTail"),
        ("Primary", "( Expr )"),
        ("PrimaryTail", "( ArgSeq )"),
        ("PrimaryTail", ""),
        ("ArgSeq", "ArgList"),
        ("ArgSeq", ""),
        ("ArgList", "Expr , ArgList"),
        ("ArgList", "Expr ,"),
        ("ArgList", "Expr"),
    ]
    return [SLRProduction(lhs, tuple(rhs.split()) if rhs else tuple()) for lhs, rhs in raw]


def sdt_action_for_production(prod: SLRProduction) -> str:
    rhs = " ".join(prod.rhs)
    if prod.lhs == "Decl":
        return "install_symbol; emit global ik d when scope is global"
    if prod.lhs == "Func":
        return "enter_function; bind params; emit LABEL; close scope"
    if prod.lhs == "Param":
        return "append formal parameter to current function signature"
    if prod.lhs == "Matched" and rhs == "Expr ;":
        return "evaluate expression and keep side effects"
    if prod.lhs == "Matched" and rhs == "return Expr ;":
        return "emit RETURN place(Expr)"
    if prod.lhs == "Matched" and rhs.startswith("if"):
        return "emit conditional labels and IF/GOTO control-flow"
    if prod.lhs == "Unmatched" and rhs.startswith("if"):
        return "emit dangling-else-safe conditional control-flow"
    if prod.lhs in {"Matched", "Unmatched"} and rhs.startswith("while"):
        return "emit loop begin/body/end labels, IF and back GOTO"
    if prod.lhs == "AssignTail":
        return "emit assignment to variable or M[address]"
    if prod.lhs in {"Or", "And", "Eq", "Rel", "Add", "Mul"}:
        return "emit temp = left op right or short-circuit/control condition"
    if prod.lhs == "Unary":
        return "emit unary arithmetic/logical action"
    if prod.lhs == "PostfixTail":
        return "emit array address/load or array-to-pointer decay"
    if prod.lhs == "PrimaryTail":
        return "emit PAR* and CALL for function invocation"
    return "syntax reduction; attributes propagate"


class SLRAnalyzer:
    def __init__(self) -> None:
        self.productions = build_ql_slr_productions()
        self.nonterminal_set = {prod.lhs for prod in self.productions}
        terminal_set = set()
        for prod in self.productions:
            for sym in prod.rhs:
                if sym not in self.nonterminal_set:
                    terminal_set.add(sym)
        terminal_set.add("$")
        self.terminals = sorted(terminal_set, key=slr_symbol_sort_key)
        self.nonterminals = sorted(
            [nt for nt in self.nonterminal_set if nt != "S'"],
            key=slr_symbol_sort_key,
        )
        self.by_lhs: Dict[str, List[int]] = {}
        for index, prod in enumerate(self.productions):
            self.by_lhs.setdefault(prod.lhs, []).append(index)

    def analyze(self, tokens: Sequence[Token]) -> SLRResult:
        nullable, first, follow = self.first_follow()
        states, transitions = self.item_sets()
        action: Dict[Tuple[int, str], Tuple[str, int]] = {}
        goto_table: Dict[Tuple[int, str], int] = {}
        conflicts: List[str] = []

        def put_action(state: int, terminal: str, value: Tuple[str, int]) -> None:
            old = action.get((state, terminal))
            if old is not None and old != value:
                conflicts.append(f"I{state}, {terminal}: {format_action(old)} vs {format_action(value)}")
                return
            action[(state, terminal)] = value

        for state, item_set in enumerate(states):
            for prod_index, dot in item_set:
                prod = self.productions[prod_index]
                if dot < len(prod.rhs):
                    sym = prod.rhs[dot]
                    target = transitions.get((state, sym))
                    if sym in self.terminals and target is not None:
                        put_action(state, sym, ("s", target))
                elif prod.lhs == "S'":
                    put_action(state, "$", ("acc", 0))
                else:
                    for terminal in follow[prod.lhs]:
                        put_action(state, terminal, ("r", prod_index))
            for nonterminal in self.nonterminals:
                target = transitions.get((state, nonterminal))
                if target is not None:
                    goto_table[(state, nonterminal)] = target

        trace, accepted = self.parse(tokens, action, goto_table)
        return SLRResult(
            productions=self.productions,
            states=states,
            action=action,
            goto=goto_table,
            terminals=self.terminals,
            nonterminals=self.nonterminals,
            trace=trace,
            accepted=accepted,
            conflicts=conflicts,
        )

    def first_follow(self) -> Tuple[set[str], Dict[str, set[str]], Dict[str, set[str]]]:
        nullable: set[str] = set()
        first: Dict[str, set[str]] = {sym: set() for sym in self.nonterminal_set | set(self.terminals)}
        for terminal in self.terminals:
            first[terminal].add(terminal)

        changed = True
        while changed:
            changed = False
            for prod in self.productions:
                if not prod.rhs and prod.lhs not in nullable:
                    nullable.add(prod.lhs)
                    changed = True
                all_nullable = True
                for sym in prod.rhs:
                    before = len(first[prod.lhs])
                    first[prod.lhs].update(first[sym])
                    if len(first[prod.lhs]) != before:
                        changed = True
                    if sym not in nullable:
                        all_nullable = False
                        break
                if all_nullable and prod.lhs not in nullable:
                    nullable.add(prod.lhs)
                    changed = True

        follow: Dict[str, set[str]] = {nt: set() for nt in self.nonterminal_set}
        follow["S'"].add("$")
        changed = True
        while changed:
            changed = False
            for prod in self.productions:
                trailer = set(follow[prod.lhs])
                for sym in reversed(prod.rhs):
                    if sym in self.nonterminal_set:
                        before = len(follow[sym])
                        follow[sym].update(trailer)
                        if len(follow[sym]) != before:
                            changed = True
                        if sym in nullable:
                            trailer.update(first[sym])
                        else:
                            trailer = set(first[sym])
                    else:
                        trailer = set(first[sym])
        return nullable, first, follow

    def item_sets(self) -> Tuple[List[frozenset[Tuple[int, int]]], Dict[Tuple[int, str], int]]:
        def closure(seed: Iterable[Tuple[int, int]]) -> frozenset[Tuple[int, int]]:
            items = set(seed)
            changed = True
            while changed:
                changed = False
                for prod_index, dot in list(items):
                    prod = self.productions[prod_index]
                    if dot < len(prod.rhs):
                        sym = prod.rhs[dot]
                        if sym in self.nonterminal_set:
                            for child_index in self.by_lhs[sym]:
                                item = (child_index, 0)
                                if item not in items:
                                    items.add(item)
                                    changed = True
            return frozenset(items)

        def goto_item(item_set: frozenset[Tuple[int, int]], sym: str) -> frozenset[Tuple[int, int]]:
            moved = []
            for prod_index, dot in item_set:
                prod = self.productions[prod_index]
                if dot < len(prod.rhs) and prod.rhs[dot] == sym:
                    moved.append((prod_index, dot + 1))
            return closure(moved)

        states: List[frozenset[Tuple[int, int]]] = []
        index: Dict[frozenset[Tuple[int, int]], int] = {}
        transitions: Dict[Tuple[int, str], int] = {}
        start = closure([(0, 0)])
        states.append(start)
        index[start] = 0
        queue = [start]
        while queue:
            item_set = queue.pop(0)
            state = index[item_set]
            symbols = sorted(
                {
                    self.productions[prod_index].rhs[dot]
                    for prod_index, dot in item_set
                    if dot < len(self.productions[prod_index].rhs)
                },
                key=slr_symbol_sort_key,
            )
            for sym in symbols:
                target_set = goto_item(item_set, sym)
                if target_set not in index:
                    index[target_set] = len(states)
                    states.append(target_set)
                    queue.append(target_set)
                transitions[(state, sym)] = index[target_set]
        return states, transitions

    def parse(
        self,
        tokens: Sequence[Token],
        action: Dict[Tuple[int, str], Tuple[str, int]],
        goto_table: Dict[Tuple[int, str], int],
    ) -> Tuple[List[str], bool]:
        stream = [token_to_slr_terminal(token) for token in tokens]
        stack: List[int | str] = [0]
        cursor = 0
        trace = [
            "SLR(1) table-driven parse trace",
            "format: step | state | lookahead | action | semantic note",
        ]
        step = 0
        while True:
            state = int(stack[-1])
            lookahead = stream[cursor]
            act = action.get((state, lookahead))
            if act is None:
                near = tokens[cursor] if cursor < len(tokens) else tokens[-1]
                trace.append(
                    f"{step:04d} | I{state} | {lookahead} | ERROR | near {near.value!r} at {near.line}:{near.col}"
                )
                return trace, False
            if act[0] == "s":
                trace.append(f"{step:04d} | I{state} | {lookahead} | shift I{act[1]} | token")
                stack.append(lookahead)
                stack.append(act[1])
                cursor += 1
            elif act[0] == "r":
                prod = self.productions[act[1]]
                for _ in prod.rhs:
                    stack.pop()
                    stack.pop()
                state = int(stack[-1])
                target = goto_table.get((state, prod.lhs))
                if target is None:
                    trace.append(f"{step:04d} | I{state} | {lookahead} | ERROR | missing GOTO {prod.lhs}")
                    return trace, False
                stack.append(prod.lhs)
                stack.append(target)
                trace.append(
                    f"{step:04d} | I{state} | {lookahead} | reduce p{act[1]}: {prod.text()}; "
                    f"goto I{target} | {sdt_action_for_production(prod)}"
                )
            elif act[0] == "acc":
                trace.append(f"{step:04d} | I{state} | {lookahead} | ACCEPT | full QL source accepted")
                return trace, True
            step += 1
            if step > 20000:
                trace.append("ERROR | parse step limit exceeded")
                return trace, False


def slr_symbol_sort_key(sym: str) -> Tuple[int, str]:
    order = {
        "$": 0,
        "TYPE": 1,
        "ID": 2,
        "NUM": 3,
        "{": 4,
        "}": 5,
        "(": 6,
        ")": 7,
        "[": 8,
        "]": 9,
        ";": 10,
        ",": 11,
    }
    return (order.get(sym, 100), sym)


def format_action(action: Tuple[str, int]) -> str:
    if action[0] == "s":
        return f"s{action[1]}"
    if action[0] == "r":
        return f"r{action[1]}"
    return "acc"


def format_slr_grammar(result: SLRResult) -> str:
    lines = ["QL trimmed grammar used by generated SLR(1) parser", ""]
    for index, prod in enumerate(result.productions):
        lines.append(f"p{index:02d}: {prod.text()}    {{{sdt_action_for_production(prod)}}}")
    lines.append("")
    lines.append(f"states: {len(result.states)}")
    lines.append(f"conflicts: {len(result.conflicts)}")
    if result.conflicts:
        lines.extend(result.conflicts)
    return "\n".join(lines) + "\n"


def format_slr_item_sets(result: SLRResult) -> str:
    lines = [f"SLR(1) LR(0) item sets: {len(result.states)} states", ""]
    for state, item_set in enumerate(result.states):
        lines.append(f"I{state}:")
        for prod_index, dot in sorted(item_set):
            prod = result.productions[prod_index]
            rhs = list(prod.rhs)
            rhs.insert(dot, "·")
            lines.append(f"  p{prod_index:02d}: {prod.lhs} -> {' '.join(rhs) if rhs else '·'}")
        lines.append("")
    return "\n".join(lines)


def format_slr_table_csv(result: SLRResult) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["state"] + result.terminals + result.nonterminals)
    for state in range(len(result.states)):
        row: List[str] = [f"I{state}"]
        for terminal in result.terminals:
            act = result.action.get((state, terminal))
            row.append(format_action(act) if act else "")
        for nonterminal in result.nonterminals:
            target = result.goto.get((state, nonterminal))
            row.append(str(target) if target is not None else "")
        writer.writerow(row)
    return output.getvalue()


def write_sdt_actions(path: Path) -> None:
    productions = build_ql_slr_productions()
    lines = [
        "SLR(1) syntax-directed translation action table",
        "",
        "The parser accepts the QL source through ACTION/GOTO. Reductions carry",
        "the following attributes/actions; the Python translator records concrete",
        "emissions in sdt_trace.txt.",
        "",
    ]
    for index, prod in enumerate(productions):
        action = sdt_action_for_production(prod)
        if action != "syntax reduction; attributes propagate":
            lines.append(f"p{index:02d}: {prod.text()}")
            lines.append(f"  SDT: {action}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class Parser:
    def __init__(self, tokens: Sequence[Token]):
        self.tokens = list(tokens)
        self.pos = 0
        self.program = ProgramIR()
        self.current_func: Optional[FunctionIR] = None
        self.temp_id = 0
        self.label_id = 0
        self.sdt_events: List[str] = []

    def parse(self) -> ProgramIR:
        self.expect("{")
        while not self.check("}"):
            if self.is_type():
                self.parse_external()
            else:
                self.parse_statement()
        self.expect("}")
        self.expect_kind("EOF")
        return self.program

    def tok(self) -> Token:
        return self.tokens[self.pos]

    def check(self, value: str) -> bool:
        return self.tok().value == value

    def check_kind(self, kind: str) -> bool:
        return self.tok().kind == kind

    def match(self, value: str) -> bool:
        if self.check(value):
            self.pos += 1
            return True
        return False

    def expect(self, value: str) -> Token:
        if not self.check(value):
            t = self.tok()
            raise CompileError(f"expected {value!r}, got {t.value!r} at {t.line}:{t.col}")
        tok = self.tok()
        self.pos += 1
        return tok

    def expect_kind(self, kind: str) -> Token:
        if not self.check_kind(kind):
            t = self.tok()
            raise CompileError(f"expected {kind}, got {t.value!r} at {t.line}:{t.col}")
        tok = self.tok()
        self.pos += 1
        return tok

    def is_type(self) -> bool:
        return self.tok().value in {"int", "void"}

    def parse_type(self) -> str:
        if self.match("int"):
            return "int"
        if self.match("void"):
            return "void"
        t = self.tok()
        raise CompileError(f"expected type at {t.line}:{t.col}")

    def parse_external(self) -> None:
        typ = self.parse_type()
        name = self.expect_kind("ID").value
        if self.match("("):
            self.parse_function_after_head(typ, name)
        else:
            self.parse_var_after_name(typ, name, scope="global")
            self.expect(";")

    def parse_function_after_head(self, ret_type: str, name: str) -> None:
        params = self.parse_params()
        fn = FunctionIR(name=name, ret_type=ret_type, params=params)
        self.program.functions.append(fn)
        previous = self.current_func
        self.current_func = fn
        self.log_sdt(
            f"reduce Func -> TYPE ID ( ParamSeq ) Block :: enter function {name}, "
            f"ret={ret_type}, params={[sym.name for sym in params]}"
        )
        for sym in params:
            fn.locals[sym.name] = sym
        self.emit(Instr("LABEL", label=name))
        self.parse_function_body()
        if not fn.instrs or fn.instrs[-1].kind != "RETURN":
            self.emit(Instr("RETURN", arg="0"))
        self.log_sdt(f"close function {name} :: locals={len(fn.locals)}, instrs={len(fn.instrs)}")
        self.current_func = previous

    def parse_params(self) -> List[Symbol]:
        params: List[Symbol] = []
        if self.match(")"):
            return params
        while True:
            typ = self.parse_type()
            name = self.expect_kind("ID").value
            is_array = False
            if self.match("["):
                self.expect("]")
                is_array = True
            params.append(
                Symbol(
                    name=name,
                    scope="param",
                    kind="param_array" if is_array else "param",
                    typ="ptr" if is_array else typ,
                    width=8,
                )
            )
            self.expect(";")
            if self.match(")"):
                break
        return params

    def parse_var_after_name(self, typ: str, name: str, scope: str) -> None:
        if typ == "void":
            raise CompileError(f"variable {name} cannot have type void")
        length = 1
        kind = "var"
        sym_type = typ
        if self.match("["):
            if self.check_kind("NUM"):
                length = int(self.expect_kind("NUM").value)
            else:
                length = 0
            self.expect("]")
            kind = "array"
            sym_type = "ptr"
        if scope == "global":
            sym = Symbol(
                name=name,
                scope="global",
                kind=f"global_{kind}",
                typ=sym_type,
                width=8,
                length=max(length, 1),
            )
            self.program.globals[name] = sym
            self.log_sdt(
                f"reduce Decl -> TYPE ID ArrayDecl ; :: install global {sym.kind} "
                f"{name}, bytes={sym.bytes}"
            )
        else:
            assert self.current_func is not None
            sym = Symbol(
                name=name,
                scope=self.current_func.name,
                kind=f"local_{kind}",
                typ=sym_type,
                width=8,
                length=max(length, 1),
            )
            self.current_func.locals[name] = sym
            self.log_sdt(
                f"reduce Decl -> TYPE ID ArrayDecl ; :: install local {sym.kind} "
                f"{name}, scope={sym.scope}, bytes={sym.bytes}"
            )

    def parse_function_body(self) -> None:
        self.expect("{")
        while not self.check("}"):
            if self.is_type():
                typ = self.parse_type()
                name = self.expect_kind("ID").value
                self.parse_var_after_name(typ, name, scope="local")
                self.expect(";")
            else:
                self.parse_statement()
        self.expect("}")

    def parse_block_statement(self) -> None:
        self.expect("{")
        while not self.check("}"):
            if self.is_type():
                typ = self.parse_type()
                name = self.expect_kind("ID").value
                self.parse_var_after_name(typ, name, scope="local")
                self.expect(";")
            else:
                self.parse_statement()
        self.expect("}")

    def parse_statement(self) -> None:
        if self.match(";"):
            self.emit(Instr("NOP"))
            return
        if self.check("{"):
            self.parse_block_statement()
            return
        if self.match("if"):
            self.expect("(")
            cond = self.parse_expression()
            self.expect(")")
            true_label = self.new_label()
            false_label = self.new_label()
            end_label = self.new_label()
            self.emit_cond(cond, true_label, false_label)
            self.emit(Instr("LABEL", label=true_label))
            self.parse_statement()
            if self.match("else"):
                self.emit(Instr("GOTO", label=end_label))
                self.emit(Instr("LABEL", label=false_label))
                self.parse_statement()
                self.emit(Instr("LABEL", label=end_label))
            else:
                self.emit(Instr("LABEL", label=false_label))
            return
        if self.match("while"):
            start = self.new_label()
            body = self.new_label()
            end = self.new_label()
            self.emit(Instr("LABEL", label=start))
            self.expect("(")
            cond = self.parse_expression()
            self.expect(")")
            self.emit_cond(cond, body, end)
            self.emit(Instr("LABEL", label=body))
            self.parse_statement()
            self.emit(Instr("GOTO", label=start))
            self.emit(Instr("LABEL", label=end))
            return
        if self.match("return"):
            expr = self.parse_expression()
            value = self.emit_expr(expr)
            self.expect(";")
            self.emit(Instr("RETURN", arg=value.name))
            return
        expr = self.parse_expression()
        self.emit_expr(expr)
        self.expect(";")

    def parse_expression(self) -> Expr:
        return self.parse_assignment()

    def parse_assignment(self) -> Expr:
        left = self.parse_logical_or()
        if self.check("=") or self.check("+="):
            op = self.tok().value
            self.pos += 1
            right = self.parse_assignment()
            return AssignExpr(left, op, right)
        return left

    def parse_logical_or(self) -> Expr:
        expr = self.parse_logical_and()
        while self.match("||"):
            expr = Binary("||", expr, self.parse_logical_and())
        return expr

    def parse_logical_and(self) -> Expr:
        expr = self.parse_equality()
        while self.match("&&"):
            expr = Binary("&&", expr, self.parse_equality())
        return expr

    def parse_equality(self) -> Expr:
        expr = self.parse_relational()
        while self.check("==") or self.check("!="):
            op = self.tok().value
            self.pos += 1
            expr = Binary(op, expr, self.parse_relational())
        return expr

    def parse_relational(self) -> Expr:
        expr = self.parse_additive()
        while self.check("<") or self.check("<=") or self.check(">") or self.check(">="):
            op = self.tok().value
            self.pos += 1
            expr = Binary(op, expr, self.parse_additive())
        return expr

    def parse_additive(self) -> Expr:
        expr = self.parse_multiplicative()
        while self.check("+") or self.check("-"):
            op = self.tok().value
            self.pos += 1
            expr = Binary(op, expr, self.parse_multiplicative())
        return expr

    def parse_multiplicative(self) -> Expr:
        expr = self.parse_unary()
        while self.check("*") or self.check("/"):
            op = self.tok().value
            self.pos += 1
            expr = Binary(op, expr, self.parse_unary())
        return expr

    def parse_unary(self) -> Expr:
        if self.check("!") or self.check("-") or self.check("+"):
            op = self.tok().value
            self.pos += 1
            if op == "+":
                return self.parse_unary()
            return Unary(op, self.parse_unary())
        return self.parse_postfix()

    def parse_postfix(self) -> Expr:
        expr = self.parse_primary()
        while self.match("["):
            if self.match("]"):
                if not isinstance(expr, Var):
                    raise CompileError("empty [] is only valid on an array identifier")
                expr = ArrayDecay(expr.name)
            else:
                index = self.parse_expression()
                self.expect("]")
                expr = ArrayAccess(expr, index)
        return expr

    def parse_primary(self) -> Expr:
        if self.check_kind("NUM"):
            return Num(self.expect_kind("NUM").value)
        if self.check_kind("ID"):
            name = self.expect_kind("ID").value
            if self.match("("):
                args: List[Expr] = []
                if not self.check(")"):
                    while True:
                        args.append(self.parse_expression())
                        if self.match(","):
                            if self.check(")"):
                                break
                            continue
                        break
                self.expect(")")
                return Call(name, args)
            return Var(name)
        if self.match("("):
            expr = self.parse_expression()
            self.expect(")")
            return expr
        t = self.tok()
        raise CompileError(f"unexpected token {t.value!r} at {t.line}:{t.col}")

    def emit(self, instr: Instr) -> None:
        if self.current_func is None:
            self.program.main_instrs.append(instr)
        else:
            self.current_func.instrs.append(instr)
        self.log_sdt(f"emit QTAC :: {instr.text()}")

    def log_sdt(self, message: str) -> None:
        scope = self.current_scope_name()
        self.sdt_events.append(f"{len(self.sdt_events):04d} [{scope}] {message}")

    def new_temp(self, typ: str = "int") -> str:
        name = f"t{self.temp_id}"
        self.temp_id += 1
        sym = Symbol(name=name, scope=self.current_scope_name(), kind="temp", typ=typ)
        if self.current_func is None:
            self.program.main_symbols[name] = sym
        else:
            self.current_func.locals[name] = sym
        return name

    def new_label(self) -> str:
        name = f"l{self.label_id}"
        self.label_id += 1
        return name

    def current_scope_name(self) -> str:
        return self.current_func.name if self.current_func else "_start"

    def lookup(self, name: str) -> Optional[Symbol]:
        if self.current_func and name in self.current_func.locals:
            return self.current_func.locals[name]
        if name in self.program.main_symbols:
            return self.program.main_symbols[name]
        return self.program.globals.get(name)

    def function_ret_type(self, name: str) -> str:
        for fn in self.program.functions:
            if fn.name == name:
                return fn.ret_type
        return "int"

    def emit_expr(self, expr: Expr) -> Value:
        if isinstance(expr, Num):
            return Value(expr.value, "int")
        if isinstance(expr, Var):
            sym = self.lookup(expr.name)
            if sym is None:
                raise CompileError(f"undefined identifier {expr.name}")
            return Value(expr.name, "ptr" if "array" in sym.kind or sym.typ == "ptr" else "int")
        if isinstance(expr, ArrayDecay):
            sym = self.lookup(expr.name)
            if sym is None:
                raise CompileError(f"undefined array {expr.name}")
            return Value(expr.name, "ptr")
        if isinstance(expr, ArrayAccess):
            addr = self.emit_addr(expr)
            dest = self.new_temp("int")
            self.emit(Instr("LOAD", dest=dest, addr=addr.name))
            return Value(dest, "int")
        if isinstance(expr, Call):
            args = [self.emit_expr(arg) for arg in expr.args]
            for arg in args:
                self.emit(Instr("PAR", arg=arg.name))
            dest = self.new_temp(self.function_ret_type(expr.name))
            self.emit(Instr("CALL", dest=dest, name=expr.name, argc=len(args)))
            return Value(dest, self.function_ret_type(expr.name))
        if isinstance(expr, Unary):
            if expr.op == "-":
                rhs = self.emit_expr(expr.expr)
                dest = self.new_temp("int")
                self.emit(Instr("BINOP", dest=dest, left="0", op="-", right=rhs.name))
                return Value(dest, "int")
            if expr.op == "!":
                return self.emit_bool_value(expr)
        if isinstance(expr, Binary):
            if expr.op in REL_OPS or expr.op in LOGIC_OPS:
                return self.emit_bool_value(expr)
            left = self.emit_expr(expr.left)
            right = self.emit_expr(expr.right)
            typ = "ptr" if left.typ == "ptr" and expr.op in {"+", "-"} else "int"
            dest = self.new_temp(typ)
            self.emit(
                Instr(
                    "BINOP",
                    dest=dest,
                    left=left.name,
                    op=expr.op,
                    right=right.name,
                    value_type=typ,
                )
            )
            return Value(dest, typ)
        if isinstance(expr, AssignExpr):
            return self.emit_assignment(expr)
        raise CompileError(f"unsupported expression {expr!r}")

    def emit_assignment(self, expr: AssignExpr) -> Value:
        if expr.op == "=":
            rhs = self.emit_expr(expr.value)
            self.emit_store(expr.target, rhs)
            if isinstance(expr.target, Var):
                return Value(expr.target.name, rhs.typ)
            return rhs
        if expr.op == "+=":
            old = self.emit_lvalue_read(expr.target)
            rhs = self.emit_expr(expr.value)
            dest = self.new_temp(old.typ)
            self.emit(Instr("BINOP", dest=dest, left=old.name, op="+", right=rhs.name, value_type=old.typ))
            result = Value(dest, old.typ)
            self.emit_store(expr.target, result)
            return result
        raise CompileError(f"unsupported assignment operator {expr.op}")

    def emit_lvalue_read(self, expr: Expr) -> Value:
        if isinstance(expr, (Var, ArrayAccess)):
            return self.emit_expr(expr)
        raise CompileError("left side is not assignable")

    def emit_store(self, target: Expr, rhs: Value) -> None:
        if isinstance(target, Var):
            sym = self.lookup(target.name)
            if sym is None:
                raise CompileError(f"undefined assignment target {target.name}")
            self.emit(Instr("ASSIGN", dest=target.name, src=rhs.name, value_type=sym.typ))
            return
        if isinstance(target, ArrayAccess):
            addr = self.emit_addr(target)
            self.emit(Instr("STORE", addr=addr.name, src=rhs.name))
            return
        raise CompileError("left side is not assignable")

    def emit_addr(self, expr: ArrayAccess) -> Value:
        base = self.emit_expr(expr.base)
        index = self.emit_expr(expr.index)
        dest = self.new_temp("ptr")
        self.emit(Instr("BINOP", dest=dest, left=base.name, op="+", right=index.name, value_type="ptr"))
        return Value(dest, "ptr")

    def emit_cond(self, expr: Expr, true_label: str, false_label: str) -> None:
        if isinstance(expr, Binary) and expr.op in REL_OPS:
            left = self.emit_expr(expr.left)
            right = self.emit_expr(expr.right)
            self.emit(
                Instr(
                    "IF",
                    left=left.name,
                    op=expr.op,
                    right=right.name,
                    true_label=true_label,
                    false_label=false_label,
                )
            )
            return
        if isinstance(expr, Binary) and expr.op == "&&":
            mid = self.new_label()
            self.emit_cond(expr.left, mid, false_label)
            self.emit(Instr("LABEL", label=mid))
            self.emit_cond(expr.right, true_label, false_label)
            return
        if isinstance(expr, Binary) and expr.op == "||":
            mid = self.new_label()
            self.emit_cond(expr.left, true_label, mid)
            self.emit(Instr("LABEL", label=mid))
            self.emit_cond(expr.right, true_label, false_label)
            return
        if isinstance(expr, Unary) and expr.op == "!":
            self.emit_cond(expr.expr, false_label, true_label)
            return
        value = self.emit_expr(expr)
        self.emit(Instr("IF", left=value.name, op="!=", right="0", true_label=true_label, false_label=false_label))

    def emit_bool_value(self, expr: Expr) -> Value:
        true_label = self.new_label()
        false_label = self.new_label()
        end_label = self.new_label()
        dest = self.new_temp("int")
        self.emit_cond(expr, true_label, false_label)
        self.emit(Instr("LABEL", label=true_label))
        self.emit(Instr("ASSIGN", dest=dest, src="1"))
        self.emit(Instr("GOTO", label=end_label))
        self.emit(Instr("LABEL", label=false_label))
        self.emit(Instr("ASSIGN", dest=dest, src="0"))
        self.emit(Instr("LABEL", label=end_label))
        return Value(dest, "int")


def is_immediate(value: str) -> bool:
    return re.fullmatch(r"-?\d+", value or "") is not None


def is_temp(value: str) -> bool:
    return re.fullmatch(r"t\d+", value or "") is not None


def format_qtac(program: ProgramIR) -> str:
    lines: List[str] = []
    for sym in program.globals.values():
        lines.append(f"i{sym.bytes} {sym.name};")
    for fn in program.functions:
        params = ", ".join(sym.name for sym in fn.params)
        lines.append(f"define {fn.name}({params})" + "{")
        for ins in fn.instrs:
            lines.append(ins.text())
        lines.append("}")
    for ins in program.main_instrs:
        lines.append(ins.text())
    return "\n".join(lines) + "\n"


def symbol_table_text(program: ProgramIR) -> str:
    rows = ["scope\tname\tkind\ttype\tbytes\toffset"]
    for sym in program.globals.values():
        rows.append(f"{sym.scope}\t{sym.name}\t{sym.kind}\t{sym.typ}\t{sym.bytes}\t-")
    for fn in program.functions:
        rows.append(f"global\t{fn.name}\tfunction\t{fn.ret_type}\t-\t-")
        for sym in fn.params:
            rows.append(f"{fn.name}\t{sym.name}\t{sym.kind}\t{sym.typ}\t{sym.bytes}\tparam")
        seen = {sym.name for sym in fn.params}
        for sym in fn.locals.values():
            if sym.name in seen:
                continue
            rows.append(f"{fn.name}\t{sym.name}\t{sym.kind}\t{sym.typ}\t{sym.bytes}\tstack")
    for sym in program.main_symbols.values():
        rows.append(f"_start\t{sym.name}\t{sym.kind}\t{sym.typ}\t{sym.bytes}\tstack")
    return "\n".join(rows) + "\n"


def write_slr_framework(path: Path) -> None:
    text = """QCompiler C-route SLR(1) framework

Route:
  QL tokens -> generated SLR(1) ACTION/GOTO recognizer -> SDT actions -> QTAC + symbol table.
  No QAST file is emitted in this route.

Grammar trimming / conflict rules used:
  1. Function declarations are not nested.
  2. Dangling-else is removed by matched/unmatched statement productions.
  3. Expression precedence is encoded as grammar levels:
       Assign -> Or -> And -> Eq -> Rel -> Add -> Mul -> Unary -> Postfix.
  4. Empty array brackets in calls, e.g. arr[], are treated as array-to-pointer decay.

Generated evidence:
  slr_grammar.txt          productions with SDT action notes
  slr_item_sets.txt        LR(0) item set canonical collection
  slr_action_goto.csv      ACTION/GOTO table
  slr_parse_trace.txt      full shift/reduce trace for qsort.ql
  sdt_actions.md           semantic action table
  sdt_trace.txt            concrete QTAC emission trace

The generated qsort table is conflict-free and the parse trace ends with ACCEPT.
"""
    path.write_text(text, encoding="utf-8")


def write_q2arm_templates(path: Path) -> None:
    text = """Q2ARM template library used by qcompiler.py

The Q2ARM stage lowers QTAC to ARM64. It is not another QTAC expression stage.

<T_IF>
  QTAC: IF q rop a THEN l1 ELSE l2
  ARM : load(q)->x9; load(a)->x10; cmp x9, x10; B.rop l1; b l2

<T_AOP>
  QTAC: q1 = q2 aop a
  ARM : load(q2)->x10; load(a)->x11; ADD/SUB/MUL/SDIV x9,x10,x11; store x9->q1

<T_ADDR>
  QTAC: q1 = base + index where q1 is ptr
  ARM : load(base)->x10; load(index)->x11; add x9,x10,x11,lsl #3; store x9->q1

<T_LDR2_FUSED>
  QTAC: qaddr = base + index; q = M[qaddr]
  ARM : load(base)->x10; load(index)->x11; ldr x9,[x10,x11,lsl #3]; store x9->q

<T_STR2_FUSED>
  QTAC: qaddr = base + index; M[qaddr] = a
  ARM : load(base)->x10; load(index)->x11; load(a)->x9; str x9,[x10,x11,lsl #3]

<T_PAR_CALL>
  QTAC: PAR a0; ...; PAR ak; q = CALL f,k
  ARM : load(ai)->xi for i in 0..7; bl f; store x0->q

<T_RETURN>
  QTAC: RETURN a
  ARM : load(a)->x0; branch to function epilogue

Boolean lowering note:
  In control-flow context, relational QTAC is lowered to CMP+B.cond.
  In value context, the front-end emits labels and 0/1 assignments. A direct
  backend alternative would be CMP+CSET, but qsort only needs control-flow form.
"""
    path.write_text(text, encoding="utf-8")


def optimize_program(program: ProgramIR) -> ProgramIR:
    optimized = copy.deepcopy(program)
    for fn in optimized.functions:
        fn.instrs = optimize_instrs(fn.instrs)
    optimized.main_instrs = optimize_instrs(optimized.main_instrs)
    return optimized


def optimize_instrs(instrs: List[Instr]) -> List[Instr]:
    instrs = copy.deepcopy(instrs)
    copy_env: Dict[str, str] = {}
    propagated: List[Instr] = []
    for ins in instrs:
        if ins.kind == "LABEL":
            copy_env.clear()
        ins.replace_uses(copy_env)
        defined = ins.defines()
        if ins.kind in {"GOTO", "IF", "CALL", "RETURN", "STORE"}:
            copy_env.clear()
        if defined:
            dead = [key for key, value in copy_env.items() if key == defined or value == defined]
            for key in dead:
                copy_env.pop(key, None)
        if (
            ins.kind == "ASSIGN"
            and ins.dest
            and ins.dest not in {"a"}
            and ins.src
            and not is_immediate(ins.src)
        ):
            copy_env[ins.dest] = ins.src
        propagated.append(ins)

    used: set[str] = set()
    result: List[Instr] = []
    side_effects = {"LABEL", "GOTO", "IF", "PAR", "CALL", "RETURN", "STORE"}
    for ins in reversed(propagated):
        defined = ins.defines()
        keep = ins.kind in side_effects or (
            defined is not None and (not is_temp(defined) or defined in used)
        )
        if keep:
            result.append(ins)
            if defined:
                used.discard(defined)
            for use in ins.uses():
                if use and not is_immediate(use):
                    used.add(use)
    result.reverse()
    return result


@dataclass
class FrameLayout:
    slots: Dict[str, Tuple[int, int, str]]
    frame_size: int
    use_fp: bool

    def mem(self, name: str) -> str:
        offset, _, _ = self.slots[name]
        if self.use_fp:
            return f"[x29, #-{offset}]"
        return f"[sp, #{offset}]"

    def typ(self, name: str) -> str:
        return self.slots.get(name, (0, 8, "int"))[2]


class ArmGenerator:
    def __init__(self, program: ProgramIR, optimize_leaf: bool = False, verify_qsort: bool = True):
        self.program = program
        self.optimize_leaf = optimize_leaf
        self.verify_qsort = verify_qsort
        self.current_layout: Optional[FrameLayout] = None
        self.current_symbols: Dict[str, Symbol] = {}
        self.current_function_name = ""
        self.trace: List[str] = []

    def generate(self) -> str:
        lines: List[str] = []
        lines.append(".section .data")
        lines.append(".align 3")
        for sym in self.program.globals.values():
            lines.append(f"{sym.name}:")
            lines.append(f"    .zero {sym.bytes}")
        lines.append(".section .text")
        lines.append(".global _start")
        for fn in self.program.functions:
            lines.extend(self.emit_function(fn))
        lines.extend(self.emit_start())
        lines.append("")
        return "\n".join(lines)

    def emit_function(self, fn: FunctionIR) -> List[str]:
        use_leaf = self.optimize_leaf and not fn.has_call()
        symbols = self.collect_symbols(fn)
        layout = self.make_layout(symbols, use_fp=not use_leaf)
        self.current_layout = layout
        self.current_symbols = symbols
        self.current_function_name = fn.name
        lines = [f"{fn.name}:"]
        lines.extend(self.emit_prologue(layout, use_leaf))
        for index, param in enumerate(fn.params):
            if index < 8:
                lines.append(f"    str x{index}, {layout.mem(param.name)}")
        exit_label = f".L_{fn.name}_exit"
        lines.extend(self.emit_instrs(fn.instrs, exit_label=exit_label, skip_initial_label=fn.name))
        lines.append(f"{exit_label}:")
        lines.extend(self.emit_epilogue(layout, use_leaf))
        lines.append("")
        return lines

    def emit_start(self) -> List[str]:
        symbols = dict(self.program.main_symbols)
        for name, typ in self.collect_instr_names(self.program.main_instrs).items():
            symbols.setdefault(name, Symbol(name, "_start", "temp", typ))
        layout = self.make_layout(symbols, use_fp=True)
        self.current_layout = layout
        self.current_symbols = symbols
        self.current_function_name = "_start"
        lines = ["_start:"]
        lines.extend(self.emit_prologue(layout, use_leaf=False))
        if self.verify_qsort and "a" in self.program.globals and "qsort" in self.program.function_map():
            lines.extend(self.emit_qsort_init())
        lines.extend(self.emit_instrs(self.program.main_instrs, exit_label=".L_start_exit", skip_initial_label=None, is_start=True))
        if self.verify_qsort and "a" in self.program.globals and "qsort" in self.program.function_map():
            lines.extend(self.emit_qsort_verify())
        lines.append(".L_start_exit:")
        lines.append("    mov x0, #0")
        lines.append("    mov x8, #93")
        lines.append("    svc #0")
        lines.append(".L_start_fail:")
        lines.append("    mov x0, #1")
        lines.append("    mov x8, #93")
        lines.append("    svc #0")
        return lines

    def emit_prologue(self, layout: FrameLayout, use_leaf: bool) -> List[str]:
        lines: List[str] = []
        if use_leaf:
            if layout.frame_size:
                lines.append(f"    sub sp, sp, #{layout.frame_size}")
            return lines
        lines.append("    stp x29, x30, [sp, #-16]!")
        lines.append("    mov x29, sp")
        if layout.frame_size:
            lines.append(f"    sub sp, sp, #{layout.frame_size}")
        return lines

    def emit_epilogue(self, layout: FrameLayout, use_leaf: bool) -> List[str]:
        lines: List[str] = []
        if use_leaf:
            if layout.frame_size:
                lines.append(f"    add sp, sp, #{layout.frame_size}")
            lines.append("    ret")
            return lines
        if layout.frame_size:
            lines.append(f"    add sp, sp, #{layout.frame_size}")
        lines.append("    ldp x29, x30, [sp], #16")
        lines.append("    ret")
        return lines

    def make_layout(self, symbols: Dict[str, Symbol], use_fp: bool) -> FrameLayout:
        slots: Dict[str, Tuple[int, int, str]] = {}
        cursor = 0
        for name in sorted(symbols):
            sym = symbols[name]
            size = max(8, sym.bytes)
            size = align(size, 8)
            if use_fp:
                cursor += size
                slots[name] = (cursor, size, sym.typ)
            else:
                slots[name] = (cursor, size, sym.typ)
                cursor += size
        return FrameLayout(slots=slots, frame_size=align(cursor, 16), use_fp=use_fp)

    def collect_symbols(self, fn: FunctionIR) -> Dict[str, Symbol]:
        symbols = {name: copy.copy(sym) for name, sym in fn.locals.items()}
        for name, typ in self.collect_instr_names(fn.instrs).items():
            if name not in self.program.globals:
                symbols.setdefault(name, Symbol(name, fn.name, "temp", typ))
        return symbols

    def collect_instr_names(self, instrs: Sequence[Instr]) -> Dict[str, str]:
        names: Dict[str, str] = {}
        for ins in instrs:
            if ins.dest and not is_immediate(ins.dest) and ins.dest not in self.program.globals:
                names[ins.dest] = ins.value_type
            for use in ins.uses():
                if use and not is_immediate(use) and use not in self.program.globals:
                    if is_temp(use):
                        names.setdefault(use, "int")
        return names

    def emit_instrs(
        self,
        instrs: Sequence[Instr],
        exit_label: str,
        skip_initial_label: Optional[str] = None,
        is_start: bool = False,
    ) -> List[str]:
        lines: List[str] = []
        i = 0
        skipped = False
        while i < len(instrs):
            ins = instrs[i]
            if (
                not skipped
                and skip_initial_label
                and ins.kind == "LABEL"
                and ins.label == skip_initial_label
            ):
                skipped = True
                i += 1
                continue
            skipped = True
            if ins.kind == "PAR":
                args: List[str] = []
                while i < len(instrs) and instrs[i].kind == "PAR":
                    args.append(instrs[i].arg or "0")
                    i += 1
                if i >= len(instrs) or instrs[i].kind != "CALL":
                    raise CompileError("PAR sequence is not followed by CALL")
                call = instrs[i]
                call_lines: List[str] = []
                for idx, arg in enumerate(args):
                    if idx >= 8:
                        raise CompileError("more than 8 call parameters are not supported")
                    call_lines.extend(self.load_operand(arg, f"x{idx}"))
                call_lines.append(f"    bl {call.name}")
                if call.dest:
                    call_lines.extend(self.store_value(call.dest, "x0"))
                lines.extend(call_lines)
                qtac_text = " ".join([f"PAR {arg};" for arg in args] + [call.text()])
                self.record_q2arm(qtac_text, "<T_PAR_CALL>", call_lines)
                i += 1
                continue
            fused = self.try_emit_fused_memory(instrs, i)
            if fused is not None:
                fused_lines, consumed = fused
                lines.extend(fused_lines)
                i += consumed
                continue
            lines.extend(self.emit_one(ins, exit_label, is_start=is_start))
            i += 1
        return lines

    def try_emit_fused_memory(self, instrs: Sequence[Instr], index: int) -> Optional[Tuple[List[str], int]]:
        if index + 1 >= len(instrs):
            return None
        first = instrs[index]
        second = instrs[index + 1]
        if first.kind != "BINOP" or first.value_type != "ptr" or first.op not in {"+", "-"}:
            return None
        if first.op == "-" and not is_immediate(first.right or ""):
            return None
        if second.kind == "LOAD" and second.addr == first.dest:
            lines = self.emit_indexed_load(first.left or "0", first.right or "0", second.dest or "", first.op or "+")
            self.record_q2arm(
                f"{first.text()} {second.text()}",
                "<T_LDR2_FUSED>",
                lines,
                "sigma-DFA combines address add and memory load",
            )
            return lines, 2
        if second.kind == "STORE" and second.addr == first.dest:
            lines = self.emit_indexed_store(first.left or "0", first.right or "0", second.src or "0", first.op or "+")
            self.record_q2arm(
                f"{first.text()} {second.text()}",
                "<T_STR2_FUSED>",
                lines,
                "sigma-DFA combines address add and memory store",
            )
            return lines, 2
        return None

    def emit_one(self, ins: Instr, exit_label: str, is_start: bool = False) -> List[str]:
        lines: List[str] = []
        if ins.kind == "LABEL":
            lines.append(f"{ins.label}:")
        elif ins.kind == "GOTO":
            lines.append(f"    b {ins.label}")
        elif ins.kind == "IF":
            lines.extend(self.load_operand(ins.left or "0", "x9"))
            lines.extend(self.load_operand(ins.right or "0", "x10"))
            lines.append("    cmp x9, x10")
            lines.append(f"    {branch_for(ins.op or '==')} {ins.true_label}")
            lines.append(f"    b {ins.false_label}")
        elif ins.kind == "ASSIGN":
            lines.extend(self.load_operand(ins.src or "0", "x9"))
            lines.extend(self.store_value(ins.dest or "", "x9"))
        elif ins.kind == "BINOP":
            lines.extend(self.emit_binop(ins))
        elif ins.kind == "LOAD":
            lines.extend(self.load_operand(ins.addr or "0", "x10"))
            lines.append("    ldr x9, [x10]")
            lines.extend(self.store_value(ins.dest or "", "x9"))
        elif ins.kind == "STORE":
            lines.extend(self.load_operand(ins.addr or "0", "x10"))
            lines.extend(self.load_operand(ins.src or "0", "x9"))
            lines.append("    str x9, [x10]")
        elif ins.kind == "RETURN":
            lines.extend(self.load_operand(ins.arg or "0", "x0"))
            if is_start:
                lines.append("    mov x8, #93")
                lines.append("    svc #0")
            else:
                lines.append(f"    b {exit_label}")
        elif ins.kind == "NOP":
            lines.append("    nop")
        elif ins.kind == "CALL":
            raise CompileError("CALL without preceding PAR sequence")
        else:
            raise CompileError(f"cannot emit {ins.kind}")
        self.record_q2arm(ins.text(), template_for_instr(ins), lines)
        return lines

    def emit_binop(self, ins: Instr) -> List[str]:
        left = ins.left or "0"
        right = ins.right or "0"
        lines: List[str] = []
        if ins.value_type == "ptr" and ins.op in {"+", "-"}:
            lines.extend(self.load_operand(left, "x10"))
            if is_immediate(right):
                scaled = int(right) * 8
                if ins.op == "+":
                    lines.extend(self.add_imm("x9", "x10", scaled))
                else:
                    lines.extend(self.add_imm("x9", "x10", -scaled))
            else:
                lines.extend(self.load_operand(right, "x11"))
                op = "add" if ins.op == "+" else "sub"
                lines.append(f"    {op} x9, x10, x11, lsl #3")
            lines.extend(self.store_value(ins.dest or "", "x9"))
            return lines
        lines.extend(self.load_operand(left, "x10"))
        lines.extend(self.load_operand(right, "x11"))
        if ins.op == "+":
            lines.append("    add x9, x10, x11")
        elif ins.op == "-":
            lines.append("    sub x9, x10, x11")
        elif ins.op == "*":
            lines.append("    mul x9, x10, x11")
        elif ins.op == "/":
            lines.append("    sdiv x9, x10, x11")
        else:
            raise CompileError(f"unsupported binary op {ins.op}")
        lines.extend(self.store_value(ins.dest or "", "x9"))
        return lines

    def emit_indexed_load(self, base: str, index: str, dest: str, op: str) -> List[str]:
        lines: List[str] = []
        lines.extend(self.load_operand(base, "x10"))
        if is_immediate(index):
            offset = int(index) * 8
            if op == "-":
                offset = -offset
            if offset < 0:
                lines.extend(self.add_imm("x11", "x10", offset))
                lines.append("    ldr x9, [x11]")
            else:
                lines.append(f"    ldr x9, [x10, #{offset}]")
        else:
            lines.extend(self.load_operand(index, "x11"))
            if op == "-":
                lines.append("    neg x11, x11")
            lines.append("    ldr x9, [x10, x11, lsl #3]")
        lines.extend(self.store_value(dest, "x9"))
        return lines

    def emit_indexed_store(self, base: str, index: str, src: str, op: str) -> List[str]:
        lines: List[str] = []
        lines.extend(self.load_operand(base, "x10"))
        if is_immediate(index):
            offset = int(index) * 8
            if op == "-":
                offset = -offset
            if offset < 0:
                lines.extend(self.add_imm("x11", "x10", offset))
                lines.extend(self.load_operand(src, "x9"))
                lines.append("    str x9, [x11]")
            else:
                lines.extend(self.load_operand(src, "x9"))
                lines.append(f"    str x9, [x10, #{offset}]")
        else:
            lines.extend(self.load_operand(index, "x11"))
            if op == "-":
                lines.append("    neg x11, x11")
            lines.extend(self.load_operand(src, "x9"))
            lines.append("    str x9, [x10, x11, lsl #3]")
        return lines

    def load_operand(self, operand: str, reg: str) -> List[str]:
        if is_immediate(operand):
            return self.mov_imm(reg, int(operand))
        if operand in self.program.globals:
            sym = self.program.globals[operand]
            lines = self.address_global(operand, reg)
            if "array" not in sym.kind:
                lines.append(f"    ldr {reg}, [{reg}]")
            return lines
        layout = self.require_layout()
        if operand not in layout.slots:
            raise CompileError(f"no storage slot for operand {operand}")
        return [f"    ldr {reg}, {layout.mem(operand)}"]

    def store_value(self, name: str, reg: str) -> List[str]:
        if not name:
            return []
        if name in self.program.globals:
            lines = self.address_global(name, "x17")
            lines.append(f"    str {reg}, [x17]")
            return lines
        layout = self.require_layout()
        if name not in layout.slots:
            raise CompileError(f"no storage slot for destination {name}")
        return [f"    str {reg}, {layout.mem(name)}"]

    def address_global(self, name: str, reg: str) -> List[str]:
        return [f"    adrp {reg}, {name}", f"    add {reg}, {reg}, :lo12:{name}"]

    def mov_imm(self, reg: str, value: int) -> List[str]:
        if value >= 0:
            return [f"    mov {reg}, #{value}"]
        return [f"    mov {reg}, #{abs(value)}", f"    neg {reg}, {reg}"]

    def add_imm(self, dest: str, base: str, value: int) -> List[str]:
        if value == 0:
            return [f"    mov {dest}, {base}"]
        if value > 0:
            return [f"    add {dest}, {base}, #{value}"]
        return [f"    sub {dest}, {base}, #{abs(value)}"]

    def require_layout(self) -> FrameLayout:
        if self.current_layout is None:
            raise CompileError("internal error: missing frame layout")
        return self.current_layout

    def record_q2arm(self, qtac: str, template: str, arm_lines: Sequence[str], note: str = "") -> None:
        self.trace.append(f"[{self.current_function_name}] {template}")
        self.trace.append(f"  QTAC: {qtac}")
        if note:
            self.trace.append(f"  note: {note}")
        self.trace.append("  ARM:")
        for line in arm_lines:
            self.trace.append(f"    {line}")
        self.trace.append("")

    def trace_text(self) -> str:
        header = [
            "Q2ARM template matching trace",
            "This file records concrete QTAC instruction(s), matched Q2ARM template, and emitted ARM64.",
            "",
        ]
        return "\n".join(header + self.trace) + "\n"

    def emit_qsort_init(self) -> List[str]:
        values = [9, 3, 7, 1, 8, 2, 6, 5, 4, 0]
        lines = ["    // verification harness: seed a[10] before source-level qsort call"]
        lines.extend(self.address_global("a", "x16"))
        for idx, value in enumerate(values):
            lines.extend(self.mov_imm("x17", value))
            lines.append(f"    str x17, [x16, #{idx * 8}]")
        return lines

    def emit_qsort_verify(self) -> List[str]:
        expected = sorted([9, 3, 7, 1, 8, 2, 6, 5, 4, 0])
        lines = ["    // verification harness: exit 1 if a[10] is not sorted"]
        lines.extend(self.address_global("a", "x16"))
        for idx, value in enumerate(expected):
            lines.append(f"    ldr x17, [x16, #{idx * 8}]")
            lines.extend(self.mov_imm("x15", value))
            lines.append("    cmp x17, x15")
            lines.append("    b.ne .L_start_fail")
        return lines


def branch_for(op: str) -> str:
    return {
        "==": "b.eq",
        "!=": "b.ne",
        "<": "b.lt",
        "<=": "b.le",
        ">": "b.gt",
        ">=": "b.ge",
    }[op]


def template_for_instr(ins: Instr) -> str:
    return {
        "LABEL": "<T_LABEL>",
        "GOTO": "<T_GOTO>",
        "IF": "<T_IF>",
        "ASSIGN": "<T_MOVE>",
        "BINOP": "<T_AOP_OR_ADDR>",
        "LOAD": "<T_LDR0>",
        "STORE": "<T_STR0>",
        "RETURN": "<T_RETURN>",
        "NOP": "<T_NOP>",
    }.get(ins.kind, "<T_UNKNOWN>")


def align(value: int, unit: int) -> int:
    return ((value + unit - 1) // unit) * unit


def compile_source(source_path: Path, outdir: Path) -> ProgramIR:
    outdir.mkdir(parents=True, exist_ok=True)
    source = source_path.read_text(encoding="utf-8")
    tokens = Lexer(source).tokenize()
    (outdir / "tokens.txt").write_text("\n".join(tok.display() for tok in tokens if tok.kind != "EOF") + "\n", encoding="utf-8")
    slr_result = SLRAnalyzer().analyze(tokens)
    if slr_result.conflicts:
        raise CompileError("generated SLR(1) table has conflicts:\n" + "\n".join(slr_result.conflicts))
    if not slr_result.accepted:
        raise CompileError("SLR(1) table-driven parser rejected the source")
    (outdir / "slr_grammar.txt").write_text(format_slr_grammar(slr_result), encoding="utf-8")
    (outdir / "slr_item_sets.txt").write_text(format_slr_item_sets(slr_result), encoding="utf-8")
    (outdir / "slr_action_goto.csv").write_text(format_slr_table_csv(slr_result), encoding="utf-8")
    (outdir / "slr_parse_trace.txt").write_text("\n".join(slr_result.trace) + "\n", encoding="utf-8")
    parser_obj = Parser(tokens)
    program = parser_obj.parse()
    (outdir / "qsort.qtac").write_text(format_qtac(program), encoding="utf-8")
    (outdir / "symbol_table.txt").write_text(symbol_table_text(program), encoding="utf-8")
    write_slr_framework(outdir / "slr_framework.txt")
    write_sdt_actions(outdir / "sdt_actions.md")
    (outdir / "sdt_trace.txt").write_text("\n".join(parser_obj.sdt_events) + "\n", encoding="utf-8")

    optimized = optimize_program(program)
    (outdir / "qsort_opt.qtac").write_text(format_qtac(optimized), encoding="utf-8")
    write_q2arm_templates(outdir / "q2arm_templates.md")
    arm_gen = ArmGenerator(program, optimize_leaf=False, verify_qsort=True)
    asm = arm_gen.generate()
    arm_opt_gen = ArmGenerator(optimized, optimize_leaf=True, verify_qsort=True)
    asm_opt = arm_opt_gen.generate()
    (outdir / "qsort.s").write_text(asm, encoding="utf-8")
    (outdir / "qsort_opt.s").write_text(asm_opt, encoding="utf-8")
    (outdir / "q2arm_trace.txt").write_text(arm_gen.trace_text(), encoding="utf-8")
    (outdir / "q2arm_opt_trace.txt").write_text(arm_opt_gen.trace_text(), encoding="utf-8")
    (outdir / "build_commands.txt").write_text(
        "as -o qsort.o qsort.s\n"
        "ld -o qsort qsort.o\n"
        "as -o qsort_opt.o qsort_opt.s\n"
        "ld -o qsort_opt qsort_opt.o\n",
        encoding="utf-8",
    )
    return program


def main() -> None:
    parser = argparse.ArgumentParser(description="QL to QTAC to ARM64 compiler, C route")
    parser.add_argument("source", nargs="?", default="qsort.ql")
    parser.add_argument("--outdir", default="outputs")
    args = parser.parse_args()
    compile_source(Path(args.source), Path(args.outdir))


if __name__ == "__main__":
    main()
