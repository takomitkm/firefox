# Firefox contributors-page historical bisect — summary

## Question 1: Does the original historical page reproduce the severe stall in a clean Firefox 162 profile?

- Revision `0070d36e1c99`: load=417.0ms, FCP=343.0ms, peak CPU=92.1%, DOM nodes=74797
- Revision `06cd5f2d6c79`: load=609.0ms, FCP=575.0ms, peak CPU=95.3%, DOM nodes=75390
- Revision `076c3b77ffa1`: load=970.0ms, FCP=932.0ms, peak CPU=90.2%, DOM nodes=73861
- Revision `1d361933122d`: load=1142.0ms, FCP=1125.0ms, peak CPU=89.2%, DOM nodes=64208
- Revision `1f3771cad5f3`: load=1069.0ms, FCP=1051.0ms, peak CPU=95.6%, DOM nodes=75920
- Revision `2099f741aa16`: load=761.0ms, FCP=652.0ms, peak CPU=86.0%, DOM nodes=78109
- Revision `21a91885b4e7`: load=605.0ms, FCP=392.0ms, peak CPU=91.9%, DOM nodes=73861
- Revision `25e0571004e1`: load=570.0ms, FCP=393.0ms, peak CPU=109.0%, DOM nodes=295
- Revision `27035e2f8ca1`: load=472.0ms, FCP=410.0ms, peak CPU=90.2%, DOM nodes=74765
- Revision `28fdf46f57e3`: load=496.0ms, FCP=478.0ms, peak CPU=90.2%, DOM nodes=75194
- Revision `2d69436e6a82`: load=629.0ms, FCP=613.0ms, peak CPU=88.8%, DOM nodes=75263
- Revision `3acac52e17c0`: load=309.0ms, FCP=272.0ms, peak CPU=84.2%, DOM nodes=73158
- Revision `3f02da2efb35`: load=755.0ms, FCP=585.0ms, peak CPU=88.7%, DOM nodes=77728
- Revision `4168833ceefd`: load=789.0ms, FCP=777.0ms, peak CPU=103.0%, DOM nodes=47034
- Revision `4222e7cfaff5`: load=389.0ms, FCP=339.0ms, peak CPU=97.7%, DOM nodes=64219
- Revision `46e0fe391dec`: load=639.0ms, FCP=492.0ms, peak CPU=82.3%, DOM nodes=71818
- Revision `47f6c68bbcb9`: load=578.0ms, FCP=502.0ms, peak CPU=86.5%, DOM nodes=74717
- Revision `4c62e4d71329`: load=427.0ms, FCP=329.0ms, peak CPU=91.4%, DOM nodes=78304
- Revision `52bbf09fcf0f`: load=831.0ms, FCP=746.0ms, peak CPU=96.0%, DOM nodes=81468
- Revision `59f69678d402`: load=283.0ms, FCP=229.0ms, peak CPU=99.1%, DOM nodes=295
- Revision `5c5d09b289c9`: load=3367.0ms, FCP=3355.0ms, peak CPU=93.3%, DOM nodes=83191
- Revision `5ecf38e5937a`: load=669.0ms, FCP=540.0ms, peak CPU=96.8%, DOM nodes=83298
- Revision `615d505c7231`: load=663.0ms, FCP=473.0ms, peak CPU=84.8%, DOM nodes=78001
- Revision `66ffecd6d736`: load=610.0ms, FCP=513.0ms, peak CPU=93.5%, DOM nodes=64434
- Revision `6c2f0cd27ad4`: load=1482.0ms, FCP=1305.0ms, peak CPU=94.6%, DOM nodes=74916
- Revision `6eeec9227703`: load=799.0ms, FCP=715.0ms, peak CPU=94.8%, DOM nodes=83112
- Revision `7062cab3c9d2`: load=529.0ms, FCP=308.0ms, peak CPU=93.5%, DOM nodes=295
- Revision `70b073db5b27`: load=382.0ms, FCP=231.0ms, peak CPU=91.3%, DOM nodes=295
- Revision `7b4e8f5e6e6d`: load=225.0ms, FCP=214.0ms, peak CPU=89.2%, DOM nodes=51326
- Revision `7c0a6023524d`: load=670.0ms, FCP=606.0ms, peak CPU=94.2%, DOM nodes=74767
- Revision `7c252f899baf`: load=730.0ms, FCP=646.0ms, peak CPU=95.5%, DOM nodes=81440
- Revision `85cdb3bb724a`: load=1160.0ms, FCP=555.0ms, peak CPU=89.4%, DOM nodes=74898
- Revision `8a4610ea2173`: load=739.0ms, FCP=631.0ms, peak CPU=121.8%, DOM nodes=73489
- Revision `8d91dd01b98a`: load=725.0ms, FCP=617.0ms, peak CPU=97.6%, DOM nodes=295
- Revision `90b3fac60616`: load=703.0ms, FCP=561.0ms, peak CPU=86.8%, DOM nodes=74901
- Revision `92de65e5ee96`: load=3476.0ms, FCP=1992.0ms, peak CPU=103.0%, DOM nodes=50890
- Revision `9b6bc9d53349`: load=566.0ms, FCP=381.0ms, peak CPU=88.8%, DOM nodes=76302
- Revision `9c67a4a2994d`: load=547.0ms, FCP=530.0ms, peak CPU=98.4%, DOM nodes=72380
- Revision `a08c6a6a8618`: load=569.0ms, FCP=520.0ms, peak CPU=91.1%, DOM nodes=75263
- Revision `a9d228fe1cc4`: load=381.0ms, FCP=370.0ms, peak CPU=86.8%, DOM nodes=81875
- Revision `aa7e58e39445`: load=2365.0ms, FCP=2042.0ms, peak CPU=108.2%, DOM nodes=78304
- Revision `ac130cbd0af9`: load=1470.0ms, FCP=1389.0ms, peak CPU=99.6%, DOM nodes=64173
- Revision `b21bf431d926`: load=394.0ms, FCP=320.0ms, peak CPU=86.6%, DOM nodes=75290
- Revision `b634149b9ebb`: load=383.0ms, FCP=330.0ms, peak CPU=95.4%, DOM nodes=83965
- Revision `b751729b6a63`: load=651.0ms, FCP=574.0ms, peak CPU=96.6%, DOM nodes=81886
- Revision `b9f895138ca4`: load=636.0ms, FCP=582.0ms, peak CPU=93.5%, DOM nodes=80903
- Revision `be235c22bd34`: load=364.0ms, FCP=294.0ms, peak CPU=89.7%, DOM nodes=64357
- Revision `bf6eb4331291`: load=562.0ms, FCP=402.0ms, peak CPU=95.2%, DOM nodes=84038
- Revision `c34f12aa7e49`: load=485.0ms, FCP=415.0ms, peak CPU=125.0%, DOM nodes=70903
- Revision `c9f00a51d0d5`: load=433.0ms, FCP=376.0ms, peak CPU=95.4%, DOM nodes=77758
- Revision `ccddf810904c`: load=575.0ms, FCP=554.0ms, peak CPU=85.0%, DOM nodes=74800
- Revision `cf42e97b30af`: load=1091.0ms, FCP=997.0ms, peak CPU=96.4%, DOM nodes=80890
- Revision `cfe15b35fe08`: load=1493.0ms, FCP=1366.0ms, peak CPU=86.5%, DOM nodes=64277
- Revision `d17a1bd2ef5a`: load=419.0ms, FCP=356.0ms, peak CPU=93.7%, DOM nodes=70902
- Revision `d60b43507574`: load=483.0ms, FCP=399.0ms, peak CPU=94.7%, DOM nodes=64434
- Revision `da9782739271`: load=696.0ms, FCP=621.0ms, peak CPU=102.2%, DOM nodes=75486
- Revision `de872bdd0c17`: load=722.0ms, FCP=584.0ms, peak CPU=88.6%, DOM nodes=75390
- Revision `e1ff55d55fd4`: load=670.0ms, FCP=487.0ms, peak CPU=90.6%, DOM nodes=83295
- Revision `e3867ee11fde`: load=321.0ms, FCP=279.0ms, peak CPU=90.5%, DOM nodes=75417
- Revision `e752778cf6ae`: load=821.0ms, FCP=701.0ms, peak CPU=86.4%, DOM nodes=82366
- Revision `ed68053d82c3`: load=530.0ms, FCP=422.0ms, peak CPU=102.6%, DOM nodes=73093
- Revision `f211b0b140b7`: load=269.0ms, FCP=206.0ms, peak CPU=115.4%, DOM nodes=295
- Revision `f2b92702fde0`: load=483.0ms, FCP=463.0ms, peak CPU=97.0%, DOM nodes=75275
- Revision `f3aa80a4731f`: load=532.0ms, FCP=511.0ms, peak CPU=82.4%, DOM nodes=73861
- Revision `f6d3f7ec7c21`: load=623.0ms, FCP=578.0ms, peak CPU=91.1%, DOM nodes=75305
- Revision `fa9bf3fa954d`: load=547.0ms, FCP=520.0ms, peak CPU=87.4%, DOM nodes=70902
- Revision `fd4e4ce52c9a`: load=371.0ms, FCP=346.0ms, peak CPU=92.0%, DOM nodes=74560
- Revision `ff48792b59f2`: load=586.0ms, FCP=422.0ms, peak CPU=95.5%, DOM nodes=74732

