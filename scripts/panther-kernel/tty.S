.global _start
_start:
 mov x0,#-100
 adr x1,path
 mov x2,#0
 mov x3,#0
 mov x8,#56
 svc #0
 tbnz x0,#63,fail
 mov x1,#0x5413
 sub sp,sp,#16
 mov x2,sp
 mov x8,#29
 svc #0
 neg x0,x0
 b done
fail:
 mov x0,#200
done:
 mov x8,#93
 svc #0
path: .asciz "/dev/access_token_id"
