"""Render three narrated explainer videos for the Naive Bayes symptom model.

Usage: python make_videos.py <model_dir> <out_dir> <work_dir>
Slides are drawn with Pillow, narration comes from macOS `say`, and the
bundled ffmpeg from imageio-ffmpeg joins them.
"""
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

MODEL_DIR, OUT, WORK = (Path(a) for a in sys.argv[1:4])
OUT.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = sys.argv[4] if len(sys.argv) > 4 else "Samantha"
M = json.load(open(MODEL_DIR / "metrics.json"))

W, H = 1280, 720
BG, INK, MUTED, ACCENT, ACCENT2, BOX, LINE = (250, 249, 246), (30, 32, 36), (105, 110, 118), (37, 99, 235), (217, 119, 6), (238, 236, 230), (210, 207, 200)
RED, GREEN = (200, 60, 50), (22, 130, 80)


def font(size, mono=False, bold=False):
    if mono:
        return ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", size)
    return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size, index=1 if bold else 0)


class Slide:
    def __init__(self, title, kicker):
        self.im = Image.new("RGB", (W, H), BG)
        self.d = ImageDraw.Draw(self.im)
        self.d.text((70, 48), kicker.upper(), font=font(20, bold=True), fill=ACCENT)
        self.d.text((70, 78), title, font=font(46, bold=True), fill=INK)
        self.d.line((70, 148, W - 70, 148), fill=LINE, width=2)

    def text(self, xy, s, size=28, color=INK, bold=False, mono=False):
        self.d.text(xy, s, font=font(size, mono, bold), fill=color)

    def bullets(self, items, x=70, y=180, size=30, gap=58):
        for it in items:
            self.d.ellipse((x, y + size * 0.35, x + 12, y + size * 0.35 + 12), fill=ACCENT)
            self.text((x + 30, y), it, size)
            y += gap
        return y

    def code(self, lines, x=70, y=180, w=None, size=24, gap=36, title=None):
        w = w or W - 140
        h = len(lines) * gap + 36 + (40 if title else 0)
        self.d.rounded_rectangle((x, y, x + w, y + h), 14, fill=BOX, outline=LINE, width=2)
        yy = y + 18
        if title:
            self.text((x + 22, yy), title, 20, MUTED, bold=True)
            yy += 40
        for ln in lines:
            color = INK
            if isinstance(ln, tuple):
                ln, color = ln
            self.text((x + 22, yy), ln, size, color, mono=True)
            yy += gap
        return y + h

    def table(self, header, rows, x=70, y=190, widths=None, size=28, gap=56, colors=None):
        widths = widths or [300] * len(header)
        xs = [x + sum(widths[:i]) for i in range(len(widths))]
        for xx, h in zip(xs, header):
            self.text((xx, y), h, size - 4, MUTED, bold=True)
        y += gap - 10
        self.d.line((x, y - 8, x + sum(widths), y - 8), fill=LINE, width=2)
        for r, row in enumerate(rows):
            for c, (xx, v) in enumerate(zip(xs, row)):
                col = colors[r][c] if colors else INK
                self.text((xx, y), str(v), size, col, bold=(c == 0))
            y += gap
        return y

    def save(self, path):
        self.im.save(path)


def box(s, xy, label, sub, color):
    x, y, w, h = xy
    s.d.rounded_rectangle((x, y, x + w, y + h), 16, fill=(255, 255, 255), outline=color, width=4)
    s.text((x + 20, y + 18), label, 26, color, bold=True)
    for i, ln in enumerate(sub):
        s.text((x + 20, y + 62 + i * 32), ln, 22, INK)


def arrow(s, x1, y1, x2, y2, color=MUTED):
    s.d.line((x1, y1, x2, y2), fill=color, width=4)
    if x2 > x1:
        s.d.polygon([(x2, y2), (x2 - 16, y2 - 10), (x2 - 16, y2 + 10)], fill=color)
    elif x2 < x1:
        s.d.polygon([(x2, y2), (x2 + 16, y2 - 10), (x2 + 16, y2 + 10)], fill=color)
    elif y2 > y1:
        s.d.polygon([(x2, y2), (x2 - 10, y2 - 16), (x2 + 10, y2 - 16)], fill=color)
    else:
        s.d.polygon([(x2, y2), (x2 - 10, y2 + 16), (x2 + 10, y2 + 16)], fill=color)


