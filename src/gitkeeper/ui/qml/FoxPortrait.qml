import QtQuick
import QtQuick.Shapes

// Kitsune sitting, seen from the front, with her nine tails open behind her.
// Written down in a 1024x1024 box around x = 512; her right side is the mirror of the left.
Item {
    id: root

    implicitWidth: 240
    implicitHeight: 240
    readonly property real unit: width / 1024
    readonly property color fur: "#EE914E"
    readonly property color furDim: "#D86F36"
    readonly property color shade: "#BF582C"
    readonly property color light: "#F8B46C"
    readonly property color cream: "#F8E3C1"
    readonly property color creamDim: "#DFB690"
    readonly property color line: "#7A2E17"
    readonly property color sock: "#5A382D"
    readonly property color ink: "#2E1A15"
    readonly property color gold: "#F4C46E"
    layer.enabled: true
    layer.samples: 8

    component Patch: FoxPatch { unit: root.unit }
    component Edged: Patch { strokeColor: root.line; strokeWidth: 8 * unit }
    component Stroke: FoxPatch {
        unit: root.unit; fillGradient: null; fillColor: "transparent"
        strokeColor: root.ink; strokeWidth: 5 * unit
    }
    component Layer: Shape {
        property bool mirrored: false
        anchors.fill: parent
        preferredRendererType: Shape.GeometryRenderer
        transform: Scale { origin.x: root.width / 2; xScale: mirrored ? -1 : 1 }
    }
    component Tails: Layer {
        Patch { from: root.shade; d: "M330 430L513 400L513 800L366 788L380 640Z" } // the dark between them
        // Each one: fur, its dark side, the white tip and the shade on that.
        Edged { from: root.fur; to: root.furDim; lit: 250; dim: 480; d: "M251 187C290 182 325 195 345 217L338 201C380 225 412 265 425 310C432 350 440 400 440 480L345 520L320 400L283 345C290 310 290 275 282 255L272 231L290 238C283 218 270 203 251 187Z" }
        Patch { from: root.shade; d: "M289 346L302 317L309 345L319 303C324 360 335 410 360 470L345 520L320 400Z" }
        Patch { from: root.cream; d: "M262 191C295 187 330 205 357 236L348 212C378 232 402 262 415 292C408 285 400 278 394 273L398 303C388 296 380 285 373 273C378 290 378 305 376 316C368 300 356 283 343 271C346 295 342 318 337 337C328 325 322 312 319 302C318 318 313 332 309 345C304 335 302 325 302 317C296 326 292 338 289 346C296 318 296 290 292 268L283 241L299 258C297 232 282 210 262 191Z" }
        Patch { from: root.creamDim; d: "M262 191C300 215 320 255 319 302L309 345L302 317L289 346C296 318 296 290 292 268L283 241L299 258C297 232 282 210 262 191Z" }

        Edged { from: root.fur; to: root.furDim; lit: 480; dim: 620; d: "M83 485C110 450 165 442 207 463L215 520C222 560 240 590 270 625L300 640L195 605C180 580 170 545 155 525C145 508 135 503 121 501L138 498C120 486 100 484 83 485Z" }
        Patch { from: root.shade; d: "M180 556L196 570L185 532C200 560 215 585 240 600L290 632L197 601Z" }
        Patch { from: root.cream; d: "M92 480C120 453 165 450 206 467L213 512C205 508 197 503 187 500C198 515 203 535 205 550C196 545 190 538 185 532C188 548 192 560 196 570C190 566 184 562 180 556L188 594C172 570 165 545 152 525C144 512 140 505 132 501L152 505C135 488 115 480 92 480Z" }
        Patch { from: root.creamDim; d: "M92 480C135 476 175 500 185 532L196 570L180 556L188 594C172 570 165 545 152 525C144 512 140 505 132 501L152 505C135 488 115 480 92 480Z" }

        Edged { from: root.fur; to: root.furDim; lit: 610; dim: 710; d: "M87 718C83 680 100 640 140 625L123 628C150 605 185 597 220 601C260 608 290 630 320 645L392 660L410 715L240 728C215 715 195 700 170 696C150 695 140 698 127 703L137 689C118 694 100 705 87 718Z" }
        Patch { from: root.shade; d: "M186 685L223 688C260 692 300 690 340 675L398 680L400 714L240 724L215 712Z" }
        Patch { from: root.light; d: "M226 614C245 616 262 622 284 634C260 614 235 605 205 605Z" }
        Patch { from: root.cream; d: "M92 706C90 675 110 640 160 623L136 623C160 605 200 602 226 614C212 614 200 617 190 621L215 629C200 632 188 636 176 641C200 642 218 650 228 660C213 659 200 661 186 663C205 670 216 680 223 688C208 688 196 686 186 685C200 695 208 705 215 712C195 700 180 692 160 692L138 695L154 683C130 680 108 690 92 706Z" }
        Patch { from: root.creamDim; d: "M92 706C110 680 135 667 165 667C180 667 192 670 200 672L223 688L186 685L215 712C195 700 180 692 160 692L138 695L154 683C130 680 108 690 92 706Z" }

        Edged { from: root.fur; to: root.furDim; lit: 700; dim: 830; d: "M138 835C165 832 185 822 198 807L180 806C205 790 212 770 228 745C250 705 300 690 345 695C370 700 385 705 420 712L420 788L366 788C330 790 305 815 280 835C265 848 250 856 232 862L245 848C205 868 160 860 138 835Z" }
        Patch { from: root.shade; d: "M278 814C300 780 330 745 400 735L400 785L366 785C335 788 315 804 290 826L307 798Z" }
        Patch { from: root.light; d: "M236 740C255 712 290 699 330 700C290 704 262 718 246 735L230 767Z" }
        Patch { from: root.cream; d: "M148 838C180 835 200 818 212 796L190 803C210 790 222 765 236 740L230 767C236 760 244 753 252 748C245 760 242 772 241 783C252 770 265 762 280 756C268 768 263 782 261 797L304 775C292 785 284 800 278 814C290 808 300 804 307 798C298 810 294 820 290 826C275 842 262 850 247 854L259 837C225 860 175 860 148 838Z" }
        Patch { from: root.creamDim; d: "M148 838C185 850 225 835 262 805L304 775C292 785 284 800 278 814L307 798C298 810 294 820 290 826C275 842 262 850 247 854L259 837C225 860 175 860 148 838Z" }

        Edged { from: root.fur; to: root.furDim; lit: 380; dim: 620; d: "M127 328C165 308 215 308 245 337L217 310C275 328 320 380 333 440C338 480 333 520 350 560C365 590 380 605 420 615L410 660C330 655 270 630 235 575C210 530 205 480 203 440C200 400 185 370 163 362L183 361C170 345 150 333 127 328Z" }
        Patch { from: root.shade; d: "M213 470L218 436L229 459L228 416C240 430 246 440 249 452C255 500 275 560 345 605L405 655C330 650 270 625 239 572C215 535 212 500 213 470Z" }
        Patch { from: root.light; d: "M304 385C320 410 329 440 329 470L330 500C328 520 334 540 345 558C324 525 326 480 322 450C319 425 312 403 304 385Z" }
        Patch { from: root.cream; d: "M139 327C175 312 215 318 244 338L230 323C260 335 290 360 306 406C297 400 285 390 278 380C288 395 290 412 290 429C280 412 265 396 249 386C256 410 256 432 253 450C242 440 235 428 228 416C230 432 230 445 229 459C224 450 221 442 218 436C215 450 214 462 213 470C210 430 205 400 191 385L174 370L198 374C185 350 165 335 139 327Z" }
        Patch { from: root.creamDim; d: "M139 327C190 335 222 370 228 416L229 459L218 436L213 470C210 430 205 400 191 385L174 370L198 374C185 350 165 335 139 327Z" }
    }
    component Body: Layer {
        Patch { from: "#D0A07B"; d: "M480 740L494 888L513 888L513 740Z" }
        Stroke { strokeColor: root.line; d: "M494 888L513 888" }
        Edged { from: root.shade; d: "M398 736C380 742 366 766 366 803C366 830 380 855 398 868L450 882L440 800L420 740Z" }
        Patch { from: root.fur; to: root.furDim; lit: 740; dim: 834; d: "M396 742C379 752 371 776 371 802C373 822 384 834 396 834C410 832 416 808 416 790C416 768 408 744 396 742Z" }
        Patch { from: root.sock; strokeColor: root.ink; strokeWidth: 6 * unit; d: "M398 869C410 865 430 868 448 879L450 892L438 905C425 909 408 908 396 906C384 902 380 890 385 880C388 874 392 870 398 869Z" }
        Edged { from: root.fur; to: root.furDim; lit: 600; dim: 800; d: "M513 550L410 550C408 582 402 600 381 630L400 626C390 645 389 660 393 684L399 665C398 690 398 712 404 735C415 775 432 800 440 835C445 855 448 870 449 890L497 886C496 850 489 810 488 765L513 775" }
        Patch { from: root.light; d: "M405 655C401 690 406 725 418 760C426 782 433 798 438 810C431 780 413 730 408 690Z" }
        Patch { from: root.shade; d: "M462 730C474 760 482 785 485 818L485 765L480 745Z" }
        Patch { from: root.sock; to: "#45291F"; lit: 790; dim: 920; d: "M436 808L441 790L449 803L454 785C462 795 468 803 473 812L474 801L486 819C490 845 496 865 497 886L449 890C448 860 442 830 436 808Z" }
        Patch { from: root.sock; to: "#45291F"; lit: 880; dim: 930; strokeColor: root.ink; strokeWidth: 6 * unit; d: "M449 886C438 896 430 908 431 918C434 928 448 932 462 931C476 932 492 928 496 915C498 905 498 895 497 882" }
        Stroke { d: "M450 903C447 909 446 914 448 921M470 903C467 909 466 914 468 922M401 882C397 887 396 893 398 899M420 881C416 887 415 893 417 899" }
        Patch { from: root.cream; strokeColor: "#A2603C"; strokeWidth: 4 * unit; d: "M513 560L436 560C437 590 434 602 415 636L432 627C420 645 420 665 428 692L436 666C436 690 448 715 462 733L464 718C475 740 492 755 513 781" }
        Patch { from: root.creamDim; d: "M436 578C438 592 441 604 448 612L451 632L456 618C462 630 466 645 470 657L472 638C480 655 492 670 513 690L513 578ZM462 731L465 721C478 738 495 748 513 755L513 778C492 755 475 741 462 731Z" }
    }

    Layer {
        Patch { // the glow of the ring
            d: "M32 527a480 480 0 1 0 960 0a480 480 0 1 0 -960 0Z"
            fillGradient: RadialGradient {
                centerX: 512 * root.unit; centerY: 527 * root.unit; focalX: centerX; focalY: centerY; centerRadius: 480 * root.unit
                GradientStop { position: 0; color: "#18D08A3C" }
                GradientStop { position: 0.68; color: "#48D08A3C" }
                GradientStop { position: 0.74; color: "#48D08A3C" }
                GradientStop { position: 1; color: "#00D08A3C" }
            }
        }
        Stroke { strokeColor: root.gold; strokeWidth: 13 * root.unit; d: "M172 527a340 340 0 1 0 680 0a340 340 0 1 0 -680 0Z" }
        Patch { // sparks
            from: root.gold
            d: "M210 232C212 243 214 245 225 247C214 249 212 251 210 262C208 251 206 249 195 247C206 245 208 243 210 232ZM119 578a6 6 0 1 0 12 0a6 6 0 1 0 -12 0ZM801 255a6 6 0 1 0 12 0a6 6 0 1 0 -12 0ZM845 745a6 6 0 1 0 12 0a6 6 0 1 0 -12 0ZM379 179a4 4 0 1 0 8 0a4 4 0 1 0 -8 0ZM663 168a4 4 0 1 0 8 0a4 4 0 1 0 -8 0ZM128 403a4 4 0 1 0 8 0a4 4 0 1 0 -8 0ZM871 412a4 4 0 1 0 8 0a4 4 0 1 0 -8 0ZM171 754a4 4 0 1 0 8 0a4 4 0 1 0 -8 0ZM693 856a4 4 0 1 0 8 0a4 4 0 1 0 -8 0Z"
        }
        Edged { from: root.fur; to: root.shade; lit: 250; dim: 400; d: "M559 104C520 118 496 140 482 166L485 143C455 175 427 220 427 285C427 330 445 380 480 400L550 400C585 375 597 330 596 285C594 240 570 215 556 185L558 154C552 160 550 168 548 172C543 150 548 125 559 104Z" }
        Patch { from: root.cream; d: "M555 110C522 122 496 146 480 172L479 156C455 185 438 225 440 267C444 250 450 240 459 229C458 250 462 262 467 273C469 252 477 236 487 222C488 250 497 272 512 292C520 278 524 262 526 240C534 250 540 262 545 276C550 262 552 248 552 232C564 244 572 256 582 268C580 235 560 205 551 180C543 155 546 130 555 110Z" }
    }
    Tails {}
    Tails { mirrored: true }
    Body {}
    Body { mirrored: true }
    FoxMark {
        x: 352 * root.unit; y: 311 * root.unit
        width: 320 * root.unit; height: width
        detailed: true; smoothed: false
    }
}
