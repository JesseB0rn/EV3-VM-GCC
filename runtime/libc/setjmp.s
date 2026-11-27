; setjmp / longjmp for the LMS VM.
; jmp_buf: r16..r31, $fp, $lr (72 bytes, consecutive locals) + $sp.
	.text
	.globl	setjmp
setjmp:
	st72	$r16, $r0
	ADD32	$r0, 72, $t1
	st4	$sp, $t1
	MOVE32_32	0, $r0
	ret

	.globl	longjmp
longjmp:
	ADD32	$r0, 72, $t1
	ld4	$sp, $t1
	ld72	$r16, $r0
	JR_NEQ32	$r1, 0, .Lnz
	MOVE32_32	1, $r1
.Lnz:
	MOVE32_32	$r1, $r0
	ret