def pct(v):
    return f"{100 * v:.1f}%"


# ---------------------------------------------------------------- video 1: the model
def v1():
    slides = []
    s = Slide("Naive Bayes symptom model", "Video 1 of 3 · The model")
    s.text((70, 200), "From a user's symptoms to:", 34, MUTED)
    s.bullets(["the most likely pathologies, with probability",
               "the severity of each one (1 = most severe)",
               "the best next question to ask the user"], y=260, size=34, gap=70)
    s.text((70, 560), "Trained on DDXPlus: 1,025,602 synthetic patients · 49 pathologies · 957 features", 24, MUTED)
    slides.append((s, "This video explains the Naive Bayes symptom model. From the symptoms a user gives, "
                      "it predicts the most likely pathologies, shows the severity of each one, "
                      "and picks the best next question to ask. It is trained on one million synthetic DDXPlus patients, "
                      "with forty nine pathologies."))

    s = Slide("Features: standardized symptom names", "The model")
    s.code(["E_66          ->  dyspn                            shortness of breath",
            "E_91          ->  fievre                           fever",
            "E_55_@_V_29   ->  douleurxx_endroitducorps_@_V_29  pain: lower chest",
            "E_56_@_7      ->  douleurxx_intens_@_7             pain intensity 7"],
           y=175, size=21, gap=38, title="evidence_code_to_symptom_name.json")
    s.table(["Symptom type", "Features", "Example"],
            [["Yes / no", 208, "dyspn"], ["Categorical, per value", 78, "douleurxx_intens_@_7"],
             ["Multi-choice, per value", 671, "pain location values"], ["Total", 957, ""]],
            y=440, widths=[400, 200, 500], size=26, gap=46)
    slides.append((s, "Every symptom code is renamed with the standardized name from the mapping file. "
                      "A yes or no symptom is one feature. A symptom with values, like pain location or intensity, "
                      "gets one feature for each value. Default values, such as pain nowhere, mean not present, "
                      "so they are not features. That gives nine hundred fifty seven binary features."))

    s = Slide("Input: one value per symptom", "The model")
    s.table(["Value", "Meaning"], [["1", "the user has the symptom"], ["0", "the user said no"],
                                   ["None", "the user does not know (or was not asked)"]],
            y=180, widths=[200, 800], size=30, gap=58)
    s.code(['answers = {"dyspn": 1, "fievre": 1, "toux": 0, "douleurxx": None}'], y=420, size=24,
           title="Python dict, keys from model/symptom_vocabulary.csv")
    s.text((70, 580), "Keyword extraction maps the user's words to these feature names.", 26, MUTED)
    slides.append((s, "The input is a dictionary. One means the user has the symptom. Zero means the user said no. "
                      "None means the user does not know. The keywords you extract from the user are mapped "
                      "to the feature names listed in the symptom vocabulary file."))

    s = Slide("Bernoulli Naive Bayes", "The model")
    s.code(["P(pathology | answers)  ∝  P(pathology) × Π  θ^x · (1 − θ)^(1 − x)",
            "",
            "θ = P(symptom | pathology) = (count + 1) / (patients + 2)"], y=180, size=26, gap=44,
           title="Formula (Laplace smoothing, alpha = 1)")
    s.bullets(["Prior = share of training patients with the pathology",
               "Each symptom counts independently (the 'naive' assumption)",
               "Output: top pathologies + probability + severity"], y=420, size=28)
    slides.append((s, "The model is a Bernoulli Naive Bayes. For each pathology, it multiplies the prior, "
                      "which is how common the pathology is, by the probability of each answer given that pathology. "
                      "Theta is learned by counting training patients, with Laplace smoothing so no probability is zero. "
                      "The output is the top pathologies with their probability and their severity."))

    s = Slide("Choosing the next question: information gain", "The model")
    s.code(["IG(q) = H(top 5) − [ P(yes)·H(top 5 | yes) + P(no)·H(top 5 | no) ]"], y=180, size=25,
           title="For every question not yet asked")
    s.bullets(["Take the 5 most likely pathologies, rescale to sum to 1",
               "Ask the question that best splits them (highest IG)",
               "Follow-ups wait for their parent: pain location after 'pain = yes'",
               "A question already in the answers is never asked again"], y=330, size=28, gap=62)
    slides.append((s, "To choose the next question, the model takes the five most likely pathologies. "
                      "For every question not yet asked, it computes the information gain: how much the answer, "
                      "yes or no, is expected to reduce the uncertainty between those five. "
                      "The question with the highest gain is asked next. Follow up questions, like pain location, "
                      "only become available after the user says yes to pain."))
    return slides