## Question 2: Does the current page in the fork reproduce the same stall?

- The fork's `perf/contributors-bounded-dom` branch (bounded-DOM/pagination) is NOT used as the historical application source per the task. The current upstream virtualized page (8d91dd01b98a+) is measured in Track A and Track B.

## Question 3: Does the page built from upstream historical source differ structurally from the current fork test page?

- Historical full wall (pre-virtualization, measured): 295-84038 DOM nodes, 66-91 `.cw-part` tables (all pre-virtualization revisions render a full static wall).
- Virtualized page (8d91dd01b98a+): ~49 KB lean head, 374 initial DOM nodes, `wall.json` + 15-30 mounted rows.

## Question 4: What exact commit first introduces the reproducible regression?

- First BAD by the frozen-data (Track B) predicate: `b466aa2803f0c3503fdecfe03d0c97f762221636`
- **WARNING: non-monotonic results — ordinary git bisect is not conclusive.**

## Question 5: What was the page structure immediately before and after that commit?

- `0070d36e1c99`: DOM=74797, wallRows=3399, cwParts=85, replayCanvases=2
- `06cd5f2d6c79`: DOM=75390, wallRows=3422, cwParts=86, replayCanvases=2
- `076c3b77ffa1`: DOM=73861, wallRows=3360, cwParts=84, replayCanvases=2
- `1d361933122d`: DOM=64208, wallRows=3221, cwParts=81, replayCanvases=2
- `1f3771cad5f3`: DOM=75920, wallRows=3440, cwParts=86, replayCanvases=2
- `2099f741aa16`: DOM=78109, wallRows=3523, cwParts=89, replayCanvases=2
- `21a91885b4e7`: DOM=73861, wallRows=3360, cwParts=84, replayCanvases=2
- `25e0571004e1`: DOM=295, wallRows=2, cwParts=0, replayCanvases=3
- `27035e2f8ca1`: DOM=74765, wallRows=3397, cwParts=85, replayCanvases=2
- `28fdf46f57e3`: DOM=75194, wallRows=3418, cwParts=86, replayCanvases=2
- `2d69436e6a82`: DOM=75263, wallRows=3419, cwParts=86, replayCanvases=2
- `3acac52e17c0`: DOM=73158, wallRows=3333, cwParts=84, replayCanvases=2
- `3f02da2efb35`: DOM=77728, wallRows=3507, cwParts=88, replayCanvases=2
- `4168833ceefd`: DOM=47034, wallRows=2426, cwParts=0, replayCanvases=2
- `4222e7cfaff5`: DOM=64219, wallRows=3221, cwParts=81, replayCanvases=2
- `46e0fe391dec`: DOM=71818, wallRows=3275, cwParts=82, replayCanvases=2
- `47f6c68bbcb9`: DOM=74717, wallRows=3395, cwParts=85, replayCanvases=2
- `4c62e4d71329`: DOM=78304, wallRows=3530, cwParts=89, replayCanvases=2
- `52bbf09fcf0f`: DOM=81468, wallRows=3493, cwParts=88, replayCanvases=2
- `59f69678d402`: DOM=295, wallRows=2, cwParts=0, replayCanvases=3
- `5c5d09b289c9`: DOM=83191, wallRows=3538, cwParts=89, replayCanvases=2
- `5ecf38e5937a`: DOM=83298, wallRows=3542, cwParts=89, replayCanvases=2
- `615d505c7231`: DOM=78001, wallRows=3518, cwParts=88, replayCanvases=2
- `66ffecd6d736`: DOM=64434, wallRows=3234, cwParts=81, replayCanvases=2
- `6c2f0cd27ad4`: DOM=74916, wallRows=3407, cwParts=86, replayCanvases=2
- `6eeec9227703`: DOM=83112, wallRows=3535, cwParts=89, replayCanvases=2
- `7062cab3c9d2`: DOM=295, wallRows=2, cwParts=0, replayCanvases=3
- `70b073db5b27`: DOM=295, wallRows=2, cwParts=0, replayCanvases=3
- `7b4e8f5e6e6d`: DOM=51326, wallRows=2624, cwParts=66, replayCanvases=2
- `7c0a6023524d`: DOM=74767, wallRows=3397, cwParts=85, replayCanvases=2
- `7c252f899baf`: DOM=81440, wallRows=3492, cwParts=88, replayCanvases=2
- `85cdb3bb724a`: DOM=74898, wallRows=3406, cwParts=86, replayCanvases=2
- `8a4610ea2173`: DOM=73489, wallRows=3345, cwParts=84, replayCanvases=2
- `8d91dd01b98a`: DOM=295, wallRows=2, cwParts=0, replayCanvases=3
- `90b3fac60616`: DOM=74901, wallRows=3406, cwParts=86, replayCanvases=2
- `92de65e5ee96`: DOM=50890, wallRows=2622, cwParts=0, replayCanvases=2
- `9b6bc9d53349`: DOM=76302, wallRows=3454, cwParts=87, replayCanvases=2
- `9c67a4a2994d`: DOM=72380, wallRows=3298, cwParts=83, replayCanvases=2
- `a08c6a6a8618`: DOM=75263, wallRows=3419, cwParts=86, replayCanvases=2
- `a9d228fe1cc4`: DOM=81875, wallRows=3502, cwParts=88, replayCanvases=2
- `aa7e58e39445`: DOM=78304, wallRows=3530, cwParts=89, replayCanvases=2
- `ac130cbd0af9`: DOM=64173, wallRows=3219, cwParts=81, replayCanvases=2
- `b21bf431d926`: DOM=75290, wallRows=3419, cwParts=86, replayCanvases=2
- `b634149b9ebb`: DOM=83965, wallRows=3608, cwParts=91, replayCanvases=2
- `b751729b6a63`: DOM=81886, wallRows=3501, cwParts=88, replayCanvases=2
- `b9f895138ca4`: DOM=80903, wallRows=3466, cwParts=87, replayCanvases=2
- `be235c22bd34`: DOM=64357, wallRows=3229, cwParts=81, replayCanvases=2
- `bf6eb4331291`: DOM=84038, wallRows=3573, cwParts=90, replayCanvases=2
- `c34f12aa7e49`: DOM=70903, wallRows=3234, cwParts=81, replayCanvases=2
- `c9f00a51d0d5`: DOM=77758, wallRows=3509, cwParts=88, replayCanvases=2
- `ccddf810904c`: DOM=74800, wallRows=3399, cwParts=85, replayCanvases=2
- `cf42e97b30af`: DOM=80890, wallRows=3465, cwParts=87, replayCanvases=2
- `cfe15b35fe08`: DOM=64277, wallRows=3224, cwParts=81, replayCanvases=2
- `d17a1bd2ef5a`: DOM=70902, wallRows=3234, cwParts=81, replayCanvases=2
- `d60b43507574`: DOM=64434, wallRows=3234, cwParts=81, replayCanvases=2
- `da9782739271`: DOM=75486, wallRows=3425, cwParts=86, replayCanvases=2
- `de872bdd0c17`: DOM=75390, wallRows=3422, cwParts=86, replayCanvases=2
- `e1ff55d55fd4`: DOM=83295, wallRows=3542, cwParts=89, replayCanvases=2
- `e3867ee11fde`: DOM=75417, wallRows=3422, cwParts=86, replayCanvases=2
- `e752778cf6ae`: DOM=82366, wallRows=3547, cwParts=89, replayCanvases=2
- `ed68053d82c3`: DOM=73093, wallRows=3329, cwParts=84, replayCanvases=2
- `f211b0b140b7`: DOM=295, wallRows=2, cwParts=0, replayCanvases=3
- `f2b92702fde0`: DOM=75275, wallRows=3419, cwParts=86, replayCanvases=2
- `f3aa80a4731f`: DOM=73861, wallRows=3360, cwParts=84, replayCanvases=2
- `f6d3f7ec7c21`: DOM=75305, wallRows=3419, cwParts=86, replayCanvases=2
- `fa9bf3fa954d`: DOM=70902, wallRows=3234, cwParts=81, replayCanvases=2
- `fd4e4ce52c9a`: DOM=74560, wallRows=3388, cwParts=85, replayCanvases=2
- `ff48792b59f2`: DOM=74732, wallRows=3396, cwParts=85, replayCanvases=2

