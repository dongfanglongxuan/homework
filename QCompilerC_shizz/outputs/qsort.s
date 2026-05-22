.section .data
.align 3
a:
    .zero 80
.section .text
.global _start
swap:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #80
    str x0, [x29, #-8]
    str x1, [x29, #-16]
    str x2, [x29, #-24]
    ldr x10, [x29, #-8]
    ldr x11, [x29, #-16]
    add x9, x10, x11, lsl #3
    str x9, [x29, #-32]
    ldr x10, [x29, #-32]
    ldr x9, [x10]
    str x9, [x29, #-40]
    ldr x9, [x29, #-40]
    str x9, [x29, #-80]
    ldr x10, [x29, #-8]
    ldr x11, [x29, #-24]
    add x9, x10, x11, lsl #3
    str x9, [x29, #-48]
    ldr x10, [x29, #-48]
    ldr x9, [x10]
    str x9, [x29, #-56]
    ldr x10, [x29, #-8]
    ldr x11, [x29, #-16]
    add x9, x10, x11, lsl #3
    str x9, [x29, #-64]
    ldr x10, [x29, #-64]
    ldr x9, [x29, #-56]
    str x9, [x10]
    ldr x10, [x29, #-8]
    ldr x11, [x29, #-24]
    add x9, x10, x11, lsl #3
    str x9, [x29, #-72]
    ldr x10, [x29, #-72]
    ldr x9, [x29, #-80]
    str x9, [x10]
    mov x0, #0
    b .L_swap_exit
.L_swap_exit:
    add sp, sp, #80
    ldp x29, x30, [sp], #16
    ret

partition:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #144
    str x0, [x29, #-8]
    str x1, [x29, #-40]
    str x2, [x29, #-16]
    ldr x10, [x29, #-8]
    ldr x11, [x29, #-16]
    add x9, x10, x11, lsl #3
    str x9, [x29, #-120]
    ldr x10, [x29, #-120]
    ldr x9, [x10]
    str x9, [x29, #-128]
    ldr x9, [x29, #-128]
    str x9, [x29, #-48]
    ldr x10, [x29, #-40]
    mov x11, #1
    sub x9, x10, x11
    str x9, [x29, #-136]
    ldr x9, [x29, #-136]
    str x9, [x29, #-24]
    ldr x10, [x29, #-40]
    mov x11, #1
    sub x9, x10, x11
    str x9, [x29, #-144]
    ldr x9, [x29, #-144]
    str x9, [x29, #-32]
l0:
    ldr x10, [x29, #-32]
    mov x11, #1
    add x9, x10, x11
    str x9, [x29, #-56]
    ldr x9, [x29, #-56]
    str x9, [x29, #-32]
    ldr x9, [x29, #-32]
    ldr x10, [x29, #-16]
    cmp x9, x10
    b.lt l1
    b l2
l1:
    ldr x10, [x29, #-8]
    ldr x11, [x29, #-32]
    add x9, x10, x11, lsl #3
    str x9, [x29, #-64]
    ldr x10, [x29, #-64]
    ldr x9, [x10]
    str x9, [x29, #-72]
    ldr x9, [x29, #-72]
    ldr x10, [x29, #-48]
    cmp x9, x10
    b.lt l3
    b l4
l3:
    ldr x10, [x29, #-24]
    mov x11, #1
    add x9, x10, x11
    str x9, [x29, #-80]
    ldr x9, [x29, #-80]
    str x9, [x29, #-24]
    ldr x0, [x29, #-8]
    ldr x1, [x29, #-24]
    ldr x2, [x29, #-32]
    bl swap
    str x0, [x29, #-88]
l4:
    b l0
l2:
    ldr x10, [x29, #-24]
    mov x11, #1
    add x9, x10, x11
    str x9, [x29, #-96]
    ldr x0, [x29, #-8]
    ldr x1, [x29, #-96]
    ldr x2, [x29, #-16]
    bl swap
    str x0, [x29, #-104]
    ldr x10, [x29, #-24]
    mov x11, #1
    add x9, x10, x11
    str x9, [x29, #-112]
    ldr x0, [x29, #-112]
    b .L_partition_exit
.L_partition_exit:
    add sp, sp, #144
    ldp x29, x30, [sp], #16
    ret

qsort:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #80
    str x0, [x29, #-8]
    str x1, [x29, #-24]
    str x2, [x29, #-16]
    ldr x9, [x29, #-24]
    ldr x10, [x29, #-16]
    cmp x9, x10
    b.lt l6
    b l7
l6:
    ldr x0, [x29, #-8]
    ldr x1, [x29, #-24]
    ldr x2, [x29, #-16]
    bl partition
    str x0, [x29, #-40]
    ldr x9, [x29, #-40]
    str x9, [x29, #-32]
    ldr x10, [x29, #-32]
    mov x11, #1
    sub x9, x10, x11
    str x9, [x29, #-48]
    ldr x0, [x29, #-8]
    ldr x1, [x29, #-24]
    ldr x2, [x29, #-48]
    bl qsort
    str x0, [x29, #-56]
    ldr x10, [x29, #-32]
    mov x11, #1
    add x9, x10, x11
    str x9, [x29, #-64]
    ldr x0, [x29, #-8]
    ldr x1, [x29, #-64]
    ldr x2, [x29, #-16]
    bl qsort
    str x0, [x29, #-72]
l7:
    mov x0, #0
    b .L_qsort_exit
.L_qsort_exit:
    add sp, sp, #80
    ldp x29, x30, [sp], #16
    ret

_start:
    stp x29, x30, [sp, #-16]!
    mov x29, sp
    sub sp, sp, #16
    // verification harness: seed a[10] before source-level qsort call
    adrp x16, a
    add x16, x16, :lo12:a
    mov x17, #9
    str x17, [x16, #0]
    mov x17, #3
    str x17, [x16, #8]
    mov x17, #7
    str x17, [x16, #16]
    mov x17, #1
    str x17, [x16, #24]
    mov x17, #8
    str x17, [x16, #32]
    mov x17, #2
    str x17, [x16, #40]
    mov x17, #6
    str x17, [x16, #48]
    mov x17, #5
    str x17, [x16, #56]
    mov x17, #4
    str x17, [x16, #64]
    mov x17, #0
    str x17, [x16, #72]
    adrp x0, a
    add x0, x0, :lo12:a
    mov x1, #0
    mov x2, #9
    bl qsort
    str x0, [x29, #-8]
    // verification harness: exit 1 if a[10] is not sorted
    adrp x16, a
    add x16, x16, :lo12:a
    ldr x17, [x16, #0]
    mov x15, #0
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #8]
    mov x15, #1
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #16]
    mov x15, #2
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #24]
    mov x15, #3
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #32]
    mov x15, #4
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #40]
    mov x15, #5
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #48]
    mov x15, #6
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #56]
    mov x15, #7
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #64]
    mov x15, #8
    cmp x17, x15
    b.ne .L_start_fail
    ldr x17, [x16, #72]
    mov x15, #9
    cmp x17, x15
    b.ne .L_start_fail
.L_start_exit:
    mov x0, #0
    mov x8, #93
    svc #0
.L_start_fail:
    mov x0, #1
    mov x8, #93
    svc #0