# ---------------------------------------------------------------- video 2: the steps
def v2():
    slides = []
    s = Slide("The pipeline", "Video 2 of 3 · The steps")
    y = 230
    box(s, (70, y, 260, 170), "Step 0", ["Standardize", "E_xx -> names"], ACCENT)
    box(s, (370, y, 260, 170), "Step 1", ["Train", "count + smooth"], ACCENT)
    box(s, (670, y, 260, 170), "Step 2", ["Predict", "+ severity"], ACCENT2)
    box(s, (970, y, 240, 170), "Step 3", ["Ask next", "question (IG)"], ACCENT2)
    for x in (330, 630, 930):
        arrow(s, x + 4, y + 85, x + 36, y + 85)
    s.d.line((1090, y + 170, 1090, y + 260), fill=ACCENT2, width=4)
    s.d.line((1090, y + 260, 800, y + 260), fill=ACCENT2, width=4)
    arrow(s, 800, y + 260, 800, y + 174, ACCENT2)
    s.text((840, y + 270), "repeat with the new answer", 24, ACCENT2)
    s.text((70, 600), "Steps 0–1 run once (offline).  Steps 2–3 run for every user, in a loop.", 26, MUTED)
    slides.append((s, "There are four steps. Steps zero and one run once, offline: standardize the data, then train. "
                      "Steps two and three run for every user, in a loop: predict the pathology, "
                      "ask the best next question, add the answer, and predict again."))

    s = Slide("Step 0 · Standardize the patient files", "The steps")
    s.code(["$ python3 code/standardize_patient_evidences.py",
            ("Wrote .../release_train_patients: 1,025,602 patients.", MUTED),
            ("Wrote .../release_validate_patients: 132,448 patients.", MUTED),
            ("Wrote .../release_test_patients: 134,529 patients.", MUTED)], y=180, size=22)
    s.bullets(["Replaces every E_xx code with its standardized name",
               "Keeps the value after _@_ and all other columns",
               "Output: naive_bayes_model/data/  (about 35 seconds)"], y=410, size=28)
    slides.append((s, "Step zero standardizes the patient files. It replaces every E code with its standardized name, "
                      "keeps the values and the other columns, and writes the three files to the data folder. "
                      "It takes about thirty five seconds."))

    s = Slide("Step 1 · Train and evaluate", "The steps")
    s.code(["$ cd naive_bayes_model",
            "$ python3 code/train.py",
            ("Trained on 1,025,602 patients, 49 pathologies, 957 features in 15s.", MUTED)], y=180, size=22)
    s.table(["Writes", "Content"],
            [["model/naive_bayes_model.json", "priors, θ, severity, features"],
             ["model/symptom_vocabulary.csv", "957 names + questions"],
             ["model/metrics.json", "test results + simulation"]],
            y=380, widths=[520, 600], size=25, gap=52)
    slides.append((s, "Step one trains the model. Training counts each symptom for each pathology "
                      "over one million training patients, which takes about fifteen seconds. "
                      "The script then tests the model and writes three files: the model, the symptom vocabulary, "
                      "and the metrics. The whole run takes about one minute."))

    s = Slide("Steps 2 and 3 · Use the model", "The steps")
    s.code(["from nb import NaiveBayesTriage",
            'm = NaiveBayesTriage.load("model/naive_bayes_model.json")',
            'answers = {"dyspn": 1, "fievre": 1, "toux": 1}',
            "",
            'm.predict(answers, top=5, unknown="skip")',
            ("  -> [{pathology, probability, severity}, ...]", MUTED),
            'm.next_questions(answers, top_k=5, n=3, unknown="skip")',
            ("  -> [{feature, ask, information_gain, p_yes}, ...]", MUTED)], y=175, size=22, gap=40)
    s.text((70, 590), "Or try it in the terminal:  python3 code/nb.py --interactive --unknown skip --yes dyspn", 23, MUTED)
    slides.append((s, "Steps two and three use the trained model. Load it, pass the answers, "
                      "and call predict to get the pathologies with probability and severity. "
                      "Call next questions to get the best questions to ask. "
                      "You can also try it in the terminal with the interactive mode."))

    s = Slide("The question loop in your app", "The steps")
    s.bullets(["1.  User describes symptoms  ->  extract keywords",
               "2.  Map keywords to feature names  (symptom_vocabulary.csv)",
               "3.  predict()  ->  top pathologies + severity",
               "4.  next_questions()  ->  ask the top question",
               "5.  Add the answer (1 / 0 / None)  and go back to 3",
               "6.  Stop when confident, or after N questions"], y=185, size=29, gap=66)
    slides.append((s, "In your app, the loop is: extract keywords from what the user says, map them to feature names, "
                      "predict, ask the top question, add the answer, and predict again. "
                      "Stop when the model is confident, or after a fixed number of questions."))
    return slides


