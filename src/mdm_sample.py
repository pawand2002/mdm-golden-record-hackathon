"""Deterministic sample customer data for four source systems, with planted
duplicates and inconsistent attributes, plus ground truth for evaluation.

Each source has its OWN schema (as in real life):
  ERP     cust_no, cust_name, addr, city, zip, phone, email, last_modified
  CRM     contact_id, first_name, last_name, street, city, postcode, mobile, email_addr, updated
  ECOM    user_id, full_name, email, shipping_address, city, postal_code, phone, created_at
  PARTNER partner_cust_id, name, email, phone, address_line, city, zip, as_of
"""
import random

NICK = {"robert": "Bob", "william": "Bill", "elizabeth": "Liz", "james": "Jim",
        "michael": "Mike", "katherine": "Kate", "david": "Dave", "thomas": "Tom",
        "jennifer": "Jen", "susan": "Sue", "richard": "Rick", "joseph": "Joe",
        "daniel": "Dan", "matthew": "Matt", "andrew": "Andy", "nicholas": "Nick"}

# first, last, street, city, zip, phone, email
BASE = [
    ("Robert", "Johnson", "123 Main Street", "Austin", "78701", "5125550142", "robert.johnson@gmail.com"),
    ("Elizabeth", "Taylor", "45 Maple Avenue", "Denver", "80203", "3035550177", "liz.taylor@outlook.com"),
    ("Michael", "Brown", "900 Sunset Boulevard", "Los Angeles", "90028", "3235550111", "mbrown@acme-corp.com"),
    ("Jennifer", "Garcia", "77 Lake Road", "Chicago", "60601", "3125550133", "jgarcia88@yahoo.com"),
    ("William", "Davis", "250 Park Avenue", "New York", "10017", "2125550190", "will.davis@gmail.com"),
    ("Susan", "Miller", "18 Elm Street", "Seattle", "98101", "2065550155", "susan.miller@hotmail.com"),
    ("David", "Martinez", "602 Oak Drive", "Phoenix", "85004", "6025550120", "dmartinez@proton.me"),
    ("Katherine", "Anderson", "31 River Lane", "Portland", "97204", "5035550166", "kate.anderson@gmail.com"),
    ("Thomas", "Moore", "5 Harbor Court", "Boston", "02110", "6175550188", "tmoore@fastmail.com"),
    ("Daniel", "Jackson", "812 Pine Street", "Atlanta", "30303", "4045550144", "dan.jackson@gmail.com"),
    ("Matthew", "Thompson", "99 Cedar Road", "Miami", "33130", "3055550122", "matt.thompson@outlook.com"),
    ("Andrew", "White", "400 Birch Avenue", "Dallas", "75201", "2145550199", "andrew.white@gmail.com"),
    ("Nicholas", "Harris", "27 Willow Lane", "San Diego", "92101", "6195550177", "nharris@icloud.com"),
    ("Richard", "Clark", "156 Spruce Street", "Houston", "77002", "7135550108", "rick.clark@gmail.com"),
    ("Joseph", "Lewis", "73 Ash Court", "Nashville", "37203", "6155550131", "joe.lewis@yahoo.com"),
    ("Olivia", "Robinson", "640 Walnut Street", "Philadelphia", "19103", "2155550162", "olivia.robinson@gmail.com"),
    ("Sophia", "Walker", "88 Chestnut Avenue", "Columbus", "43215", "6145550183", "sophia.walker@outlook.com"),
    ("Liam", "Young", "301 Poplar Road", "Charlotte", "28202", "7045550114", "liam.young@gmail.com"),
    ("Emma", "King", "14 Magnolia Drive", "Tampa", "33602", "8135550175", "emma.king@gmail.com"),
    ("Noah", "Wright", "525 Hickory Lane", "Minneapolis", "55401", "6125550148", "noah.wright@proton.me"),
    ("Isabella", "Scott", "62 Sycamore Court", "Detroit", "48226", "3135550129", "isabella.scott@gmail.com"),
    ("Ethan", "Green", "710 Dogwood Street", "Baltimore", "21202", "4105550136", "ethan.green@yahoo.com"),
]
# 18 more personas for the 100+ record version (distinct names, cities, phones and emails)
BASE_MORE = [
    ("Ava", "Hall", "215 Juniper Street", "Sacramento", "95814", "9165550121", "ava.hall@gmail.com"),
    ("Lucas", "Allen", "38 Aspen Way", "Salt Lake City", "84101", "8015550152", "lucas.allen@outlook.com"),
    ("Mia", "Torres", "9 Laurel Court", "Albuquerque", "87102", "5055550167", "mia.torres@gmail.com"),
    ("Mason", "Nguyen", "447 Redwood Drive", "Honolulu", "96813", "8085550139", "mason.nguyen@yahoo.com"),
    ("Amelia", "Rivera", "120 Sequoia Lane", "Las Vegas", "89101", "7025550118", "amelia.rivera@gmail.com"),
    ("Logan", "Campbell", "76 Banyan Road", "Orlando", "32801", "4075550173", "logan.campbell@proton.me"),
    ("Harper", "Mitchell", "305 Alder Avenue", "Kansas City", "64106", "8165550145", "harper.mitchell@gmail.com"),
    ("Elijah", "Carter", "81 Cypress Court", "Raleigh", "27601", "9195550126", "elijah.carter@icloud.com"),
    ("Evelyn", "Roberts", "19 Linden Street", "Pittsburgh", "15222", "4125550181", "evelyn.roberts@outlook.com"),
    ("Benjamin", "Phillips", "560 Hawthorn Boulevard", "St. Louis", "63101", "3145550134", "ben.phillips@gmail.com"),
    ("Charlotte", "Evans", "63 Sagebrush Trail", "Tucson", "85701", "5205550159", "charlotte.evans@gmail.com"),
    ("Henry", "Turner", "402 Beechwood Lane", "Indianapolis", "46204", "3175550142", "henry.turner@yahoo.com"),
    ("Grace", "Parker", "11 Holly Street", "Cleveland", "44113", "2165550108", "grace.parker@gmail.com"),
    ("Jack", "Collins", "730 Maplewood Avenue", "Milwaukee", "53202", "4145550171", "jack.collins@outlook.com"),
    ("Chloe", "Edwards", "58 Elmwood Road", "Richmond", "23219", "8045550166", "chloe.edwards@gmail.com"),
    ("Samuel", "Stewart", "290 Rosewood Drive", "Louisville", "40202", "5025550137", "samuel.stewart@proton.me"),
    ("Zoe", "Morris", "16 Fernwood Court", "Omaha", "68102", "4025550124", "zoe.morris@gmail.com"),
    ("Owen", "Rogers", "844 Oakwood Street", "Tulsa", "74103", "9185550158", "owen.rogers@icloud.com"),
]
SYSTEMS = ["ERP", "CRM", "ECOM", "PARTNER"]
ABBR = [("Street", "St"), ("Avenue", "Ave"), ("Road", "Rd"), ("Boulevard", "Blvd"),
        ("Drive", "Dr"), ("Lane", "Ln"), ("Court", "Ct")]
