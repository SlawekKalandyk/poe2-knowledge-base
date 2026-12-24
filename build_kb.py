"""Generate a Claude-friendly Markdown knowledge base for Path of Exile 2.

Usage:  python build_kb.py
        (after `node ../tools/export_game_data.mjs` and/or `git -C ../pob2 pull`)

Reads   ../game-data/   game tables, stat description files and single game files (passive tree graph, item type
                        files, Character.ot) exported from the Steam install
        ../pob2/src/    Path of Building PoE2: which gems are live (Gems.lua) and uniques (Data/Uniques), the two
                        things the game data doesn't settle
Rewrites every generated folder below. Never touches CLAUDE.md, README.md, builds/ or this script.
"""
import difflib
import json
import math
import re
import shutil
import struct
import subprocess
from collections import Counter, defaultdict, deque
from functools import cache
from pathlib import Path

KB = Path(__file__).resolve().parent
ROOT = KB.parent
TABLES = ROOT / "game-data" / "tables"
POB = ROOT / "pob2" / "src"
STAT_DESC = ROOT / "game-data" / "StatDescriptions"
GAME_FILES = ROOT / "game-data" / "files"  # single game files the exporter copies (passive tree graph, Character.ot)
GENERATED = ["classes", "ascendancies", "passives", "skills", "supports", "items", "mods", "world", "monsters", "mechanics", "SOURCE.md"]
MAX_GEM_LEVEL = 20  # levels shown in skill tables; the data goes to 40 (reachable only with +levels)


@cache
def table(name):
    return json.loads((TABLES / f"{name}.json").read_text("utf-8"))


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def clean(text):
    """Game markup to plain text: [Id|Shown] -> Shown, [Term] -> Term, <tag>{x} -> x."""
    if not text:
        return ""
    text = re.sub(r"<<[^>]*>>|[-]", "", text)  # markup tags, private-use icon glyphs
    text = re.sub(r"<[^>{}]*>\{([^}]*)\}", r"\1", text)
    text = re.sub(r"\[([^\]|]*)\|([^\]]*)\]", r"\2", text)
    text = re.sub(r"\[([^\]]*)\]", r"\1", text)
    return text.replace("\r", "").replace("\\n", "\n").strip()


def no_placeholder(name):
    """Names filled in at runtime ("Spectre: {0}", "Command: {0}") -> "Spectre", "Command"."""
    return re.sub(r":?\s*\{\d\}", "", name)


def quote(text):
    return "\n".join("> " + line for line in clean(text).split("\n"))


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def write(rel, text):
    path = KB / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(re.sub(r"\n{3,}", "\n\n", text).rstrip() + "\n", "utf-8")


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


# ---------------------------------------------------------------- stat descriptions (port of PoB2 StatDescriber)

def stat_desc_name(rel):
    """Path below Data/StatDescriptions without .csd -> scope name: skill-specific files are flattened the way
    Path of Building names them (specific_skill_stat_descriptions/arc/statset_0 -> arc_statset_0)."""
    return rel.replace("\\", "/").lower().removeprefix("specific_skill_stat_descriptions/").replace("/", "_")


@cache
def stat_desc_files():
    return {stat_desc_name(p.relative_to(STAT_DESC).with_suffix("").as_posix()): p for p in STAT_DESC.rglob("*.csd")}


def _round(x, dp=0):
    return math.floor(x * 10 ** dp + 0.5) / 10 ** dp


def _floor(x, dp=0):
    return math.floor(x * 10 ** dp) / 10 ** dp


# name -> (transform, format); format None = keep "d"
SPECIALS = {
    "negate": (lambda x: -x, None),
    "invert_chance": (lambda x: 100 - x, None),
    "negate_and_double": (lambda x: -2 * x, None),
    "divide_by_two_0dp": (lambda x: _round(x / 2), None),
    "divide_by_three": (lambda x: x / 3, "g"),
    "divide_by_four": (lambda x: x / 4, "g"),
    "divide_by_five": (lambda x: x / 5, "g"),
    "divide_by_six": (lambda x: x / 6, "g"),
    "divide_by_ten_0dp": (lambda x: _round(x / 10), None),
    "divide_by_ten_1dp": (lambda x: _round(x / 10, 1), "g"),
    "divide_by_ten_1dp_if_required": (lambda x: _round(x / 10, 1), "g"),
    "divide_by_twelve": (lambda x: x / 12, "g"),
    "divide_by_fifteen_0dp": (lambda x: _round(x / 15), None),
    "divide_by_twenty": (lambda x: x / 20, "g"),
    "divide_by_twenty_then_double_0dp": (lambda x: _round(x / 20) * 2, None),
    "divide_by_fifty": (lambda x: x / 50, "g"),
    "divide_by_one_hundred": (lambda x: x / 100, "g"),
    "divide_by_one_hundred_0dp": (lambda x: _round(x / 100), "g"),
    "divide_by_one_hundred_1dp": (lambda x: _round(x / 100, 1), "g"),
    "divide_by_one_hundred_2dp": (lambda x: _round(x / 100, 2), "g"),
    "divide_by_one_hundred_2dp_if_required": (lambda x: _round(x / 100, 2), "g"),
    "divide_by_one_hundred_and_negate": (lambda x: -x / 100, "g"),
    "divide_by_one_thousand": (lambda x: x / 1000, "g"),
    "divide_by_ten_thousand_1dp": (lambda x: _round(x / 10000, 1), "g"),
    "per_minute_to_per_second": (lambda x: _floor(x / 60, 1), "g"),
    "per_minute_to_per_second_0dp": (lambda x: _round(x / 60), None),
    "per_minute_to_per_second_1dp": (lambda x: _round(x / 60, 1), "g"),
    "per_minute_to_per_second_2dp": (lambda x: _round(x / 60, 2), "g"),
    "per_minute_to_per_second_2dp_if_required": (lambda x: _round(x / 60, 2), "g"),
    "milliseconds_to_seconds": (lambda x: x / 1000, "g"),
    "milliseconds_to_seconds_halved": (lambda x: x / 2000, "g"),
    "milliseconds_to_seconds_0dp": (lambda x: _round(x / 1000), None),
    "milliseconds_to_seconds_1dp": (lambda x: _round(x / 1000, 1), "g"),
    "milliseconds_to_seconds_2dp": (lambda x: _round(x / 1000, 2), "g"),
    "milliseconds_to_seconds_2dp_if_required": (lambda x: _round(x / 1000, 2), "g"),
    "deciseconds_to_seconds": (lambda x: x / 10, ".2f"),
    # Seconds per full turn: Blade Vortex's description prints 360 degrees/second as "orbit you once per second".
    "degrees_per_second_to_degrees_2dp_if_required": (lambda x: _round(360 / x, 2) if x else 0, "g"),
    "30%_of_value": (lambda x: x * 0.3, None),
    "60%_of_value": (lambda x: x * 0.6, None),
    "one_hundred_divide_by_value": (lambda x: _round(100 / x, 2) if x else 0, "g"),
    "multiplicative_damage_modifier": (lambda x: 100 + x, None),
    "multiplicative_permyriad_damage_modifier": (lambda x: 100 + x / 100, "g"),
    "times_one_point_five": (lambda x: x * 1.5, None),
    "double": (lambda x: x * 2, None),
    "multiply_by_four": (lambda x: x * 4, None),
    "multiply_by_four_and_negate": (lambda x: -x * 4, None),
    "multiply_by_ten": (lambda x: x * 10, None),
    "times_twenty": (lambda x: x * 20, None),
    "multiply_by_one_hundred": (lambda x: x * 100, None),
    "plus_two_hundred": (lambda x: x + 200, None),
    "add_one": (lambda x: x + 1, None),
}
NO_OP_SPECIALS = {"reminderstring", "canonical_line", "canonical_stat"}
unknown_specials = set()
unmapped_classes = set()  # equipment item classes missing from BASE_CLASSES


def fmt_num(v, fmt):
    if fmt == "s":
        return str(v)
    if fmt == "g":
        return f"{v:g}"
    if fmt == ".2f":
        return f"{v:.2f}"
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


class StatDescriber:
    def __init__(self):
        self.scopes = {}

    def has(self, name):
        return self._path(name) is not None

    @staticmethod
    def _path(name):
        """The game's own .csd file for a scope (exported to game-data/StatDescriptions)."""
        return stat_desc_files().get(name)

    def scope_list(self, name):
        if name not in self.scopes:
            path = self._path(name)
            data = csd_load(path)
            parent = data.get("parent")
            self.scopes[name] = [data] + (self.scope_list(parent) if parent else [])
        return self.scopes[name]

    def order(self, stat, scope):
        """Sort key of a stat's description line: parent files first, then position in the file."""
        for depth, sc in enumerate(self.scope_list(scope)):
            if stat in sc:
                return -depth, sc[stat]
        return 1, 0

    def describe(self, stats, scope, quality=False):
        """stats: {stat_id: number or (min, max)} -> [(line, key stat id)]"""
        found = {}
        for s, v in stats.items():
            lo, hi = v if isinstance(v, tuple) else (v, v)
            if lo == 0 and hi == 0:
                continue
            for depth, sc in enumerate(self.scope_list(scope)):
                if s in sc:
                    desc = sc[sc[s]]
                    if desc.get(1):
                        found[desc["stats"][0]] = (depth, sc[s], desc)
                    break
        out = []
        for depth, order, desc in sorted(found.values(), key=lambda d: (-d[0], d[1])):
            vals = []
            for s in desc["stats"]:
                v = stats.get(s, 0)
                lo, hi = v if isinstance(v, tuple) else (v, v)
                vals.append({"min": lo, "max": hi, "fmt": "d"})
            variant = self._match(desc[1], vals, quality)
            if not variant:
                continue
            for i in range(1, 100):
                spec = variant.get(i)
                if spec is None:
                    break
                self._special(vals, spec)
            for line in re.split(r"\\n|\n", self._fill(variant["text"], vals)):
                if line.strip():
                    out.append((line.strip().lstrip("•").strip(), desc["stats"][0]))  # game bullet "•"
        return out

    @staticmethod
    def _match(variants, vals, quality):
        for variant in variants:
            if variant.get("gem_quality") and not quality:
                continue
            ok = True
            for i, (lo, hi) in enumerate(variant.get("limit", [])):
                v = vals[i]["min"] if i < len(vals) else 0
                if lo == "!":
                    if v == hi:
                        ok = False
                        break
                elif (hi != "#" and v > hi) or (lo != "#" and v < lo):
                    ok = False
                    break
            if ok:
                return variant
        return None

    @staticmethod
    def _special(vals, spec):
        k, i = spec.get("k"), spec.get("v", 1) - 1
        if k in NO_OP_SPECIALS or i >= len(vals):
            return
        if k == "mod_value_to_item_class":
            classes = table("ItemClasses")
            for end in ("min", "max"):
                vals[i][end] = classes[int(vals[i][end])]["Name"]
            vals[i]["fmt"] = "s"
            return
        if k not in SPECIALS:
            unknown_specials.add(k)
            return
        fn, fmt = SPECIALS[k]
        lo, hi = fn(vals[i]["min"]), fn(vals[i]["max"])
        vals[i]["min"], vals[i]["max"] = min(lo, hi), max(lo, hi)
        if fmt:
            vals[i]["fmt"] = fmt

    @staticmethod
    def _fill(text, vals):
        def one(idx, sign):
            v = vals[idx] if idx < len(vals) else {"min": 0, "max": 0, "fmt": "d"}
            lo, hi, f = v["min"], v["max"], v["fmt"]
            if lo == hi:
                s = fmt_num(lo, f)
                return ("+" + s) if sign == "+" and isinstance(lo, (int, float)) and lo >= 0 else s
            if sign in "+-" and sign:
                return f"-({fmt_num(-lo, f)}-{fmt_num(-hi, f)})" if hi < 0 else f"+({fmt_num(lo, f)}-{fmt_num(hi, f)})"
            return f"({fmt_num(lo, f)}-{fmt_num(hi, f)})"

        text = re.sub(r"\{(\d*)(?::([+-]?)d)?\}", lambda m: one(int(m.group(1) or 0), m.group(2) or ""), text)
        return text.replace("%%", "%")


def csd_load(path):
    """Parse a game stat description file (.csd) into the same shape as PoB2's Lua files.
    Port of PoB2 Export/Scripts/statdesc.lua (English text only)."""
    data, n, cur, english, prepend = {}, 0, None, False, ""
    for raw in Path(path).read_bytes().decode("utf-16").splitlines():
        line, prepend = (prepend + raw).strip(), ""
        if not line:
            continue
        if m := re.match(r'include "Data/StatDescriptions/(.+)\.csd"$', line):
            data["parent"] = stat_desc_name(m.group(1))
        elif m := re.match(r"no_description ([\w+\-%]+)", line):
            n += 1
            data[n], data[m.group(1)], cur = {"stats": [m.group(1)]}, n, None
        elif line.startswith("handed_description") or ("description" in line and "_description" not in line):
            n += 1
            cur, english = {1: []}, True
            data[n] = cur
        elif cur is None:
            continue
        elif "stats" not in cur:
            if m := re.match(r"\d+\s+([\w+\-% ]+)$", line):
                cur["stats"] = m.group(1).split()
                for s in cur["stats"]:
                    data[s] = n
            else:
                prepend = line  # the stat list continues on the next line
        elif line.startswith("lang "):
            english = False
        elif english and "table_only" not in line:
            m = re.match(r'([\d\-#| !]+)\s*(\w*)\s*"(.*?)"\s*(.*)$', line)
            if not m:
                continue
            limits, quality, text, special = m.groups()
            variant = {"text": clean(text), "limit": []}
            for lim in re.findall(r"[!\d\-#|]+", limits):
                if lim == "#":
                    variant["limit"].append(["#", "#"])
                elif re.fullmatch(r"-?\d+", lim):
                    variant["limit"].append([int(lim), int(lim)])
                elif neg := re.fullmatch(r"!(-?\d+)", lim):
                    variant["limit"].append(["!", int(neg.group(1))])
                else:
                    lo, _, hi = lim.partition("|")
                    variant["limit"].append([int(lo) if lo.lstrip("-").isdigit() else lo,
                                             int(hi) if hi.lstrip("-").isdigit() else hi])
            tokens, k = re.findall(r"[\w%]+", special), 0
            while k < len(tokens):
                if tokens[k] == "canonical_line" or k + 1 >= len(tokens):
                    k += 1
                    continue
                v = tokens[k + 1]
                variant[len([x for x in variant if isinstance(x, int)]) + 1] = {
                    "k": tokens[k], "v": int(v) if v.lstrip("-").isdigit() else v}
                k += 2
            if "gem_quality" in quality:
                variant["gem_quality"] = True
            cur[1].append(variant)
    return data


DESCRIBER = StatDescriber()


# ---------------------------------------------------------------- passive tree (game data: PassiveSkills + .psg graph)
# The .psg layout and the node rules follow poe2-toolkit's tree extractor (MIT, github.com/rajtik76/poe2-toolkit),
# which reproduces Path of Building's tree export.

def parse_psg(buf):
    """metadata/passiveskillgraph.psg -> (roots, [(skill id, [connected skill ids])]) in file order."""
    o = 0

    def take(fmt):
        nonlocal o
        vals = struct.unpack_from("<" + fmt, buf, o)
        o += struct.calcsize("<" + fmt)
        return vals if len(vals) > 1 else vals[0]

    _version, _graph_type, orbit_count = take("BBB")
    o += orbit_count  # passives per orbit (geometry only)
    roots = [take("Ii")[0] for _ in range(take("I"))]
    nodes = []
    for _ in range(take("I")):  # groups
        o += 4 + 4 + 4 + 4 + 1  # x, y, flag, unknown, proxy
        for _ in range(take("I")):
            skill, _orbit, _orbit_index, n = take("IIII")
            nodes.append((skill, [take("Ii")[0] for _ in range(n)]))
    assert o == len(buf), f"psg: read {o} of {len(buf)} bytes"
    return roots, nodes


def released_ascendancy(a):
    return bool(a["Name"]) and not a["Name"].startswith("[DNT") and not a["Disabled"]


def passive_stats(row):
    stats_t = table("Stats")
    values = [row[f"Stat{i}Value"] for i in range(1, 8)]
    stats = {}
    for idx, v in zip(row["Stats"], values):
        stats[stats_t[idx]["Id"]] = v
    return [line for line, _ in DESCRIBER.describe(stats, "passive_skill_stat_descriptions")]


