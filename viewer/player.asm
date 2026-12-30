.pc=$9000 "Bank flip"
start:
    sei
    lda #$35
    sta $01
    lda #$7f
    sta $dc0d
    sta $dd0d
    lda $dc0d
    lda $dd0d
    sta $d418
    lda #0
    sta $d011
    sta $d015
    sta $d020
    sta $d021
    // Relocate the bottom picture pages before enabling the IRQ.
    dec $01
    ldx #0
!:
    .for(var i=2;i<16;i++){
        .var base=List().add($5000,$5800,$d000,$d800)
        lda base.get(floor(i/4))+(i&3)*256,x
        sta i*256,x
    }
    inx
    bne !-
    // Use the relocated staging area for a transparent pre-roll.
    lda #0
    ldx #63
!:  sta $5000,x
    sta $d000,x
    dex
    bpl !-
    lda #$40
    ldx #5
!:  sta $53fa,x
    sta $d3fa,x
    dex
    bpl !-
    inc $01
    ldx #39
    lda #0
!:  sta $dbc0,x
    dex
    bpl !-
    .for(var s=0;s<6;s++) {
        lda #<(48+48*s)
        sta $d004+2*s
    }
    lda #$80
    sta $d010
    lda #$fc
    sta $d01b
    sta $d01c
    sta $d01d
    lda #8
    sta $d016
    lda #0
    sta $dd00
    sta $dd02
    // Prime the vertical border before the first picture. Enable DEN after
    // line 48 so this blank frame opens at 51 without fetching any cells.
!high:
    bit $d011
    bpl !high-
!low:
    bit $d011
    bmi !low-
    lda #49
!:  cmp $d012
    bne !-
    lda #$18
    sta $d011
    lda #249
!:  cmp $d012
    bne !-
    lda #$10
    sta $d011
!:  bit $d011
    bpl !-
    lda #<302
!:  cmp $d012
    bne !-
    sei
    lda #<tick
    sta $fffe
    lda #>tick
    sta $ffff
    lda #0
    sta $d012
    lda #2
    sta $dd00
    lda #3
    sta $dd02
    lda #$53
    sta $d011
    lda #1
    sta $d019
    sta $d01a
    cli
idle:
    jmp idle

tick:
    pha
    txa
    pha
    tya
    pha
    lda #38
    sta $d012
    lda #<first
    sta $fffe
    lda #>first
    sta $ffff
    lda #1
    sta $d019
    // PA1 selects the field. 2 selects A, 0 selects B.
    lda field
    eor #2
    sta field
    sta $dd00
    asl
    asl
    tax
    .for(var i=0;i<8;i++){
        lda inks+i,x
        sta $d025+(i>=2?i+2:i)
    }
    jmp return_irq
field: .byte 0
inks:
.fill 16,$ff
// Discard the second interrupt's stack frame and resolve the remaining
// one-cycle phase difference with the raster comparison.
.align $100
first:
    pha
    txa
    pha
    tya
    pha
    lda #<stable
    sta $fffe
    inc $d012
    lda #1
    sta $d019
    tsx
    cli
    .fill 24,$ea
stable:
    bit $ea
    txs
    ldx #8
!:  dex
    bne !-
    lda $d012
    cmp $d012
    beq !+
!:
    lda #45
    .for(var s=0;s<6;s++) { sta $d005+2*s }
    lda #$fc
    sta $d015
    sta $d017
    lda #3
    sta $dd02
    // Screen 4 hides pre-picture fetches without blanking rows 39 and 40.
    lda #$4f
    sta $d018
    lda #0
    ldx #64
!:  dex
    bne !-

// Both clears land at VICE cycle 15. The first 126-line sprite run
// spans the top of the picture, with a normal restart at raster 171.
crunch:
    sta $d017
    ldx #$fc
    stx $d017
    nop
    lda #171
    .for(var s=0;s<6;s++) { sta $d005+2*s }
    lda #0
    .fill 4,$ea
    sta $d017
    stx $d017
    nop
    ldx #$ae
    ldy #$bf
    // Arm raster 48 as a normal badline before its DMA window. The
    // first matrix starts with three $ff bytes to match later FLI rows.
    lda #$38
    sta $d011
    lda #$7f
    sta $d018
    lda #$39
    .fill 7,$ea
    bit $ea


// One D011 update per scanline, with the six expanded sprites active.
// X=$ae Y=$bf. D018 reads its low bit set, so LSR $39 yields $1d,
// then SRE shifts $1d into $0e and EORs $23 into $2d for scroll 4/5.
.const Ctrl=$d011
.const Map=$d018
raster_begin:
.for(var row=0; row<25; row++){
    .if (row==0){
        sty $d020
    } else {
        .if (row!=13){
            lda #$39
            sec
        }
        sax Ctrl
    }
    sta Map
    sta Ctrl
    .if (row==24) {
        lda #$b3
        ldy #$2f
    } else {
        .if (row==12) {lda #$33} else {lda #$23}
        sec
    }
    sax Ctrl
    lsr Map
    sta Ctrl
    sre Map
    sax Ctrl
    .if (row<12) {
        sta Map
        sta Ctrl
        slo Map
        stx Ctrl
        sta Map
        sty Ctrl
    } else .if (row==12) {
        sta Map
        sta Ctrl
        sax Map
        stx Ctrl
        lda #$39
        sec
        sty Ctrl
        dec $dd02
    } else .if (row==24) {
        stx Map
        sta Ctrl
        sta Map
        stx Ctrl
        sty Map
        sty Ctrl
    } else {
        stx Map
        sta Ctrl
        .if (row>=15 && row<20) {ror $d005+2*(row-15)} else {sty Map}
        stx Ctrl
        .if (row==19) {ror $d00f} else {sta Map}
        sty Ctrl
    }
}
done:

    // Hold grey for the entire right border on line 247. The last STY
    // holds RSEL through the comparison. The STA below straddles the
    // six sprite fetches and finishes at the far left of line 248,
    // before the normal PAL viewport. $70 gives black in D020 and
    // selects ECM + BMM in D011 without another immediate load.
    lda #$70
    sta $d020
    // On 248, clear RSEL before the 251 comparison. ECM and BMM
    // together blank the display while the vertical border is open.
    // Page 8 supplies transparent sprite pointers at +$23fa.
border_mode:
    sta $d011
    lda #$8e
    sta $d018
    lda #0
    sta $d015
    sta $d017
    sta $d012
    // Use bank zero while the border is open, then use bank one
    // with ECM idle fetches at $79ff through the frame boundary.
    lda #2
    sta $dd00
!:  bit $d011
    bpl !-

    lda #3
    sta $dd02
    lda #$53
    sta $d011
    lda #<tick
    sta $fffe
    lda #>tick
    sta $ffff
    lda #1
    sta $d019
    lda #<302
!:  cmp $d012
    bne !-
picture_complete:
return_irq:
    pla
    tay
    pla
    tax
    pla
    rti
