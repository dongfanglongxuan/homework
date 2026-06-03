Q2ARM template library used by qcompiler.py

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
