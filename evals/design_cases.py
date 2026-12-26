"""Pages for judging designs. DEV may be used while improving the program. SEALED is only for the last measurement: never tune against it.
FIRST was sealed too, until its pictures had been looked at; it is now development material.

A case: rows as a person would type them, a request in their words, `most` (the largest change it calls for), and what must be true:
`group`: columns that make sensible headings (None: grouping is not needed), `see`: columns whose values must stand out by color,
`also`: another page with formulas that read this one, which must keep its results.
"""


def spread(*lists, n):
    """n rows, each list cycled at its own pace, so that things repeat unevenly."""
    return [[x[(i * (j + 1) + i // (j + 2)) % len(x)] if isinstance(x, (list, tuple)) else x(i) for j, x in enumerate(lists)] for i in range(n)]


DEV = {
    "deals": {"rows": [["Ref", "Client", "Region", "Rep", "Stage", "Value", "Currency", "Next call", "Notes"]] + spread(
        lambda i: f"D-{310 + i}", lambda i: ["Norwell Foods", "Kite & Co", "Baltic Paper", "Juno Labs", "Arden Mills", "Petra Stone", "Volta Bikes", "Oakline"][i % 8] + ("" if i < 8 else " II"),
        lambda i: ["North", "South", "East"][i * 2 % 3], lambda i: ["Ana Ruiz", "Tom Hale", "Mei Lin"][i * 2 % 3], ["New", "Offer sent", "Won", "Lost"], lambda i: 1200 + i * 730,
        lambda i: "EUR", lambda i: f"2027-02-{(i * 7) % 27 + 1:02d}", lambda i: "" if i % 3 else "Asked for a longer contract and a second visit in spring", n=14),
        "request": "this is hard to work with, can you make it nice so I see who I need to call next?", "most": "redesign", "group": None, "see": ["Stage"],
        "also": [["Open value"], ['=SUMIF({}E:E,"New",{}F:F)']]},
    "shifts": {"rows": [["Neighborhood kitchen helpers"], [], ["Day", "Shift", "Helper", "Phone", "Job", "Confirmed"]] + [
        [d, s, h, f"555-01{i:02d}", j, c] for i, (d, s, h, j, c) in enumerate([
            ("Monday", "Morning", "Rosa Lind", "Cooking", "Yes"), ("Monday", "Morning", "Ike Dunn", "Dishes", "No"), ("Monday", "Evening", "Pia Wolf", "Cooking", "Yes"),
            ("Wednesday", "Morning", "Rosa Lind", "Serving", "Yes"), ("Wednesday", "Evening", "Omar Said", "Dishes", ""), ("Wednesday", "Evening", "Lena Fox", "Cooking", "Yes"),
            ("Friday", "Morning", "Ike Dunn", "Serving", "No"), ("Friday", "Evening", "Pia Wolf", "Dishes", "Yes"), ("Friday", "Evening", "Tess Moor", "Cooking", "")])],
        "request": "Monday is written again and again. Can you organize it by day so it is not so repetitive?", "most": "structure", "group": ["Day"], "see": []},
    "homework": {"rows": [["Student", "Subject", "Task", "Due", "Handed in", "Grade"]] + spread(
        ["Lia", "Noah", "Emre", "Zoe"], ["Math", "History", "Biology"], lambda i: f"Worksheet {i + 1}", lambda i: f"2027-03-{i + 2:02d}", ["Yes", "No", "Late"],
        lambda i: "" if i % 3 == 1 else 60 + i * 2, n=12), "request": "my eyes are not so good, please make this easier to read", "most": "visual", "group": None, "see": []},
}
DEV["vans"] = {"rows": [["Week", "Van", "Driver", "Miles", "Fuel", "Tolls"]] + spread(lambda i: f"2027-01-{i // 2 * 7 + 1:02d}", ["Red", "Blue"], ["Al", "Bea", "Cy"], lambda i: 900 + i * 70,
               lambda i: 20 + i, lambda i: 1.5 * i, n=10) + [["Total", "", "", "=SUM(D2:D11)", "=SUM(E2:E11)", "=SUM(F2:F11)"]],
               "request": "make this look good, my boss wants to see it", "most": "redesign", "group": None, "see": []}

FIRST = {
    "rentals": {"rows": [["Unit", "Building", "Street", "Tenant", "Rent", "Paid", "Lease ends", "Remarks"]] + spread(
        lambda i: f"{i // 5 + 1}{'ABCDE'[i % 5]}", lambda i: ["Elm House", "Mill Court", "Dock 9"][i % 3], lambda i: ["Elm Rd 4", "Mill St 18", "Harbor Way 9"][i % 3],
        lambda i: ["J. Park", "M. Silva", "R. Osei", "K. Brandt", "A. Novak", "S. Ito", "D. Cruz"][i % 7] if i != 4 else "", lambda i: 780 + i * 25, ["Paid", "Late", "Paid", "Partly"],
        lambda i: f"2027-{i % 12 + 1:02d}-28", lambda i: "Heating was repaired twice this winter; ask about the bill" if i % 5 == 0 else "", n=15),
        "request": "I manage these flats. Make this page nice so I can see at once who has not paid", "most": "redesign", "group": None, "see": ["Paid"],
        "also": [["Rent expected"], ["=SUM({}E2:E16)"]]},
    "repairs": {"rows": [["Job", "Site", "Trade", "Problem", "Priority", "State", "Reported"]] + spread(
        lambda i: 4100 + i, ["Library", "Town hall", "Pool", "School"], ["Electric", "Plumbing", "Roof"],
        lambda i: ["Light flickers in the hall", "Tap drips", "Tiles loose above the side door, water comes in when it rains hard", "Door does not close"][i % 4],
        ["High", "Low", "Medium"], ["Open", "Done", "Waiting for parts"], lambda i: f"2027-01-{i + 3:02d}", n=16),
        "request": "please organize this better, the men go from site to site and lose track", "most": "structure", "group": ["Site"], "see": []},
    "loans": {"rows": [["Item", "Kind", "Borrower", "Card", "Out", "Back by", "Status"]] + spread(
        lambda i: ["Drill", "Tent", "Projector", "Ladder", "Canoe", "Sewing machine"][i % 6] + f" {i // 6 + 1}", lambda i: ["Tools", "Outdoor", "Media", "Tools", "Outdoor", "Home"][i % 6],
        lambda i: f"Member {chr(65 + i)}", lambda i: f"C{900 + i}", lambda i: f"2027-04-{i + 1:02d}", lambda i: f"2027-04-{i + 15:02d}", ["On loan", "Returned", "Overdue"], n=13),
        "request": "can you put colors on it so the overdue ones stand out, and keep the top line visible when I scroll. don't move anything", "most": "visual", "group": None, "see": ["Status"]},
    "pantry": {"rows": [["Date", "Donor", "Type of donor", "What", "Amount", "Unit", "Stored in"]] + spread(
        lambda i: f"2027-05-{i // 2 + 1:02d}", ["Green Grocer", "St. Mark", "Family Otto", "Bakery Kuhn"], lambda i: ["Shop", "Church", "Private", "Shop"][(i + i // 2) % 4 if False else i % 4],
        ["Rice", "Bread", "Apples", "Beans", "Milk"], lambda i: 5 + i * 3 % 17, ["kg", "pieces", "liters"], ["Shelf A", "Cold room", "Shelf B"], n=18) + [
        ["Total", "", "", "", "=SUM(E2:E19)", "", ""]], "request": "make this look tidy and professional, I have to show it to our board", "most": "redesign", "group": None, "see": []},
    "hiring": {"rows": [["Candidates spring 2027"], [], ["Name", "Role", "Team", "Email", "Step", "Interviewer", "Score", "Comment"]] + spread(
        lambda i: ["Ada Fromm", "Bo Lindt", "Cem Aydin", "Dora Pell", "Eli Roth", "Fay Quist", "Gus Tarr", "Hana Mori", "Ivo Beck", "Jun Sato", "Kaya Demir"][i], lambda i: ["Nurse", "Driver", "Cook"][i % 3],
        lambda i: ["Ward", "Transport", "Kitchen"][i % 3], lambda i: f"person{i}@example.org", ["Applied", "Interview", "Offer", "Declined"], ["Kim", "Lou"], lambda i: 3 + i % 3,
        lambda i: "Very calm under pressure, but can only start in June because of a course" if i % 4 == 1 else "", n=11),
        "request": "too crowded! group the people by the job they want", "most": "structure", "group": ["Role", "Team"], "see": []},
    "bugs": {"rows": [["ID", "Title", "Area", "Severity", "State", "Owner", "Version", "Opened"]] + spread(
        lambda i: f"BUG-{77 + i}", lambda i: ["Crash when saving", "Wrong total", "Slow search", "Icon missing", "Mail not sent"][i % 5] + (" again" if i > 4 else ""),
        ["Billing", "Search", "Login"], ["Critical", "Minor", "Major"], ["Open", "In progress", "Fixed", "Closed"], ["Uma", "Vic", ""], lambda i: "4.2", lambda i: f"2027-06-{i + 1:02d}", n=17),
        "request": "Redesign this page for our Monday meeting, most urgent first", "most": "redesign", "group": None, "see": ["Severity", "State"],
        "also": [["Owner of BUG-80"], ['=VLOOKUP("BUG-80",{}A:H,6,FALSE)']]},
    "garden": {"rows": [["Plot", "Gardener", "Size m2", "Fee", "Fee paid", "Water key", "Waiting since"]] + spread(
        lambda i: i + 1, lambda i: f"{['Ola', 'Per', 'Siv', 'Tor', 'Una'][i % 5]} {'KLM'[i % 3]}.", lambda i: 40 + i % 4 * 10, lambda i: 20 + i % 4 * 5, ["TRUE", "FALSE", "TRUE"], ["TRUE", "TRUE", "FALSE"],
        lambda i: "" if i % 4 else f"2025-{i % 9 + 1:02d}-10", n=20), "request": "letters are tiny and the columns are all squeezed, I am 81, help", "most": "visual", "group": None, "see": []},
    "machines": {"rows": [["Machine", "Hall", "Foreman", "Service", "Interval (weeks)", "Last done", "Next due", "Result"]] + spread(
        lambda i: f"Press {i // 3 + 1}", lambda i: f"Hall {i // 6 + 1}", lambda i: ["Mr Bell", "Ms Adler", "Mr Cho"][i // 6], ["Oil", "Belt", "Safety check"], [4, 12, 26], lambda i: f"2027-02-{i + 1:02d}",
        lambda i: f"2027-0{i % 3 + 3}-{i % 27 + 1:02d}", ["Passed", "Failed", "Passed", ""], n=18),
        "request": "the same machine and hall names are repeated on every line, can you arrange it so that I read them only once", "most": "structure", "group": ["Hall", "Machine", "Foreman"], "see": []},
    "museum": {"rows": [["Inventory no", "Object", "Period", "Room", "Condition", "Insured for", "Lent to", "Description"]] + spread(
        lambda i: f"M.{1900 + i}.{i % 4}", ["Vase", "Coin", "Mask", "Letter", "Clock"], ["Roman", "Baroque", "Modern"], lambda i: f"Room {i % 4 + 1}", ["Good", "Fragile", "Damaged"], lambda i: 500 * (i + 1),
        lambda i: "City Museum" if i == 6 else "", lambda i: "Found in 1911 near the old bridge, cleaned in 1954, small crack on the left side" if i % 2 else "Gift", n=15),
        "request": "make this easy to use for our volunteers, they walk through the rooms and check the condition", "most": "redesign", "group": ["Room"], "see": ["Condition"]},
    "expenses": {"rows": [["Date", "Shop", "For", "Paid by", "Amount"]] + spread(
        lambda i: f"2027-07-{i + 1:02d}", ["Supermarket", "Pharmacy", "Gas station", "School", "Vet"], ["Food", "Health", "Car", "Kids", "Pets"], ["Mia", "Jon"], lambda i: 12.5 + i * 4.25, n=16),
        "request": "our family spending. can you make it pretty and show me the total on top?", "most": "redesign", "group": None, "see": [],
        "also": [["Mia paid"], ['=SUMIF({}D2:D17,"Mia",{}E2:E17)']]},
}

SEALED = {
    "bees": {"rows": [["Hive", "Place", "Keeper", "Checked", "Queen seen", "Honey kg", "Mood", "What I saw"]] + spread(
        lambda i: f"H{i + 1:02d}", ["Orchard", "Hill", "Creek"], ["Nell", "Ravi"], lambda i: f"2027-05-{(i * 5) % 28 + 1:02d}", ["yes", "no", "yes"], lambda i: round(2.5 + i * .75, 2), ["Calm", "Nervous", "Sick"],
        lambda i: "Few eggs in the lower box, two frames full of pollen, look again next week" if i % 4 == 2 else "", n=14),
        "request": "make this nice please, I want to know which hives I must look after first", "most": "redesign", "group": None, "see": ["Mood"], "also": [["All honey"], ["=SUM({}F2:F15)"]]},
    "choir": {"rows": [["Lakeside choir, autumn"], [], ["Singer", "Voice", "Phone", "Street", "Dues", "Since"]] + spread(
        lambda i: ["Abel", "Bette", "Carlo", "Dina", "Enzo", "Frida", "Gita", "Hugo", "Inez", "Jonas", "Kira", "Leo"][i] + " " + "RSTV"[i % 4] + ".", ["Alto", "Tenor", "Soprano", "Bass"], lambda i: f"555-2{i:03d}",
        lambda i: f"Pine St {i * 3 + 2}", ["paid", "open", "paid"], lambda i: 1998 + i * 2, n=12), "request": "sort them out by voice so I find people faster", "most": "structure", "group": ["Voice"], "see": []},
    "parcels": {"rows": [["Tracking", "To", "Town", "Weight kg", "Driver", "Delivery", "Sent"]] + spread(
        lambda i: f"TX{88120 + i * 37}", lambda i: f"Customer {i + 1}", ["Arlon", "Dinant", "Namur", "Huy"], lambda i: 1 + i % 9 * .5, ["Bas", "Eva", "Bas"], ["Delivered", "On the road", "Problem", "Delivered"], lambda i: f"2027-08-{i // 3 + 1:02d}", n=18),
        "request": "I cant see the problems between all the others. only change colors, everything has to stay where it is", "most": "visual", "group": None, "see": ["Delivery"]},
    "wedding": {"rows": [["Guest", "Side", "Table", "Reply", "Food", "Email", "Needs"]] + spread(
        lambda i: ["Aunt May", "Uncle Sol", "Cousin Bea", "Mr Ortiz", "Mrs Ortiz", "Lola", "Finn", "Greta", "Otis", "Pam", "Quinn", "Rhea", "Sven", "Tilda", "Umar", "Vera"][i], ["Bride", "Groom"], lambda i: i // 4 + 1,
        ["Yes", "No answer", "Yes", "No"], ["Fish", "Vegetarian", "Beef"], lambda i: f"guest{i}@example.org", lambda i: "Wheelchair, seat near the door" if i == 2 else "", n=16),
        "request": "Please make a nice overview by table, with how many said yes on top", "most": "redesign", "group": ["Table"], "see": ["Reply"]},
    "tutoring": {"rows": [["Month", "Tutor", "Pupil", "Subject", "Hours", "Rate", "To pay"]] + spread(
        lambda i: ["January", "February", "March"][i // 5], ["Ms Hart", "Mr Lowe"], ["Ben", "Cleo", "Dan", "Edie", "Finn"], ["English", "Math"], lambda i: 2 + i % 4, lambda i: 18, lambda i: (2 + i % 4) * 18, n=15) + [
        ["Total", "", "", "", "=SUM(E2:E16)", "", "=SUM(G2:G16)"]], "request": "the month is there again and again, it is annoying. arrange it better", "most": "structure", "group": ["Month"], "see": []},
    "clinic": {"rows": [["Time", "Patient no", "Reason", "Room", "Doctor", "Came"]] + spread(
        lambda i: f"{8 + i // 4}:{i % 4 * 15:02d}", lambda i: 70210 + i * 13, ["Check-up", "Blood test", "Vaccination"], ["Room A", "Room B"], ["Dr Imre", "Dr Vale", "Dr Osei"], ["yes", "", "no"], n=20),
        "request": "too small to read from the front desk, bigger please and easier on the eyes", "most": "visual", "group": None, "see": [], "bigger": True},
    "films": {"rows": [["Title", "Year", "Director", "Genre", "Minutes", "Copy", "Rights until", "Country"]] + spread(
        lambda i: ["Low Tide", "The Clerk", "Snow Line", "Paper Boat", "Nine Doors", "Old Radio", "Marble", "Last Bus"][i % 8] + (" 2" if i > 7 else ""), lambda i: 1961 + i * 4, ["A. Berg", "C. Diaz", "E. Funk"], ["Drama", "Comedy", "Thriller"],
        lambda i: 81 + i * 3, ["Good", "Scratched", "Lost"], lambda i: f"20{28 + i % 5}-12-31", lambda i: "Norway", n=15),
        "request": "Can you redesign the film list? We plan evenings with it and need to know which copies we can still show", "most": "redesign", "group": None, "see": ["Copy"],
        "also": [["Minutes of Marble"], ['=VLOOKUP("Marble",{}A:H,5,FALSE)']]},
    "tasks": {"rows": [["What", "Who", "When", "How far", "Part of"]] + spread(
        lambda i: ["Order chairs", "Call printer", "Book band", "Get permit", "Test sound", "Buy cups", "Hang signs", "Ask mayor", "Clean hall", "Count tickets", "Thank helpers"][i], ["Ida", "Jo", "Kim"], lambda i: f"2027-09-{(i * 4) % 27 + 1:02d}",
        ["done", "not started", "half done"], ["Hall", "Music", "Papers"], n=11), "request": "make it look good and put what is due first at the top", "most": "redesign", "group": None, "see": ["How far"]},
    "stockroom": {"rows": [["Shelf", "Article", "Color", "Size", "Pieces", "Price", "Supplier", "Supplier phone"]] + spread(
        lambda i: f"S{i // 4 + 1}", ["Shirt", "Scarf", "Cap", "Sock"], ["blue", "red", "grey"], ["S", "M", "L"], lambda i: 3 + i * 5 % 40, lambda i: 4.5 + i % 4 * 3, lambda i: ["Weft Ltd", "Yarnia"][i // 8], lambda i: ["555-7001", "555-7002"][i // 8], n=16),
        "request": "It is too crowded with the same things over and over, tidy it up for the people who fetch from the shelves", "most": "structure", "group": ["Shelf"], "see": []},
    "donors": {"rows": [["Received", "From", "Amount", "Way", "For", "Thanked"]] + spread(
        lambda i: f"2027-10-{i + 1:02d}", lambda i: f"Donor {chr(65 + i)}", lambda i: 25 * (i % 6 + 1) + 1000 * (i % 7 == 3), ["Bank", "Cash", "Card"], ["Roof", "Youth club"], ["TRUE", "FALSE", "FALSE"], n=17),
        "request": "make a professional page out of this for our yearly meeting, with the sum of the donations", "most": "redesign", "group": None, "see": []},
}