# ---------------------------------------------------------------- video 3: the output
def v3():
    slides = []
    t = M["test_all_evidence"]; ti = M["test_initial_evidence_only"]
    v = M["validate_all_evidence"]
    s = Slide("Test results", "Video 3 of 3 · The output")
    s.table(["Data set", "Patients", "Top-1", "Top-3", "Top-5"],
            [["Validate, all symptoms known", f"{v['patients']:,}", pct(v["top1_accuracy"]), pct(v["top3_accuracy"]), pct(v["top5_accuracy"])],
             ["Test, all symptoms known", f"{t['patients']:,}", pct(t["top1_accuracy"]), pct(t["top3_accuracy"]), pct(t["top5_accuracy"])],
             ["Test, first symptom only", f"{ti['patients']:,}", pct(ti["top1_accuracy"]), pct(ti["top3_accuracy"]), pct(ti["top5_accuracy"])]],
            y=190, widths=[470, 190, 170, 170, 170], size=27, gap=64)
    s.text((70, 480), "With all symptoms known, the model is almost always right.", 28)
    s.text((70, 525), "With one symptom it is not, so it must ask questions.", 28)
    s.text((70, 610), "Note: synthetic data made by a rule system. Expect lower accuracy on real users.", 23, MUTED)
    slides.append((s, f"Here are the test results. With all symptoms known, top one accuracy is "
                      f"{100 * t['top1_accuracy']:.1f} percent on the test set. With only the first symptom, it is "
                      f"{100 * ti['top1_accuracy']:.1f} percent. So the model needs to ask questions. "
                      "Remember the data is synthetic, so expect lower numbers on real users."))

    s = Slide("Example output · dyspn + fievre + toux", "The output")
    s.code(["Prediction:",
            "  43.1%  severity 3  Pneumonia",
            "  29.8%  severity 4  Bronchitis",
            "  25.8%  severity 3  Tuberculosis",
            "   0.7%  severity 1  Ebola",
            "Next questions:",
            "  IG 0.959  lesions_peau: skin lesions or redness?",
            "  IG 0.789  douleurxx: pain related to your visit?",
            "  IG 0.625  j17_j18: ever had pneumonia?"], y=175, size=22, gap=38,
           title='$ python3 code/nb.py --unknown skip --yes dyspn fievre toux')
    slides.append((s, "This is a real output. The user has shortness of breath, fever and cough. "
                      "The model gives pneumonia forty three percent, bronchitis thirty percent, and tuberculosis twenty six percent, "
                      "each with its severity. Then it suggests the next question: skin lesions, "
                      "because that answer splits these pathologies best."))

    # chart
    s = Slide("Question loop: top-1 accuracy vs questions asked", "The output")
    z = M["question_loop_simulation_unknown_zero"]["accuracy_after_q_questions"]
    k = M["question_loop_simulation_unknown_skip"]["accuracy_after_q_questions"]
    qs = sorted(int(q) for q in z)
    x0, y0, cw, ch = 150, 590, 760, 380
    for g in range(0, 101, 25):
        yy = y0 - ch * g / 100
        s.d.line((x0, yy, x0 + cw, yy), fill=LINE, width=1)
        s.text((x0 - 70, yy - 12), f"{g}%", 20, MUTED)
    for q in qs:
        xx = x0 + cw * q / qs[-1]
        s.text((xx - 8, y0 + 12), str(q), 20, MUTED)
    s.text((x0 + cw / 2 - 80, y0 + 42), "questions asked", 20, MUTED)
    for data, color, name in ((k, GREEN, 'unknown = "skip"'), (z, RED, 'unknown = "zero"')):
        pts = [(x0 + cw * q / qs[-1], y0 - ch * data[str(q)]["top1"]) for q in qs]
        s.d.line(pts, fill=color, width=5, joint="curve")
        for p in pts:
            s.d.ellipse((p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6), fill=color)
        last = data[str(qs[-1])]["top1"]
        s.text((pts[-1][0] + 16, pts[-1][1] - 14), f"{name}  {pct(last)}", 22, color, bold=True)
    s.text((70, 165), f"{M['question_loop_simulation_unknown_skip']['patients']} test patients · start from the first symptom · patient record answers", 22, MUTED)
    slides.append((s, "We simulated the question loop on five hundred test patients. Each starts from the first symptom, "
                      "and the patient record answers each question. In green, unknown symptoms are skipped: "
                      f"accuracy rises from {100 * k['0']['top1']:.0f} to {100 * k['10']['top1']:.0f} percent in ten questions. "
                      f"In red, unknown symptoms count as zero: accuracy only reaches {100 * z[str(qs[-1])]['top1']:.0f} percent "
                      "after twenty questions."))

    s = Slide("Why unknown must not count as 0", "The output")
    s.code(['--unknown zero:  Tuberculosis 100.0%   next-question IG ≈ 0.001',
            '--unknown skip:  Pneumonia 43% · Bronchitis 30% · TB 26%   IG 0.959'],
           y=180, size=22, gap=42, title="Same input: dyspn + fievre + toux")
    s.bullets(["With 3 answers, 'zero' treats the other 954 features as 'no'",
               "The model becomes 100% sure too early, so no question helps",
               "Recommendation: 0 only for an explicit 'no';  skip unknowns",
               'Use unknown="skip"  (or --unknown skip)'], y=360, size=28, gap=60)
    slides.append((s, "Why the difference? If unknown counts as zero, three answers mean the other nine hundred fifty four "
                      "symptoms count as no. The model is falsely sure, and no question helps. "
                      "We recommend: use zero only when the user says no, and skip unknowns, with unknown equals skip."))

    s = Slide("Summary", "The output")
    s.bullets(["Model: Bernoulli Naive Bayes, 957 features, 49 pathologies",
               "Output: top pathologies + probability + severity",
               "Next question: information gain over the top 5",
               "Test: 99.7% top-1 with all symptoms known",
               "Loop with unknown='skip': 95% top-1 after 10 questions",
               "Everything is in naive_bayes_model/  (see README.md)"], y=185, size=29, gap=64)
    slides.append((s, "In summary: a Bernoulli Naive Bayes with nine hundred fifty seven features predicts the pathology "
                      "and its severity, and information gain picks the next question. "
                      "With unknowns skipped, it reaches ninety five percent after ten questions. "
                      "Everything is in the naive bayes model folder, with a readme."))
    return slides


def render(name, slides):
    segs = []
    for i, (slide, narration) in enumerate(slides):
        png, aiff, seg = WORK / f"{name}_{i}.png", WORK / f"{name}_{i}.aiff", WORK / f"{name}_{i}.mp4"
        slide.save(png)
        subprocess.run(["say", "-v", VOICE, "-r", "175", "-o", str(aiff), narration], check=True)
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-framerate", "25", "-i", str(png),
                        "-i", str(aiff), "-af", "apad=pad_dur=0.8", "-c:v", "libx264", "-tune", "stillimage",
                        "-pix_fmt", "yuv420p", "-r", "25", "-c:a", "aac", "-ar", "44100", "-b:a", "128k",
                        "-shortest", str(seg)], check=True)
        segs.append(seg)
    lst = WORK / f"{name}.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in segs))
    out = OUT / f"{name}.mp4"
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    # Keep the first slide as a preview image.
    print("wrote", out)


render("1_the_model", v1())
render("2_the_steps", v2())
render("3_the_output", v3())
