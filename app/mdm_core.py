"""Core MDM logic shared by the pipeline notebooks and the steward app.

Pure Python (rapidfuzz is imported lazily) so it can be unit-tested locally.
Stages: standardise -> block -> score -> band -> cluster -> survivorship/lineage.
"""
import hashlib
import json
import re
from collections import defaultdict
from itertools import combinations

# ----------------------------------------------------------------- config
AUTO_MERGE_MIN = 0.92   # >= this: auto-merge
REVIEW_MIN = 0.70       # >= this (and < auto): human review
KEEP_MIN = 0.60         # pairs below this are not stored
MAX_BLOCK = 200         # oversized blocks are skipped (and counted)
WEIGHTS = {"name": 0.35, "email": 0.25, "phone": 0.20, "address": 0.20}
SOURCE_TRUST = {"CRM": 4, "ERP": 3, "ECOM": 2, "PARTNER": 1}

NICKNAMES = {
    "bob": "robert", "rob": "robert", "bobby": "robert", "bill": "william",
    "will": "william", "billy": "william", "liz": "elizabeth", "beth": "elizabeth",
    "betty": "elizabeth", "jim": "james", "jimmy": "james", "mike": "michael",
    "kate": "katherine", "katie": "katherine", "kathy": "katherine",
    "dave": "david", "steve": "steven", "tom": "thomas", "tony": "anthony",
    "chris": "christopher", "jen": "jennifer", "jenny": "jennifer",
    "sue": "susan", "peggy": "margaret", "maggie": "margaret", "dick": "richard",
    "rick": "richard", "ted": "edward", "ed": "edward", "joe": "joseph",
    "dan": "daniel", "matt": "matthew", "nick": "nicholas", "andy": "andrew",
    "greg": "gregory",
}
ADDR_ABBR = {
    "st": "street", "str": "street", "ave": "avenue", "av": "avenue", "rd": "road",
    "blvd": "boulevard", "dr": "drive", "ln": "lane", "ct": "court",
    "apt": "apartment", "ste": "suite", "pl": "place", "n": "north",
    "s": "south", "e": "east", "w": "west",
}


# ----------------------------------------------------------- standardise
def _clean_alpha(s):
    return re.sub(r"[^a-z ]", "", (s or "").lower()).strip()


def std_name(first=None, last=None, full=None):
    """Return (first_std, last_std). Handles 'Last, First' and nicknames."""
    if (not first or not last) and full:
        full = full.strip()
        if "," in full:
            last, first = [p.strip() for p in full.split(",", 1)]
        else:
            parts = full.split()
            if len(parts) >= 2:
                first, last = parts[0], parts[-1]
            elif parts:
                first, last = parts[0], None
    f = _clean_alpha(first).split(" ")[0] if first else ""
    l = _clean_alpha(last).replace(" ", "") if last else ""
    f = NICKNAMES.get(f, f)
    return (f or None, l or None)


def std_email(email):
    if not email or "@" not in email:
        return None
    e = email.strip().lower()
    local, _, domain = e.partition("@")
    if not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", domain) or not local:
        return None
    if domain in ("gmail.com", "googlemail.com"):
        local = local.split("+")[0].replace(".", "")
        domain = "gmail.com"
    else:
        local = local.split("+")[0]
    return f"{local}@{domain}"


def std_phone(phone):
    if not phone:
        return None
    d = re.sub(r"\D", "", phone)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) == 10 else None


def std_street(street):
    if not street:
        return None
    s = re.sub(r"[^a-z0-9 ]", " ", street.lower())
    toks = [ADDR_ABBR.get(t, t) for t in s.split()]
    return " ".join(toks) or None


def std_zip(z):
    if not z:
        return None
    d = re.sub(r"\D", "", str(z))
    return d[:5] if len(d) >= 5 else None


def std_city(c):
    c = re.sub(r"[^a-z ]", "", (c or "").lower()).strip()
    return c or None


def standardise(rec):
    """rec: dict with src_key, source_system, src_record_id, updated_at and the
    unified raw fields first,last,full,email,phone,street,city,zip."""
    f, l = std_name(rec.get("first"), rec.get("last"), rec.get("full"))
    return {
        "src_key": rec["src_key"], "source_system": rec["source_system"],
        "src_record_id": rec["src_record_id"], "updated_at": rec.get("updated_at"),
        "first_std": f, "last_std": l,
        "email_std": std_email(rec.get("email")),
        "phone_std": std_phone(rec.get("phone")),
        "street_std": std_street(rec.get("street")),
        "city_std": std_city(rec.get("city")),
        "zip_std": std_zip(rec.get("zip")),
    }