PHONE_FMT = [lambda p: f"({p[:3]}) {p[3:6]}-{p[6:]}", lambda p: f"{p[:3]}.{p[3:6]}.{p[6:]}",
             lambda p: f"+1 {p[:3]} {p[3:6]} {p[6:]}", lambda p: f"{p[:3]}-{p[3:6]}-{p[6:]}",
             lambda p: p]


def _typo(s, rng):
    if len(s) < 4:
        return s
    i = rng.randrange(1, len(s) - 2)
    return s[:i] + s[i + 1] + s[i] + s[i + 2:] if rng.random() < 0.5 else s[:i] + s[i + 1:]


def _variant(p, rng, force_clean=False):
    first, last, street, city, zip_, phone, email = p
    if not force_clean:
        if first.lower() in NICK and rng.random() < 0.5:
            first = NICK[first.lower()]
        if rng.random() < 0.2:
            last = _typo(last, rng)
        if rng.random() < 0.55:
            for a, b in ABBR:
                street = street.replace(a, b)
            if rng.random() < 0.5:
                street += "."
        if rng.random() < 0.15:
            street += f" Apt {rng.randint(1, 20)}"
        if rng.random() < 0.15:
            phone = None
        if rng.random() < 0.10:
            zip_ = None
        if rng.random() < 0.12:
            email = None
        elif rng.random() < 0.15:
            email = email.upper()
    ph = rng.choice(PHONE_FMT)(phone) if phone else None
    return {"first": first, "last": last, "street": street, "city": city,
            "zip": zip_, "phone": ph, "email": email}


