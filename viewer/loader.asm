// BASIC SYS 2061. Expand runs backwards into RAM under ROM and I/O.
.pc=$0801 "BASIC"
.byte $0b,$08,0,0,$9e,$32,$30,$36,$31,0,0,0
.const src=$fb
.const dst=$fd
start:
    sei
    lda #$34
    sta $01
    lda packed_end
    sta src
    lda packed_end+1
    sta src+1
    lda #$40
    sta dst
    lda #$fc
    sta dst+1
    ldy #0
next:
    jsr read
    bmi run
    tax
literal:
    jsr read
    jsr write
    dex
    bpl literal
    bmi check
run:
    and #$7f
    tax
    jsr read
copy:
    jsr write
    dex
    bpl copy
check:
    lda dst
    bne next
    lda dst+1
    cmp #$20
    bne next
    jmp $9000
read:
    lda src
    bne !+
    dec src+1
!:  dec src
    lda (src),y
    rts
write:
    pha
    lda dst
    bne !+
    dec dst+1
!:  dec dst
    pla
    sta (dst),y
    rts
packed_end:
    .word 0
