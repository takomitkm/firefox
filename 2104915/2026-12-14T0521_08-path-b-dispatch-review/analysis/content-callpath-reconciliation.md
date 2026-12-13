# Content-side call-path reconciliation — pinned REV `37cde210054934bf909a7b6bb83a4c3e51441d0f`

## Corrected classification

The earlier claim "explicit CSS-family initialization via BuildFontList → AddFamilyToFontList" applies only to the first two transactions. The two long transactions and the last two are **missing-glyph fallback** paths through `FindFontForChar` / `SearchAllFontsForChar`.

## Source facts at REV

- `gfxTextRun.cpp:2117–2132` — `gfxFontGroup::AddFamilyToFontList(fontlist::Family*, StyleGenericFontFamily)`:
  - calls `pfl->InitializeFamily(aFamily)` if `!aFamily->IsInitialized()` (line 2120);
  - the declaration `gfxPlatformFontList.h:431–432` gives the **pointer overload a default `aLoadCmaps = false`**;
  - this is also invoked at `gfxTextRun.cpp:2056/2058` while constructing the font group's initial family list.
- `gfxTextRun.cpp:3162–3196` — `FindFallbackFaceForChar`: calls `family.SearchAllFontsForChar(list, &data)` (line 3190).
- `SharedFontList.cpp:507–521` — `Family::SearchAllFontsForChar`: if no family charmap, calls `gfxPlatformFontList::InitializeFamily(this, true)` — **explicit `aLoadCmaps=true`**.
- `gfxTextRun.cpp:3250+` — `FindFontForChar`: after trying first font and preferred fonts, falls back through `FindFallbackFaceForChar` (lines 3360/3366, 3551/3564) and global fallback; `ComputeRanges` calls `FindFontForChar` from `InitScriptRun` ( Gumby frames in profile).

## Per-transaction content stacks (fully symbolized)

Data: `analysis/p1-content-callpath.json`, `analysis/p1-content-callpath.log`.

| TX | Caller immediately above `PContent::Msg_InitializeFamily` | Higher callers | Path class |
|---:|---|---|---|
| 1 | `gfxFontGroup::AddFamilyToFontList(fontlist::Family*, …)` | `gfxFontGroup::InitScriptRun<unsigned char>` → `MakeTextRun` → `BuildTextRunsScanner::BuildTextRunForFrames` → `nsTextFrame::AddInlinePrefISizeForFlow` → flex reflow | **Initial CSS family-list construction** (pointer overload, default `aLoadCmaps=false`) |
| 2 | `gfxFontGroup::AddFamilyToFontList(fontlist::Family*, …)` | `InitScriptRun<unsigned char>` → `MakeTextRun` → `BuildTextRunsScanner::BuildTextRunForFrames` → `nsTextFrame::ReflowText` → table cell reflow | Same initial-list path |
| 3 | `gfxFontGroup::FindFontForChar` | `ComputeRanges<char16_t>` → `InitScriptRun<char16_t>` → `MakeTextRun` → reflow | **Dynamic missing-glyph fallback** (`SearchAllFontsForChar`, `aLoadCmaps=true`) |
| 4 | `mozilla::fontlist::Family::SearchAllFontsForChar(FontList*, GlobalFontMatch*)` | `gfxFontGroup::FindFontForChar` → `ComputeRanges<char16_t>` → `InitScriptRun<char16_t>` → reflow | Dynamic fallback (`aLoadCmaps=true`) |
| 5 | (too short to sample; same caller family as tx4 by adjacent samples) | — | Dynamic fallback |
| 6 | `mozilla::fontlist::Family::SearchAllFontsForChar` | `gfxFontGroup::FindFontForChar` → `ComputeRanges<char16_t>` → reflow | Dynamic fallback (`aLoadCmaps=true`) |

## Exact `aLoadCmaps` value

- IPDL and parent generation overload: no default (verified prior report). Pointer overload: `bool aLoadCmaps = false` (`gfxPlatformFontList.h:431–432`).
- **tx1/tx2** use the pointer overload from `AddFamilyToFontList` → **`aLoadCmaps = false`**.
- **tx3–tx6** use `Family::SearchAllFontsForChar` → `InitializeFamily(this, true)` → **`aLoadCmaps = true`**.

## Answers to requested questions

1. **Does `FindFontForChar` call `AddFamilyToFontList` in this version?** No direct call. It calls `FindFallbackFaceForChar` → `Family::SearchAllFontsForChar` → `InitializeFamily(&family, true)`. The profile confirms tx3/tx4/tx6 use this path.
2. **Dynamic fallback or initial CSS-family-list construction?** TX1/TX2 = initial list construction; TX3–TX6 = dynamic fallback.
3. **Exact branch/caller conditions:** shown above.
4. **Missing-glyph search first?** Yes for TX3–TX6: `FindFontForChar` tries first/preferred fonts before `FindFallbackFaceForChar`/`SearchAllFontsForChar`.
5. **Related to CommonFontFallback / SearchAllFontsForChar?** Yes; tx4/tx6 stacks explicitly contain `SearchAllFontsForChar`.
6. **Pointer overload used?** Yes for tx1/tx2; generation overload (from `SearchAllFontsForChar` with `true`) for tx3–tx6.
7. **Value of aLoadCmaps:** false (tx1/tx2), true (tx3–tx6).
8. **All six same path?** No — two distinct paths as tabulated.

No source file was modified; all cited files are from the pinned REV archive with SHA-256 hashes recorded in the prior `SOURCE-RECEIVER-AND-CMAPS.md`.
