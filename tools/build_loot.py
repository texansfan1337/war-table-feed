#!/usr/bin/env python3
"""Turn the party loot Google Doc (plain-text export) into loot.json for the board.

Usage: python3 -I tools/build_loot.py DOC.txt loot.json

One item per line. Optional headings ("Magic items:") put the lines under them
in that category; lines with no heading are sorted by keyword. A line naming
platinum/gold/silver/copper amounts is read as the party purse.
"""
import json, re, sys
from datetime import datetime, timezone

CATS = [
    ("stone", "Magistone"),
    ("magic", "Magic items"),
    ("cons", "Potions & consumables"),
    ("val", "Gems & valuables"),
    ("goods", "Goods, curiosities & papers"),
]
HEADING_ALIASES = {
    "stone": ["magistone", "stone", "stones", "relics"],
    "magic": ["magic", "magic items", "items", "gear", "equipment"],
    "cons": ["potions", "consumables", "potions & consumables", "potions and consumables", "supplies"],
    "val": ["gems", "valuables", "gems & valuables", "gems and valuables", "treasure", "jewelry"],
    "goods": ["goods", "curiosities", "papers", "documents", "favors", "other", "misc", "miscellaneous"],
}
# Checked in order; the first match wins.
RULES = [
    ("goods", r"\bpapers?\b|\bthoughts\b|\bfavou?r\b|\bletter\b|\bnotes?\b|\bjournal\b|\bmap\b"),
    ("cons", r"\bpotion|\bseaweed\b|\bvenom\b|\bpoison\b|\bgunpowder\b|\bliquor\b|\bale\b|\bwine\b|\brations?\b|\bscroll\b|\belixir\b|\boil\b"),
    ("stone", r"magistone|nullstone|bloodshard|bloodstone|spellglass|\bmote\b|crystali?zed dust"),
    ("val", r"\bamethyst|\bruby\b|\bagates?\b|\bpendant\b|\bring\b|\bcoin\b|\bgems?\b|\bpearl\b(?! of)|\bjewel|\bsapphire|\bemerald|\bdiamond|\bopal"),
    ("magic", r"\bwand\b|\brod\b|\bstaff\b|pearl of|\bnecklace\b|\btrident\b|bag of tricks|bag of holding|\bgoggles\b|\beye\b|\bshackles\b|\bgloves\b|\bcloak\b|\bboots\b|\bamulet\b|\bof [a-z]+ command\b"),
]
PARTY = ["Carver", "Jasper", "Hans", "Gustav", "Varsen", "Onotaro"]
COIN = {"platinum": ("pp", 10), "pp": ("pp", 10), "gold": ("gp", 1), "gp": ("gp", 1),
        "silver": ("sp", 0.1), "sp": ("sp", 0.1), "copper": ("cp", 0.01), "cp": ("cp", 0.01)}
NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
UNIT = r"(?:oz|ounces?|lbs?|pounds?|liters?|litres?|l|ml|gallons?|pints?|kg|g)"


def num(s):
    s = s.lower().strip()
    if s in NUM_WORDS:
        return NUM_WORDS[s]
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def fmt(n):
    if n != int(n) and abs(n * 2 - round(n * 2)) < 1e-9:
        return (f"{int(n):,}" if int(n) else "") + "½"
    return f"{n:,.1f}".rstrip("0").rstrip(".") if n != int(n) else f"{int(n):,}"


def purse(line):
    found = re.findall(r"(\d[\d,]*)\s*(platinum|gold|silver|copper|pp|gp|sp|cp)\b", line.lower())
    if len({COIN[u][0] for _, u in found}) < 2:
        return None
    p = {"pp": 0, "gp": 0, "sp": 0, "cp": 0}
    for n, u in found:
        p[COIN[u][0]] += int(n.replace(",", ""))
    return p


def heading(line):
    m = re.fullmatch(r"#*\s*([A-Za-z &]+?)\s*:?\s*", line)
    if not m or not (line.endswith(":") or line.startswith("#")):
        return None
    key = m.group(1).lower().strip()
    for cat, names in HEADING_ALIASES.items():
        if key in names:
            return cat
    return None


def split_items(line):
    """'rock, gloves of x' is two items; 'hides,' or 'magistone - 40 charges, of which' is one."""
    line = line.strip().rstrip(",").strip()
    if " - " in line or "(" in line or re.search(r"\d", line):
        return [line]
    parts = [p.strip() for p in line.split(",") if p.strip()]
    return parts if len(parts) > 1 and all(len(p.split()) <= 6 for p in parts) else [line]