@cache
def tree():
    """The passive tree in the shape the builders use: nodes keyed by skill id (name, stats, connections, flags,
    ascendancyName, classesStart, options for an ascendancy that reuses another's nodes) and the playable classes."""
    rows, chars, ascs = table("PassiveSkills"), table("Characters"), table("Ascendancy")
    gems, bases = table("SkillGems"), table("BaseItemTypes")
    _, graph = parse_psg((GAME_FILES / "metadata" / "passiveskillgraph.psg").read_bytes())
    by_graph_id = {r["PassiveSkillGraphId"]: r for r in rows if r["PassiveSkillGraphId"] is not None}

    def is_mastery(r):
        return r["MasteryGroup"] is not None and not r["Stats"] and not r["IsNotable"] and not r["IsKeystone"]

    def released(r):
        # Free nodes without an icon are quest rewards (1.0's Boons) that GGG's tree export leaves out; a mastery
        # needs no name (1.0 ships an unnamed one).
        if not r or (not r["Name"] and not is_mastery(r)) or (r["Name"] or "").startswith("[DNT") \
                or (r["IsFree"] and not r["Icon_DDSFile"]):
            return False
        return r["Ascendancy"] is None or released_ascendancy(ascs[r["Ascendancy"]])

    live = {skill for skill, _ in graph if released(by_graph_id.get(skill))}
    # 1.0 variant nodes: the node's VariantType lists its picks, in game order. Generic attribute nodes carry one
    # too but keep their own Str/Dex/Int choice.
    variants = defaultdict(list)
    for v in table("PassiveSkillVariants"):
        r = rows[v["Variant"]] if v["Variant"] is not None else None
        if v["Type"] is not None and r and r["PassiveSkillGraphId"] is not None and released(r):
            variants[v["Type"]].append(r)
    recipes = {}
    results, items = table("BlightCraftingResults"), table("BlightCraftingItems")
    for rec in table("BlightCraftingRecipes"):
        res = results[rec["BlightCraftingResult"]] if rec["BlightCraftingResult"] is not None else None
        if res and res["PassiveSkill"] is not None:
            recipes[res["PassiveSkill"]] = [clean(items[i]["NameShort"]) for i in rec["BlightCraftingItems"]]

    def node_stats(r):
        lines = passive_stats(r)
        if r["GrantedSkill"] is not None:
            name = bases[gems[r["GrantedSkill"]]["BaseItemType"]]["Name"]
            if name:
                lines.append(f"Grants Skill: {name}")
        if r.get("GrantedItem") is not None and bases[r["GrantedItem"]]["Name"]:  # column named by the exporter
            lines.append(f"Grants Item: {bases[r['GrantedItem']]['Name']}")
        if r["SkillPointsGranted"]:
            n = r["SkillPointsGranted"]
            lines.append(f"Grants {n} Passive Skill Point{'s' if n != 1 else ''}")
        if r["WeaponPointsGranted"]:
            lines.append(f"{r['WeaponPointsGranted']} Passive Skill Points become Weapon Set Skill Points")
        return lines

    nodes = {}
    for skill, conns in graph:
        if skill not in live:
            continue
        r = by_graph_id[skill]
        asc = ascs[r["Ascendancy"]] if r["Ascendancy"] is not None else None
        mastery = is_mastery(r)
        n = {"skill": skill, "stringId": r["Id"], "stats": node_stats(r),
             "name": asc["Name"] if r["IsAscendancyStartingNode"] and asc else clean(r["Name"]),
             "connections": [{"id": c} for c in conns if c in live]}
        flags = {"isNotable": r["IsNotable"], "isKeystone": r["IsKeystone"], "isOnlyImage": mastery,
                 "isJewelSocket": r["IsJewelSocket"] and not (r["IsKeystone"] or r["IsNotable"] or mastery),
                 "isAscendancyStart": r["IsAscendancyStartingNode"], "isMultipleChoice": r["IsMultipleChoice"],
                 "isMultipleChoiceOption": r["IsMultipleChoiceOption"], "isFreeAllocate": r["IsFree"],
                 "isAttribute": r["IsAttribute"]}
        n.update({k: True for k, v in flags.items() if v})
        if r["IsJewelSocket"] and r["IsAnointmentOnly"]:
            n.update(sinister=True, noRadius=True)
        if asc:
            n["ascendancyName"] = asc["Name"]
        starts = [chars[i]["Name"] for i in r["Characters"] or []]
        if starts:
            n["classesStart"] = starts
        if clean(r["FlavourText"]):
            n["flavourText"] = clean(r["FlavourText"])
        if r["_index"] in recipes:
            n["recipe"] = recipes[r["_index"]]
        if r["VariantType"] is not None and not r["IsAttribute"] and variants[r["VariantType"]]:
            n["variants"] = [{"name": clean(v["Name"]), "stats": node_stats(v)} for v in variants[r["VariantType"]]]
        unlock = [rows[i]["PassiveSkillGraphId"] for i in r["UnlockedBy"] or []]
        if unlock:
            n["unlockConstraint"] = {"nodes": unlock}
            if r["VisibleForAscendancy"] is not None:
                n["unlockConstraint"]["ascendancy"] = ascs[r["VisibleForAscendancy"]]["Name"]
        nodes[skill] = n

    # An ascendancy built on another (Abyssal Lich on Lich) reuses its nodes, swapping some for its own.
    swaps = defaultdict(dict)
    for o in table("AscendancyPassiveSkillOverrides"):
        swaps[o["AscendancyToOverrideFor"]][rows[o["SkillToOverride"]]["PassiveSkillGraphId"]] = rows[o["Override"]]
    for i, a in enumerate(ascs):
        if a["BaseAscendancy"] is None or not released_ascendancy(a):
            continue
        base_name = ascs[a["BaseAscendancy"]]["Name"]
        for skill, n in nodes.items():
            if n.get("ascendancyName") != base_name:
                continue
            opt = {"ascendancyName": a["Name"]}
            if skill in swaps[i]:
                r = swaps[i][skill]
                opt.update(name=clean(r["Name"]), stats=node_stats(r))
            n.setdefault("options", {})[a["Name"]] = opt

    classes = []
    for ci, c in enumerate(chars):
        own = [a for a in ascs if a["Character"] == ci and released_ascendancy(a)]
        if own:
            classes.append({"name": c["Name"], "base_str": c["BaseStrength"], "base_dex": c["BaseDexterity"],
                            "base_int": c["BaseIntelligence"], "ascendancies": [{"id": a["Id"], "name": a["Name"]}
                                                                                for a in own]})
    return {"nodes": nodes, "classes": classes}


def tree_nodes():
    return dict(tree()["nodes"])


def tree_graph(nodes):
    adj = defaultdict(set)
    for nid, n in nodes.items():
        for c in n.get("connections", []):
            if c["id"] in nodes:
                adj[nid].add(c["id"])
                adj[c["id"]].add(nid)
    return adj


def nearest_starts(nodes, adj):
    """node id -> (distance, 'Class/Class') to the closest class start, main tree only."""
    main = {nid for nid, n in nodes.items() if not n.get("ascendancyName") and not n.get("isOnlyImage")}
    best = {}
    for sid, s in nodes.items():
        if not s.get("classesStart"):
            continue
        playable = {c["name"] for c in tree()["classes"]}
        label = "/".join(c for c in s["classesStart"] if c in playable) or "/".join(s["classesStart"])
        dist = {sid: 0}
        queue = deque([sid])
        while queue:
            cur = queue.popleft()
            for nxt in adj[cur]:
                if nxt in main and nxt not in dist:
                    dist[nxt] = dist[cur] + 1
                    queue.append(nxt)
        for nid, d in dist.items():
            if nid not in best or d < best[nid][0]:
                best[nid] = (d, label)
            elif d == best[nid][0] and label not in best[nid][1].split(", "):
                best[nid] = (d, ", ".join(sorted(best[nid][1].split(", ") + [label])))
    return best


GRANTS_SKILL = re.compile(r"(Grants? Skill: (?:Level \S+ )?)(.+)")  # group 2 = skill name


# ---------------------------------------------------------------- gems (game data; live list from PoB2 Gems.lua)

def live_gem_ids():
    return set(re.findall(r'gameId = "([^"]+)"', (POB / "Data" / "Gems.lua").read_text("utf-8")))


def skill_types_expr(type_ids):
    """Skill-type lists are RPN with AND/OR/NOT; items left on the stack are OR-ed."""
    names = table("ActiveSkillType")
    stack = []
    for t in type_ids:
        name = names[t]["Id"]
        if name in ("AND", "OR") and len(stack) >= 2:
            b, a = stack.pop(), stack.pop()
            stack.append(f"({a} {name.lower()} {b})" if name == "OR" else f"{a} + {b}")
        elif name == "NOT" and stack:
            stack.append(f"not {stack.pop()}")
        else:
            stack.append(name)
    return " or ".join(s.removeprefix("(").removesuffix(")") if len(stack) == 1 else s for s in stack)


@cache
def per_level_index():
    by_ge = defaultdict(dict)
    for r in table("GrantedEffectsPerLevel"):
        by_ge[r["GrantedEffect"]][r["Level"]] = r
    by_set = defaultdict(lambda: defaultdict(list))
    for r in table("GrantedEffectStatSetsPerLevel"):
        by_set[r["StatSet"]][r["GemLevel"]].append(r)
    req = {(r["ItemExperienceType"], r["ItemCurrentLevel"]): r["Level"] for r in table("ItemExperiencePerLevel")}
    return by_ge, by_set, req


def scope_for(active, index, support):
    if support:
        return "gem_stat_descriptions"
    path = (active or {}).get("StatDescription") or ""
    name = stat_desc_name(path.removeprefix("Data/StatDescriptions/").removesuffix(".csd"))
    if index:
        alt = re.sub(r"statset_\d+$", f"statset_{index}", name)
        if DESCRIBER.has(alt):
            return alt
    return name if name and DESCRIBER.has(name) else "skill_stat_descriptions"


def stat_set_stats(ss, row):
    stats_t = table("Stats")
    out = {stats_t[s]["Id"]: v for s, v in zip(ss["ConstantStats"], ss["ConstantStatsValues"])}
    out.update({stats_t[s]["Id"]: 1 for s in ss["ImplicitStats"]})
    if row:
        out.update({stats_t[s]["Id"]: v for s, v in zip(row["FloatStats"], row["BaseResolvedValues"])})
        out.update({stats_t[s]["Id"]: v for s, v in zip(row["AdditionalStats"], row["AdditionalStatsValues"])})
        out.update({stats_t[s]["Id"]: 1 for s in row["AdditionalFlags"]})
    return out


NUM = re.compile(r"\d+(?:\.\d+)?")


def level_lines(ge_idx, ge, active, support, levels):
    """Per stat set: (label, constant lines, varying columns {template: {level: numbers}}, crit by level)."""
    _, by_set, _ = per_level_index()
    sets = [ge["StatSet"]] + ge["AdditionalStatSets"]
    out = []
    for k, ss_idx in enumerate(s for s in sets if s is not None):
        ss = table("GrantedEffectStatSets")[ss_idx]
        scope = scope_for(active, k, support)
        per_level, crit, damage = {}, {}, {}
        for lvl in levels:
            rows = by_set[ss_idx].get(lvl, [])
            row = next((r for r in rows if ge_idx in r["GrantedEffects"]), rows[0] if rows else None)
            per_level[lvl] = DESCRIBER.describe(stat_set_stats(ss, row), scope)
            if row:
                c = row["SpellCritChance"] or row["AttackCritChance"]
                if c > 0:  # negative values (-200) appear on secondary stat sets; PoB2 ignores them
                    crit[lvl] = f"{c / 100:g}%"
                damage[lvl] = f"{100 + row['BaseMultiplier'] / 100:g}% of base"
        order, cols = [], defaultdict(dict)
        for lvl, lines in per_level.items():
            for line, key in lines:
                col = (key, NUM.sub("#", line))
                if col not in cols:
                    order.append(col)
                cols[col][lvl] = (line, " / ".join(NUM.findall(line)))
        constant, varying = [], []
        for col in order:
            vals = cols[col]
            if len(vals) == len(levels) and len({v[0] for v in vals.values()}) == 1:
                constant.append(next(iter(vals.values()))[0])
            else:
                varying.append((col[1], {lvl: v[1] for lvl, v in vals.items()}))
        label = table("GrantedEffectLabels")[ss["Label"]] if ss["Label"] is not None else None
        label = clean(label["Text"]) if label and label["Id"] not in ("Hidden", "Shown") else None
        extras = {"Critical hit chance": crit}
        if any(v != "100% of base" for v in damage.values()):
            extras["Attack damage"] = damage
        out.append((label if k else None, constant, varying, extras))
    return out


def cost_text(ge, row):
    types = table("CostTypes")
    parts = []
    for t, amount in zip(ge["CostTypes"], row["CostAmounts"] if row else []):
        ct = types[t]
        v = amount / (ct["Divisor"] or 1)  # per-minute types have Divisor 60, which already gives per second
        parts.append((ct["FormatText"] or "{0} " + ct["Id"]).replace("{0}", fmt_num(_round(v, 2), "g")))
    return ", ".join(parts)


def gem_record(gem, live):
    base = table("BaseItemTypes")[gem["BaseItemType"]]
    effect = table("GemEffects")[gem["GemEffects"][0]]
    ge_idx = effect["GrantedEffect"]
    ge = table("GrantedEffects")[ge_idx]
    active = table("ActiveSkills")[ge["ActiveSkill"]] if ge["ActiveSkill"] is not None else None
    tags = [clean(table("GemTags")[t]["Name"]) for t in effect["GemTags"]]  # unnamed tags are hidden in-game
    attrs = [f"{a} {gem[f'{a}RequirementPercent']}%" for a in ("Strength", "Dexterity", "Intelligence")
             if gem[f"{a}RequirementPercent"]]
    return {
        "gem": gem, "name": no_placeholder(base["Name"]), "id": base["Id"], "effect": effect, "ge_idx": ge_idx, "ge": ge,
        "active": active, "support": ge["IsSupport"], "tags": [t for t in tags if t],
        "attrs": ", ".join(attrs) or "none", "tier": gem["CraftingLevel"] or None,
    }


def assign_slugs(records):
    """Same-name gems in one folder get the gem's item id as suffix (Metadata/.../SkillGemFoo -> Foo)."""
    by_slug = defaultdict(list)
    for r in records:
        by_slug[(r["support"], slug(r["name"]))].append(r)
    for (_, s), group in by_slug.items():
        for r in group:
            tag = re.sub(r"^(SkillGem|SupportGem)", "", r["id"].split("/")[-1])
            r["slug"] = s if len(group) == 1 else f"{s}-{slug(tag)}"
            r["title"] = r["name"] if len(group) == 1 else f"{r['name']} ({tag})"


def gem_page(r, granted_by):
    gem, ge, active = r["gem"], r["ge"], r["active"]
    kind = "Support gem" if r["support"] else "Skill gem" if r["tier"] else "Granted skill"
    lines = [f"# {r['title']}", ""]
    facts = [kind]
    if r["tier"]:
        facts.append(f"Tier {r['tier']}")
    facts.append(f"Attributes: {r['attrs']}")
    lines.append(" · ".join(facts))
    if r["tags"]:
        lines.append(f"Tags: {', '.join(r['tags'])}")
    if active and active["WeaponRequirements"] is not None:
        lines.append(f"Weapon: {table('ActiveSkillWeaponRequirement')[active['WeaponRequirements']]['Id']}")
    if r["support"]:
        sg = r.get("support_row")
        if sg:
            if sg["IsLineage"]:
                lines.append("Lineage support")
            if sg["Family"]:
                fams = [table("SupportGemFamily")[f]["Text"] for f in sg["Family"]]
                lines.append(f"Support family: {', '.join(fams)}")
        if ge["AllowedActiveSkillTypes"]:
            lines.append(f"Supports skills of type: {skill_types_expr(ge['AllowedActiveSkillTypes'])}")
        if ge["ExcludedActiveSkillTypes"]:
            lines.append(f"Can't support: {skill_types_expr(ge['ExcludedActiveSkillTypes'])}")
        if ge["AddedActiveSkillTypes"]:
            lines.append(f"Adds skill types: {skill_types_expr(ge['AddedActiveSkillTypes'])}")
        if ge["SupportWeaponRestrictions"]:
            wc = table("WieldableClasses")
            names = [table("ItemClasses")[wc[w]["ItemClass"]]["Name"] for w in ge["SupportWeaponRestrictions"]]
            lines.append(f"Only with: {', '.join(names)}")
    if granted_by:
        lines.append("Granted by: " + "; ".join(granted_by))
    elif not r["tier"]:
        lines.append("No tier: not cut from an uncut gem" + ("" if r["support"] else
                     "; no passive, base item or unique grants it by name (sources such as other skills and "
                     "shapeshift forms aren't traced)"))
    lines.append("")
    desc = clean(r["effect"]["SupportText"]) if r["support"] else clean(active["Description"]) if active else ""
    if desc:
        lines += [desc, ""]
    if r["support"] and r.get("support_row") and r["support_row"]["FlavourText"] is not None:
        lines += [quote(table("FlavourText")[r["support_row"]["FlavourText"]]["Text"]), ""]

    lines += effect_body(gem, r["ge_idx"], r["name"], "##")
    for extra in r["effect"]["AdditionalGrantedEffects"]:
        xge = table("GrantedEffects")[extra]
        xact = table("ActiveSkills")[xge["ActiveSkill"]] if xge["ActiveSkill"] is not None else None
        xname = no_placeholder(clean((xact or {}).get("DisplayedName"))) or ("Support effect" if xge["IsSupport"] else xge["Id"])
        lines += [f"## Also grants: {xname}", ""]
        xdesc = clean((xact or {}).get("Description"))
        if xdesc and xdesc != desc:
            lines += [xdesc, ""]
        lines += effect_body(gem, extra, xname, "###")
    return "\n".join(lines)