def _fmt(system, v, idx, date):
    full = f"{v['first']} {v['last']}"
    if system == "ERP":
        return {"cust_no": f"E{1000 + idx}", "cust_name": full.upper(), "addr": v["street"],
                "city": v["city"], "zip": v["zip"], "phone": v["phone"], "email": v["email"],
                "last_modified": date}
    if system == "CRM":
        return {"contact_id": f"C{2000 + idx}", "first_name": v["first"], "last_name": v["last"],
                "street": v["street"], "city": v["city"], "postcode": v["zip"],
                "mobile": v["phone"], "email_addr": v["email"], "updated": date}
    if system == "ECOM":
        return {"user_id": f"W{3000 + idx}", "full_name": full, "email": v["email"],
                "shipping_address": v["street"], "city": v["city"], "postal_code": v["zip"],
                "phone": v["phone"], "created_at": date}
    return {"partner_cust_id": f"P{4000 + idx}", "name": f"{v['last']}, {v['first']}",
            "email": v["email"], "phone": v["phone"], "address_line": v["street"],
            "city": v["city"], "zip": v["zip"], "as_of": date}


def _date(rng):
    return f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}"


def generate(seed=42):
    """Returns (data, truth). data = {system: [row dicts]}; truth = {src_key: person_id}."""
    rng = random.Random(seed)
    data = {s: [] for s in SYSTEMS}
    truth, counter = {}, [0]

    def emit(system, v, pid, date=None):
        counter[0] += 1
        row = _fmt(system, v, counter[0], date or _date(rng))
        idcol = {"ERP": "cust_no", "CRM": "contact_id", "ECOM": "user_id",
                 "PARTNER": "partner_cust_id"}[system]
        data[system].append(row)
        truth[f"{system}:{row[idcol]}"] = pid

    # random personas spread over 1-4 systems
    for n, p in enumerate(BASE, 1):
        k = rng.choice([1, 2, 2, 3, 3, 4])
        for s in rng.sample(SYSTEMS, k):
            emit(s, _variant(p, rng), f"P{n:03d}")

    # ---- planted hard cases (fixed, so the demo is reproducible) ----
    # 1) Same name, different people (must NOT merge)
    emit("ERP", {"first": "John", "last": "Smith", "street": "10 Congress Avenue", "city": "Austin",
                 "zip": "78701", "phone": "(512) 555-0101", "email": "jsmith@mail.com"}, "P101", "2026-03-04")
    emit("CRM", {"first": "John", "last": "Smith", "street": "22 Beacon Street", "city": "Boston",
                 "zip": "02108", "phone": "617-555-0199", "email": "john.smith77@gmail.com"}, "P102", "2026-05-11")
    # 2) Spouses sharing address and phone (different people)
    emit("ERP", {"first": "Maria", "last": "Hernandez", "street": "48 Vista Lane", "city": "El Paso",
                 "zip": "79901", "phone": "915-555-0120", "email": "maria.hernandez@gmail.com"}, "P103", "2026-02-01")
    emit("CRM", {"first": "Carlos", "last": "Hernandez", "street": "48 Vista Ln", "city": "El Paso",
                 "zip": "79901", "phone": "(915) 555-0120", "email": "carlos.h@gmail.com"}, "P104", "2026-04-09")
    # 3) Customer moved: same email, different address -> rule match
    emit("CRM", {"first": "Priya", "last": "Nair", "street": "12 Oak Avenue", "city": "Dallas",
                 "zip": "75202", "phone": "214-555-0182", "email": "priya.nair@gmail.com"}, "P105", "2026-01-15")
    emit("ECOM", {"first": "Priya", "last": "Nair", "street": "98 Pine St", "city": "Plano",
                  "zip": "75024", "phone": None, "email": "p.riya.nair@gmail.com"}, "P105", "2026-09-30")
    # 4) Initial only vs full name, same home, different phone (genuinely uncertain: TRUE duplicate)
    emit("ERP", {"first": "James", "last": "Wilson", "street": "5 Bay Road", "city": "Tampa",
                 "zip": "33606", "phone": "813-555-0150", "email": None}, "P106", "2026-06-02")
    emit("PARTNER", {"first": "J.", "last": "Wilson", "street": "5 Bay Rd", "city": "Tampa",
                     "zip": "33606", "phone": "+1 813 555 0188", "email": "jwilson@example.com"}, "P106", "2026-08-19")
    # 4b) Near-identical name + nearby address, different phone/email (uncertain: really DIFFERENT people)
    emit("ECOM", {"first": "Jon", "last": "Smith", "street": "15 Congress Avenue", "city": "Austin",
                  "zip": "78701", "phone": "512-555-0177", "email": "jon.smith@outlook.com"}, "P109", "2026-07-21")
    # 5) Duplicate inside one source system
    emit("CRM", {"first": "Aisha", "last": "Khan", "street": "700 Market Street", "city": "San Francisco",
                 "zip": "94103", "phone": "415-555-0173", "email": "aisha.khan@gmail.com"}, "P107", "2026-02-20")
    emit("CRM", {"first": "Aisha", "last": "Khan", "street": "700 Market St", "city": "San Francisco",
                 "zip": "94103", "phone": "4155550173", "email": "aisha.khan@gmail.com"}, "P107", "2026-07-07")
    # 6) Gmail dots/plus-tag variation
    emit("ECOM", {"first": "Wei", "last": "Chen", "street": "33 Grant Avenue", "city": "San Jose",
                  "zip": "95112", "phone": "408-555-0166", "email": "wei.chen+shop@gmail.com"}, "P108", "2026-05-05")
    emit("ERP", {"first": "Wei", "last": "Chen", "street": "33 Grant Ave", "city": "San Jose",
                 "zip": "95112", "phone": "(408) 555-0166", "email": "weichen@gmail.com"}, "P108", "2026-03-12")
    # ---- scale-up personas (added after the planted cases so earlier record IDs stay unchanged) ----
    for n, p in enumerate(BASE_MORE, 1):
        k = rng.choice([1, 2, 2, 3, 3, 4])
        for s in rng.sample(SYSTEMS, k):
            emit(s, _variant(p, rng), f"P{200 + n:03d}")
    return data, truth


def to_unified(system, row):
    """Map one raw source row to the common raw schema used by standardisation."""
    if system == "ERP":
        return dict(src_record_id=row["cust_no"], full=row["cust_name"], street=row["addr"],
                    city=row["city"], zip=row["zip"], phone=row["phone"], email=row["email"],
                    updated_at=row["last_modified"])
    if system == "CRM":
        return dict(src_record_id=row["contact_id"], first=row["first_name"], last=row["last_name"],
                    street=row["street"], city=row["city"], zip=row["postcode"], phone=row["mobile"],
                    email=row["email_addr"], updated_at=row["updated"])
    if system == "ECOM":
        return dict(src_record_id=row["user_id"], full=row["full_name"], street=row["shipping_address"],
                    city=row["city"], zip=row["postal_code"], phone=row["phone"], email=row["email"],
                    updated_at=row["created_at"])
    return dict(src_record_id=row["partner_cust_id"], full=row["name"], street=row["address_line"],
                city=row["city"], zip=row["zip"], phone=row["phone"], email=row["email"],
                updated_at=row["as_of"])