def quality_flags(r):
    missing = [k.replace("_std", "") for k in
               ("first_std", "last_std", "email_std", "phone_std", "street_std", "zip_std")
               if not r.get(k)]
    return ",".join(missing)


# --------------------------------------------------------------- blocking
def block_pairs(records):
    """records: list of standardised dicts. Returns (set of (i,j), stats)."""
    blocks = defaultdict(list)
    for i, r in enumerate(records):
        if r["email_std"]:
            blocks[("em", r["email_std"])].append(i)
        if r["phone_std"]:
            blocks[("ph", r["phone_std"])].append(i)
            blocks[("p7", r["phone_std"][-7:])].append(i)
        if r["last_std"] and r["zip_std"]:
            blocks[("nz", r["last_std"][:4] + r["zip_std"])].append(i)
        if r["last_std"] and r["first_std"]:
            blocks[("nm", r["last_std"] + r["first_std"][:1])].append(i)
        # typo-tolerant keys: do not depend on the (possibly misspelt) surname
        if r["first_std"] and r["zip_std"]:
            blocks[("fz", r["first_std"][:3] + r["zip_std"])].append(i)
        if r["street_std"] and r["zip_std"]:
            blocks[("sz", r["street_std"] + r["zip_std"])].append(i)
    pairs, skipped = set(), 0
    for _, idx in blocks.items():
        if len(idx) < 2:
            continue
        if len(idx) > MAX_BLOCK:
            skipped += 1
            continue
        for i, j in combinations(sorted(set(idx)), 2):
            pairs.add((i, j))
    n = len(records)
    return pairs, {"records": n, "all_pairs": n * (n - 1) // 2,
                   "candidate_pairs": len(pairs), "blocks_skipped": skipped}


# ---------------------------------------------------------------- scoring
def _jw(a, b):
    from rapidfuzz.distance import JaroWinkler
    return JaroWinkler.similarity(a, b) if a and b else None


def _name_score(a, b):
    fa, la, fb, lb = a["first_std"], a["last_std"], b["first_std"], b["last_std"]
    if not (la and lb) and not (fa and fb):
        return None

    def direct(fa, la, fb, lb):
        ls = _jw(la, lb)
        fs = _jw(fa, fb)
        if fa and fb and (len(fa) == 1 or len(fb) == 1) and fa[0] == fb[0]:
            fs = max(fs or 0, 0.9)  # initial vs full first name
        if ls is None:
            return fs
        if fs is None:
            return ls * 0.8
        return 0.4 * fs + 0.6 * ls

    s = direct(fa, la, fb, lb)
    swapped = direct(fa, la, lb, fb)  # first/last transposed
    return max(s or 0, (swapped or 0) * 0.95)


def _email_score(a, b):
    ea, eb = a["email_std"], b["email_std"]
    if not (ea and eb):
        return None
    return 1.0 if ea == eb else _jw(ea, eb) ** 3


def _phone_score(a, b):
    pa, pb = a["phone_std"], b["phone_std"]
    if not (pa and pb):
        return None
    if pa == pb:
        return 1.0
    if pa[-7:] == pb[-7:]:
        return 0.8
    from rapidfuzz.distance import Levenshtein
    return Levenshtein.normalized_similarity(pa, pb) ** 2


def _addr_score(a, b):
    from rapidfuzz import fuzz
    parts, w = 0.0, 0.0
    if a["street_std"] and b["street_std"]:
        parts += 0.6 * fuzz.token_set_ratio(a["street_std"], b["street_std"]) / 100
        w += 0.6
    if a["zip_std"] and b["zip_std"]:
        parts += 0.25 * (1.0 if a["zip_std"] == b["zip_std"] else 0.0)
        w += 0.25
    if a["city_std"] and b["city_std"]:
        parts += 0.15 * (1.0 if a["city_std"] == b["city_std"] else 0.0)
        w += 0.15
    return parts / w if w else None


def pair_id(ka, kb):
    a, b = sorted([ka, kb])
    return f"{a}~{b}"


def band_for(score):
    if score >= AUTO_MERGE_MIN:
        return "AUTO_MERGE"
    if score >= REVIEW_MIN:
        return "REVIEW"
    return "NO_MATCH"