def effect_body(gem, ge_idx, name, heading):
    """Base line, per-stat-set constant lines and level tables, cost and quality of one granted effect."""
    ge = table("GrantedEffects")[ge_idx]
    active = table("ActiveSkills")[ge["ActiveSkill"]] if ge["ActiveSkill"] is not None else None
    support = ge["IsSupport"]
    by_ge, _, req = per_level_index()
    levels = sorted(l for l in by_ge[ge_idx] if l <= MAX_GEM_LEVEL) or [1]
    lines = []
    row1 = by_ge[ge_idx].get(levels[0])
    base = []
    is_attack = active and any(table("ActiveSkillType")[t]["Id"] == "Attack" for t in active["ActiveSkillTypes"])
    if ge["CastTime"] and not is_attack:  # attacks use weapon attack speed instead
        base.append(f"Cast time {ge['CastTime'] / 1000:g} s")
    if row1:
        if row1["AttackSpeedMultiplier"]:
            base.append(f"Attack speed {100 + row1['AttackSpeedMultiplier']}% of base")
        if row1["Cooldown"]:
            uses = f" ({row1['StoredUses']} uses)" if row1["StoredUses"] > 1 else ""
            base.append(f"Cooldown {row1['Cooldown'] / 1000:g} s{uses}")
        if support and row1["CostMultiplier"] and row1["CostMultiplier"] != 100:
            base.append(f"Cost multiplier {row1['CostMultiplier']}%")
        if row1["Reservation"]:
            base.append(f"Reserves {row1['Reservation']} Spirit")
    if base:
        lines += [" · ".join(base), ""]

    costs = {l: cost_text(ge, by_ge[ge_idx].get(l)) for l in levels}
    cost_column = len(set(costs.values())) > 1  # shown once, in the first table
    for label, constant, varying, extras in level_lines(ge_idx, ge, active, support, levels):
        if label and label != name:
            lines += [f"{heading} {label}", ""]
        extra_cols = {}
        for col, vals in extras.items():
            if len(set(vals.values())) == 1:
                lines.append(f"- {col}: {next(iter(vals.values()))}")
            elif vals:
                extra_cols[col] = vals
        lines += [f"- {c}" for c in constant]
        lines.append("")
        if len(levels) > 1 and (varying or cost_column or extra_cols):
            headers = ["Level", "Req. level"] + (["Cost"] if cost_column else []) + list(extra_cols) + \
                      [t for t, _ in varying]
            rows = []
            for lvl in levels:
                row = [lvl, req.get((gem["ItemExperienceType"], lvl)) or ""]
                if cost_column:
                    row.append(costs[lvl])
                row += [vals.get(lvl, "—") for vals in extra_cols.values()]
                row += [vals.get(lvl, "—") for _, vals in varying]
                rows.append(row)
            lines += [md_table(headers, rows), ""]
            cost_column = False
        elif len(levels) == 1 and varying:
            lines += [f"- {t.replace('#', v)}" for t, vals in varying for v in vals.values()]
            lines.append("")
    if len(set(costs.values())) == 1 and costs[levels[0]]:
        lines += [f"Cost: {costs[levels[0]]}", ""]

    quality = [q for q in table("GrantedEffectQualityStats") if q["GrantedEffect"] == ge_idx]
    if quality:
        stats_t = table("Stats")
        q = quality[0]
        qstats = {stats_t[s]["Id"]: _round(v * 20 / 1000, 2) for s, v in zip(q["Stats"], q["StatsValuesPermille"])}
        qlines = [l for l, _ in DESCRIBER.describe(qstats, scope_for(active, 0, support), quality=True)]
        if qlines:
            lines += ["At 20% quality: " + "; ".join(qlines), ""]
    return lines


@cache
def gem_records():
    live = live_gem_ids()
    support_rows = {s["SkillGem"]: s for s in table("SupportGems")}
    records = []
    for gem in table("SkillGems"):
        base = table("BaseItemTypes")[gem["BaseItemType"]]
        if base["Id"] in live and gem["GemEffects"]:
            r = gem_record(gem, live)
            r["support_row"] = support_rows.get(gem["_index"])
            records.append(r)
    assign_slugs(records)
    return sorted(records, key=lambda r: (r["support"], r["title"]))


def gems_by_name():
    """Name -> the one record that 'Grants Skill: Name' refers to. Same-name variants: prefer an active skill
    without a tier (the granted copy, e.g. a unique's Lightning Bolt) over the cut gem."""
    by_name = {}
    for r in sorted(gem_records(), key=lambda r: (r["support"], r["tier"] is not None, r["title"])):
        by_name.setdefault(r["name"], r)
    return by_name


def build_gems(grants):
    """grants: skill name -> sources (passives, items); applied only to the record gems_by_name() picks."""
    canonical = gems_by_name()
    actives = [r for r in gem_records() if not r["support"]]
    supports = [r for r in gem_records() if r["support"]]
    for r in gem_records():
        r["grants"] = grants.get(r["name"], []) if canonical.get(r["name"]) is r else []
    for r in actives + supports:
        folder = "supports" if r["support"] else "skills"
        write(f"{folder}/{r['slug']}.md", gem_page(r, r["grants"]))

    def summary(r):
        a = r["active"]
        return clean((a or {}).get("ShortDescription") or (a or {}).get("Description") or "")

    def weapon(r):
        a = r["active"]
        if a and a["WeaponRequirements"] is not None:
            return table("ActiveSkillWeaponRequirement")[a["WeaponRequirements"]]["Id"]
        return ""

    cut = [r for r in actives if r["tier"]]
    granted = [r for r in actives if not r["tier"]]
    idx = ["# Skills", "",
           f"{len(actives)} active skills. File: `skills/<slug>.md`. Tier = uncut gem level needed to cut it.", "",
           f"## Skill gems ({len(cut)})", "",
           md_table(["Skill", "Tier", "Attributes", "Tags", "Weapon", "Summary"],
                    [[f"[{r['title']}]({r['slug']}.md)", r["tier"], r["attrs"], ", ".join(r["tags"]), weapon(r),
                      summary(r)] for r in sorted(cut, key=lambda r: (r["tier"], r["title"]))]), "",
           f"## Granted skills ({len(granted)})", "",
           "Not cut from uncut gems: granted by ascendancy passives, items, shapeshift forms, other skills.", "",
           md_table(["Skill", "Granted by", "Tags", "Summary"],
                    [[f"[{r['title']}]({r['slug']}.md)", "; ".join(r["grants"]),
                      ", ".join(r["tags"]), summary(r)] for r in granted])]
    write("skills/_index.md", "\n".join(idx))

    def support_effect(r):
        return clean(r["effect"]["SupportText"])

    idx = ["# Support gems", "",
           f"{len(supports)} supports. File: `supports/<slug>.md` (full stats, which skills it can support).", "",
           md_table(["Support", "Tier", "Attributes", "Tags", "Lineage", "Effect"],
                    [[f"[{r['title']}]({r['slug']}.md)", r["tier"] or "", r["attrs"], ", ".join(r["tags"]),
                      "yes" if (r.get("support_row") or {}).get("IsLineage") else "", support_effect(r)]
                     for r in supports])]
    write("supports/_index.md", "\n".join(idx))


# ---------------------------------------------------------------- passives, classes, ascendancies

def skill_name(name, gems):
    """Item texts sometimes add ' Minion' to the gem name (sceptres: 'Skeletal Warrior Minion')."""
    return name if name in gems else name.removesuffix(" Minion")


def skill_link(name, gems, up=".."):
    r = gems.get(skill_name(name, gems))
    return f"[{name}]({up}/skills/{r['slug']}.md)" if r and not r["support"] else name


def link_grants(text, gems, up=".."):
    """'Grants Skill: X' -> link to the skill page (up = path from the page's folder to the KB root)."""
    return GRANTS_SKILL.sub(lambda m: m.group(1) + skill_link(m.group(2), gems, up), text)


def node_text(n, gems=None):
    stats = n.get("stats", [])
    if gems:
        stats = [link_grants(s, gems) for s in stats]
    return "; ".join(stats)


def build_passives(nodes, adj, near, gems):
    def where(nid):
        d = near.get(nid)
        return f"{d[1]} start +{d[0]}" if d else "not connected"

    main = {nid: n for nid, n in nodes.items() if not n.get("ascendancyName")}
    keystones = sorted((n for n in main.values() if n.get("isKeystone")), key=lambda n: n["name"])
    out = ["# Keystones", "", f"{len(keystones)} keystones on the passive tree. Near = closest class start and "
           "number of passives from it.", ""]
    for n in keystones:
        out += [f"## {n['name']}", ""] + [f"- {s}" for s in n["stats"]]
        if n.get("flavourText"):
            out += ["", quote(n["flavourText"])]
        out += ["", f"Near: {where(n['skill'])}", ""]
    write("passives/keystones.md", "\n".join(out))

    notables = sorted((n for n in main.values() if n.get("isNotable")), key=lambda n: n["name"])
    out = ["# Notable passives", "",
           f"{len(notables)} notables, one per line: name: stats · near (closest class start +passives) · "
           "anoint (Distilled Emotions). Grep, don't read whole.", ""]
    for n in notables:
        extra = [f"near {where(n['skill'])}"]
        if n.get("recipe"):
            extra.append("anoint " + " + ".join(n["recipe"]))
        uc = n.get("unlockConstraint")
        if uc and uc.get("ascendancy"):
            extra.append(f"only for {uc['ascendancy']}")
        elif uc:  # 1.0: unlocked by other passives instead of an ascendancy
            extra.append("unlocked by " + ", ".join(nodes[x]["name"] for x in uc["nodes"] if x in nodes))
        out.append(f"- **{n['name']}**: {node_text(n, gems)} · {' · '.join(extra)}")
    write("passives/notables.md", "\n".join(out))

    sockets = sorted((n for n in main.values() if n.get("isJewelSocket")), key=lambda n: (n["name"], n["skill"]))
    out = ["# Jewel sockets", "", "Notables listed are within 4 passives of the socket.", ""]
    for n in sockets:
        dist = {n["skill"]: 0}
        queue = deque([n["skill"]])
        while queue:
            cur = queue.popleft()
            if dist[cur] == 4:
                continue
            for nxt in adj[cur]:
                if nxt in main and nxt not in dist:
                    dist[nxt] = dist[cur] + 1
                    queue.append(nxt)
        close = sorted({main[i]["name"] for i in dist if main[i].get("isNotable")})
        flags = [f for f, label in (("sinister", "sinister"), ("noRadius", "no radius")) if n.get(f)]
        out.append(f"- **{n['name']}** (node {n['skill']}{', ' + ', '.join(flags) if flags else ''}): near "
                   f"{where(n['skill'])}; notables nearby: {', '.join(close) or 'none'}")
    write("passives/jewel-sockets.md", "\n".join(out))
    return len(keystones), len(notables)


def ascendancy_nodes(nodes, name):
    out = {}
    for nid, n in nodes.items():
        if n.get("ascendancyName") == name:
            out[nid] = n
        elif isinstance(n.get("options"), dict) and name in n["options"]:
            out[nid] = {**n, **n["options"][name]}
    return out


def build_classes(nodes, adj, gems):
    chars = {c["Name"]: c for c in table("Characters")}
    asc_rows = {a["Name"]: a for a in table("Ascendancy")}
    classes = tree()["classes"]
    starts = {c: n for n in nodes.values() for c in n.get("classesStart", [])}
    idx_rows = []
    for c in classes:
        name = c["name"]
        ch = chars.get(name, {})
        ascs = [a["name"] for a in c["ascendancies"]]
        idx_rows.append([f"[{name}]({slug(name)}.md)", c["base_str"], c["base_dex"], c["base_int"],
                         ", ".join(f"[{a}](../ascendancies/{slug(a)}.md)" for a in ascs)])
        shared = [x for x in starts.get(name, {}).get("classesStart", []) if x != name]
        out = [f"# {name}", "", clean(ch.get("Description")), "",
               f"- Base attributes: Str {c['base_str']}, Dex {c['base_dex']}, Int {c['base_int']}"]
        if shared:
            out.append(f"- Shares its passive tree start with: {', '.join(shared)} (not a playable class)"
                       if all(s not in [x['name'] for x in classes] for s in shared)
                       else f"- Shares its passive tree start with: {', '.join(shared)}")
        out += ["", "## Ascendancies", ""]
        for a in ascs:
            flav = clean(asc_rows.get(a, {}).get("FlavourText"))
            out.append(f"- [{a}](../ascendancies/{slug(a)}.md)" + (f": {flav}" if flav else ""))
        write(f"classes/{slug(name)}.md", "\n".join(out))
        build_ascendancy(nodes, adj, name, a_list=ascs, gems=gems, asc_rows=asc_rows)
    unplayable = ", ".join(sorted(set(starts) - {c["name"] for c in classes}))
    write("classes/_index.md", "\n".join(
        ["# Classes", "", "Playable classes (from the live passive tree). Leftover PoE1 classes in the game "
         f"data ({unplayable}) are not playable and not listed.", "",
         md_table(["Class", "Str", "Dex", "Int", "Ascendancies"], idx_rows)]))
    asc_idx = [[f"[{a['name']}]({slug(a['name'])}.md)", c["name"], clean(asc_rows.get(a["name"], {}).get("FlavourText"))]
               for c in classes for a in c["ascendancies"]]
    write("ascendancies/_index.md", "\n".join(
        ["# Ascendancies", "", md_table(["Ascendancy", "Class", "Theme"], asc_idx)]))


def build_ascendancy(nodes, adj, class_name, a_list, gems, asc_rows):
    for asc in a_list:
        an = ascendancy_nodes(nodes, asc)
        start = next((nid for nid, n in an.items() if n.get("isAscendancyStart")), None)
        parent, order = {start: None}, [start]
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            for nxt in sorted(adj[cur]):
                if nxt in an and nxt not in parent:
                    parent[nxt] = cur
                    order.append(nxt)
                    queue.append(nxt)

        def path(nid):
            p = []
            cur = parent.get(nid)
            while cur is not None and cur != start:
                n = an[cur]
                p.append(f"{n['name']} ({node_text(n) or 'no stats'})")
                cur = parent.get(cur)
            return list(reversed(p))

        flav = clean(asc_rows.get(asc, {}).get("FlavourText"))
        out = [f"# {asc}", "", f"Ascendancy of the [{class_name}](../classes/{slug(class_name)}.md)."]
        if flav:
            out += ["", quote(flav)]
        out += ["", "Notables in order of distance from the start. \"Path\" = the passives you must take "
                "first (shortest route from the start).", ""]
        choice_opts = {nid for nid, n in an.items() if n.get("isMultipleChoiceOption")}
        for nid in order:
            n = an[nid]
            if nid == start or not n.get("isNotable") or nid in choice_opts:
                continue
            out += [f"## {n['name']}", ""]
            if n.get("isFreeAllocate"):
                out.append("Allocated for free.")
            if n.get("isMultipleChoice"):
                out.append("Choose one of:")
                for o in sorted(x for x in adj[nid] if x in choice_opts):
                    out.append(f"- **{an[o]['name']}**: {node_text(an[o], gems)}")
            else:
                out += [f"- {s}" for s in node_text(n, gems).split("; ") if s]
            if n.get("variants"):
                out += ([""] if out[-1] else []) + ["Choose one of:"]
                out += [f"- **{v['name']}**: {node_text(v, gems)}" for v in n["variants"]]
            p = path(nid)
            out += ["", f"Path: {' → '.join(p) if p else 'directly from the start'}", ""]
        unconnected = [n for nid, n in an.items() if nid not in parent and n.get("isNotable") and nid not in choice_opts]
        for n in unconnected:
            out += [f"## {n['name']}", "", f"- {node_text(n, gems)}", "", "Path: not connected in the tree data", ""]
        main_only = [n for n in nodes.values() if (n.get("unlockConstraint") or {}).get("ascendancy") == asc]
        if main_only:
            out += ["## Main-tree passives only this ascendancy can take", ""]
            out += [f"- **{n['name']}**: {node_text(n, gems)}" for n in sorted(main_only, key=lambda n: n["name"])]
        write(f"ascendancies/{slug(asc)}.md", "\n".join(out))