## Question 6: How much did FCP, DCL, Load and font readiness change?

| Revision | FCP (ms) | DCL (ms) | Load (ms) | Fonts (ms) |
|---|---:|---:|---:|---:|
| `0070d36e1c99` | 343.0 | 376.0 | 417.0 | 433.0 |
| `06cd5f2d6c79` | 575.0 | 583.0 | 609.0 | 655.0 |
| `076c3b77ffa1` | 932.0 | 942.0 | 970.0 | 1020.0 |
| `1d361933122d` | 1125.0 | 1136.0 | 1142.0 | 1217.0 |
| `1f3771cad5f3` | 1051.0 | 1060.0 | 1069.0 | 1118.0 |
| `2099f741aa16` | 652.0 | 726.0 | 761.0 | 937.0 |
| `21a91885b4e7` | 392.0 | 466.0 | 605.0 | 791.0 |
| `25e0571004e1` | 393.0 | 281.0 | 570.0 | 660.0 |
| `27035e2f8ca1` | 410.0 | 426.0 | 472.0 | 573.0 |
| `28fdf46f57e3` | 478.0 | 490.0 | 496.0 | 623.0 |
| `2d69436e6a82` | 613.0 | 624.0 | 629.0 | 821.0 |
| `3acac52e17c0` | 272.0 | 280.0 | 309.0 | 387.0 |
| `3f02da2efb35` | 585.0 | 699.0 | 755.0 | 878.0 |
| `4168833ceefd` | 777.0 | 769.0 | 789.0 | 1409.0 |
| `4222e7cfaff5` | 339.0 | 355.0 | 389.0 | 457.0 |
| `46e0fe391dec` | 492.0 | 490.0 | 639.0 | 661.0 |
| `47f6c68bbcb9` | 502.0 | 521.0 | 578.0 | 745.0 |
| `4c62e4d71329` | 329.0 | 401.0 | 427.0 | 495.0 |
| `52bbf09fcf0f` | 746.0 | 762.0 | 831.0 | 954.0 |
| `59f69678d402` | 229.0 | 170.0 | 283.0 | 400.0 |
| `5c5d09b289c9` | 3355.0 | 3363.0 | 3367.0 | 3528.0 |
| `5ecf38e5937a` | 540.0 | 537.0 | 669.0 | 770.0 |
| `615d505c7231` | 473.0 | 537.0 | 663.0 | 973.0 |
| `66ffecd6d736` | 513.0 | 537.0 | 610.0 | 732.0 |
| `6c2f0cd27ad4` | 1305.0 | 1314.0 | 1482.0 | 1581.0 |
| `6eeec9227703` | 715.0 | 793.0 | 799.0 | 969.0 |
| `7062cab3c9d2` | 308.0 | 306.0 | 529.0 | 661.0 |
| `70b073db5b27` | 231.0 | 229.0 | 382.0 | 444.0 |
| `7b4e8f5e6e6d` | 214.0 | 211.0 | 225.0 | 279.0 |
| `7c0a6023524d` | 606.0 | 664.0 | 670.0 | 874.0 |
| `7c252f899baf` | 646.0 | 662.0 | 730.0 | 928.0 |
| `85cdb3bb724a` | 555.0 | 621.0 | 1160.0 | 1199.0 |
| `8a4610ea2173` | 631.0 | 702.0 | 739.0 | 807.0 |
| `8d91dd01b98a` | 617.0 | 628.0 | 725.0 | 795.0 |
| `90b3fac60616` | 561.0 | 583.0 | 703.0 | 761.0 |
| `92de65e5ee96` | 1992.0 | 2054.0 | 3476.0 | 3730.0 |
| `9b6bc9d53349` | 381.0 | 553.0 | 566.0 | 726.0 |
| `9c67a4a2994d` | 530.0 | 538.0 | 547.0 | 687.0 |
| `a08c6a6a8618` | 520.0 | 566.0 | 569.0 | 690.0 |
| `a9d228fe1cc4` | 370.0 | 378.0 | 381.0 | 512.0 |
| `aa7e58e39445` | 2042.0 | 2019.0 | 2365.0 | 2472.0 |
| `ac130cbd0af9` | 1389.0 | 1400.0 | 1470.0 | 1544.0 |
| `b21bf431d926` | 320.0 | 369.0 | 394.0 | 438.0 |
| `b634149b9ebb` | 330.0 | 378.0 | 383.0 | 510.0 |
| `b751729b6a63` | 574.0 | 612.0 | 651.0 | 769.0 |
| `b9f895138ca4` | 582.0 | 631.0 | 636.0 | 853.0 |
| `be235c22bd34` | 294.0 | 316.0 | 364.0 | 450.0 |
| `bf6eb4331291` | 402.0 | 514.0 | 562.0 | 670.0 |
| `c34f12aa7e49` | 415.0 | 446.0 | 485.0 | 622.0 |
| `c9f00a51d0d5` | 376.0 | 428.0 | 433.0 | 592.0 |
| `ccddf810904c` | 554.0 | 569.0 | 575.0 | 830.0 |
| `cf42e97b30af` | 997.0 | 1051.0 | 1091.0 | 1248.0 |
| `cfe15b35fe08` | 1366.0 | 1376.0 | 1493.0 | 1589.0 |
| `d17a1bd2ef5a` | 356.0 | 413.0 | 419.0 | 555.0 |
| `d60b43507574` | 399.0 | 443.0 | 483.0 | 580.0 |
| `da9782739271` | 621.0 | 690.0 | 696.0 | 895.0 |
| `de872bdd0c17` | 584.0 | 648.0 | 722.0 | 1802.0 |
| `e1ff55d55fd4` | 487.0 | 537.0 | 670.0 | 798.0 |
| `e3867ee11fde` | 279.0 | 293.0 | 321.0 | 355.0 |
| `e752778cf6ae` | 701.0 | 709.0 | 821.0 | 874.0 |
| `ed68053d82c3` | 422.0 | 482.0 | 530.0 | 699.0 |
| `f211b0b140b7` | 206.0 | 143.0 | 269.0 | 496.0 |
| `f2b92702fde0` | 463.0 | 475.0 | 483.0 | 572.0 |
| `f3aa80a4731f` | 511.0 | 522.0 | 532.0 | 645.0 |
| `f6d3f7ec7c21` | 578.0 | 588.0 | 623.0 | 794.0 |
| `fa9bf3fa954d` | 520.0 | 542.0 | 547.0 | 640.0 |
| `fd4e4ce52c9a` | 346.0 | 342.0 | 371.0 | 474.0 |
| `ff48792b59f2` | 422.0 | 524.0 | 586.0 | 663.0 |

