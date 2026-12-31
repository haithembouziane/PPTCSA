#!/usr/bin/env python3
"""Add the DDXPlus antecedents to the symptom tree and build the key-to-tree mapping.

Reads   input/abstract_tree_original.html, input/release_evidences.json,
        input/evidence_code_to_symptom_name.json
Writes  abstract_tree.html                         the tree, with an Antecedents section
        naive_bayes_model/data/feature_map.json    key -> tree name, type, values, question

The concept names of the antecedents are a draft. A clinician must review them.
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E = html.escape

# The data uses "yes" as UNABLE (53% of inguinal hernia patients, almost nobody else),
# but the released English and French questions ask if the patient is able.
QUESTION_FIX = {"E_150": "Are you unable to pass stools or gas since your symptoms increased?"}
TREE_FIX = {"E_150": ("stool_or_gas_passage", "polarity: unable")}
FIX_NOTE = ("Corrected. The released question asks if the patient is ABLE to pass stools or gas, "
            "but in the data a yes means UNABLE.")

# code: (concept, details)
ANTECEDENTS = {
    # conditions of the patient
    "E_102": ("condition", "name: hypertension, role: reason_for_visit"),
    "E_104": ("condition", "name: hypertension"),
    "E_105": ("condition", "name: heart_attack_or_angina, time: ever"),
    "E_108": ("condition", "name: poor_circulation"),
    "E_71": ("condition", "name: high_cholesterol"),
    "E_69": ("condition", "name: diabetes"),
    "E_107": ("condition", "name: stroke, time: ever"),
    "E_95": ("condition", "name: parkinson"),
    "E_37": ("condition", "name: cancer, stage: metastatic"),
    "E_34": ("condition", "name: cancer, stage: active"),
    "E_153": ("condition", "name: osteoporosis, status: treated"),
    "E_124": ("condition", "name: asthma"),
    "E_101": ("condition", "name: asthma, event: hospitalised, time: past_year"),
    "E_46": ("condition", "name: asthma, event: 2_or_more_attacks, time: past_year"),
    "E_123": ("condition", "name: copd"),
    "E_31": ("condition", "name: copd, intensity: severe"),
    "E_72": ("condition", "name: copd, event: flare_up, time: past_year"),
    "E_98": ("condition", "name: hiatal_hernia"),
    "E_125": ("condition", "name: gastroesophageal_reflux, time: ever"),
    "E_47": ("condition", "name: crohn_or_ulcerative_colitis"),
    "E_126": ("condition", "name: liver_cirrhosis"),
    "E_6": ("condition", "name: chronic_pancreatitis"),
    "E_24": ("condition", "name: anemia, time: ever"),
    "E_113": ("condition", "name: chronic_kidney_failure"),
    "E_197": ("condition", "name: protein_losing_kidney_disease"),
    "E_20": ("condition", "name: rheumatoid_arthritis"),
    "E_138": ("condition", "name: fibromyalgia"),
    "E_80": ("condition", "name: depression, time: ever"),
    "E_81": ("condition", "name: chronic_anxiety"),
    "E_139": ("condition", "name: heart_defect"),
    "E_22": ("condition", "name: heart_valve_disease"),
    "E_106": ("condition", "name: heart_failure"),
    "E_3": ("condition", "name: pericarditis, time: ever"),
    "E_19": ("condition", "name: hyperthyroidism"),
    "E_158": ("condition", "name: endocrine_disease"),
    "E_109": ("condition", "name: deep_vein_thrombosis, time: ever"),
    "E_18": ("condition", "name: cystic_fibrosis"),
    "E_186": ("condition", "name: obstructive_sleep_apnea, time: ever"),
    "E_21": ("condition", "name: spontaneous_pneumothorax, time: ever"),
    "E_5": ("condition", "name: fluid_in_lungs, time: ever"),
    "E_119": ("condition", "name: chronic_sinusitis"),
    "E_121": ("condition", "name: deviated_nasal_septum"),
    "E_120": ("condition", "name: nasal_polyps"),
    "E_12": ("condition", "name: food_allergy, intensity: severe"),
    "E_226": ("condition", "name: allergy_prone"),
    "E_227": ("condition", "name: immunosuppression"),
    "E_70": ("condition", "name: overweight"),
    "E_208": ("condition", "name: underweight"),
    # infections
    "E_2": ("infection", "name: hiv"),
    "E_116": ("infection", "name: cold, time: past_2_weeks"),
    "E_0": ("infection", "name: viral, time: recent"),
    "E_118": ("infection", "name: pneumonia, time: ever"),
    "E_27": ("infection", "name: sexually_transmitted, time: ever"),
    # family
    "E_165": ("family_history", "name: pneumothorax"),
    "E_25": ("family_history", "name: cluster_headache"),
    "E_99": ("family_history", "name: migraine, who: self_or_family"),
    "E_4": ("family_history", "name: croup, who: self_or_family"),
    "E_26": ("family_history", "name: anemia"),
    "E_28": ("family_history", "name: myasthenia_gravis"),
    "E_86": ("family_history", "name: allergies_hay_fever_or_eczema"),
    "E_87": ("family_history", "name: asthma"),
    "E_142": ("family_history", "name: asthma, who: mother"),
    "E_29": ("family_history", "name: psychiatric_illness"),
    "E_225": ("family_history", "name: cardiovascular_disease, age: under_50"),
    "E_224": ("family_history", "name: lung_cancer"),
    "E_223": ("family_history", "name: pancreatic_cancer"),
    # medicines and treatment
    "E_146": ("medication", "agent: new_oral_anticoagulant"),
    "E_100": ("medication", "agent: hormones"),
    "E_10": ("medication", "agent: nsaid, time: current_or_recent"),
    "E_184": ("medication", "agent: vasodilator"),
    "E_44": ("medication", "agent: corticosteroid"),
    "E_149": ("medication", "agent: calcium_channel_blocker"),
    "E_15": ("medication", "agent: antipsychotic, time: past_7_days"),
    "E_213": ("medication", "agent: decongestant_or_stimulant, time: recent"),
    "E_1": ("medication", "agent: oral_antibiotic, reason: ear_infection"),
    "E_147": ("medication", "route: injected_in_hospital, reason: nausea_or_agitation"),
    "E_8": ("treatment", "name: dialysis"),
    "E_209": ("treatment", "name: vaccination, status: up_to_date"),
    "E_196": ("surgery", "time: past_month"),
    "E_137": ("surgery", "name: lymph_node_removal, time: ever"),
    # past events
    "E_185": ("past_injury", "location: head, time: ever"),
    "E_110": ("immobility", "duration: over_3_days, time: past_4_weeks"),
    "E_160": ("birth_history", "event: premature_or_complication"),
    "E_141": ("reproductive_history", "event: first_period, age: under_12"),
    "E_11": ("reproductive_history", "event: breastfed, duration: over_9_months"),
    "E_167": ("reproductive_history", "event: pregnancy, status: known_or_suspected"),
    # substances, habits
    "E_79": ("substance_use", "agent: tobacco, time: current"),
    "E_191": ("substance_use", "agent: tobacco, time: former"),
    "E_222": ("substance_use", "agent: tobacco, route: secondhand"),
    "E_78": ("substance_use", "agent: alcohol, intensity: excessive"),
    "E_62": ("substance_use", "agent: stimulant_drugs"),
    "E_61": ("substance_use", "agent: intravenous_drugs"),
    "E_60": ("substance_use", "agent: energy_drinks"),
    "E_35": ("substance_use", "agent: coffee_or_tea"),
    "E_7": ("lifestyle", "name: poor_diet"),
    "E_143": ("lifestyle", "name: regular_exercise"),
    # contacts and risks
    "E_41": ("contact", "who: similar_symptoms, time: past_2_weeks"),
    "E_40": ("contact", "who: pertussis_case"),
    "E_73": ("contact", "who: ebola_case, time: past_month"),
    "E_115": ("contact", "kind: unprotected_sex, partners: several"),
    "E_189": ("contact", "kind: sex_with_hiv_positive, time: past_year"),
    "E_187": ("recent_food", "name: dark_fish_or_swiss_cheese"),
    "E_204": ("travel", "region: ?, time: past_4_weeks"),
    # living and work
    "E_48": ("living_situation", "household: 4_or_more_people"),
    "E_207": ("living_situation", "area: big_city"),
    "E_195": ("living_situation", "area: suburbs"),
    "E_183": ("living_situation", "area: rural"),
    "E_49": ("occupation", "place: daycare"),
    "E_198": ("occupation", "sector: agriculture"),
    "E_200": ("occupation", "sector: mining"),
    "E_199": ("occupation", "sector: construction"),
    "E_17": ("origin", "ancestry: asian"),
}


def svg_section(groups):
    """Draw {concept: [(code, name, details)]} like the original sections: two columns."""
    total = sum(len(v) for v in groups.values())
    items, left, n = list(groups.items()), [], 0
    while n < total / 2:
        left.append(items.pop(0))
        n += len(left[-1][1])
    links, nodes, height = [], [], 0
    for x0, col in ((0, left), (848, items)):
        y, prev = 24.0, None
        for concept, rows in col:
            top = y
            start = 0 if prev is None else prev - 8
            links.append(f'<path class="link" d="M{x0+8},{start} V{top-8} Q{x0+8},{top} {x0+16},{top} H{x0+32}"/>')
            links.append(f'<path class="link" d="M{x0+244},{top} H{x0+272}"/>')
            nodes.append(f'<rect class="box" x="{x0+32}" y="{top-12}" width="212" height="24" rx="6"/>'
                         f'<text class="name" x="{x0+44}" y="{top+4}">{E(concept.replace("_", " "))}</text>')
            if len(rows) > 1:
                nodes.append(f'<text class="count" x="{x0+234}" y="{top+4}">{len(rows)}</text>')
            for i, (code, name, details) in enumerate(rows):
                if i:
                    links.append(f'<path class="link" d="M{x0+260},{y-24 if i == 1 else y-32} V{y-8} '
                                 f'Q{x0+260},{y} {x0+268},{y} H{x0+272}"/>')
                shown = details.replace("_", " ").replace("region: ?", "region: ? (12 values)")
                nodes.append(f'<g><title>{E(f"{concept} {{{details}}}")}\nantecedent</title>'
                             f'<circle class="dot" cx="{x0+276}" cy="{y}" r="4"/>'
                             f'<text class="leaf" x="{x0+288}" y="{y+4}">{E("{" + shown + "}")}</text>'
                             f'<text class="key" x="{x0+800}" y="{y+4}">{E(f"{code} · {name}")}</text></g>')
                height = max(height, y + 24)
                y += 24
            prev = top
            y += 12
    return (f'<section><h2>Antecedents</h2><p>Past conditions, family history, medicines and risk factors. '
            f'{total} keys.</p><svg viewBox="0 0 1648 {height:.0f}" role="img" aria-label="Tree of concepts and keys">'
            + "".join(links) + "".join(nodes) + "</svg></section>")


def overview(boxes, total):
    w, gap = 258, 20
    out = ['<svg viewBox="0 0 1648 184" role="img" aria-label="Overview tree"><path class="link" d="M824,64 V84"/>']
    for i in range(len(boxes)):
        cx = i * (w + gap) + w / 2
        s = 8 if cx < 824 else -8
        out.append(f'<path class="link" d="M824,84 H{cx+s} Q{cx},84 {cx},92 V104"/>')
    out.append('<rect class="box root" x="674" y="8" width="300" height="56" rx="6"/>'
               '<text class="name root big" text-anchor="middle" x="824" y="32">Clinical findings</text>'
               f'<text class="sub root" text-anchor="middle" x="824" y="50">{total} keys</text>')
    for i, (name, about, sub) in enumerate(boxes):
        x = i * (w + gap)
        out.append(f'<rect class="box" x="{x}" y="104" width="{w}" height="76" rx="6"/>'
                   f'<text class="name big" x="{x+14}" y="130">{name}</text>'
                   f'<text class="about" x="{x+14}" y="149">{about}</text><text class="sub" x="{x+14}" y="168">{sub}</text>')
    return "".join(out) + "</svg>"


def main():
    ev = json.load(open(ROOT / "input/release_evidences.json", encoding="utf-8"))
    names = json.load(open(ROOT / "input/evidence_code_to_symptom_name.json", encoding="utf-8"))
    src = (ROOT / "input/abstract_tree_original.html").read_text(encoding="utf-8")

    # ---- read the original tree
    tree, who = {}, []
    for title, typ, key in re.findall(r'<g><title>([^\n<]*)\n(\w+)[^<]*</title>.*?class="key"[^>]*>([^<]*)</text></g>', src, re.S):
        title, key = html.unescape(title), html.unescape(key)
        concept, details = re.fullmatch(r"(\S+) \{(.*)\}", title).groups()
        m = re.match(r"(E_\d+) · ", key)
        if m:
            tree[m[1]] = (concept, details, typ)
        else:
            who.append({"key": key, "tree": title, "concept": concept, "details": details, "type": typ})
    assert len(tree) == 111 and len(who) == 76, (len(tree), len(who))
    for code, (c, d) in TREE_FIX.items():
        tree[code] = (c, d, tree[code][2])
    assert not set(tree) & set(ANTECEDENTS)
    for code, (c, d) in ANTECEDENTS.items():
        tree[code] = (c, d, "antecedent")
    assert set(tree) == set(ev), sorted(set(ev) ^ set(tree))
    assert all(ev[c]["is_antecedent"] for c in ANTECEDENTS)
    labels = [f"{c} {{{d}}}" for c, d, _ in tree.values()]
    assert len(set(labels)) == len(labels), "two keys share one tree name"

    # ---- mapping file
    feats = {"AGE": {"tree": "age {}", "type": "demographic", "data_type": "number", "question": "How old are you?"},
             "SEX": {"tree": "sex {}", "type": "demographic", "data_type": "sex", "question": "What is your sex?",
                     "values": {"M": "M", "F": "F"}}}
    for code, e in ev.items():
        c, d, typ = tree[code]
        f = {"code": code, "tree": f"{c} {{{d}}}", "concept": c, "details": d, "type": typ,
             "question": QUESTION_FIX.get(code, e["question_en"])}
        if code in QUESTION_FIX:
            f["original_question"], f["note"] = e["question_en"], FIX_NOTE
        parent = e["code_question"]
        f["parent"] = names[parent] if parent != code and parent in ev else None
        default, vals = str(e["default_value"]), [str(v) for v in e["possible-values"]]
        if e["data_type"] == "B":
            f["data_type"] = "binary"
        elif vals == ["V_10", "V_12"]:
            f["data_type"], f["yes_value"] = "binary", "V_12"
        elif all(v.isdigit() for v in vals):
            f["data_type"], f["values"] = "scale_0_10", {v: v for v in vals if v != default}
        else:
            f["data_type"] = "choice" if e["data_type"] == "C" else "multi_choice"
            f["values"] = {e["value_meaning"][v]["en"]: v for v in vals if v != default}
        feats[names[code]] = f
    json.dump({"about": "Maps each model feature to the abstract tree. Draft concept names: need clinical review.",
               "input_values": {"binary": "1 = yes, 0 = no, null = unknown",
                                "scale_0_10": "0 to 10, null = unknown",
                                "choice": "one value name (or V_ code), 0 = none, null = unknown",
                                "multi_choice": "list of value names (or V_ codes), [] = none, null = unknown",
                                "number": "age in years, null = unknown", "sex": "M, F, null = unknown"},
               "features": feats, "who_items_not_in_model": who},
              open(ROOT / "naive_bayes_model/data/feature_map.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # ---- tree page
    groups = {}
    for code, (c, d) in ANTECEDENTS.items():
        groups.setdefault(c, []).append((code, names[code], d))
    page = src
    old = re.search(r'stool_or_gas_passage \{polarity: able\}\nsymptom\n[^<]*</title>', page)[0]
    page = page.replace(old, f"stool_or_gas_passage {{polarity: unable}}\nsymptom\n{E(FIX_NOTE)}</title>")
    page = page.replace("{polarity: able}</text>", "{polarity: unable}</text>")
    boxes = [(h, a, s) for h, a, s in re.findall(
        r'<text class="name big" x="\d+" y="130">([^<]*)</text><text class="about"[^>]*>([^<]*)</text><text class="sub"[^>]*>([^<]*)</text>', page)]
    assert len(boxes) == 5
    boxes.append(("Antecedents", "History, medicines and risks", f"{len(ANTECEDENTS)} keys · {len(groups)} concepts"))
    start = page.index('<svg viewBox="0 0 1648 184"')
    end = page.index("</svg>", start) + 6
    page = page[:start] + overview(boxes, 187 + len(ANTECEDENTS)) + page[end:]
    page = page.replace("</section></main>", "</section>" + svg_section(groups) + "</main>")
    (ROOT / "abstract_tree.html").write_text(page, encoding="utf-8")
    print(f"{len(feats)} features mapped (with AGE, SEX), {len(ANTECEDENTS)} antecedents added "
          f"in {len(groups)} concepts, {len(who)} WHO items listed apart.")


if __name__ == "__main__":
    main()