def passive_skill_grants(nodes):
    """Skill name -> where it is granted (ascendancy notables, keystones...)."""
    grants = defaultdict(list)
    for n in nodes.values():
        # Abyssal Lich swaps some Lich nodes for its own (options): those grants belong to Abyssal Lich
        for v in [n] + list(n.get("options", {}).values()) + n.get("variants", []):
            for s in v.get("stats", []):
                m = GRANTS_SKILL.match(s)
                if m:
                    asc = v.get("ascendancyName") or n.get("ascendancyName")
                    where = f"{asc} ascendancy" if asc else "passive tree"
                    grants[m.group(2)].append(f"{v.get('name', n['name'])} ({where})")
    return grants


# ---------------------------------------------------------------- items

def mod_lines(mod_idx, scope="stat_descriptions"):
    """Text of one Mods row with its roll ranges, e.g. '+(5-8) to Strength'."""
    m = table("Mods")[mod_idx]
    stats_t = table("Stats")
    stats = {}
    for i in range(1, 9):
        s = m.get(f"Stat{i}")
        if s is not None:
            lo, hi = m.get(f"Stat{i}Value") or (0, 0)
            stats[stats_t[s]["Id"]] = (lo, hi)
    return [line for line, _ in DESCRIBER.describe(stats, scope)]


def stats_lines(stat_ids, values, scope="stat_descriptions"):
    stats_t = table("Stats")
    return [line for line, _ in DESCRIBER.describe(
        {stats_t[s]["Id"]: v for s, v in zip(stat_ids, values)}, scope)]


def fmt_range(lo, hi):
    return f"{lo:g}" if lo == hi else f"{lo:g}–{hi:g}"


@cache
@cache
def item_type_file(path):
    """A game item type file (Metadata/Items/...): (parent path, [(tag op, tag)], socket_info or None)."""
    f = GAME_FILES / f"{path.lower()}.it"
    if not f.exists():
        return "nothing", [], None
    raw = f.read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    parent = (re.search(r'extends "(.+?)"', text) or [None, "nothing"])[1]
    ops = re.findall(r'^\s*(tag|remove_tag) = "(.+?)"', text, re.M)
    sockets = re.search(r'socket_info = "(.*?)"', text)
    return parent, ops, sockets.group(1) if sockets else None


def item_type_tags(path):
    """Tags a base inherits through its item type files, parents first (port of PoB2's getBaseItemTags)."""
    if path == "nothing":
        return []
    parent, ops, _ = item_type_file(path)
    tags = item_type_tags(parent)
    for op, tag in ops:
        if op == "tag":
            tags.append(tag)
        elif tag in tags:
            tags.remove(tag)
    return tags


def item_type_sockets(path):
    """Most augment sockets an item type can have: the highest count in the nearest socket_info
    ("count:item level:weight ..."; level 9999 = never)."""
    while path != "nothing":
        parent, _, info = item_type_file(path)
        if info is not None:
            counts = [int(c) for c, lvl, _ in (x.split(":") for x in info.split()) if int(lvl) < 9999]
            return max(counts, default=0)
        path = parent
    return 0


# Item classes in the game data -> knowledge base group (file under items/bases/ and mods/).
BASE_CLASSES = {c: c for c in (
    "Amulets", "Belts", "Body Armours", "Boots", "Bows", "Bucklers", "Charms", "Claws", "Crossbows", "Daggers",
    "Fishing Rods", "Flails", "Foci", "Gloves", "Helmets", "Jewels", "One Hand Axes", "One Hand Maces",
    "One Hand Swords", "Quarterstaves", "Quivers", "Rings", "Sceptres", "Spears", "Staves", "Talismans", "Targes",
    "Tower Shields", "Crest Shields", "Traps", "Two Hand Axes", "Two Hand Maces", "Two Hand Swords", "Wands")}
BASE_CLASSES.update({"Life Flasks": "Flasks", "Mana Flasks": "Flasks", "Transcendent Arm": "Transcendent Limbs",
                     "Transcendent Leg": "Transcendent Limbs"})
DEFENCES = (("Armour", "Armour"), ("Evasion", "Evasion"), ("Energy Shield", "EnergyShield"))
# Defence type by attribute tag: mods are restricted by these tags (some bases' defence values differ from their
# tag, e.g. Runeforged variants); bases without one are labelled by their non-zero defences.
ARMOUR_TAG_TYPES = {"str_dex_int_armour": "Armour/Evasion/Energy Shield", "str_dex_armour": "Armour/Evasion",
                    "str_int_armour": "Armour/Energy Shield", "dex_int_armour": "Evasion/Energy Shield",
                    "str_armour": "Armour", "dex_armour": "Evasion", "int_armour": "Energy Shield"}
WEAPON_DAMAGE_STATS = {  # hidden implicit stats that turn a weapon's base damage into another type, or add to it
    "conversion": {f"local_weapon_implicit_hidden_%_base_damage_is_{t.lower()}": t
                   for t in ("Fire", "Cold", "Lightning", "Chaos")},
    "min": {f"local_weapon_implicit_hidden_added_minimum_{t.lower()}_damage": t
            for t in ("Fire", "Cold", "Lightning", "Chaos")},
    "max": {f"local_weapon_implicit_hidden_added_maximum_{t.lower()}_damage": t
            for t in ("Fire", "Cold", "Lightning", "Chaos")},
}


def mod_stats(mod):
    """Mods row -> {stat id: (min, max)}."""
    stats_t = table("Stats")
    return {stats_t[mod[f"Stat{i}"]]["Id"]: tuple(mod[f"Stat{i}Value"]) for i in range(1, 9)
            if mod.get(f"Stat{i}") is not None}


def implicit_lines(mod_rows):
    """Implicit mods -> lines, mods ordered by where their first line sits in the stat descriptions. The spear's
    display-only Spear Throw mod has no description; it comes first and names the skill it grants."""
    described = []
    for mod in mod_rows:
        if mod["Id"] == "SpearImplicitDisplaySpearThrow1":
            described.append(((-99, 0), ["Grants Skill: Spear Throw"]))
            continue
        lines = DESCRIBER.describe(mod_stats(mod), "stat_descriptions")
        if lines:
            described.append((DESCRIBER.order(lines[0][1], "stat_descriptions"), [l for l, _ in lines]))
    return [l for _, lines in sorted(described, key=lambda d: d[0]) for l in lines]


def weapon_stats(wt, implicits):
    """Weapon damage by type after the hidden implicit conversions and additions, as Path of Building computes it."""
    conv, added_min, added_max = defaultdict(float), defaultdict(int), defaultdict(int)
    for mod in implicits:
        for stat, (lo, _) in mod_stats(mod).items():
            if stat in WEAPON_DAMAGE_STATS["conversion"]:
                conv[WEAPON_DAMAGE_STATS["conversion"][stat]] += lo
            elif stat in WEAPON_DAMAGE_STATS["min"]:
                added_min[WEAPON_DAMAGE_STATS["min"][stat]] += lo
            elif stat in WEAPON_DAMAGE_STATS["max"]:
                added_max[WEAPON_DAMAGE_STATS["max"][stat]] += lo
    total = sum(conv.values())
    factor = 100 / total if total > 100 else 1
    w = {}
    for t in ("Physical", "Fire", "Cold", "Lightning", "Chaos"):
        share = 1 - min(total / 100, 1) if t == "Physical" else conv[t] * factor / 100
        if share:
            w[f"{t}Min"], w[f"{t}Max"] = math.floor(wt["DamageMin"] * share), math.floor(wt["DamageMax"] * share)
        if added_min[t]:
            w[f"{t}Min"] = added_min[t]
        if added_max[t]:
            w[f"{t}Max"] = added_max[t]
    w["CritChanceBase"] = wt["CritChance"] / 100
    w["AttackRateBase"] = round(1000 / wt["Speed"], 2)
    if wt["ReloadTime"] > 0:
        w["ReloadTimeBase"] = round(wt["ReloadTime"] / 1000, 2)
    return w


@cache
def game_bases():
    """Equipment, flask, charm and jewel bases from the game tables (fields and rules as Path of Building's base
    export: implicit text, weapon damage, defences, flask/charm stats, requirement level, tags for mod rolling)."""
    bt, classes, mods = table("BaseItemTypes"), table("ItemClasses"), table("Mods")
    by_base = lambda name, key="BaseItemType": {r[key]: r for r in table(name)}
    weapons, armours, shields = by_base("WeaponTypes"), by_base("ArmourTypes"), by_base("ShieldTypes")
    spirit, attrs, flasks = by_base("ItemSpirit"), by_base("AttributeRequirements"), by_base("Flasks")
    inherent, charges = by_base("ItemInherentSkills"), by_base("ComponentCharges", "BaseItemTypesKey")
    gems, effects, ges, act = table("SkillGems"), table("GemEffects"), table("GrantedEffects"), table("ActiveSkills")
    xp_levels = Counter(r["ItemExperienceType"] for r in table("ItemExperiencePerLevel"))
    mod_types, tags_t = table("ModType"), table("Tags")
    charm_slots = next(m for m in mods if m["Id"] == "BeltImplicitCharmSlots3")
    equipment = set(weapons) | set(armours) | set(shields) | set(attrs) | set(flasks)
    out = []
    for b in bt:
        cls = classes[b["ItemClass"]]["Name"] if b["ItemClass"] is not None else None
        name = (b["Name"] or "").strip()
        if cls not in BASE_CLASSES and b["_index"] in equipment and name and "DNT" not in name:
            unmapped_classes.add(cls)  # a patch added or renamed an equipment class: add it to BASE_CLASSES
        if cls not in BASE_CLASSES or not name or "DNT" in name or "Unique" in b["Id"] or "Runemastered" in name:
            continue
        i = b["_index"]
        implicits = [mods[m] for m in b["Implicit_Mods"]]
        if cls == "Belts" and not any(mod_types[m["ModType"]]["Name"] == "CharmSlots" for m in implicits):
            implicits.append(charm_slots)  # every belt has charm slots; some bases leave the mod out
        lines = implicit_lines(implicits)
        tags = set(item_type_tags(b["InheritsFrom"])) | {tags_t[t]["Id"] for t in b["Tags"]}
        # Implicit mods can add tags, e.g. Grasping Mail's "Can roll Ring Modifiers" adds ring
        tags |= {tags_t[t]["Id"] for m in b["Implicit_Mods"] for t in mods[m]["Tags"]}
        if tags & {"belt", "ring"}:  # granted at runtime by the Genesis Tree, so the game tables leave them out
            tags |= {"genesis_tree_minion", "genesis_tree_caster"}
        skills = inherent.get(i, {}).get("SkillsGranted") or []
        for gi in skills:
            gem = gems[gi]
            ge = ges[effects[gem["GemEffects"][0]]["GrantedEffect"]]
            skill = clean(act[ge["ActiveSkill"]]["DisplayedName"])
            top = xp_levels.get(gem["ItemExperienceType"], 0) if not ge["IsSupport"] else 1
            level = f"Level (1-{top}) " if top > 1 else ""
            lines.append(("One variant: " if len(skills) > 1 else "") + f"Grants Skill: {level}{skill}")
        base = {"name": name, "id": b["Id"], "group": BASE_CLASSES[cls], "tags": dict.fromkeys(tags, True),
                "implicit": "\n".join(lines), "socketLimit": item_type_sockets(b["InheritsFrom"])}
        if i in weapons:
            base["weapon"] = weapon_stats(weapons[i], implicits)
        if i in armours:
            a = armours[i]
            base["armour"] = {k: a[col] for k, col in (("Armour", "Armour"), ("Evasion", "Evasion"),
                                                       ("EnergyShield", "EnergyShield")) if a[col]}
            if i in shields:
                base["armour"]["BlockChance"] = shields[i]["Block"]
            if a["IncreasedMovementSpeed"]:
                base["armour"]["MovementPenalty"] = -a["IncreasedMovementSpeed"] / 10000
            if cls != "Foci":  # armour pieces are labelled by defence type; foci are all energy shield
                base["subType"] = next((label for tag, label in ARMOUR_TAG_TYPES.items() if tag in tags),
                                       "/".join(label for label, col in DEFENCES if a[col]))
        if i in spirit:
            base["spirit"] = spirit[i]["SpiritGranted"]
        if i in flasks:
            f, c = flasks[i], charges.get(b["Id"], {})
            kind = "charm" if cls == "Charms" else "flask"
            base[kind] = {k: v for k, v in (("life", f["LifePerUse"]), ("mana", f["ManaPerUse"])) if v}
            base[kind].update(duration=f["RecoveryTime"] / 10, chargesUsed=c.get("PerCharge"),
                              chargesMax=c.get("MaxCharges"))
            buff_stats = {}
            for u in f["UtilityBuff"]:
                ub = table("UtilityFlaskBuffs")[u]
                bd = table("BuffDefinitions")[ub["BuffDefinition"]]
                stats_t = table("Stats")
                buff_stats.update({stats_t[s]["Id"]: v for s, v in zip(bd["GrantedStats"], ub["StatValues"])})
                buff_stats.update({stats_t[s]["Id"]: 1 for s in bd["GrantedFlags"]})
            if buff_stats:
                base[kind]["buff"] = [l for l, _ in DESCRIBER.describe(buff_stats, "stat_descriptions")]
        level = 1
        if (i in weapons or i in armours or skills or i in attrs) and b["DropLevel"] > 4:
            level = b["DropLevel"]
        if i in flasks and b["DropLevel"] > 2:
            level = b["DropLevel"]
        level = max([level] + [math.floor(m["Level"] * 0.8) for m in implicits if m is not charm_slots])
        req = {"level": level} if level > 1 else {}
        if i in attrs:
            req.update({k: attrs[i][col] for k, col in (("str", "ReqStr"), ("dex", "ReqDex"), ("int", "ReqInt"))
                        if attrs[i][col]})
        base["req"] = req
        out.append(base)
    return out


def base_group(b):
    return b["group"]


def req_text(b):
    r = b.get("req") or {}
    parts = [f"Lv {r['level']}"] if r.get("level") else []
    parts += [f"{r[k]} {k.capitalize()}" for k in ("str", "dex", "int") if r.get(k)]
    return ", ".join(parts)


def weapon_damage(b):
    w = b.get("weapon") or {}
    parts = [f"{t} {fmt_range(w[t + 'Min'], w[t + 'Max'])}"
             for t in ("Physical", "Fire", "Cold", "Lightning", "Chaos") if w.get(t + "Min") or w.get(t + "Max")]
    return ", ".join(parts)


def base_implicit(b, gems):
    return "; ".join(link_grants(line, gems, "../..") for line in clean(b.get("implicit")).split("\n") if line)


def _g(section, key, fmt="{:g}"):
    def get(b):
        v = (b.get(section) or {}).get(key)
        return fmt.format(v) if v not in (None, 0, "") else ""
    return get