## Question 7: How much did peak single-core CPU utilization change?

| Revision | Peak thread CPU (%) | P95 (%) | P99 (%) | Aggregate (core-eq) |
|---|---:|---:|---:|---:|
| `0070d36e1c99` | 92.1 | 8.5 | 39.3 | 4.1 |
| `06cd5f2d6c79` | 95.3 | 8.8 | 57.6 | 5.8 |
| `076c3b77ffa1` | 90.2 | 10.2 | 56.0 | 4.2 |
| `1d361933122d` | 89.2 | 7.1 | 33.2 | 4.6 |
| `1f3771cad5f3` | 95.6 | 9.9 | 41.3 | 5.6 |
| `2099f741aa16` | 86.0 | 11.0 | 67.8 | 5.6 |
| `21a91885b4e7` | 91.9 | 7.3 | 36.5 | 4.2 |
| `25e0571004e1` | 109.0 | 8.7 | 44.8 | 4.2 |
| `27035e2f8ca1` | 90.2 | 9.2 | 49.9 | 4.8 |
| `28fdf46f57e3` | 90.2 | 9.3 | 55.5 | 4.6 |
| `2d69436e6a82` | 88.8 | 8.9 | 47.8 | 5.2 |
| `3acac52e17c0` | 84.2 | 6.1 | 24.8 | 4.7 |
| `3f02da2efb35` | 88.7 | 10.7 | 63.6 | 4.9 |
| `4168833ceefd` | 103.0 | 8.1 | 72.5 | 5.8 |
| `4222e7cfaff5` | 97.7 | 10.2 | 61.9 | 5.6 |
| `46e0fe391dec` | 82.3 | 10.1 | 48.9 | 4.6 |
| `47f6c68bbcb9` | 86.5 | 7.8 | 46.4 | 4.3 |
| `4c62e4d71329` | 91.4 | 9.0 | 48.4 | 5.0 |
| `52bbf09fcf0f` | 96.0 | 10.1 | 55.0 | 6.1 |
| `59f69678d402` | 99.1 | 10.7 | 37.8 | 4.7 |
| `5c5d09b289c9` | 93.3 | 7.6 | 46.9 | 5.0 |
| `5ecf38e5937a` | 96.8 | 10.9 | 66.2 | 4.3 |
| `615d505c7231` | 84.8 | 10.6 | 61.4 | 4.0 |
| `66ffecd6d736` | 93.5 | 7.1 | 44.7 | 5.1 |
| `6c2f0cd27ad4` | 94.6 | 9.0 | 54.0 | 6.8 |
| `6eeec9227703` | 94.8 | 8.7 | 56.2 | 4.3 |
| `7062cab3c9d2` | 93.5 | 6.2 | 24.0 | 4.4 |
| `70b073db5b27` | 91.3 | 9.4 | 42.0 | 5.2 |
| `7b4e8f5e6e6d` | 89.2 | 7.8 | 29.7 | 5.2 |
| `7c0a6023524d` | 94.2 | 11.7 | 59.5 | 5.1 |
| `7c252f899baf` | 95.5 | 8.3 | 47.5 | 4.3 |
| `85cdb3bb724a` | 89.4 | 5.4 | 32.1 | 5.1 |
| `8a4610ea2173` | 121.8 | 10.0 | 58.8 | 4.7 |
| `8d91dd01b98a` | 97.6 | 9.6 | 40.0 | 5.7 |
| `90b3fac60616` | 86.8 | 9.1 | 49.5 | 5.6 |
| `92de65e5ee96` | 103.0 | 7.2 | 56.7 | 4.2 |
| `9b6bc9d53349` | 88.8 | 10.8 | 62.4 | 4.9 |
| `9c67a4a2994d` | 98.4 | 9.0 | 57.6 | 4.4 |
| `a08c6a6a8618` | 91.1 | 11.0 | 64.1 | 6.5 |
| `a9d228fe1cc4` | 86.8 | 8.7 | 47.5 | 5.5 |
| `aa7e58e39445` | 108.2 | 8.6 | 48.5 | 4.4 |
| `ac130cbd0af9` | 99.6 | 7.7 | 42.8 | 4.9 |
| `b21bf431d926` | 86.6 | 9.9 | 60.2 | 4.9 |
| `b634149b9ebb` | 95.4 | 8.7 | 52.4 | 4.7 |
| `b751729b6a63` | 96.6 | 9.9 | 49.2 | 5.7 |
| `b9f895138ca4` | 93.5 | 10.4 | 55.3 | 6.4 |
| `be235c22bd34` | 89.7 | 9.3 | 49.9 | 6.6 |
| `bf6eb4331291` | 95.2 | 8.6 | 37.9 | 4.6 |
| `c34f12aa7e49` | 125.0 | 9.9 | 44.9 | 5.0 |
| `c9f00a51d0d5` | 95.4 | 10.6 | 53.4 | 5.2 |
| `ccddf810904c` | 85.0 | 9.3 | 50.9 | 5.7 |
| `cf42e97b30af` | 96.4 | 11.4 | 65.9 | 4.3 |
| `cfe15b35fe08` | 86.5 | 9.5 | 51.3 | 5.5 |
| `d17a1bd2ef5a` | 93.7 | 9.6 | 51.3 | 4.9 |
| `d60b43507574` | 94.7 | 9.6 | 47.4 | 5.1 |
| `da9782739271` | 102.2 | 11.0 | 63.9 | 5.0 |
| `de872bdd0c17` | 88.6 | 5.8 | 34.2 | 5.3 |
| `e1ff55d55fd4` | 90.6 | 8.4 | 42.2 | 4.4 |
| `e3867ee11fde` | 90.5 | 8.2 | 48.5 | 4.2 |
| `e752778cf6ae` | 86.4 | 8.3 | 50.1 | 5.9 |
| `ed68053d82c3` | 102.6 | 10.7 | 60.9 | 5.9 |
| `f211b0b140b7` | 115.4 | 8.4 | 32.8 | 3.7 |
| `f2b92702fde0` | 97.0 | 9.6 | 62.2 | 4.9 |
| `f3aa80a4731f` | 82.4 | 9.2 | 46.6 | 5.4 |
| `f6d3f7ec7c21` | 91.1 | 10.0 | 67.0 | 5.1 |
| `fa9bf3fa954d` | 87.4 | 7.8 | 40.0 | 4.3 |
| `fd4e4ce52c9a` | 92.0 | 8.8 | 49.4 | 4.5 |
| `ff48792b59f2` | 95.5 | 10.3 | 51.1 | 5.5 |