def parse_item(text):
    note_bits, holder = [], None
    # Notes in parentheses
    out, depth, buf = [], 0, ""
    for ch in text:
        if ch == "(":
            if depth:
                buf += ch
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
            if depth:
                buf += ch
            else:
                note_bits.append(buf.strip())
                buf = ""
        elif depth:
            buf += ch
        else:
            out.append(ch)
    text = re.sub(r"\s+", " ", "".join(out)).strip()
    # "Name - note"
    if re.search(r"\s[-–—]\s", text):
        head, rest = re.split(r"\s[-–—]\s", text, maxsplit=1)
        if head.strip() in PARTY:
            holder, text = head.strip(), rest.strip()
            if "," in text:
                text, more = text.split(",", 1)
                note_bits.insert(0, more.strip())
        else:
            text = head.strip()
            note_bits.insert(0, rest.strip())
    notes = "; ".join(b for b in note_bits if b)

    # Value
    value, unknown = None, False
    per = False
    m = re.search(r"\bworth\s+(\?|\d[\d,]*)\s*(?:gold|gp|g)?\s*(apiece|a piece|each)?", text, re.I)
    if m:
        if m.group(1) == "?":
            unknown = True
        else:
            value, per = num(m.group(1)), bool(m.group(2))
            if per:
                note_bits.insert(0, f"{fmt(value)} gp apiece")
                notes = "; ".join(b for b in note_bits if b)
        text = (text[:m.start()] + text[m.end():]).strip()
    else:
        m = re.search(r"\bworth\s+(\d[\d,]*)\s*(?:gold|gp|g)\b\s*(apiece|a piece|each)?", notes, re.I)
        if m:
            value, per = num(m.group(1)), bool(m.group(2))
            notes = re.sub(r"\s*;?\s*worth\s+\d[\d,]*\s*(?:gold|gp|g)\b\s*(apiece|a piece|each)?", "", notes, flags=re.I).strip("; ")
            if per:
                notes = (f"{fmt(value)} gp apiece; " + notes).strip("; ")
    m = re.match(r"(\d[\d,]*)\s*(?:gp|gold)\s+", text, re.I)
    if m and value is None:
        value = num(m.group(1))
        text = text[m.end():]

    # Quantity
    qty, count = None, 1
    m = re.match(r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten)(\s+and\s+a\s+half)?\s+", text, re.I)
    if m and num(m.group(1)) is not None:
        count = num(m.group(1)) + (0.5 if m.group(2) else 0)
        rest = text[m.end():]
        u = re.match(rf"(\d+\s*{UNIT})\s+(barrels?|kegs?|bags?|sacks?|jars?|bottles?)\s+of\s+", rest, re.I)
        if u:
            qty = f"{fmt(count)} × {u.group(1).replace(' ', '')} {u.group(2).lower()}"
            rest = rest[u.end():]
        else:
            u = re.match(rf"({UNIT})\.?\s+(?:of\s+)?", rest, re.I)
            if u:
                qty = f"{fmt(count)} {u.group(1).lower()}"
                rest = rest[u.end():]
            else:
                u = re.match(r"(pieces?|spools?|portions?|bundles?|vials?|flasks?|bars?|sets?|pairs?)\s+of\s+", rest, re.I)
                qty = f"{fmt(count)} {u.group(1).lower()}" if u and u.group(1).lower().startswith(("spool", "vial", "flask", "bundle", "pair", "set")) else fmt(count)
                if u:
                    rest = rest[u.end():]
        text = rest
    else:
        m = re.match(rf"(\d+(?:\.\d+)?)\s*({UNIT})\s+", text, re.I)
        if m:
            count, qty = num(m.group(1)), f"{fmt(num(m.group(1)))} {m.group(2).lower()}"
            text = text[m.end():]
        else:
            m = re.match(r"(large|small|many|several)\s+(?:portions?\s+)?of\s+", text, re.I)
            if m:
                qty = m.group(1).capitalize()
                text = text[m.end():]
    if qty is None:
        c = re.match(r"(\d+)\s+charges?\b", notes)
        if c:
            qty = f"{c.group(1)} charges"
            notes = notes[c.end():].lstrip(", ;")
        else:
            qty = "1"
    if holder:
        notes = (f"Carried by {holder}; " + notes).strip("; ")

    if value is not None and per:
        value *= count
    text = re.sub(r"\s+", " ", text).strip(" ,;")
    if ", " in text:
        text, extra = text.split(", ", 1)
        notes = "; ".join(b for b in [extra[:1].upper() + extra[1:], notes] if b)
    name = text[:1].upper() + text[1:]
    notes = notes[:1].upper() + notes[1:] if notes else ""
    return {"name": name, "qty": qty, "value": value, "note": notes}


def categorize(name, note):
    s = f"{name} {note}".lower()
    for cat, rx in RULES:
        if re.search(rx, name.lower()):
            return cat
    for cat, rx in RULES:
        if re.search(rx, s):
            return cat
    return "goods"


def build(text):
    text = text.replace("\ufeff", "").replace("\r", "")
    coins, items, cat = {"pp": 0, "gp": 0, "sp": 0, "cp": 0}, [], None
    for raw in text.split("\n"):
        line = raw.strip().replace("\u2019", "'")
        if not line:
            continue
        h = heading(line)
        if h:
            cat = h
            continue
        p = purse(line)
        if p:
            for k in coins:
                coins[k] += p[k]
            continue
        for part in split_items(line):
            it = parse_item(part)
            if it["name"]:
                it["cat"] = cat or categorize(it["name"], it["note"])
                items.append(it)
    gp = round(coins["pp"] * 10 + coins["gp"] + coins["sp"] / 10 + coins["cp"] / 100, 2)
    known = round(sum(i["value"] for i in items if i["value"]), 2)
    return {
        "source": "Song of Sundering Party Loot List",
        "synced": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "coins": coins, "purseGp": gp, "knownGoodsGp": known,
        "categories": [{"id": c, "name": n} for c, n in CATS],
        "items": items,
    }


def main():
    src, out = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as f:
        data = build(f.read())
    if not data["items"] and not any(data["coins"].values()):
        sys.exit("The doc came back empty; loot.json left as it was.")
    try:
        with open(out, encoding="utf-8") as f:
            old = json.load(f)
        if {k: v for k, v in old.items() if k != "synced"} == {k: v for k, v in data.items() if k != "synced"}:
            print("NO CHANGE")
            return
    except (OSError, ValueError):
        pass
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"Wrote {out}: {len(data['items'])} items, purse {data['purseGp']} gp")


if __name__ == "__main__":
    main()