BASE_COLUMNS = [
    ("Type", lambda b: b.get("subType", "")),
    ("Requires", req_text),
    ("Damage", weapon_damage),
    ("Attacks/s", _g("weapon", "AttackRateBase")),
    ("Crit", _g("weapon", "CritChanceBase", "{:g}%")),
    ("Reload", _g("weapon", "ReloadTimeBase", "{:g} s")),
    ("Armour", _g("armour", "Armour")),
    ("Evasion", _g("armour", "Evasion")),
    ("Energy Shield", _g("armour", "EnergyShield")),
    ("Block", _g("armour", "BlockChance", "{:g}%")),
    ("Movement", lambda b: f"-{b['armour']['MovementPenalty'] * 100:g}%"
     if (b.get("armour") or {}).get("MovementPenalty") else ""),
    ("Spirit", lambda b: b.get("spirit") or ""),
    ("Charm slots", lambda b: b.get("charmLimit") or ""),
    ("Life", _g("flask", "life")),
    ("Mana", _g("flask", "mana")),
    ("Duration", lambda b: f"{(b.get('flask') or b.get('charm'))['duration']:g} s"
     if (b.get("flask") or b.get("charm") or {}).get("duration") else ""),
    ("Charges used/max", lambda b: "{chargesUsed}/{chargesMax}".format(**(b.get("flask") or b.get("charm")))
     if (b.get("flask") or b.get("charm") or {}).get("chargesMax") else ""),
    ("Sockets", lambda b: b.get("socketLimit") or ""),
]


SOCKETS_NOTE = (" Sockets = augment sockets listed in the base's item type file; other sources can add more, and "
                "the overall cap isn't in this data.")


def build_bases(gems):
    """items/bases/<group>.md from the game's bases. Returns skill name -> ['<group> bases (implicit)']."""
    groups = defaultdict(list)
    for b in game_bases():
        groups[base_group(b)].append(b)
    grants = defaultdict(list)
    idx = []
    for group, bases in sorted(groups.items()):
        bases.sort(key=lambda b: ((b.get("req") or {}).get("level", 0), b["name"]))
        cols = [(h, f) for h, f in BASE_COLUMNS if any(f(b) for b in bases)]
        rows = []
        for b in bases:
            effect = base_implicit(b, gems)
            if b.get("charm"):
                effect = "; ".join(x for x in [effect, "; ".join(b["charm"].get("buff") or [])] if x)
            rows.append([b["name"]] + [f(b) for _, f in cols] + [effect])
            for m in GRANTS_SKILL.finditer(clean(b.get("implicit"))):
                if f"{group} bases (implicit)" not in grants[m.group(2)]:
                    grants[m.group(2)].append(f"{group} bases (implicit)")
        file = slug(group)
        write(f"items/bases/{file}.md", "\n".join([
            f"# {group}", "", f"{len(bases)} bases, by required level. Implicit = the base's built-in "
            "modifier (charms: trigger; effect)." + (SOCKETS_NOTE if any(h == "Sockets" for h, _ in cols) else ""), "",
            md_table(["Base"] + [h for h, _ in cols] + ["Implicit"], rows)]))
        idx.append([f"[{group}]({file}.md)", len(bases)])
    write("items/bases/_index.md", "\n".join([
        "# Base items", "", "Equipment, flask, charm and jewel base types from the game data. Bases marked "
        "[DNT], unique-only by their id, or Runemastered are left out; the list can still include bases that exist "
        "only on uniques (Golden Plate, Timeless Jewel ...) or don't drop. Uniques: `../uniques/`.", "",
        md_table(["Item class", "Bases"], idx)]))
    return grants


UNIQUE_GROUPS = {"amulet": "Amulets", "axe": "Axes", "belt": "Belts", "body": "Body Armours", "boots": "Boots",
                 "bow": "Bows", "buckler": "Bucklers", "claw": "Claws",
                 "crestshield": "Crest Shields", "crossbow": "Crossbows", "dagger": "Daggers",
                 "fishing": "Fishing Rods", "flail": "Flails", "flask": "Flasks and Charms", "focus": "Foci",
                 "gloves": "Gloves", "helmet": "Helmets", "incursionlimb": "Transcendent Limbs", "jewel": "Jewels",
                 "mace": "Maces", "quarterstaff": "Quarterstaves", "quiver": "Quivers", "ring": "Rings", "sceptre": "Sceptres",
                 "soulcore": "Soul Cores", "spear": "Spears", "staff": "Staves", "sword": "Swords",
                 "talisman": "Talismans", "targe": "Targes", "tincture": "Tinctures",
                 "towershield": "Tower Shields", "traptool": "Traps", "wand": "Wands"}
UNIQUE_META = {"Source", "League", "Variant", "Selected Variant", "Selected Alt Variant",
               "Selected Alt Variant Two", "Selected Alt Variant Three", "Has Alt Variant", "Has Alt Variant Two",
               "Has Alt Variant Three", "Sockets", "Limited to", "Radius", "Implicits", "Version", "Crafted",
               "Allow Duplicate Variants", "Right ring slot", "Left ring slot", "LevelReq", "Requires Level",
               "Selected Version", "Selected Variant Group", "Base Type Id"}


def parse_unique(text):
    lines = [l.strip() for l in text.strip().split("\n") if l.strip()]
    meta, raw = defaultdict(list), []
    for line in lines[1:]:
        m = re.match(r"^([A-Z][A-Za-z ]+): (.*)$", line) or re.match(r"^(Requires Level) (\d+)$", line)
        if m and m.group(1) in UNIQUE_META:
            meta[m.group(1)].append(m.group(2))
        else:
            raw.append(line)

    def live(labels):  # "Pre 0.x" = an older version of the item
        return {i + 1 for i, v in enumerate(labels) if not re.search(r"\bPre \d", v)} or (
            {len(labels)} if labels else set())

    names, versions = meta["Variant"], meta["Version"]
    current, current_versions = live(names), live(versions)
    n_implicit = int(meta["Implicits"][0]) if meta["Implicits"] else 0
    # the base is the first line after the metadata; items whose base changed have one tagged line per version
    base_names = {b["Name"] for b in table("BaseItemTypes")}
    n_bases = 1
    while n_bases < len(raw) and raw[n_bases].startswith("{") and re.sub(r"\{[^}]*\}", "", raw[n_bases]) in base_names:
        n_bases += 1
    bases, implicits, mods = [], [], []
    for i, line in enumerate(raw, -n_bases):
        variants = version = None
        desecrated = False
        while m := re.match(r"^\{([^}]*)\}", line):
            key, _, val = m.group(1).partition(":")
            nums = {int(v) for v in val.split(",") if v.strip().isdigit()}
            if key == "variant":
                variants = nums
            elif key == "version":
                version = nums
            elif key == "desecrated":
                desecrated = True
            line = line[m.end():]
        if version is not None and current_versions and not version & current_versions:
            continue
        label = ""
        if i < 0 and variants is not None and not variants & current:
            continue
        if i < 0:
            bases.append(line)
            continue
        if variants is not None and current:
            hit = variants & current
            if not hit:
                continue
            if len(current) > 1 and hit != current:
                label = "(" + ", ".join(names[v - 1] for v in sorted(hit)) + ") "
        (implicits if i < n_implicit else mods).append(label + line + (" (desecrated)" if desecrated else ""))
    plain = lambda s: re.sub(r"\w+\{([^}]*)\}", r"\1", s)
    return {"name": lines[0], "base": " / ".join(bases), "source": [plain(s) for s in meta["Source"]],
            "level": meta["Requires Level"] + meta["LevelReq"],
            "league": meta["League"], "limited": meta["Limited to"], "radius": meta["Radius"],
            "variants": [names[v - 1] for v in sorted(current)] if len(current) > 1 else [],
            "implicits": implicits, "mods": mods}


@cache
def pob_uniques():
    out = []
    for f in sorted((POB / "Data" / "Uniques").glob("*.lua")):
        group = UNIQUE_GROUPS.get(f.stem, f.stem.title())
        for text in re.findall(r"\[\[(.*?)\]\]", f.read_text("utf-8"), re.S):
            u = parse_unique(text)
            u["group"] = group
            out.append(u)
    return out


def build_uniques(gems):
    """items/uniques/<group>/<unique>.md. Returns skill name -> ['<unique> (unique <base>)']."""
    grants = defaultdict(list)
    idx, files = [], set()
    for u in sorted(pob_uniques(), key=lambda u: (u["group"], u["name"])):
        group = u["group"]
        rel = f"{slug(group)}/{slug(u['name'])}.md"
        if rel in files:  # same name twice in a group: tell them apart by base
            rel = f"{slug(group)}/{slug(u['name'] + ' ' + u['base'])}.md"
        files.add(rel)
        out = [f"# {u['name']}", "", f"Unique {group.lower()} · Base: {u['base']}"]
        for label, key in (("Requires level", "level"), ("Source", "source"), ("League", "league"),
                           ("Limited to", "limited"), ("Radius", "radius"), ("Variants", "variants")):
            if u[key]:
                out.append(f"{label}: {', '.join(u[key])}")
        out.append("")
        if u["implicits"]:
            out += ["Implicit:"] + [f"- {link_grants(l, gems, '../../..')}" for l in u["implicits"]] + ["", "Mods:"]
        out += [f"- {link_grants(l, gems, '../../..')}" for l in u["mods"]]
        write(f"items/uniques/{rel}", "\n".join(out))
        for line in u["implicits"] + u["mods"]:
            m = GRANTS_SKILL.search(re.sub(r"^\([^)]*\) ", "", line))
            if m:
                grants[m.group(2)].append(f"{u['name']} (unique {u['base']})")
        idx.append([u["name"], u["base"], f"`{rel}`"])
    write("items/uniques/jewels/heart-of-the-well.md", "\n".join(heart_of_the_well()))
    idx.append(["Heart of the Well", "(generated jewel)", "`jewels/heart-of-the-well.md`"])
    words = table("Words")
    in_game = {words[r["WordsKey"]]["Text"] for r in table("UniqueStashLayout")
               if r["RenamedVersion"] is None and not r["IsAlternateArt"]}
    ours = {u["name"] for u in pob_uniques()} | {"Heart of the Well"}
    # spelling differs between the game and Path of Building for a few (Brynabas / Byrnabas)
    missing = sorted(n for n in in_game - ours if not difflib.get_close_matches(n, ours, 1, 0.85))
    write("items/uniques/_index.md", "\n".join([
        "# Uniques", "", f"{len(idx)} unique items (from Path of Building PoE2, current versions only; older "
        "versions of a unique are left out), one file per unique in a folder per item class. Grep this folder for a "
        "mod: the file name of each hit is the unique.", "",
        md_table(["Unique", "Base", "File (in this folder)"], sorted(idx)), "",
        "## In the game's unique collection but not described here", "",
        "Path of Building generates these in code or doesn't have them yet; their mods aren't in this knowledge "
        "base: " + ", ".join(missing) + "."]))
    return grants


def layout_items(table_name):
    """Base item indexes in a stash tab layout table, in layout order."""
    schema = schema_tables()[table_name]
    col = next(c["name"] for c in schema["columns"] if (c["references"] or {}).get("table") == "BaseItemTypes")
    seen = []
    for r in table(table_name):
        if r.get(col) is not None and r[col] not in seen:
            seen.append(r[col])
    return seen


@cache
def schema_tables():
    schema = json.loads((ROOT / "game-data" / "_schema.json").read_text("utf-8"))
    return {t["name"]: t for t in schema["tables"]}


def currency_row(base_idx):
    """[name, effect, how to use, stack size] for a currency-like base item."""
    base = table("BaseItemTypes")[base_idx]
    cur = currency_rows().get(base_idx)
    if cur:
        return [base["Name"], clean(cur["Description"]), clean(cur["Directions"]), cur["StackSize"] or ""]
    flavour = clean(table("FlavourText")[base["FlavourText"]]["Text"]) if base["FlavourText"] is not None else ""
    return [base["Name"], flavour, "", ""]


@cache
def currency_rows():
    return {c["BaseItemType"]: c for c in table("CurrencyItems")}


CURRENCY_TABS = [("CurrencyStashTabLayout", "Currency"), ("RitualStashTabLayout", "Ritual (omens, fragments)"),
                 ("AbyssStashTabLayout", "Abyss (omens)"), ("BreachStashTabLayout", "Breach"),
                 ("DeliriumStashTabLayout", "Delirium (distilled emotions, simulacra)"),
                 ("ExpeditionStashTabLayout", "Expedition"), ("FragmentStashTabLayout", "Fragments")]
UNCUT_CLASSES = ("UncutSkillGemStackable", "UncutSupportGemStackable", "UncutReservationGemStackable")
CURRENCY_HEADERS = ["Name", "Effect", "How to use", "Stack"]


def build_currency():
    out = ["# Currency", "", "Currency items by stash tab, in the game's stash tab order: what each does and how to "
           "use it, one row per item. Essences: `essences.md`; soul cores and runes: `soul-cores-and-runes.md`.", ""]
    for tab, title in CURRENCY_TABS:
        items = [i for i in layout_items(tab) if "[" not in table("BaseItemTypes")[i]["Name"]]
        out += [f"## {title}", "", md_table(CURRENCY_HEADERS, [currency_row(i) for i in items]), ""]
    classes = table("ItemClasses")
    uncut = [i for i, b in enumerate(table("BaseItemTypes")) if b["ItemClass"] is not None
             and classes[b["ItemClass"]]["Id"] in UNCUT_CLASSES and b["Name"] and "[" not in b["Name"]]
    uncut.sort(key=lambda i: table("BaseItemTypes")[i]["Name"])
    out += ["## Uncut gems", "", md_table(CURRENCY_HEADERS, [currency_row(i) for i in uncut])]
    write("items/currency.md", "\n".join(out))


def build_essences():
    essences = {e["BaseItemType"]: (i, e) for i, e in enumerate(table("Essences"))}
    by_essence = defaultdict(list)
    for em in table("EssenceMods"):
        by_essence[em["Essence"]].append(em)
    cats = table("EssenceTargetItemCategories")

    def effect(em):
        if em["Mod"] is not None:
            return "; ".join(mod_lines(em["Mod"]))
        parts = [clean(em["Text"])] if clean(em["Text"]) else []
        if em["DisplayMod"] is not None:
            parts.append("shown as: " + "; ".join(mod_lines(em["DisplayMod"])))
        if em["OutcomeMods"]:
            parts.append("adds one of: " + " | ".join("; ".join(mod_lines(o)) for o in em["OutcomeMods"]))
        return " — ".join(parts)

    # one table per use text ("Upgrades a Magic item…"), one row per essence and item category
    by_use = defaultdict(list)
    for base_idx in layout_items("EssenceStashTabLayout"):
        base = table("BaseItemTypes")[base_idx]
        if "[" in base["Name"]:
            continue
        cur = currency_rows().get(base_idx)
        use = clean(cur["Description"]) if cur else ""
        if base_idx not in essences:
            by_use[use].append([base["Name"], "", "", ""])
            continue
        idx, e = essences[base_idx]
        tier = (str(e["Tier"]) if e["Tier"] else "") + (" Perfect" if e["Perfect"] else "")
        rows = [[base["Name"], tier.strip(),
                 clean(cats[em["TargetItemCategory"]]["Text"]) or cats[em["TargetItemCategory"]]["Id"], effect(em)]
                for em in by_essence[idx]]
        by_use[use] += rows or [[base["Name"], tier.strip(), "", ""]]
    out = ["# Essences", "", "Each essence adds a guaranteed modifier that depends on the item class it's used on. "
           "One row per essence and item category. Values in ( ) are roll ranges.", ""]
    for use, rows in by_use.items():
        out += [f"## {use or 'Other'}", "", md_table(["Essence", "Tier", "Used on", "Adds"], rows), ""]
    write("items/essences.md", "\n".join(out))


