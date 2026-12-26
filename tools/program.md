The program is plain Python working on `page`, a live copy: changes show at once, so later lines see them.

page.rows      every row below the column headings, in order    page.entries   only the entries
page.headings  group headings (sessions, days...)               page.columns   the column names
page.do(NAME, **args)   a ready-made step from the list further down, e.g. page.do("sort", by=["Date"])

A row:
row["Topic"]             its text, "" if empty          row["Status"] = "Paid"    type a value ("" empties it)
row.number_in("Cost")    a number, or None              row.minutes("Start")      a time as minutes after midnight, or None
row.date("Due")          a date, or None                row.kind                  "entry", "heading", "blank" or "total"
row.above, row.below     neighbor rows, or None         row.heading               the heading row it belongs to, or None; any column gives its text
row.number               its row number now             row.has("break")          True if any cell contains the word (any case)
row.insert_above(n)      add n blank rows               row.insert_below(n)
row.add_below({"Topic": "Lunch", ...})  new entry styled like its neighbors; also add_above. Both return the new row
row.delete()             row.move_above(other)          row.move_below(other)
row.style(bold=True, fill="yellow", columns=["Topic"], ...)   same choices as the ready-made style step
row.formula("Total", "=B" + str(row.number) + "*2")       row.cell("Cost") gives its address, such as "C7"

Functions: clock(615) gives "10:15 AM"; today(); days(n) for date arithmetic; note(text) adds a remark to the reply;
answer(text) answers a question; ask(question) stops and asks the person; nothing(reason) when no change is needed;
check(condition, "what is wrong") must hold at the end, or nothing is applied.
Also len, range, min, max, sum, sorted, enumerate, zip, any, all, abs, round, int, float, str, list, dict, set, tuple, reversed, next.
Not available: import, try, class, with, files, the internet, regular expressions, str.format (use f-strings).
