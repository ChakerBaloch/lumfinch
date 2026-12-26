---
name: clean-data
description: Read when values are messy - duplicates, mixed spellings, stray spaces, dates or numbers stored as text, several facts in one cell. For a messy layout use design-sheet.
metadata:
  command: clean
  example: Same customers are typed in different ways, sort it out
---

# Clean data without losing any

1. **Find out:** `sheet profile` and `sheet audit`, then list each problem with a count and an example.
2. **Separate safe from risky.**

| Safe: do it and report it | Risky: propose it, do not apply it |
|---|---|
| Trim spaces, repair letter case | Merge names that only look alike ("Jon Lee", "John Lee") |
| Same value, different spelling, no doubt | Delete duplicates that differ in any column |
| Unambiguous dates and numbers to real values | Dates like 03/04/2027 when the order is unclear |
| Split "City, State" into two columns | Fill in blanks, or correct odd amounts |

3. **Write the clean version to a new tab** with `sheet build`. Leave the source as it is. Clean in place only
   if they asked for that, and copy the tab first (`duplicateSheet` through `sheet batch`).
4. **Keep the trail.** Add a small "Changes" table: what, how many, an example before and after. Mark risky
   rows with a `status` column ("Check") rather than deciding for them.
5. **Prove nothing was lost:** rows in = rows out + rows removed, and totals of amounts are equal.

To decide date order, look for a day above 12 in the same column, then at the locale in `sheet info`.
Keep identifiers as text: phone numbers, postcodes and codes with leading zeros are not numbers.