def build_soul_cores():
    types, cats, limits = table("SoulCoreTypes"), table("SoulCoreStatCategories"), table("SoulCoreLimits")
    strings = table("ClientStrings2")
    stats_by_core = defaultdict(list)
    for s in table("SoulCoreStats"):
        stats_by_core[s["SoulCore"]].append(s)
    flags = (("CanSocketInUniqueItems", "unique items"), ("CanSocketInJewellery", "jewellery"),
             ("CanSocketInMartialArtistSlots", "Martial Artist slots"),
             ("CanSocketInCorruptedSanctified", "corrupted or sanctified items"))
    cores = [(i, c) for i, c in enumerate(table("SoulCores")) if "[" not in table("BaseItemTypes")[c["BaseItemType"]]["Name"]]
    by_type = defaultdict(list)
    for i, c in cores:
        by_type[clean(types[c["Type"]]["Name"]) if c["Type"] is not None else "Other"].append((i, c))
    out = ["# Soul cores, runes and other socketables", "",
           "Socketed into equipment sockets. One row per item. Effects: `Item type: effect`, separated by ` · `. "
           "\"(bonded)\" effects are Bonded Modifiers: only for players who allocated the Shaman's Wisdom of the Maji "
           f"notable ({glossary_link('Bonded Modifiers', '..')}).", ""]
    for type_name, entries in sorted(by_type.items()):
        rows = []
        for i, c in sorted(entries, key=lambda e: (e[1]["RequiredLevel"], table("BaseItemTypes")[e[1]["BaseItemType"]]["Name"])):
            limit = ""
            if c["Limit"] is not None:
                lim = limits[c["Limit"]]
                limit = clean(lim["Text"].replace("{0}", str(lim["Limit"]))) if lim["Text"] else f"Limit {lim['Limit']} per item"
            blocked = [label for key, label in flags if not c[key]]
            restrictions = "; ".join(filter(None, [limit, "can't be socketed in " + ", ".join(blocked) if blocked else ""]))
            effects = []
            for s in stats_by_core[i]:
                cat = cats[s["StatCategory"]] if s["StatCategory"] is not None else {}
                where = clean(cat.get("Display")) or cat.get("Id") or "Any item"
                text = "; ".join(stats_lines(s["Stats"], s["StatsValues"]))
                if text:
                    effects.append(f"{where}: {text}")
                bonded = "; ".join(stats_lines(s["BondedStats"], s["BondedStatsValues"]))
                if bonded:
                    effects.append(f"{where} (bonded): {bonded}")
            notes = " ".join(clean(strings[c[k]]["Text"]) for k in ("Description", "ExtraDescription")
                             if c[k] is not None and clean(strings[c[k]]["Text"]))
            rows.append([table("BaseItemTypes")[c["BaseItemType"]]["Name"], c["RequiredLevel"] or "",
                         restrictions, " · ".join(effects), notes])
        headers = ["Name", "Level", "Restrictions", "Effects", "Notes"]
        if not any(r[4] for r in rows):
            headers, rows = headers[:4], [r[:4] for r in rows]
        out += [f"## {type_name}", "", md_table(headers, rows), ""]
    write("items/soul-cores-and-runes.md", "\n".join(out))


def build_timeless_jewels():
    versions = table("AlternateTreeVersions")
    kinds = {1: "small attribute", 2: "small", 3: "notable", 4: "keystone"}

    def alt_lines(row, n):
        stats_t = table("Stats")
        stats = {stats_t[s]["Id"]: tuple(row[f"Stat{k + 1}"]) for k, s in enumerate(row["Stats"][:n])}
        return "; ".join(l for l, _ in DESCRIBER.describe(stats, "passive_skill_stat_descriptions"))

    out = ["# Timeless jewels", "", "Timeless jewels conquer the passives in their radius: passives of the listed kinds "
           "are replaced by (or gain) the conqueror's passives below. Values in ( ) are roll ranges.", ""]
    for u in [u for u in pob_uniques() if u["base"] == "Timeless Jewel"]:
        line = next((l for l in u["mods"] if "Conquered by the" in l), "")
        word = line.rsplit(" ", 1)[-1].lower()[:5]
        vidx = next((i for i, v in enumerate(versions) if word and v["ConquerorType"].lower().startswith(word)), None)
        out += [f"## {u['name']}", ""] + [f"- {l}" for l in u["mods"]] + [""]
        if u["source"]:
            out += [f"Source: {', '.join(u['source'])}", ""]
        if vidx is None:
            out += ["The data has no conquered-passive list matching this jewel.", ""]
            continue
        v = versions[vidx]
        rules = [f"small attribute passives replaced: {'yes' if v['SmallAttributeReplaced'] else 'no'}",
                 f"small passives replaced: {'yes' if v['SmallNormalPassiveReplaced'] else 'no'}",
                 f"notable replacement weight: {v['NotableReplacementSpawnWeight']}"]
        out += [f"Conqueror type in the data: {v['ConquerorType']} ({'; '.join(rules)})", ""]
        alts = [a for a in table("AlternatePassiveSkills") if a["AlternateTreeVersion"] == vidx]
        for kind in (4, 3, 2, 1):
            group = [a for a in alts if kind in a["PassiveType"]]
            if not group:
                continue
            out += [f"### Replacement {kinds[kind]} passives", ""]
            if kind == 4:
                out += ["One keystone per conqueror (numbered by the data's conqueror index; the variant names above "
                        "are in Path of Building's order, which the data doesn't confirm).", ""]
            for a in sorted(group, key=lambda a: (a["ConquerorIndex"], a["Name"])):
                conq = f" (conqueror {a['ConquerorIndex']})" if kind == 4 and a["ConquerorIndex"] else ""
                out.append(f"- **{a['Name']}**{conq}: {alt_lines(a, 6)}")
            out.append("")
        adds = [a for a in table("AlternatePassiveAdditions") if a["AlternateTreeVersion"] == vidx]
        if adds:
            out += ["### Added to passives in radius", ""]
            out += [f"- {', '.join(kinds.get(k, str(k)) for k in a['PassiveType'])} passives gain: {alt_lines(a, 3)}"
                    for a in adds] + [""]
        if v["ConquerorType"] == "Abyss":
            extra = veiled_with_tag("historic_abyss_jewel")
            if extra:
                out += ["### Desecrated modifiers it can have", "",
                        "The game's desecrated modifiers with the spawn tags historic_abyss_jewel_1/_2.", ""]
                out += [f"- {'; '.join(m['lines'])}" for m in extra] + [""]
    write("passives/timeless-jewels.md", "\n".join(out))


def veiled_with_tag(prefix):
    """Untyped desecrated (veiled) mods whose spawn tag starts with prefix (jewel-specific mod pools)."""
    return [m for m in game_mods("veiled")
            if not m["type"] and any(t.startswith(prefix) and w for t, w in m["weights"])]


def heart_of_the_well():
    """Heart of the Well is generated in code by Path of Building; its mod pools are desecrated (veiled) mods."""
    out = ["# Heart of the Well", "", "Unique jewels · Base: jewel (Path of Building generates this unique in code)", "",
           "Its modifiers come from these pools (the game's desecrated modifiers with spawn tags "
           "heart_unique_jewel_prefix / _suffix; how many it gets isn't in this data):", ""]
    for kind in ("prefix", "suffix"):
        pool = veiled_with_tag(f"heart_unique_jewel_{kind}")
        out += [f"{kind.title()}es:"] + [f"- {'; '.join(m['lines'])}" for m in pool] + [""]
    return out


# ---------------------------------------------------------------- mods

MOD_KINDS = {"Flasks": "flask", "Charms": "charm", "Jewels": "jewel"}  # every other class: item
RANGE = re.compile(r"\((-?[\d.]+)-(-?[\d.]+)\)|\d+(?:\.\d+)?")  # roll range or number -> "#"


# ---------------------------------------------------------------- mods (game Mods table)

DOMAIN = {"item": 1, "flask_charm": 2, "jewel": 11, "veiled": 28}
GEN_TYPE = {1: "Prefix", 2: "Suffix", 3: "Intrinsic", 5: "Corrupted"}


@cache
def game_mods(kind):
    """Mods of one kind (item, flask, charm, jewel, veiled, corrupted), selected the way Path of Building splits
    the game's Mods table: {id, type, affix, level, group, lines, weights [(spawn tag, weight)]}."""
    families, mod_types, tags_t = table("ModFamily"), table("ModType"), table("Tags")
    gen = lambda m: GEN_TYPE.get(m["GenerationType"], "")
    affix = lambda m: gen(m) in ("Prefix", "Suffix")
    fam_ids = lambda m: [families[f]["Id"] for f in m["Families"]]
    select = {
        "item": lambda m: m["Domain"] == DOMAIN["item"] and affix(m) and "AuraBonus" not in fam_ids(m)[:1]
        and "Cowards" not in m["Id"] and "Master" not in m["Id"],
        "flask": lambda m: m["Domain"] == DOMAIN["flask_charm"] and affix(m) and m["Id"].startswith("Flask"),
        "charm": lambda m: m["Domain"] == DOMAIN["flask_charm"] and (
            (gen(m) == "Prefix" and m["Id"].startswith("Charm")) or (gen(m) == "Suffix" and "Immunity" not in m["Id"])),
        "jewel": lambda m: m["Domain"] == DOMAIN["jewel"] and affix(m),
        "veiled": lambda m: m["Domain"] == DOMAIN["veiled"] and "Map" not in m["Id"],
        "corrupted": lambda m: m["Domain"] in (DOMAIN["item"], DOMAIN["jewel"]) and (
            (gen(m) == "Intrinsic" and "SpecialCorruption" in m["Id"]) or gen(m) == "Corrupted"),
    }[kind]
    out = []
    for m in table("Mods"):
        if not select(m):
            continue
        lines = [l for l, _ in DESCRIBER.describe(mod_stats(m), "stat_descriptions")]
        if not lines:
            continue
        # A "nearby enemy" display stat isn't shown on the item (Path of Building drops that line too).
        for index, fam in enumerate(fam_ids(m)):
            if "LocalDisplayNearbyEnemy" in fam and len(lines) > index + 1:
                del lines[index]
                break
        # Jewel-domain mods with the "default" spawn tag roll on any jewel; on other items they can't.
        weights = [("jewel" if m["Domain"] == DOMAIN["jewel"] and tags_t[t]["Id"] == "default" else tags_t[t]["Id"], w)
                   for t, w in zip(m["SpawnWeight_Tags"], m["SpawnWeight_Values"])]
        kind_text = {"Corrupted": "Corrupted"}.get(gen(m), gen(m) if affix(m) else "")
        if gen(m) == "Intrinsic" and "SpecialCorruption" in m["Id"]:
            kind_text = "SpecialCorrupted"
        out.append({"id": m["Id"], "type": kind_text, "affix": m["Name"] or "", "level": m["Level"],
                    "group": mod_types[m["ModType"]]["Name"], "lines": lines, "weights": weights})
    return out


def spawn_weight(mod, tags):
    """The first of the mod's weight tags that the base has decides its weight (0 = can't roll)."""
    for tag, weight in mod["weights"]:
        if tag in tags:
            return weight
    return 0


def template(lines):
    return "; ".join(RANGE.sub("#", l) for l in lines)


def base_label(b):
    """Armour pieces by defence type (Armour, Evasion/Energy Shield…), everything else by base name."""
    return b.get("subType") or b["name"]


def mod_section(title, mods, bases, intro=None, kind_label=str.lower):
    """Tier tables for the mods that can roll on any of `bases`, grouped by mod group. Every row names its type
    (prefix, suffix …) so a grep hit is complete without its heading."""
    groups = defaultdict(list)
    for m in mods:
        on = [(b, spawn_weight(m, b.get("tags") or {})) for b in bases]
        on = [(b, w) for b, w in on if w]
        if on:
            groups[(m["type"], m["group"])].append((m, on))
    if not groups:
        return []
    out = [f"## {title}", ""] + ([intro, ""] if intro else [])
    names_by_label = defaultdict(set)
    for b in bases:
        names_by_label[base_label(b)].add(b["name"])
    for (kind, _), entries in sorted(groups.items(), key=lambda g: (g[0][0], template(max(
            g[1], key=lambda e: e[0]["level"])[0]["lines"]).lower())):
        entries.sort(key=lambda e: -e[0]["level"])
        head = template(entries[0][0]["lines"])
        label = kind_label(kind)
        out += [f"### {head}" + (f" ({label})" if label else ""), ""]
        rows = []
        for tier, (m, on) in enumerate(entries, 1):
            on_by_label = defaultdict(set)
            for b, _ in on:
                on_by_label[base_label(b)].add(b["name"])
            # a label stands for all its bases; name the bases when the mod rolls on only some (Grasping Mail)
            full = {lab for lab, names in on_by_label.items() if names == names_by_label[lab]}
            parts = sorted(full) + sorted(n for lab in on_by_label.keys() - full for n in on_by_label[lab])
            only = "" if full == names_by_label.keys() else ", ".join(parts)
            rows.append({"Tier": f"T{tier}", "Type": label, "Affix": m["affix"], "Item level": m["level"],
                         "Effect": "; ".join(m["lines"]), "Only on": only})
        headers = ["Tier", "Type", "Affix", "Item level", "Effect", "Only on"]
        headers = [h for h in headers if any(r[h] for r in rows) or h in ("Tier", "Item level", "Effect")]
        out += [md_table(headers, [[r[h] for h in headers] for r in rows]), ""]
    return out


def build_mods():
    groups = defaultdict(list)
    for b in game_bases():
        groups[base_group(b)].append(b)
    veiled = game_mods("veiled")
    corrupted = game_mods("corrupted")
    idx = []
    for group, bases in sorted(groups.items()):
        regular = game_mods(MOD_KINDS.get(group, "item"))
        out = [f"# {group} modifiers", "",
               f"Modifiers that can roll on {group.lower()}. One table per mod group (only one mod of a group per "
               "item); T1 = highest tier. Item level = minimum item level for that tier. \"Only on\" = the base types "
               "it's limited to.", ""]
        out += mod_section("Prefixes and suffixes", [m for m in regular if m["type"] in ("Prefix", "Suffix")], bases)
        out += mod_section("Desecrated modifiers", [m for m in veiled if m["type"] in ("Prefix", "Suffix")], bases,
                           "The game's desecrated (veiled) modifiers.",
                           lambda kind: f"desecrated {kind.lower()}")
        out += mod_section("Corrupted implicits", corrupted, bases,
                           "Implicits a corruption can add.", lambda kind: "corrupted implicit")
        if len(out) <= 4:
            continue
        write(f"mods/{slug(group)}.md", "\n".join(out))
        idx.append([f"[{group}]({slug(group)}.md)", sum(1 for line in out if line.startswith("### "))])
    n_way = build_waystone_mods()
    idx.append(["[Waystones](waystones.md)", n_way])
    n_fists = build_fists_of_stone()
    idx.append(["[Fists of Stone (Way of the Stonefist)](fists-of-stone.md)", n_fists])
    write("mods/_index.md", "\n".join([
        "# Modifiers", "",
        "Random modifiers (prefixes and suffixes) that can roll on each item class, with tiers, item levels "
        "and roll ranges; plus desecrated modifiers and corrupted implicits per class. Unique mods are in "
        "`../items/uniques/`, essence mods in `../items/essences.md`.", "",
        "- Magic items have 1 prefix and 1 suffix; rares up to 3 prefixes and 3 suffixes (glossary: " + glossary_link("Item Rarity", "..") + "). Only one mod per group.",
        "- Which mods a base can get comes from its tags: the first of a mod's weight tags that the base has "
        "decides whether it can roll (weight 0 = it can't). The game data gives every rollable mod weight 1, "
        "so how common a mod is isn't in the data.",
        "- Values in ( ) are roll ranges.", "",
        md_table(["Item class", "Mod groups"], idx)]))


HAND_WRAPS = "HandWraps"  # the game's Mods-table prefix for the Fists of Stone version of a glove mod