def score_pair(a, b):
    fields = {"name": _name_score(a, b), "email": _email_score(a, b),
              "phone": _phone_score(a, b), "address": _addr_score(a, b)}
    present = {k: v for k, v in fields.items() if v is not None}
    if not present:
        return None
    wsum = sum(WEIGHTS[k] for k in present)
    total = sum(WEIGHTS[k] * v for k, v in present.items()) / wsum
    rules = []
    name = fields["name"]
    if fields["email"] == 1.0 and (name or 0) >= 0.75:
        total = max(total, 0.95)
        rules.append("EXACT_EMAIL+NAME")
    if fields["phone"] == 1.0 and (name or 0) >= 0.85:
        total = max(total, 0.93)
        rules.append("EXACT_PHONE+NAME")
    if name is not None and name < 0.60:
        total = min(total, 0.74)
        rules.append("NAME_CONFLICT_CAP")
    total = round(total, 4)
    return {
        "pair_id": pair_id(a["src_key"], b["src_key"]),
        "src_key_a": min(a["src_key"], b["src_key"]),
        "src_key_b": max(a["src_key"], b["src_key"]),
        "name_score": None if name is None else round(name, 4),
        "email_score": None if fields["email"] is None else round(fields["email"], 4),
        "phone_score": None if fields["phone"] is None else round(fields["phone"], 4),
        "address_score": None if fields["address"] is None else round(fields["address"], 4),
        "total_score": total, "band": band_for(total),
        "rules_fired": ",".join(rules),
    }


def match_records(records):
    """records: standardised dicts. Returns (pair_rows, blocking_stats)."""
    cand, stats = block_pairs(records)
    rows = []
    for i, j in sorted(cand):
        s = score_pair(records[i], records[j])
        if s and s["total_score"] >= KEEP_MIN:
            rows.append(s)
    stats["stored_pairs"] = len(rows)
    stats["pair_reduction_x"] = round(stats["all_pairs"] / max(stats["candidate_pairs"], 1), 1)
    return rows, stats


def fallback_explanation(p):
    """Deterministic explanation used when the LLM call fails or is disabled."""
    bits = []
    for k in ("name", "email", "phone", "address"):
        v = p.get(f"{k}_score")
        if v is None:
            bits.append(f"{k}: not comparable (missing)")
        else:
            bits.append(f"{k}: {v:.2f}")
    rec = {"AUTO_MERGE": "merge", "REVIEW": "review", "NO_MATCH": "reject"}[p["band"]]
    rules = f" Rules fired: {p['rules_fired']}." if p.get("rules_fired") else ""
    return (f"Overall similarity {p['total_score']:.2f} ({'; '.join(bits)}).{rules} "
            f"Recommended action: {rec}.")


# ------------------------------------------------------------- clustering
def cluster(src_keys, accepted_pairs, cannot_links=()):
    """Union-find honouring cannot-link constraints.
    accepted_pairs: (key_a, key_b) or (key_a, key_b, priority). Strongest evidence is merged first;
    an edge is skipped if it would put a cannot-link pair into the same cluster (so rejecting one
    pair splits a cluster even when the records are also linked through other pairs).
    Returns {src_key: cluster_id}; cluster_id is stable per smallest member."""
    parent = {k: k for k in src_keys}
    members = {k: {k} for k in src_keys}
    cl = defaultdict(set)
    for x, y in cannot_links:
        cl[x].add(y)
        cl[y].add(x)

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    edges = sorted(((e[0], e[1], e[2] if len(e) > 2 else 0.0) for e in accepted_pairs),
                   key=lambda e: -e[2])
    for a, b, _ in edges:
        if a not in parent or b not in parent:
            continue
        ra, rb = find(a), find(b)
        if ra == rb:
            continue
        if any(cl[x] & members[rb] for x in members[ra] if x in cl):
            continue  # would join two records a steward said are different
        lo, hi = min(ra, rb), max(ra, rb)
        parent[hi] = lo
        members[lo] |= members.pop(hi)
    return {k: "G-" + hashlib.sha1(find(k).encode()).hexdigest()[:8].upper() for k in src_keys}


# ----------------------------------------------------------- survivorship
def _title(s):
    return s.title() if s else s


