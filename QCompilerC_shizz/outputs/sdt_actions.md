SLR(1) syntax-directed translation action table

The parser accepts the QL source through ACTION/GOTO. Reductions carry
the following attributes/actions; the Python translator records concrete
emissions in sdt_trace.txt.

p07: Decl -> TYPE ID ArrayDecl ;
  SDT: install_symbol; emit global ik d when scope is global
p10: Func -> TYPE ID ( ParamSeq ) Block
  SDT: enter_function; bind params; emit LABEL; close scope
p13: Param -> TYPE ID ParamArray ;
  SDT: append formal parameter to current function signature
p24: Matched -> Expr ;
  SDT: evaluate expression and keep side effects
p25: Matched -> while ( Expr ) Matched
  SDT: emit loop begin/body/end labels, IF and back GOTO
p26: Matched -> return Expr ;
  SDT: emit RETURN place(Expr)
p28: Matched -> if ( Expr ) Matched else Matched
  SDT: emit conditional labels and IF/GOTO control-flow
p29: Unmatched -> if ( Expr ) Stmt
  SDT: emit dangling-else-safe conditional control-flow
p30: Unmatched -> if ( Expr ) Matched else Unmatched
  SDT: emit dangling-else-safe conditional control-flow
p31: Unmatched -> while ( Expr ) Unmatched
  SDT: emit loop begin/body/end labels, IF and back GOTO
p34: AssignTail -> = Assign
  SDT: emit assignment to variable or M[address]
p35: AssignTail -> += Assign
  SDT: emit assignment to variable or M[address]
p36: AssignTail -> epsilon
  SDT: emit assignment to variable or M[address]
p37: Or -> Or || And
  SDT: emit temp = left op right or short-circuit/control condition
p38: Or -> And
  SDT: emit temp = left op right or short-circuit/control condition
p39: And -> And && Eq
  SDT: emit temp = left op right or short-circuit/control condition
p40: And -> Eq
  SDT: emit temp = left op right or short-circuit/control condition
p41: Eq -> Eq == Rel
  SDT: emit temp = left op right or short-circuit/control condition
p42: Eq -> Eq != Rel
  SDT: emit temp = left op right or short-circuit/control condition
p43: Eq -> Rel
  SDT: emit temp = left op right or short-circuit/control condition
p44: Rel -> Rel < Add
  SDT: emit temp = left op right or short-circuit/control condition
p45: Rel -> Rel <= Add
  SDT: emit temp = left op right or short-circuit/control condition
p46: Rel -> Rel > Add
  SDT: emit temp = left op right or short-circuit/control condition
p47: Rel -> Rel >= Add
  SDT: emit temp = left op right or short-circuit/control condition
p48: Rel -> Add
  SDT: emit temp = left op right or short-circuit/control condition
p49: Add -> Add + Mul
  SDT: emit temp = left op right or short-circuit/control condition
p50: Add -> Add - Mul
  SDT: emit temp = left op right or short-circuit/control condition
p51: Add -> Mul
  SDT: emit temp = left op right or short-circuit/control condition
p52: Mul -> Mul * Unary
  SDT: emit temp = left op right or short-circuit/control condition
p53: Mul -> Mul / Unary
  SDT: emit temp = left op right or short-circuit/control condition
p54: Mul -> Unary
  SDT: emit temp = left op right or short-circuit/control condition
p55: Unary -> ! Unary
  SDT: emit unary arithmetic/logical action
p56: Unary -> - Unary
  SDT: emit unary arithmetic/logical action
p57: Unary -> Postfix
  SDT: emit unary arithmetic/logical action
p59: PostfixTail -> [ Expr ] PostfixTail
  SDT: emit array address/load or array-to-pointer decay
p60: PostfixTail -> [ ] PostfixTail
  SDT: emit array address/load or array-to-pointer decay
p61: PostfixTail -> epsilon
  SDT: emit array address/load or array-to-pointer decay
p65: PrimaryTail -> ( ArgSeq )
  SDT: emit PAR* and CALL for function invocation
p66: PrimaryTail -> epsilon
  SDT: emit PAR* and CALL for function invocation