def build_fists_of_stone():
    """mods/fists-of-stone.md: what Way of the Stonefist turns glove mods into. The game's Mods table holds a
    'HandWraps<id>' copy of each glove mod it transforms (rare and magic affixes and unique mods); this pairs each
    with mod <id>. Unique gloves come from Path of Building's export files, which list each unique's mod ids.
    Returns the number of mod groups."""
    mods, mod_types = table("Mods"), table("ModType")
    by_id = {m["Id"].rstrip("_"): i for i, m in enumerate(mods)}  # ids differ only in trailing "_" (Rating7__)
    gems, bases = table("SkillGems"), table("BaseItemTypes")
    granted = defaultdict(list)  # mod index -> skills it grants (ModGrantedSkills; no stat text for these)
    for r in table("ModGrantedSkills"):
        granted[r["Mod"]].append(f"Grants Skill: {bases[gems[r['Skill']]['BaseItemType']]['Name']}")
    text = lambda i: "; ".join(granted[i] + mod_lines(i)) or "(no visible text)"
    paired, orphans = set(), []
    groups = defaultdict(list)
    for i, m in enumerate(mods):
        if not m["Id"].startswith(HAND_WRAPS) or "Implicit" in m["Id"]:
            continue
        src = by_id.get(m["Id"][len(HAND_WRAPS):].rstrip("_"))
        if src is None:
            orphans.append(i)
            continue
        paired.add(src)
        s = mods[src]
        if GEN_TYPE.get(s["GenerationType"]) not in ("Prefix", "Suffix"):
            continue  # unique mods: listed per unique below
        kind = GEN_TYPE[s["GenerationType"]].lower()
        if s["Domain"] == DOMAIN["veiled"]:
            kind = f"desecrated {kind}"
        groups[(mod_types[s["ModType"]]["Name"], kind)].append((s["Level"], s["Name"] or "", src, i))
    out = ["# Fists of Stone modifiers", "",
           "Martial Artist's Way of the Stonefist turns equipped gloves into the Fists of Stone base and their explicit "
           "modifiers into \"more powerful related Modifiers\". The game's Mods table holds a Fists of Stone version "
           "of each glove mod it transforms (internal id `HandWraps` + the mod's id); this page pairs them by id. "
           "The pairing is by id only: the data has no table that says the game applies it this way. Every row "
           "names both mods, so one grep hit is complete.", "",
           "## Rare and magic glove modifiers", "",
           "One table per mod group of the normal glove mod. Item level = the normal mod's minimum item level "
           "(its tier). Roll ranges of the Fists of Stone version are its own; how a rolled value carries over "
           "isn't in the data.", ""]
    for (group, kind), rows in sorted(groups.items(), key=lambda g: (g[0][1], template(mod_lines(g[1][0][2])))):
        rows.sort()
        out += [f"### {template(mod_lines(rows[0][2]))} ({kind})", "",
                md_table(["Type", "Affix", "Item level", "Glove mod", "As Fists of Stone"],
                         [[kind, cell(affix), str(lvl), cell(text(src)), cell(text(fos))]
                          for lvl, affix, src, fos in rows]), ""]
    out += ["## Unique gloves", "",
            "Each unique glove's current mods (Path of Building export) and their Fists of Stone versions. Glove "
            "mods are shown with the game's roll range; a unique's own range can differ (see its page). "
            "\"No Fists of Stone version\" = the data has no `HandWraps` copy of that mod; such mods probably stay as "
            "they are (poe2db's Fists of Stone uniques show them unchanged), but the game data doesn't say.", ""]
    export = (POB / "Export" / "Uniques" / "gloves.lua").read_text("utf-8")
    for u in sorted((parse_unique(t) for t in re.findall(r"\[\[(.*?)\]\]", export, re.S)), key=lambda u: u["name"]):
        rows = []
        for line in u["implicits"] + u["mods"]:
            m = re.match(r"^(\([^)]*\) )?([A-Za-z0-9_]+)", line)
            src = by_id.get(m.group(2).rstrip("_")) if m else None
            if src is None:
                continue
            fos = by_id.get(HAND_WRAPS + mods[src]["Id"].rstrip("_"))
            rows.append([u["name"], (m.group(1) or "") + cell(text(src)),
                         cell(text(fos)) if fos is not None else "No Fists of Stone version (likely unchanged)"])
        page = f"../items/uniques/gloves/{slug(u['name'])}.md"
        link = f"[{u['name']}]({page})" if (KB / "items" / "uniques" / "gloves" / f"{slug(u['name'])}.md").exists() \
            else u["name"]
        out += [f"### {link} ({u['base']})", "", md_table(["Unique", "Unique mod", "As Fists of Stone"], rows), ""]
    if orphans:
        out += ["## Fists of Stone mods with no matching glove mod", "",
                "`HandWraps` mods whose source id isn't in the Mods table under that name (probably uniques Path of "
                "Building doesn't have yet, or renamed source mods):", ""]
        out += [f"- `{mods[i]['Id']}`: {text(i)}" for i in orphans]
    write("mods/fists-of-stone.md", "\n".join(out))
    return len(groups)


def build_waystone_mods():
    """Waystone prefixes/suffixes from game data (PoB2 has no waystone mod list)."""
    tags_t, mods_t, classes = table("Tags"), table("Mods"), table("ItemClasses")
    stones = [b for b in table("BaseItemTypes") if b["ItemClass"] is not None
              and classes[b["ItemClass"]]["Id"] == "Map" and b["Name"].startswith("Waystone")]
    stone_tags = [(b, {tags_t[t]["Id"] for t in b["Tags"]} | {"default"}) for b in stones]
    rows_by_group = defaultdict(list)
    for m in mods_t:
        if m["Domain"] not in (6, 28) or m["GenerationType"] not in (1, 2):
            continue
        mod = {"weights": [(tags_t[t]["Id"], v) for t, v in zip(m["SpawnWeight_Tags"], m["SpawnWeight_Values"])]}
        on = [(b, spawn_weight(mod, tags)) for b, tags in stone_tags]
        on = [(b, w) for b, w in on if w]
        if not on:
            continue
        lines = mod_lines(m["_index"], "map_stat_descriptions")
        kind = "prefix" if m["GenerationType"] == 1 else "suffix"
        tiers = sorted(re.search(r"\d+", b["Name"]).group() for b, _ in on)
        rows_by_group[(kind, m["ModType"])].append(
            [kind, m["Name"], "; ".join(lines) or m["Id"],
             f"{min(map(int, tiers))}–{max(map(int, tiers))}" if len(tiers) > 1 else tiers[0]])
    out = ["# Waystone modifiers", "", "Prefixes and suffixes that can roll on waystones (from the game data). "
           "Waystone tiers = the waystone tiers it can roll on.", ""]
    for (kind, _), rows in sorted(rows_by_group.items(), key=lambda g: (g[0][0], g[1][0][2])):
        rows.sort(key=lambda r: int(r[3].split("–")[0]))  # by lowest waystone tier
        out += [f"### {template([rows[-1][2]])} ({kind})", "",
                md_table(["Type", "Affix", "Effect", "Waystone tiers"], rows), ""]
    write("mods/waystones.md", "\n".join(out))
    return len(rows_by_group)


# ---------------------------------------------------------------- world, monsters, character

def unique_names(names):
    out = []
    for n in names:
        if n and "[" not in n and n not in out:
            out.append(n)
    return out


def monster_skills(mv):
    """Named skills of a monster (internal helper effects have no displayed name)."""
    ge_t, act = table("GrantedEffects"), table("ActiveSkills")
    names = [clean(act[ge_t[g]["ActiveSkill"]]["DisplayedName"]) for g in mv["GrantedEffects"]
             if ge_t[g]["ActiveSkill"] is not None]
    return [n for n in unique_names(names) if n not in ("Basic Attack", "Move")]


def act_titles():
    return {a["ActNumber"]: (clean(a["UI_Title"]) or f"Act {a['ActNumber']}", clean(a["Description"]))
            for a in table("Acts")}


def campaign_areas():
    """Campaign areas (G* = acts, P* = interludes), skipping duplicate instances of the same area."""
    out, seen = [], set()
    for i, a in enumerate(table("WorldAreas")):
        if not re.match(r"^[GP]\d", a["Id"]) or a["Id"].endswith("WorldMap") or not a["Name"] or "[" in a["Name"]:
            continue  # "[DNT]" = unused placeholder
        key = (a["Act"], a["Name"])
        if key in seen and not a["Bosses_MonsterVarietiesKeys"] and not a["HasWaypoint"]:
            continue
        seen.add(key)
        out.append((i, a))
    return out


def quest_rewards(quest_idx):
    offers = [o for o in table("QuestRewardOffers") if o["QuestKey"] == quest_idx]
    rewards = defaultdict(list)
    for r in table("QuestRewards"):
        rewards[r["RewardOffer"]].append(r)
    lines = []
    for o in offers:
        items = []
        for r in sorted(rewards[o["_index"]], key=lambda r: r["RewardOrder"]):
            name = table("BaseItemTypes")[r["Reward"]]["Name"]
            extra = [f"×{r['RewardStack']}"] if r["RewardStack"] > 1 else []
            if r["Characters"]:
                extra.append(", ".join(table("Characters")[c]["Name"] for c in r["Characters"]) + " only")
            items.append(name + (f" ({'; '.join(extra)})" if extra else ""))
        items = unique_names(items)
        if items:
            lines.append(("Choose one: " if len(items) > 1 else "") + " | ".join(items))
    return lines


def build_campaign():
    titles, areas_t = act_titles(), table("WorldAreas")
    mv = table("MonsterVarieties")
    by_act = defaultdict(list)
    for i, a in campaign_areas():
        by_act[a["Act"]].append((i, a))
    quests = defaultdict(list)
    for qi, q in enumerate(table("Quest")):
        if q["Name"] and "[" not in q["Name"]:  # an act number missing from Acts is no act (league quests)
            quests[q["Act"] if q["Act"] in titles or q["Act"] in by_act else 0].append((qi, q))
    reward_types = table("QuestRewardType")
    idx = []
    titles.setdefault(0, ("Other quests", "Quests the data files under no act (e.g. the Trial of the Sekhemas)."))
    for act in sorted(set(by_act) | set(quests)):  # some acts have quests but no areas (endgame)
        areas = by_act.get(act, [])
        title, desc = titles.get(act, (f"Act {act}", ""))
        file = slug(title)
        out = [f"# {title}", ""] + ([desc, ""] if desc else [])
        out += ["## Areas", "", "In game data order (roughly the order you reach them).", ""] if areas else \
            ["No campaign areas for this act in the game data; only its quests are listed.", ""]
        for i, a in areas:
            facts = [f"Area level {a['AreaLevel']}"] + (["town"] if a["IsTown"] else []) + \
                    (["waypoint"] if a["HasWaypoint"] else [])
            out += [f"### {a['Name']}", "", " · ".join(facts)]
            bosses = unique_names(mv[b]["Name"] for b in a["Bosses_MonsterVarietiesKeys"])
            if bosses:
                out.append("Bosses: " + ", ".join(bosses))
            links = unique_names(areas_t[c]["Name"] for c in a["Connections"] if areas_t[c]["Name"] != a["Name"])
            if links:
                out.append("Connects to: " + ", ".join(links))
            out.append("")
        if quests[act]:
            out += ["## Quests", ""]
            for qi, q in quests[act]:
                out += [f"### {q['Name']}", ""]
                where = unique_names(areas_t[w]["Name"] for w in q["WorldAreas"])
                if where:
                    out.append("Areas: " + ", ".join(where))
                kinds = unique_names(reward_types[t]["Name"] for t in q["NormalReward"])
                if kinds:
                    out.append("Reward: " + ", ".join(kinds))
                out += [f"- {line}" for line in quest_rewards(qi)] + [""]
        write(f"world/campaign/{file}.md", "\n".join(out))
        levels = [a["AreaLevel"] for _, a in areas if a["AreaLevel"] and not a["IsTown"]]
        towns = unique_names(a["Name"] for _, a in areas if a["IsTown"])
        idx.append([f"[{title}]({file}.md)", len(areas), f"{min(levels)}–{max(levels)}" if levels else "",
                    ", ".join(towns), len(quests[act])])
    write("world/campaign/_index.md", "\n".join([
        "# Campaign", "", "Acts: areas with level, waypoints, bosses and connections; quests with "
        "rewards.", "", md_table(["Act", "Areas", "Area levels", "Towns", "Quests"], idx)]))


def build_endgame_maps():
    areas_t, mv = table("WorldAreas"), table("MonsterVarieties")
    content, biomes = table("EndgameMapContent"), table("EndgameMapBiomes")
    strings = table("ClientStrings2")
    biome_by_tag = {b["AreaTag"]: clean(b["Name"]) for b in biomes if b["AreaTag"] is not None}
    seen, rows = set(), []
    for m in sorted(table("EndgameMaps"), key=lambda m: areas_t[m["WorldArea"]]["Name"]):
        a = areas_t[m["WorldArea"]]
        if not a["Name"] or "[" in a["Name"] or a["Name"] in seen:
            continue
        seen.add(a["Name"])
        objective = clean(strings[m["ObjectiveDescription"]]["Text"]) if m["ObjectiveDescription"] is not None else ""
        notes = " ".join(clean(m[key]) for key in ("SpecialMapText", "SpecialMapHelpText") if clean(m[key]))
        rows.append([a["Name"], a["AreaLevel"], "yes" if a["IsUniqueMapArea"] else "",
                     ", ".join(unique_names(biome_by_tag[t] for t in a["Tags"] if t in biome_by_tag)),
                     ", ".join(unique_names(mv[b]["Name"] for b in a["Bosses_MonsterVarietiesKeys"])),
                     ", ".join(unique_names(clean(content[c]["Name"]) for c in m["MapContent"])),
                     objective, notes, clean(m["SpecialMapFlavourText"]) or clean(m["FlavourText"])])
    out = ["# Atlas maps", "", "Endgame map areas (what a waystone opens), one row per map: area level, whether it's "
           "a unique map, biome, boss, possible map content, objective, special rules, flavour text.", "",
           md_table(["Map", "Area level", "Unique", "Biome", "Boss", "Map content", "Objective", "Notes", "Flavour"],
                    rows), "",
           "## Biomes", "", ", ".join(clean(b["Name"]) for b in biomes if clean(b["Name"]))]
    write("world/endgame/maps.md", "\n".join(out))


def build_tablets():
    tags_t, mods_t, classes = table("Tags"), table("Mods"), table("ItemClasses")
    tablets = [b for b in table("BaseItemTypes") if b["ItemClass"] is not None
               and classes[b["ItemClass"]]["Id"] == "TowerAugmentation" and b["Name"]]
    out = ["# Tablets", "", "Glossary: \"Tablets are special items that can be used in the Map Device to add more "
           "Endgame Mechanics to Maps on your Atlas.\" Implicit = the "
           "tablet's own effect; then the prefixes and suffixes only it can roll. Every tablet can also roll the ones "
           "under \"Any tablet\". Values in ( ) are roll ranges.", ""]

    def rollable(b):
        tags = {tags_t[t]["Id"] for t in b["Tags"]} | {"default"}
        return {m["_index"] for m in mods_t if m["GenerationType"] in (1, 2) and m["Domain"] == b["ModDomain"]
                and spawn_weight({"weights": [(tags_t[t]["Id"], v) for t, v in
                                              zip(m["SpawnWeight_Tags"], m["SpawnWeight_Values"])]}, tags)}

    def mod_table(indexes):
        rows = [["prefix" if mods_t[i]["GenerationType"] == 1 else "suffix", mods_t[i]["Name"], mods_t[i]["Level"],
                 "; ".join(mod_lines(i, "tablet_stat_descriptions")) or mods_t[i]["Id"]] for i in indexes]
        return [md_table(["Type", "Affix", "Item level", "Effect"], sorted(rows, key=lambda r: (r[0], r[3]))), ""]

    pools = [rollable(b) for b in tablets]
    shared = set.intersection(*pools)
    out += ["## Any tablet", "", *mod_table(shared)]
    for b, pool in zip(tablets, pools):
        out += [f"## {b['Name']}", ""]
        for mi in b["Implicit_Mods"]:
            out += [f"Implicit: {'; '.join(mod_lines(mi, 'tablet_stat_descriptions')) or mods_t[mi]['Id']}"]
        out.append("")
        if pool - shared:
            out += mod_table(pool - shared)
    write("world/endgame/tablets.md", "\n".join(out))


def build_bosses():
    titles = act_titles()
    mv = table("MonsterVarieties")

    def boss_line(b, where):
        m = mv[b]
        parts = [f"life ×{m['LifeMultiplier'] / 100:g}", f"damage ×{m['DamageMultiplier'] / 100:g}"]
        skills = monster_skills(m)
        if skills:
            parts.append("skills: " + ", ".join(skills))
        return f"- **{m['Name']}** ({where}): " + " · ".join(parts)

    out = ["# Bosses", "", "Bosses by where they're fought. life/damage × = the monster's own base multiplier over a "
           "normal monster of the same level (game data); rarity, area and map modifiers come on top and aren't "
           "included. Skills = the boss's named skills; many boss abilities have no name in the data.",
           ""]
    by_act = defaultdict(list)
    for i, a in campaign_areas():
        by_act[a["Act"]].append(a)
    for act, areas in sorted(by_act.items()):
        lines = []
        for a in areas:
            for b in unique_names_idx(a["Bosses_MonsterVarietiesKeys"], mv):
                lines.append(boss_line(b, f"{a['Name']}, area level {a['AreaLevel']}"))
        if lines:
            out += [f"## {titles.get(act, (f'Act {act}',))[0]}", ""] + unique_names(lines) + [""]
    maps, other, trials = [], [], []
    for a in table("WorldAreas"):
        if not a["Bosses_MonsterVarietiesKeys"] or not a["Name"] or "[" in a["Name"]:
            continue
        if a["Id"].startswith("Sanctum_"):
            target = trials
        elif a["Act"] == 10 and not a["Id"].startswith("BossRush"):  # Boss Rush = event/test areas
            target = maps if a["Id"].startswith("Map") else other
        else:
            continue
        for b in unique_names_idx(a["Bosses_MonsterVarietiesKeys"], mv):
            target.append(boss_line(b, f"{a['Name']}, area level {a['AreaLevel']}"))
    # Pinnacle fights the area data doesn't link to their boss (e.g. The Burning Monolith)
    atlas = [i for i, m in enumerate(mv) if "/AtlasBosses/" in m["Id"] and "Clone" not in m["Id"]
             and m["LifeMultiplier"] >= 200]  # leaves out the bosses' minions
    out += ["## Endgame: pinnacle and other bosses", ""] + sorted(unique_names(other)) +            [boss_line(b, "atlas pinnacle boss") for b in unique_names_idx(atlas, mv)] + [""]
    out += ["## Trial of the Sekhemas", ""] + unique_names(trials) + [""]
    out += ["## Endgame: map bosses", ""] + sorted(unique_names(maps))
    write("monsters/bosses.md", "\n".join(out))