def build_golden(cluster_id, members):
    """members: list of dicts with std fields + source_system + updated_at.
    Returns (golden_row, lineage_rows)."""
    def trust(m):
        return SOURCE_TRUST.get(m["source_system"], 0)

    lineage = []

    def add(attr, value, chosen, rule, alt_field):
        lineage.append({
            "golden_id": cluster_id, "attribute": attr, "value": value,
            "chosen_src_key": chosen["src_key"] if chosen else None,
            "chosen_source_system": chosen["source_system"] if chosen else None,
            "rule": rule,
            "alternatives": json.dumps([
                {"src_key": m["src_key"], "value": m.get(alt_field)}
                for m in members if m.get(alt_field)]),
        })

    golden = {"golden_id": cluster_id, "member_count": len(members),
              "source_systems": ",".join(sorted({m["source_system"] for m in members})),
              "member_src_keys": ",".join(sorted(m["src_key"] for m in members))}

    # names: highest-trust source that has the value
    for attr, fld in (("first_name", "first_std"), ("last_name", "last_std")):
        cands = sorted([m for m in members if m.get(fld)], key=lambda m: -trust(m))
        ch = cands[0] if cands else None
        golden[attr] = _title(ch[fld]) if ch else None
        add(attr, golden[attr], ch, "source_trust", fld)

    # email: majority vote, ties broken by trust
    votes = defaultdict(list)
    for m in members:
        if m.get("email_std"):
            votes[m["email_std"]].append(m)
    if votes:
        val, ms = max(votes.items(), key=lambda kv: (len(kv[1]), max(trust(m) for m in kv[1])))
        ch = max(ms, key=trust)
        golden["email"] = val
        add("email", val, ch, "majority_vote", "email_std")
    else:
        golden["email"] = None
        add("email", None, None, "majority_vote", "email_std")

    # phone: most recent record that has one
    cands = sorted([m for m in members if m.get("phone_std")],
                   key=lambda m: (str(m.get("updated_at") or ""), trust(m)), reverse=True)
    ch = cands[0] if cands else None
    golden["phone"] = ch["phone_std"] if ch else None
    add("phone", golden["phone"], ch, "most_recent", "phone_std")

    # address block: most complete record (street + zip + city), keep together
    def completeness(m):
        return (sum(bool(m.get(k)) for k in ("street_std", "zip_std", "city_std")),
                len(m.get("street_std") or ""), trust(m))
    cands = sorted([m for m in members if m.get("street_std") or m.get("zip_std")],
                   key=completeness, reverse=True)
    ch = cands[0] if cands else None
    for attr, fld in (("street", "street_std"), ("city", "city_std"), ("zip", "zip_std")):
        v = ch.get(fld) if ch else None
        golden[attr] = _title(v) if attr != "zip" else v
        add(attr, golden[attr], ch, "most_complete", fld)
    return golden, lineage


def build_all_golden(std_records, accepted_pairs, cannot_links=()):
    """Cluster, then build one golden record + lineage per cluster."""
    by_key = {r["src_key"]: r for r in std_records}
    cmap = cluster(list(by_key), accepted_pairs, cannot_links)
    groups = defaultdict(list)
    for k, cid in cmap.items():
        groups[cid].append(by_key[k])
    goldens, lineage = [], []
    for cid, members in sorted(groups.items()):
        g, l = build_golden(cid, members)
        goldens.append(g)
        lineage.extend(l)
    return goldens, lineage, cmap


# --------------------------------------------------------------- decisions
def _ts(v):
    """Comparable timestamp string whether it came from a datetime, the SQL connector or the REST API."""
    t = v.isoformat() if hasattr(v, "isoformat") else str(v)
    return t.replace(" ", "T").replace("Z", "+00:00")


def latest_decisions(decisions):
    latest = {}
    for d in sorted(decisions, key=lambda d: _ts(d["decided_at"])):
        latest[d["pair_id"]] = d
    return latest


def accepted_pairs(pairs, decisions):
    """Edges to merge, as (key_a, key_b, priority). The latest steward decision wins; with none,
    AUTO_MERGE pairs are accepted. Approved pairs outrank automatic ones."""
    latest = latest_decisions(decisions)
    out = []
    for p in pairs:
        dec = (latest.get(p["pair_id"]) or {}).get("decision")
        score = float(p.get("total_score") or 0)
        if dec == "APPROVE":
            out.append((p["src_key_a"], p["src_key_b"], 2.0 + score))
        elif dec is None and p["band"] == "AUTO_MERGE":
            out.append((p["src_key_a"], p["src_key_b"], score))
    return out


def cannot_links(pairs, decisions):
    """Pairs a steward rejected: these records must never share a golden record."""
    latest = latest_decisions(decisions)
    return [(p["src_key_a"], p["src_key_b"]) for p in pairs
            if (latest.get(p["pair_id"]) or {}).get("decision") == "REJECT"]