## Question 8: Was the regression primarily DOM construction, style, layout/reflow, font, replay, or images?

- The harness measures DOM node count, replay canvas count, image failure count, and long tasks. The dominant signal (large static DOM, many `.cw-part` tables, replay canvas count) is compared per revision in `page-structure.jsonl`.

## Question 9: Does the December 14 virtualization change eliminate the issue under the same frozen-data conditions?

- The virtualization commit (`8d91dd01b98a`) is measured under frozen data (Track B); see revision-metrics.csv for its load/CPU vs the pre-virtualization revision.

## Question 10: Can the issue still be reproduced through `?all=1` after virtualization?

- `0070d36e1c99` ?all=1: load=364.0ms, peak CPU=100.3%, DOM=74797
- `06cd5f2d6c79` ?all=1: load=535.0ms, peak CPU=97.8%, DOM=75390
- `076c3b77ffa1` ?all=1: load=718.0ms, peak CPU=90.9%, DOM=73861
- `1d361933122d` ?all=1: load=434.0ms, peak CPU=89.6%, DOM=64208
- `1f3771cad5f3` ?all=1: load=643.0ms, peak CPU=100.7%, DOM=75920
- `2099f741aa16` ?all=1: load=736.0ms, peak CPU=91.0%, DOM=78109
- `21a91885b4e7` ?all=1: load=489.0ms, peak CPU=96.9%, DOM=73861
- `25e0571004e1` ?all=1: load=826.0ms, peak CPU=101.3%, DOM=84234
- `27035e2f8ca1` ?all=1: load=488.0ms, peak CPU=96.7%, DOM=74765
- `28fdf46f57e3` ?all=1: load=632.0ms, peak CPU=107.5%, DOM=75194
- `2d69436e6a82` ?all=1: load=386.0ms, peak CPU=88.8%, DOM=75263
- `3acac52e17c0` ?all=1: load=340.0ms, peak CPU=90.4%, DOM=73158
- `3f02da2efb35` ?all=1: load=636.0ms, peak CPU=93.6%, DOM=77728
- `4168833ceefd` ?all=1: load=593.0ms, peak CPU=101.6%, DOM=47034
- `4222e7cfaff5` ?all=1: load=459.0ms, peak CPU=89.2%, DOM=64219
- `46e0fe391dec` ?all=1: load=1382.0ms, peak CPU=98.1%, DOM=71818
- `47f6c68bbcb9` ?all=1: load=555.0ms, peak CPU=95.2%, DOM=74717
- `4c62e4d71329` ?all=1: load=342.0ms, peak CPU=93.0%, DOM=78304
- `52bbf09fcf0f` ?all=1: load=640.0ms, peak CPU=108.2%, DOM=81468
- `59f69678d402` ?all=1: load=717.0ms, peak CPU=95.5%, DOM=84698
- `5c5d09b289c9` ?all=1: load=1367.0ms, peak CPU=98.3%, DOM=83191
- `5ecf38e5937a` ?all=1: load=605.0ms, peak CPU=97.3%, DOM=83298
- `615d505c7231` ?all=1: load=705.0ms, peak CPU=99.7%, DOM=78001
- `66ffecd6d736` ?all=1: load=552.0ms, peak CPU=87.3%, DOM=64434
- `6c2f0cd27ad4` ?all=1: load=462.0ms, peak CPU=95.2%, DOM=74916
- `6eeec9227703` ?all=1: load=712.0ms, peak CPU=87.8%, DOM=83112
- `7062cab3c9d2` ?all=1: load=646.0ms, peak CPU=90.1%, DOM=84275
- `70b073db5b27` ?all=1: load=1184.0ms, peak CPU=99.6%, DOM=84695
- `7b4e8f5e6e6d` ?all=1: load=232.0ms, peak CPU=103.2%, DOM=51326
- `7c0a6023524d` ?all=1: load=551.0ms, peak CPU=97.2%, DOM=74767
- `7c252f899baf` ?all=1: load=675.0ms, peak CPU=110.3%, DOM=81440
- `85cdb3bb724a` ?all=1: load=621.0ms, peak CPU=98.5%, DOM=74898
- `8a4610ea2173` ?all=1: load=516.0ms, peak CPU=99.3%, DOM=73489
- `8d91dd01b98a` ?all=1: load=583.0ms, peak CPU=93.4%, DOM=84234
- `90b3fac60616` ?all=1: load=1102.0ms, peak CPU=91.9%, DOM=74901
- `92de65e5ee96` ?all=1: load=705.0ms, peak CPU=127.9%, DOM=50890
- `9b6bc9d53349` ?all=1: load=511.0ms, peak CPU=97.2%, DOM=76302
- `9c67a4a2994d` ?all=1: load=497.0ms, peak CPU=95.3%, DOM=72380
- `a08c6a6a8618` ?all=1: load=527.0ms, peak CPU=97.5%, DOM=75263
- `a9d228fe1cc4` ?all=1: load=1098.0ms, peak CPU=87.4%, DOM=81875
- `aa7e58e39445` ?all=1: load=502.0ms, peak CPU=110.2%, DOM=78304
- `ac130cbd0af9` ?all=1: load=442.0ms, peak CPU=94.7%, DOM=64173
- `b21bf431d926` ?all=1: load=393.0ms, peak CPU=101.7%, DOM=75290
- `b634149b9ebb` ?all=1: load=404.0ms, peak CPU=93.4%, DOM=83965
- `b751729b6a63` ?all=1: load=511.0ms, peak CPU=99.6%, DOM=81886
- `b9f895138ca4` ?all=1: load=655.0ms, peak CPU=136.6%, DOM=80903
- `be235c22bd34` ?all=1: load=399.0ms, peak CPU=98.5%, DOM=64357
- `bf6eb4331291` ?all=1: load=611.0ms, peak CPU=98.1%, DOM=84038
- `c34f12aa7e49` ?all=1: load=584.0ms, peak CPU=98.9%, DOM=70903
- `c9f00a51d0d5` ?all=1: load=413.0ms, peak CPU=90.1%, DOM=77758
- `ccddf810904c` ?all=1: load=571.0ms, peak CPU=99.9%, DOM=74800
- `cf42e97b30af` ?all=1: load=674.0ms, peak CPU=98.8%, DOM=80890
- `cfe15b35fe08` ?all=1: load=414.0ms, peak CPU=91.6%, DOM=64277
- `d17a1bd2ef5a` ?all=1: load=551.0ms, peak CPU=98.7%, DOM=70902
- `d60b43507574` ?all=1: load=473.0ms, peak CPU=102.2%, DOM=64434
- `da9782739271` ?all=1: load=520.0ms, peak CPU=119.1%, DOM=75486
- `de872bdd0c17` ?all=1: load=585.0ms, peak CPU=89.1%, DOM=75390
- `e1ff55d55fd4` ?all=1: load=550.0ms, peak CPU=82.8%, DOM=83295
- `e3867ee11fde` ?all=1: load=369.0ms, peak CPU=96.5%, DOM=75417
- `e752778cf6ae` ?all=1: load=415.0ms, peak CPU=96.2%, DOM=82366
- `ed68053d82c3` ?all=1: load=557.0ms, peak CPU=95.9%, DOM=73093
- `f211b0b140b7` ?all=1: load=984.0ms, peak CPU=96.2%, DOM=84667
- `f2b92702fde0` ?all=1: load=619.0ms, peak CPU=88.8%, DOM=75275
- `f3aa80a4731f` ?all=1: load=577.0ms, peak CPU=103.1%, DOM=73861
- `f6d3f7ec7c21` ?all=1: load=693.0ms, peak CPU=102.5%, DOM=75305
- `fa9bf3fa954d` ?all=1: load=611.0ms, peak CPU=99.3%, DOM=70902
- `fd4e4ce52c9a` ?all=1: load=374.0ms, peak CPU=88.1%, DOM=74560
- `ff48792b59f2` ?all=1: load=508.0ms, peak CPU=93.6%, DOM=74732

## Question 11: Which observations are historical reconstruction results, and which rely on current online fallback data?

- Track A = historical reconstruction (revision's own source + build pipeline + reachable tags).
- Track B = frozen-data renderer (frozen pre-virtualization data, revision's renderer).
- Fallback data usage is recorded in `data-provenance.json` (produced by the build jobs).

## Question 12: What remains unproven?

- Whether the regression reproduces on a Windows GitHub Actions runner vs the original reporter's environment.
- Whether the exact thresholds chosen for the BAD predicate match the reporter's subjective stall.
- Whether any measurement is confounded by browser-cache or profile-initialization effects (cold vs warm is recorded separately).