def unique_names_idx(idxs, mv):
    out, names = [], set()
    for i in idxs:
        n = mv[i]["Name"]
        if n and "[" not in n and n not in names:
            names.add(n)
            out.append(i)
    return out


SPECTRE_EXCLUDED_IDS = ("NPC", "TestSpawn", "Mtx", "InsectTest", "TEMP", "GenericTest", "PhysicsTest", "Royale")


def spawn_locations(name):
    """Areas whose monster packs contain a monster of this name (as Path of Building's minion export finds them)."""
    packs, areas, tags_t = table("MonsterPacks"), table("WorldAreas"), table("Tags")
    mv = table("MonsterVarieties")
    pack_ids = [e["MonsterPacksKey"] for e in table("MonsterPackEntries")
                if e["MonsterPacksKey"] is not None and e["MonsterVarietiesKey"] is not None
                and mv[e["MonsterVarietiesKey"]]["Name"] == name]
    pack_ids += [p["_index"] for p in packs if any(mv[m]["Name"] == name for m in p["AdditionalMonsters"] + p["BossMonsters"])]
    maps_by_pack = defaultdict(list)
    for m in table("EndGameMaps"):
        for p in m["MonsterPacks"]:
            maps_by_pack[p].append(m["WorldArea"])

    def label(area, map_suffix_only=False):
        if not area["Name"] or area["Name"] == "NULL" or "DNT" in area["Name"]:
            return None
        if any(tags_t[t]["Id"] == "map" for t in area["Tags"]):
            return f"{area['Name']} (Map)"
        if not map_suffix_only and (m := re.match(r"Sanctum_(\d+)", area["Id"])):
            return f"{area['Name']} (Floor {m.group(1)})"
        if area["Act"] and area["Act"] != 10 and (map_suffix_only or area["Name"] != "Trial of the Sekhemas"):
            return f"{area['Name']} (Act {area['Act']})"
        return area["Name"]

    names = []
    for p in pack_ids:
        found = [label(areas[a]) for a in packs[p]["WorldAreas"]]
        found += [label(areas[a], True) for a in maps_by_pack[p] if a is not None]
        for n in found:
            if n and n not in names:
                names.append(n)
    return ["Found in Maps" if n == "The Ziggurat Refuge" else n for n in sorted(names)]


@cache
def game_spectres():
    """Monsters that can be bound as spectres: the game's spectre flag plus Path of Building's spectre-list filters
    (no bosses except beasts, no summoned/test/NPC monsters, ...). Versions that render the same row are merged
    by build_spectres."""
    mv, types, res, cats = table("MonsterVarieties"), table("MonsterTypes"), table("MonsterResistances"), table("MonsterCategories")
    mods, tags_t, ges = table("Mods"), table("Tags"), table("GrantedEffects")
    override = {o["Monster"]: o["Spectre"] for o in table("SpectreOverrides") if o["Spectre"] is not None}
    seen, out = set(), []
    for m in mv:
        beast = m["MonsterCategory"] is not None and cats[m["MonsterCategory"]]["Name"] == "Beast"
        name = m["Name"] or ""
        if (m.get("NotSpectre") is not False or (m["BossHealthBar"] and not beast)
                or types[m["MonsterType"]]["IsSummoned"] or any(x in m["Id"] for x in SPECTRE_EXCLUDED_IDS)
                or any(x in name for x in ("DNT", "Daemon", "Invisible")) or "NoAI" in (m["AISFile"] or "")
                or not m["GrantedEffects"]
                or any(mods[i]["Id"] == "CannotBeUsedAsMinion" for i in m["Mods"] + m["Mods2"])
                or any(tags_t[t]["Id"] == "unusable_corpse" for t in m["Tags"])):
            continue
        s = mv[override.get(m["_index"], m["_index"])]  # the spectre version of this monster, if it has one
        if s["_index"] in seen:
            continue
        seen.add(s["_index"])
        t = types[s["MonsterType"]]
        r = res[t["MonsterResistances"][0]] if t["MonsterResistances"] else None
        resist = lambda col: (r[col] or [0])[0] if r else 0  # Fire1 = normal monsters, Fire3 = rare (companions)
        xp = s["ExperienceMultiplier"] / 100
        out.append({
            "id": s["Id"], "name": s["Name"],
            "monsterCategory": cats[s["MonsterCategory"]]["Name"] if s["MonsterCategory"] is not None else "",
            "life": s["LifeMultiplier"] / 100, "damage": s["DamageMultiplier"] / 100,
            "armour": t["Armour"] / 100, "evasion": t["Evasion"] / 100, "energyShield": t["EnergyShieldFromLife"] / 100,
            **{f"{e}Resist": resist(f"{e.title()}1") for e in ("fire", "cold", "lightning", "chaos")},
            **{f"companion{e}Resist": resist(f"{e}3") for e in ("Fire", "Cold", "Lightning", "Chaos")},
            # Spirit costs: Path of Building's formulas from the experience multiplier (not in the game data)
            "spectreReservation": math.floor(xp ** 0.75 * 50),
            "companionReservation": float(f"{math.floor(math.sqrt(xp) * 100) / 100 * 30:.2f}"),
            "spawnLocation": spawn_locations(s["Name"]), "skillList": [ges[g]["Id"] for g in s["GrantedEffects"]],
        })
    return out


def build_spectres():
    ge_by_id = {g["Id"]: g for g in table("GrantedEffects")}
    act = table("ActiveSkills")

    def skills(s):
        names = []
        for gid in s.get("skillList") or []:
            g = ge_by_id.get(gid)
            if g and g["ActiveSkill"] is not None:
                names.append(clean(act[g["ActiveSkill"]]["DisplayedName"]))
        return ", ".join(n for n in unique_names(names) if n not in ("Basic Attack", "Move"))

    def res(s, prefix=""):
        key = (lambda e: f"{prefix}{e}Resist") if not prefix else (lambda e: f"companion{e}Resist")
        return "/".join(str(s.get(key(e), 0)) for e in ("fire", "cold", "lightning", "chaos")) if not prefix else \
            "/".join(str(s.get(f"companion{e}Resist", 0)) for e in ("Fire", "Cold", "Lightning", "Chaos"))

    rows = []
    for s in sorted(game_spectres(), key=lambda s: (s.get("monsterCategory", ""), s["name"])):
        defence = ", ".join(f"{k} ×{s[k]:g}" for k in ("armour", "evasion", "energyShield") if s.get(k))
        beast = s.get("monsterCategory") == "Beast"  # the Companion skill summons a "Beast Companion"
        row = [s["name"], s.get("monsterCategory", ""), f"×{s['life']:g}", f"×{s['damage']:g}", defence,
               res(s), res(s, "c") if beast else "—", s.get("spectreReservation", ""),
               f"{s['companionReservation']:g}" if beast else "—",
               "; ".join(s.get("spawnLocation") or []), skills(s)]
        if row not in rows:  # several monster versions often share every listed value
            rows.append(row)
    write("monsters/spectres-and-companions.md", "\n".join([
        "# Spectres and companions", "",
        f"{len(rows)} monsters that can be bound as a spectre (the game's spectre flag, filtered the way Path of "
        "Building's spectre list is: no bosses except beasts, no summoned, test or NPC monsters). Beasts can also be "
        "companions (the Companion skill summons a \"Beast Companion\"); companion columns are filled only for them. "
        "Life/damage × = multiplier over a normal monster; armour etc. × = fraction of a normal monster's value. "
        "Resists = fire/cold/lightning/chaos as a spectre and as a companion. Spirit = Spirit reserved as spectre / "
        "as companion, from Path of Building's formulas on the monster's experience multiplier (the game data has no "
        "Spirit cost). Grep the monster name.", "",
        md_table(["Monster", "Category", "Life", "Damage", "Defences", "Resists (spectre)", "Resists (companion)",
                  "Spirit (spectre)", "Spirit (companion)", "Found in", "Skills"], rows)]))


def build_buffs():
    seen, lines = set(), []
    for b in table("BuffDefinitions"):
        name, desc = clean(b["Name"]), clean(b["Description"])
        if b["Invisible"] or not name or not desc or "[" in b["Name"] and "DNT" in b["Name"]:
            continue
        key = (name, desc)
        if key not in seen:
            seen.add(key)
            lines.append(f"- **{name}**: {desc.replace(chr(10), ' ')}")
    write("mechanics/buffs-and-ailments.md", "\n".join([
        "# Buffs, debuffs and ailments", "",
        f"{len(lines)} visible buff and debuff names with their tooltip text (the game files also keep some from "
        "old or removed content). For full explanations of ailments and mechanics, see the glossary (" + glossary_link("Ignite", "..") + " and the other files in `glossary/`). Grep the "
        "name.", ""] + sorted(lines, key=str.lower)))


CHARACTER_CONSTANTS = [
    ("life_per_level", "Maximum life per character level"), ("mana_per_level", "Maximum mana per character level"),
    ("accuracy_rating_per_level", "Accuracy rating per character level"),
    ("base_evasion_rating", "Base evasion rating"),
    ("base_maximum_all_resistances_%", "Maximum resistances (%)"),
    ("maximum_physical_damage_reduction_%", "Physical damage reduction cap (%)"),
    ("object_inherent_base_maximum_block_%_from_ot", "Block chance cap (%)"),
    ("energy_shield_recharge_rate_per_minute_%", "Energy shield recharge (% per minute)"),
    ("character_inherent_mana_regeneration_rate_per_minute_%", "Inherent mana regeneration (% per minute)"),
    ("unarmed_base_critical_strike_chance", "Unarmed critical hit chance (1/100 %)"),
    ("base_critical_hit_damage_bonus", "Base critical damage bonus (%)"),
    ("max_endurance_charges", "Maximum endurance charges"), ("max_frenzy_charges", "Maximum frenzy charges"),
    ("max_power_charges", "Maximum power charges"), ("base_number_of_weapon_sets", "Weapon sets"),
    ("base_presence_radius", "Presence radius (1/10 metres)"),
    ("base_maximum_number_of_stored_corpses", "Corpses you can store"),
]


def character_constants():
    """`key = value` lines in the Stats and Pathfinding blocks of the game file Metadata/Characters/Character.ot."""
    raw = (GAME_FILES / "metadata" / "characters" / "character.ot").read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    consts, block = {}, False
    for line in text.splitlines():
        if line.startswith(("Stats", "Pathfinding")):
            block = True
        elif line.startswith("}"):
            block = False
        elif block and "=" in line:
            key, _, value = re.sub(r"\s+", "", line).partition("=")
            consts[key] = int(value) if re.fullmatch(r"-?\d+", value) else value
    return consts


def build_character():
    consts = character_constants()
    rows = [[label, consts[k], f"`{k}`"] for k, label in CHARACTER_CONSTANTS if k in consts]
    classes = tree()["classes"]
    xp = sorted(table("ExperienceLevels"), key=lambda r: r["Level"])
    out = ["# Character basics", "",
           "Base values every character starts from (game file Character.ot) and the "
           "experience table. Attribute effects: see the glossary: " + ", ".join(glossary_link(a, "..") for a in ("Strength", "Dexterity", "Intelligence")) + ".", "",
           "## Constants", "", md_table(["Value", "Amount", "Game stat"], rows), "",
           "## Starting attributes", "",
           md_table(["Class", "Str", "Dex", "Int"], [[c["name"], c["base_str"], c["base_dex"], c["base_int"]]
                                                     for c in classes]), "",
           "## Experience", "", "Total experience needed to reach each level.", "",
           md_table(["Level", "Experience"], [[r["Level"], f"{r['Experience']:,}"] for r in xp])]
    write("mechanics/character.md", "\n".join(out))


# ---------------------------------------------------------------- mechanics

def build_glossary():
    """mechanics/glossary/<term>.md, one file per keyword; a term with several definitions keeps them all."""
    entries = sorted(table("KeywordPopups"), key=lambda k: (clean(k["Term"]) or k["Id"]).lower())
    terms = {}  # slug -> (term, [definitions])
    for k in entries:
        term, text = clean(k["Term"]) or k["Id"], clean(k["Definition"])
        if not text:
            continue
        name, texts = terms.setdefault(slug(term), (term, []))
        if not any(text in t for t in texts):  # skip a definition another one already contains
            texts[:] = [t for t in texts if t not in text] + [text]
    for s, (term, texts) in terms.items():
        write(f"mechanics/glossary/{s}.md", "\n\n".join([f"# {term}"] + texts))
    letters = defaultdict(list)
    for s, (term, _) in sorted(terms.items()):
        letters[s[0].upper()].append(term)
    write("mechanics/glossary/_index.md", "\n".join(
        ["# Glossary", "", f"{len(terms)} in-game keyword tooltips (the text shown when hovering a highlighted "
         "term), one file per term. File name = the term in lowercase with dashes: `Heavy Stun` -> `heavy-stun.md`. "
         "To find which terms mention something, grep this folder.", ""]
        + [f"- **{letter}**: {', '.join(names)}" for letter, names in sorted(letters.items())]))
    return terms


def glossary_link(term, up):
    """Relative link to a glossary file; fails the build if the term doesn't exist."""
    path = KB / "mechanics" / "glossary" / f"{slug(term)}.md"
    assert path.exists(), f"glossary term missing: {term}"
    return f"[{term}]({up}/mechanics/glossary/{slug(term)}.md)"


# ---------------------------------------------------------------- main

def source_md():
    manifest = json.loads((ROOT / "game-data" / "manifest.json").read_text("utf-8"))
    commit = subprocess.run(["git", "-C", str(ROOT / "pob2"), "log", "-1", "--format=%h %cs"],
                            capture_output=True, text=True).stdout.strip()
    write("SOURCE.md", "\n".join([
        "# Source", "",
        f"- Game data: Steam build {manifest['steamBuildId']}, exported {manifest['exportedAt'][:10]} "
        f"(`../game-data`, schema github.com/poe-tool-dev/dat-schema): every table, stat description file, the "
        f"passive tree graph, item type files and Character.ot.",
        f"- Path of Building PoE2 commit {commit} (`../pob2`): which gems are live, and uniques.", "",
        "Regenerate: `node ../tools/export_game_data.mjs`, `git -C ../pob2 pull`, then `python build_kb.py`."]))


def main():
    for name in GENERATED:
        p = KB / name
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    nodes = tree_nodes()
    adj = tree_graph(nodes)
    near = nearest_starts(nodes, adj)
    build_glossary()  # first: other pages link to its files
    gems = gems_by_name()
    grants = passive_skill_grants(nodes)
    for item_grants in (build_bases(gems), build_uniques(gems)):
        for skill, sources in item_grants.items():
            grants[skill_name(skill, gems)] += sources
    build_gems(grants)
    k, n = build_passives(nodes, adj, near, gems)
    build_classes(nodes, adj, gems)
    build_currency()
    build_mods()
    build_essences()
    build_soul_cores()
    build_timeless_jewels()
    build_campaign()
    build_endgame_maps()
    build_tablets()
    build_bosses()
    build_spectres()
    build_buffs()
    build_character()
    source_md()
    print(f"{len(list((KB / 'skills').glob('[!_]*.md')))} skills, "
          f"{len(list((KB / 'supports').glob('[!_]*.md')))} supports, {k} keystones, {n} notables")
    if unknown_specials:
        print("Unknown stat description functions (values left raw):", ", ".join(sorted(unknown_specials)))
    if unmapped_classes:
        print("Equipment item classes left out (not in BASE_CLASSES):", ", ".join(sorted(unmapped_classes)))


if __name__ == "__main__":
    main()
