"""Render the long video: how the four models work, take keywords, ask questions, and compare.

Usage: python make_long_video.py <naive_bayes_model dir> <work dir> [voice]
Writes videos/4_models_explained.mp4. Needs Pillow and imageio-ffmpeg, and the
macOS `say` command. The results come from model/comparison.json; the worked
examples were read from the trained models on 2026-12-10.
"""
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT, WORK = Path(sys.argv[1]), Path(sys.argv[2])
VOICE = sys.argv[3] if len(sys.argv) > 3 else "Samantha"
WORK.mkdir(parents=True, exist_ok=True)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
R = json.load(open(ROOT / "model" / "comparison.json"))

W, H = 1280, 720
BG, INK, MUTED, ACCENT, ACCENT2 = (250, 249, 246), (30, 32, 36), (105, 110, 118), (37, 99, 235), (217, 119, 6)
BOX, LINE, RED, GREEN, PURPLE = (238, 236, 230), (210, 207, 200), (200, 60, 50), (22, 130, 80), (124, 58, 237)
MODEL_COLORS = {"nb": MUTED, "nb_agesex": GREEN, "logreg": ACCENT, "lgbm": ACCENT2}
MODEL_NAMES = {"nb": "Naive Bayes", "nb_agesex": "NB + age/sex", "logreg": "Logistic regression", "lgbm": "LightGBM"}


def font(size, mono=False, bold=False):
    if mono:
        return ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", size)
    return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size, index=1 if bold else 0)


class Slide:
    def __init__(self, title, kicker):
        self.im = Image.new("RGB", (W, H), BG)
        self.d = ImageDraw.Draw(self.im)
        self.d.text((70, 48), kicker.upper(), font=font(20, bold=True), fill=ACCENT)
        self.d.text((70, 78), title, font=font(44, bold=True), fill=INK)
        self.d.line((70, 146, W - 70, 146), fill=LINE, width=2)

    def text(self, xy, s, size=28, color=INK, bold=False, mono=False):
        self.d.text(xy, s, font=font(size, mono, bold), fill=color)

    def bullets(self, items, x=70, y=180, size=29, gap=58):
        for it in items:
            if not it.startswith(" "):          # indented lines continue the bullet above
                self.d.ellipse((x, y + size * 0.35, x + 12, y + size * 0.35 + 12), fill=ACCENT)
            self.text((x + 30, y), it, size)
            y += gap
        return y

    def code(self, lines, x=70, y=180, w=None, size=23, gap=36, title=None):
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

    def table(self, header, rows, x=70, y=190, widths=None, size=26, gap=52, colors=None, bold_cells=()):
        widths = widths or [300] * len(header)
        xs = [x + sum(widths[:i]) for i in range(len(widths))]
        for xx, h in zip(xs, header):
            self.text((xx, y), h, size - 5, MUTED, bold=True)
        y += gap - 12
        self.d.line((x, y - 8, x + sum(widths), y - 8), fill=LINE, width=2)
        for r, row in enumerate(rows):
            for c, (xx, v) in enumerate(zip(xs, row)):
                col = colors[r][c] if colors else INK
                self.text((xx, y), str(v), size, col, bold=(c == 0 or (r, c) in bold_cells))
            y += gap
        return y

    def chip(self, x, y, s, color, size=24):
        w = self.d.textlength(s, font=font(size, mono=True)) + 28
        self.d.rounded_rectangle((x, y, x + w, y + size + 22), 10, fill=(255, 255, 255), outline=color, width=3)
        self.text((x + 14, y + 10), s, size, color, mono=True)
        return x + w

    def arrow(self, x1, y1, x2, y2, color=MUTED):
        self.d.line((x1, y1, x2, y2), fill=color, width=4)
        if x2 > x1 and y1 == y2:
            self.d.polygon([(x2, y2), (x2 - 16, y2 - 10), (x2 - 16, y2 + 10)], fill=color)
        elif y2 > y1:
            self.d.polygon([(x2, y2), (x2 - 10, y2 - 16), (x2 + 10, y2 - 16)], fill=color)

    def box(self, x, y, w, h, label, lines, color):
        self.d.rounded_rectangle((x, y, x + w, y + h), 16, fill=(255, 255, 255), outline=color, width=4)
        self.text((x + 18, y + 16), label, 25, color, bold=True)
        for i, ln in enumerate(lines):
            self.text((x + 18, y + 58 + i * 31), ln, 21)

    def line_chart(self, series, xs, x0=150, y0=600, cw=720, ch=380, ymin=0.0, label_fmt="{:.1%}"):
        for g in range(5):
            v = ymin + (1 - ymin) * g / 4
            yy = y0 - ch * g / 4
            self.d.line((x0, yy, x0 + cw, yy), fill=LINE, width=1)
            self.text((x0 - 80, yy - 12), f"{100 * v:g}%", 20, MUTED)
        for q in xs:
            self.text((x0 + cw * q / xs[-1] - 8, y0 + 12), str(q), 20, MUTED)
        self.text((x0 + cw / 2 - 80, y0 + 40), "questions asked", 20, MUTED)
        ends = []
        for name, vals, color in series:
            pts = [(x0 + cw * q / xs[-1], y0 - ch * (v - ymin) / (1 - ymin)) for q, v in zip(xs, vals)]
            self.d.line(pts, fill=color, width=5, joint="curve")
            for p in pts:
                self.d.ellipse((p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6), fill=color)
            ends.append([pts[-1][1], name, vals[-1], color])
        ends.sort()
        for i in range(1, len(ends)):                      # keep end labels apart
            ends[i][0] = max(ends[i][0], ends[i - 1][0] + 30)
        for yy, name, v, color in ends:
            self.text((x0 + cw + 18, yy - 13), f"{name}  {label_fmt.format(v)}", 21, color, bold=True)


def p(v):
    return f"{100 * v:.1f}%"


def chapter(n, title, sub):
    s = Slide("", f"Chapter {n}")
    s.text((70, 260), title, 60, INK, bold=True)
    s.text((70, 350), sub, 30, MUTED)
    return s


# --------------------------------------------------------------------------- slides
S = []

s = Slide("Four models for symptom triage", "Long explainer")
s.text((70, 190), "How each model works, how it takes keywords,", 32, MUTED)
s.text((70, 235), "how questions are chosen, and which model is best.", 32, MUTED)
s.table(["Chapter", ""], [["1", "What the comparison means"], ["2", "From the user's words to model input"],
                          ["3-6", "The four models, one by one"], ["7", "How the next question is chosen"],
                          ["8", "Results"], ["9", "What to use"]], y=320, widths=[150, 700], size=25, gap=44)
S.append((s, "This video explains the four models we trained to predict a pathology from a user's symptoms. "
             "For each one, you will see how it works and how it takes the keywords from the user. "
             "Then we look at how the next question is chosen, at the results, and at which model to use."))

# ---- chapter 1
S.append((chapter(1, "What the comparison means", "The question, and the answer in one slide"),
          "Chapter one. What the comparison means."))

s = Slide("The question we asked", "Chapter 1 · What it means")
s.bullets(["Same 134,529 test patients for every model",
           "Same input: symptoms answered yes, answered no, age group, sex",
           "Three situations, from easy to realistic:"], y=180)
s.table(["Situation", "What the model knows"],
        [["All known", "every symptom of the patient (easy, not realistic)"],
         ["Few known", "the user types 1 or 5 symptoms, no questions"],
         ["Question loop", "1 or 5 symptoms, then up to 10 questions"]], y=380, widths=[300, 800], size=25, gap=50)
S.append((s, "We gave the four models exactly the same test: the same one hundred thirty four thousand test patients, "
             "and the same kind of input: the symptoms answered yes, the symptoms answered no, the age group and the sex. "
             "We tested three situations. First, every symptom is known. That is easy, but not realistic. "
             "Second, the user types only one or five symptoms, and no questions are asked. "
             "Third, the question loop: the user gives one or five symptoms, and the app asks up to ten questions. "
             "The third situation is the one your app will use."))

s = Slide("The answer in one slide", "Chapter 1 · What it means")
s.table(["Model", "Best at", "Loop: 1 symptom + 10 questions"],
        [["NB + age/sex", "the question loop  (the winner)", p(R["loop_from_1"]["nb_agesex"]["10"]["top1"])],
         ["Naive Bayes", "almost the same as NB + age/sex", p(R["loop_from_1"]["nb"]["10"]["top1"])],
         ["Logistic regression", "one guess, no questions", p(R["loop_from_1"]["logreg"]["10"]["top1"])],
         ["LightGBM", "nothing: last or near last", p(R["loop_from_1"]["lgbm"]["10"]["top1"])]],
        y=185, widths=[340, 520, 360], size=26, gap=58,
        colors=[[GREEN, INK, GREEN], [INK] * 3, [ACCENT, INK, INK], [ACCENT2, INK, INK]])
s.text((70, 500), "Top-1 = the right pathology is the model's first answer.", 24, MUTED)
s.text((70, 540), "Use NB + age/sex: it predicts and it chooses the questions.", 28, INK, bold=True)
S.append((s, "Here is the answer. Naive Bayes with age and sex is the best model for your app. "
             f"Starting from one symptom and asking ten questions, it gets the right pathology first "
             f"{100 * R['loop_from_1']['nb_agesex']['10']['top1']:.1f} percent of the time. "
             "Logistic regression is the best when you make a single guess with no questions, "
             "but in the loop it falls behind, to about eighty percent. LightGBM is last or near last. "
             "Top one means the right pathology is the model's first answer. "
             "So the recommendation is to use Naive Bayes with age and sex, because it does both jobs: "
             "it predicts, and it chooses the questions."))

# ---- chapter 2
S.append((chapter(2, "From the user's words to model input", "Keywords become features"),
          "Chapter two. From the user's words to the model input."))

s = Slide("Keywords become feature names", "Chapter 2 · Input")
s.text((70, 175), '"I have a fever and a cough, it is hard to breathe,', 26, MUTED)
s.text((70, 210), ' and my chest hurts at the bottom."   Woman, 34', 26, MUTED)
y = 290
for word, feat, col in (("fever", "fievre", GREEN), ("cough", "toux", GREEN), ("hard to breathe", "dyspn", GREEN),
                        ("chest hurts", "douleurxx", ACCENT), ("at the bottom", "douleurxx_endroitducorps_@_V_29", ACCENT)):
    s.text((90, y + 8), word, 25)
    s.arrow(330, y + 22, 400, y + 22)
    s.chip(420, y, feat, col)
    y += 62
s.text((70, 620), "The list of all 957 names and their questions: model/symptom_vocabulary.csv", 23, MUTED)
S.append((s, "Here is an example. A thirty four year old woman says: I have a fever and a cough, it is hard to breathe, "
             "and my chest hurts at the bottom. Your keyword extraction maps each phrase to a feature name. "
             "Fever becomes fievre. Cough becomes toux. Hard to breathe becomes dyspn. "
             "Chest hurts becomes douleurxx, which means pain, and at the bottom of the chest becomes "
             "the pain location value V twenty nine, lower chest. "
             "All nine hundred fifty seven names, with their questions, are in the symptom vocabulary file."))

s = Slide("One input, two shapes", "Chapter 2 · Input")
s.code(['answers = {"fievre": 1, "toux": 1, "dyspn": 1, "douleurxx": 1,',
        '           "douleurxx_endroitducorps_@_V_29": 1}',
        'age = 34, sex = "F"'], y=170, size=22, title="What the app builds")
s.box(70, 360, 540, 230, "Naive Bayes (both versions)", ["uses the dict directly",
                                                        "1 = yes, 0 = no, missing = unknown",
                                                        "unknowns are skipped", "+ age group and sex (version 2)"], GREEN)
s.box(670, 360, 540, 230, "Logistic regression, LightGBM", ["turn it into 1,923 columns:",
                                                           "957 'yes' + 957 'no' columns",
                                                           "8 age groups + 1 sex column",
                                                           "unknown = 0 in both yes and no"], ACCENT)
S.append((s, "The app builds one dictionary: one for yes, zero for no, and anything missing is unknown, plus the age and sex. "
             "Naive Bayes uses the dictionary directly, and skips unknown symptoms. "
             "Logistic regression and LightGBM need a fixed row of numbers. So the dictionary becomes one thousand nine hundred "
             "twenty three columns: a yes column and a no column for each feature, eight age group columns, and one sex column. "
             "An unknown symptom has zero in both its yes and its no column. That is how these models tell 'no' apart from 'unknown'."))

s = Slide("Age groups", "Chapter 2 · Input")
s.table(["Group", "<1", "1-4", "5-14", "15-29", "30-44", "45-59", "60-74", "75+"],
        [["index", 0, 1, 2, 3, 4, 5, 6, 7]], y=200, widths=[160] + [120] * 8, size=26)
s.bullets(["Age is always known: the app asks it first", "Sex: M or F",
           "The original Naive Bayes ignores both"], y=360)
S.append((s, "Age is turned into eight groups, from under one year to seventy five and over. "
             "Age and sex are always known, because the app asks for them first. "
             "The original Naive Bayes ignores them. The other three models use them."))

# ---- chapter 3: NB
S.append((chapter(3, "Model 1 · Naive Bayes", "Count, then multiply"), "Chapter three. Naive Bayes."))

s = Slide("Training = counting", "Chapter 3 · Naive Bayes")
s.text((70, 170), "P(symptom | pathology) from 1,025,602 training patients", 25, MUTED)
s.table(["Symptom", "Pneumonia", "Bronchitis", "Tuberculosis", "URTI"],
        [["dyspn  (short of breath)", "68.5%", "57.2%", "58.2%", "0.0%"],
         ["fievre  (fever)", "69.7%", "53.6%", "64.4%", "70.0%"],
         ["toux  (cough)", "82.8%", "87.2%", "100%", "68.2%"],
         ["How common (prior)", "2.5%", "2.6%", "1.6%", "6.3%"]],
        y=220, widths=[400, 200, 200, 220, 160], size=25, gap=54)
s.text((70, 520), "θ = (patients with the symptom + 1) / (patients + 2)", 25, INK, mono=True)
s.text((70, 570), "The +1 and +2 (Laplace smoothing) keep every value above zero.", 23, MUTED)
S.append((s, "Training Naive Bayes is just counting. For each pathology, it counts how many training patients have each symptom. "
             "For example, sixty eight point five percent of pneumonia patients are short of breath, "
             "but almost no patients with an upper respiratory infection are. "
             "It also stores how common each pathology is: the prior. "
             "The plus one and plus two in the formula, called Laplace smoothing, keep every value above zero, "
             "so a single symptom can never rule out a pathology completely."))

s = Slide("Prediction = multiply", "Chapter 3 · Naive Bayes")
s.code(["score(pathology) = prior × θ(yes answers) × (1 − θ)(no answers)",
        "probability     = score / sum of all 49 scores"], y=170, size=22)
s.table(["Input: dyspn + fievre + toux", "Probability", "Severity"],
        [["Pneumonia", "43.1%", 3], ["Bronchitis", "29.8%", 4], ["Tuberculosis", "25.8%", 3],
         ["Ebola", "0.7%", 1], ["Bronchiolitis", "0.6%", 3]], y=310, widths=[500, 250, 200], size=25, gap=46)
S.append((s, "To predict, Naive Bayes multiplies. For each of the forty nine pathologies: the prior, times the probability of "
             "each yes answer, times one minus the probability of each no answer. Then the scores are scaled to sum to one. "
             "With shortness of breath, fever and cough, the result is pneumonia forty three percent, bronchitis thirty percent, "
             "and tuberculosis twenty six percent. Each one comes with its severity."))

s = Slide("Strengths and limits", "Chapter 3 · Naive Bayes")
s.bullets(["+  Trains in under 1 second; easy to explain",
           "+  Unknown symptoms are simply skipped",
           "+  Gives P(symptom | pathology): needed to choose questions",
           "−  'Naive': treats every symptom as independent",
           "−  Linked symptoms (pain + pain location) are counted twice",
           "    so it can be over-confident"], y=185, gap=62)
S.append((s, "Naive Bayes has three strengths. It trains in under a second and is easy to explain. "
             "Unknown symptoms are simply skipped. And it knows the probability of each symptom for each pathology, "
             "which is exactly what we need to choose questions. Its limit is the naive part: it treats every symptom as independent. "
             "Symptoms that go together, like pain and pain location, are counted twice, so it can be over confident."))

# ---- chapter 4: NB + age/sex
S.append((chapter(4, "Model 2 · Naive Bayes + age and sex", "Two more tables"),
          "Chapter four. Naive Bayes with age and sex."))

s = Slide("Two more probability tables", "Chapter 4 · NB + age/sex")
s.table(["P(age group | pathology)", "<1", "1-4", "5-14", "15-29", "30+"],
        [["Bronchiolitis", "70.1%", "29.9%", "0%", "0%", "0%"],
         ["Croup", "17.7%", "37.2%", "45.1%", "0%", "0%"],
         ["Heart attack (NSTEMI/STEMI)", "0%", "0%", "0%", "22.8%", "77.2%"],
         ["Pneumonia", "2.8%", "5.2%", "11.7%", "21.5%", "58.8%"]],
        y=180, widths=[420, 150, 150, 150, 150, 150], size=24, gap=52)
s.text((70, 470), "score = prior × P(age group) × P(sex) × symptom terms", 25, INK, mono=True)
s.text((70, 520), "Sex is about 50/50 for every pathology in this data, so it adds little.", 24, MUTED)
S.append((s, "The second model is the same Naive Bayes, with two more tables: the probability of each age group, "
             "and of each sex, for each pathology. In this data, seventy percent of bronchiolitis patients are under one year old, "
             "and none are older than four. Croup only affects children. A heart attack never appears under fifteen. "
             "These two terms are multiplied in, like the symptoms. Sex is about fifty fifty for every pathology in this data, "
             "so it adds little."))

s = Slide("What age and sex change", "Chapter 4 · NB + age/sex")
k1 = R["known_1"]
s.table(["Test", "NB", "NB + age/sex"],
        [["1 symptom: top-1", p(k1["nb"]["top1"]), p(k1["nb_agesex"]["top1"])],
         ["1 symptom: right severity first", p(k1["nb"]["top1_severity_correct"]), p(k1["nb_agesex"]["top1_severity_correct"])],
         ["Loop from 1, start: top-1", p(R["loop_from_1"]["nb"]["0"]["top1"]), p(R["loop_from_1"]["nb_agesex"]["0"]["top1"])],
         ["Loop from 1, after 10 questions", p(R["loop_from_1"]["nb"]["10"]["top1"]), p(R["loop_from_1"]["nb_agesex"]["10"]["top1"])]],
        y=190, widths=[560, 220, 260], size=26, gap=58)
s.text((70, 480), "Helps most at the start, when there is little else to go on.", 27)
s.text((70, 525), "Costs nothing: still trains in under 1 second.", 27)
S.append((s, "Age and sex help most at the start, when the model has little else to go on. "
             f"With one symptom, top one goes from {100 * k1['nb']['top1']:.1f} to {100 * k1['nb_agesex']['top1']:.1f} percent, "
             f"and the right severity comes first more often: {100 * k1['nb_agesex']['top1_severity_correct']:.0f} "
             f"instead of {100 * k1['nb']['top1_severity_correct']:.0f} percent. "
             "Once the user has answered more questions, the gain disappears. It costs nothing: it still trains in under a second."))

# ---- chapter 5: logistic regression
S.append((chapter(5, "Model 3 · Logistic regression", "A weight for every column"),
          "Chapter five. Logistic regression."))

s = Slide("A weight for every column", "Chapter 5 · Logistic regression")
s.code(["score(pathology) = bias + Σ weight(column, pathology) × value(column)",
        "probability     = softmax(scores)        (49 × 1,923 weights)"], y=170, size=21)
s.table(["Pneumonia", "weight", "Bronchiolitis", "weight"],
        [["lesions_peau  (skin)", "+8.26", "wheez  (wheezing)", "+6.23"],
         ["friss  (chills)", "+6.74", "rhino_clair  (runny nose)", "+5.50"],
         ["expecto  (phlegm)", "+6.73", "fievre  (fever)", "+4.88"],
         ["NO: lesions_peau", "−2.61", "douleurxx  (pain)", "−4.90"],
         ["", "", "age 30-44", "−1.90"]], y=300, widths=[360, 150, 420, 150], size=24, gap=46)
S.append((s, "Logistic regression gives every column a weight for every pathology: forty nine times one thousand nine hundred "
             "twenty three weights. The score of a pathology is the sum of the weights of the columns that are on. "
             "The scores are then turned into probabilities. For pneumonia, skin problems, chills and phlegm push up. "
             "Answering no to skin problems pushes down. For bronchiolitis, wheezing, runny nose and fever push up, "
             "while having pain, or being thirty to forty four years old, push down. "
             "In this synthetic data, almost every pneumonia patient has a skin problem, which is why that weight is so big."))

s = Slide("Training on partial patients (masking)", "Chapter 5 · Logistic regression")
s.bullets(["A full patient has about 20 symptoms; a user gives 1 to 5",
           "So each training patient is shown with symptoms hidden:",
           "    keep the first symptom + a random number of the others",
           "    add 0 to 10 'no' answers on likely symptoms",
           f"On average: {R['masked_training_mean_yes']} yes and {R['masked_training_mean_no']} no answers per row",
           "Trained on all 1,025,602 masked patients in 49 seconds"], y=185, gap=60)
S.append((s, "A full patient in the data has about twenty symptoms, but a user gives one to five. "
             "A model trained only on full patients would be lost with so little. "
             "So each training patient is shown with symptoms hidden: we keep the first symptom and a random number of the others, "
             "and add up to ten no answers on symptoms that are likely for that patient's differential diagnosis. "
             f"On average a training row has {R['masked_training_mean_yes']} yes answers and {R['masked_training_mean_no']} no answers. "
             "Logistic regression trained on all one million masked patients in forty nine seconds."))

s = Slide("Strengths and limits", "Chapter 5 · Logistic regression")
s.bullets(["+  Learns how much each symptom adds, given the others",
           "    so linked symptoms are not double-counted",
           f"+  Best single guess from 5 symptoms: {p(R['known_5']['logreg']['top1'])}",
           "−  Cannot choose questions by itself",
           "−  Only knows the kind of input it was trained on:",
           "    long runs of targeted 'no' answers confuse it"], y=185, gap=60)
S.append((s, "Its strength: all weights are learned together, so linked symptoms are not counted twice. "
             f"That makes it the best at a single guess from five symptoms: {100 * R['known_5']['logreg']['top1']:.1f} percent. "
             "Its limits: it cannot choose questions by itself, and it only knows the kind of input it was trained on. "
             "As we will see, the long runs of targeted no answers from the question loop confuse it."))

# ---- chapter 6: LightGBM
S.append((chapter(6, "Model 4 · LightGBM", "Many small decision trees"), "Chapter six. LightGBM."))

s = Slide("Many small decision trees", "Chapter 6 · LightGBM")
s.box(70, 180, 330, 200, "Tree 1", ["is column A on?", "  is column B on?", "    leaf: +0.24"], ACCENT2)
s.box(450, 180, 330, 200, "Tree 2", ["fixes errors of tree 1", "is column C on?", "    leaf: −0.10"], ACCENT2)
s.box(830, 180, 380, 200, "…  Tree 1,274", ["26 rounds × 49 pathologies", "", "score = sum of leaves"], ACCENT2)
s.text((70, 420), "Most useful columns (by gain):", 25, MUTED)
s.bullets(["pain 'exhausting' · sex · pale rash · runny nose · pain",
           "NO: irregular pulse · NO: short of breath on effort · diarrhea"], y=465, size=25, gap=50)
S.append((s, "LightGBM builds many small decision trees. Each tree asks a few yes or no questions about the columns, "
             "and ends in a leaf that adds a small score. Each new tree corrects the errors of the trees before it. "
             "Our model has twenty six rounds of forty nine trees, one per pathology: one thousand two hundred seventy four trees. "
             "The score of a pathology is the sum of its leaves. The most useful columns were things like exhausting pain, sex, "
             "a pale rash, a runny nose, and some no answers, such as no irregular pulse."))

s = Slide("Why it came last", "Chapter 6 · LightGBM")
s.bullets([f"Trained on {R['lgbm_train_rows']:,} masked patients (not 1M) in 52 seconds",
           f"Early stopping ended it at round {R['lgbm_best_round']}: under-tuned",
           "957 rare yes/no columns suit weights better than splits",
           "Same masking problem as logistic regression in the loop",
           "Cannot choose questions by itself"], y=190, gap=62)
S.append((s, f"LightGBM came last. It was trained on three hundred thousand masked patients, not one million, "
             f"and early stopping ended it at round {R['lgbm_best_round']}, so it is under tuned. "
             "But with nine hundred fifty seven rare yes or no columns, adding weights works better than splitting one column at a time. "
             "It has the same masking problem as logistic regression in the loop, and it cannot choose questions either."))

# ---- chapter 7: questions
S.append((chapter(7, "How the next question is chosen", "Information gain"),
          "Chapter seven. How the next question is chosen."))

s = Slide("Information gain, step by step", "Chapter 7 · Questions")
s.bullets(["1.  Take the 5 most likely pathologies; rescale to 100%",
           "2.  For each question not asked yet:",
           "       P(yes) from Naive Bayes:  Σ P(pathology) × θ",
           "       uncertainty after yes, and after no (entropy)",
           "3.  IG = uncertainty now − expected uncertainty after",
           "4.  Ask the question with the highest IG",
           "Follow-ups wait for their parent · nothing is asked twice"], y=180, size=27, gap=58)
S.append((s, "Questions are chosen with information gain. First, take the five most likely pathologies and rescale them to one hundred percent. "
             "Then, for each question not asked yet, Naive Bayes gives the chance of a yes answer, and how uncertain we would be "
             "after a yes and after a no. The information gain is the uncertainty now, minus the expected uncertainty after the answer. "
             "The question with the highest gain is asked. A follow up, like pain location, waits for its parent question, "
             "and nothing is asked twice."))

s = Slide("Worked example", "Chapter 7 · Questions")
s.text((70, 165), "Now: Pneumonia 43% · Bronchitis 30% · Tuberculosis 26% · Ebola 0.7% · Bronchiolitis 0.6%", 22, MUTED)
s.table(["Candidate question", "IG", "P(yes)"],
        [["lesions_peau: skin problem?", "0.959", "43%"], ["douleurxx: pain?", "0.789", "72%"],
         ["j17_j18: ever had pneumonia?", "0.625", "35%"]], y=205, widths=[560, 160, 160], size=24, gap=46,
        colors=[[GREEN, GREEN, GREEN], [INK] * 3, [INK] * 3])
s.box(70, 420, 520, 180, "If YES", ["Pneumonia 99.98%", "(99.3% of pneumonia patients", " have it; the others ~0%)"], GREEN)
s.box(650, 420, 560, 180, "If NO", ["Bronchitis 52%", "Tuberculosis 45%", "next question splits these two"], RED)
S.append((s, "Here is a real example. With shortness of breath, fever and cough, the model is split between pneumonia, bronchitis "
             "and tuberculosis. The best question is: do you have a skin problem? Its information gain is zero point nine six. "
             "In this data, ninety nine percent of pneumonia patients have one, and the others almost never do. "
             "If the answer is yes, pneumonia goes to ninety nine point nine eight percent. If no, pneumonia is out, "
             "and the next question splits bronchitis and tuberculosis. Either way, one answer removes a lot of doubt."))

s = Slide("Who chooses the questions?", "Chapter 7 · Questions")
s.bullets(["Information gain needs P(symptom | pathology)",
           "Naive Bayes has it: the θ table",
           "Logistic regression and LightGBM go the other way:",
           "    symptoms -> pathology only",
           "In the test, NB + age/sex chose every question,",
           "    so all four models saw the same questions and answers"], y=185, gap=60)
S.append((s, "Information gain needs the probability of each symptom for each pathology. Naive Bayes has it: it is the theta table. "
             "Logistic regression and LightGBM only go the other way, from symptoms to pathology. "
             "So in the test, Naive Bayes with age and sex chose every question, and all four models saw exactly the same questions "
             "and answers. Only their predictions differ."))

# ---- chapter 8: results
S.append((chapter(8, "Results", "Same patients, same questions"), "Chapter eight. The results."))

rows, cols = [], []
for key, label in (("all_known", "All symptoms known"), ("known_5", "5 symptoms, no questions"),
                   ("known_1", "1 symptom, no questions")):
    vals = [R[key][m]["top1"] for m in R["models"]]
    best = max(vals)
    rows.append([label] + [p(v) for v in vals])
    cols.append([INK] + [GREEN if v == best else INK for v in vals])
for key, q, label in (("loop_from_1", "10", "Loop: 1 symptom + 10 questions"),
                      ("loop_from_5", "3", "Loop: 5 symptoms + 3 questions"),
                      ("loop_from_5", "10", "Loop: 5 symptoms + 10 questions")):
    vals = [R[key][m][q]["top1"] for m in R["models"]]
    best = max(vals)
    rows.append([label] + [p(v) for v in vals])
    cols.append([INK] + [GREEN if v == best else INK for v in vals])
s = Slide("Top-1 accuracy, all tests", "Chapter 8 · Results")
s.table(["Test", "NB", "NB+age/sex", "LogReg", "LightGBM"], rows, y=180,
        widths=[470, 165, 200, 165, 180], size=23, gap=52, colors=cols)
s.text((70, 560), "Green = best in the row. Ties within ~1 point are noise.", 22, MUTED)
S.append((s, "Here are all the results. With every symptom known, all four models are near ninety nine point seven percent: "
             "the synthetic data is easy when everything is known. With five symptoms and no questions, logistic regression is best, "
             "at ninety seven percent. With one symptom, all are near thirty five percent. "
             "But in the question loop, the Naive Bayes models win every row."))

xs = [0, 1, 3, 5, 10]
s = Slide("Question loop from 1 symptom", "Chapter 8 · Results")
s.line_chart([(MODEL_NAMES[m], [R["loop_from_1"][m][str(q)]["top1"] for q in xs], MODEL_COLORS[m])
              for m in R["models"]], xs, ymin=0.2)
s.text((70, 160), "1,000 test patients · top-1 accuracy after each question", 22, MUTED)
S.append((s, "This chart shows the loop starting from one symptom. All four models start near thirty five percent. "
             "With each answer, the Naive Bayes models climb to about ninety three percent after ten questions. "
             "Logistic regression and LightGBM climb more slowly, and stop near eighty percent."))

s = Slide("Question loop from 5 symptoms", "Chapter 8 · Results")
s.line_chart([(MODEL_NAMES[m], [R["loop_from_5"][m][str(q)]["top1"] for q in xs], MODEL_COLORS[m])
              for m in R["models"]], xs, ymin=0.9)
s.text((70, 160), "1,000 test patients · note the scale starts at 90%", 22, MUTED)
S.append((s, "Starting from five symptoms, logistic regression starts best, at ninety seven percent. "
             "After one question it is still slightly ahead, but after three questions the Naive Bayes models pass it, "
             "and they reach ninety nine point eight percent. Logistic regression peaks at ninety nine percent after three questions "
             "and then slowly drops to ninety seven, and LightGBM stays near ninety six percent. "
             "Note that this chart starts at ninety percent."))

l1 = R["loop_from_1"]
s = Slide("Severe cases and why the loop hurts LogReg", "Chapter 8 · Results")
s.table(["Severity 1-2 not in top 3", "NB", "NB+age/sex", "LogReg", "LightGBM"],
        [["Loop from 1, after 10 questions"] + [p(l1[m]["10"]["severe_missed_from_top3"]) for m in R["models"]]],
        y=180, widths=[470, 165, 200, 165, 180], size=23, gap=52)
s.bullets(["Loop answers are not random: IG asks about the top 5",
           "-> many targeted 'no' answers in a row",
           "Masked training had 0-10 random 'no' answers",
           "-> LogReg and LightGBM see input unlike their training",
           "Naive Bayes just multiplies one more term: no problem"], y=320, gap=56)
S.append((s, "For triage, missing a severe pathology matters most. After ten questions, the Naive Bayes models leave a severe case "
             "out of the top three two and a half percent of the time, against four to five percent for the other two. "
             "Why does the loop hurt logistic regression and LightGBM? The questions are not random: information gain asks about "
             "the top five pathologies, so the user gives many targeted no answers in a row. "
             "The masked training data had zero to ten random no answers, so this input looks unlike anything they were trained on. "
             "Naive Bayes just multiplies in one more term for each answer, so it has no such problem."))

# ---- chapter 9
S.append((chapter(9, "What to use", "Recommendation and caveats"), "Chapter nine. What to use."))

s = Slide("Recommendation", "Chapter 9 · What to use")
s.bullets(["Use NB + age/sex for the whole loop:",
           "    predict + severity, and choose each question",
           "    best in the loop, trains in < 1 s, easy to explain",
           "Logistic regression: only for a one-shot guess",
           "    could improve if trained on simulated question loops",
           "Drop LightGBM for now"], y=185, gap=60)
S.append((s, "The recommendation: use Naive Bayes with age and sex for the whole loop. It predicts the pathology with its severity, "
             "and it chooses each question. It is the best in the loop, trains in under a second, and is easy to explain. "
             "Keep logistic regression only if you need a single guess with no questions. It could improve if it were trained "
             "on simulated question loops instead of random masking. Drop LightGBM for now."))

s = Slide("Caveats", "Chapter 9 · What to use")
s.bullets(["Synthetic data from a rule system: real users will score lower",
           "In the test, every answer is true and every keyword is right",
           "One run, one random seed; loops use 1,000 patients",
           "    differences under ~2 points are noise",
           "The 5 starting symptoms are random, not what users say first",
           "Not clinically validated"], y=185, gap=60)
S.append((s, "Some caveats. The data is synthetic, made by a rule system, so real users will score lower. "
             "In the test, every answer is true and every keyword is mapped correctly, which a real app will not always manage. "
             "This was one run with one random seed, and the loops used one thousand patients, so differences under about two points "
             "are noise. And none of this is clinically validated."))

s = Slide("Summary", "Long explainer")
s.bullets(["Keywords -> feature names -> yes / no / unknown + age + sex",
           "NB: count and multiply · LogReg: weights · LightGBM: trees",
           "Questions: information gain over the top 5, from Naive Bayes",
           f"Best: NB + age/sex · {p(R['loop_from_1']['nb_agesex']['10']['top1'])} after 10 questions from 1 symptom",
           f"               {p(R['loop_from_5']['nb_agesex']['10']['top1'])} after 10 questions from 5 symptoms",
           "Files: naive_bayes_model/model/comparison.json"], y=185, gap=62, size=27)
S.append((s, "To summarize. Keywords become feature names, with yes, no or unknown, plus age and sex. "
             "Naive Bayes counts and multiplies, logistic regression adds weights, and LightGBM adds up trees. "
             "Questions are chosen by information gain over the top five pathologies, using Naive Bayes. "
             "The best model is Naive Bayes with age and sex: from one symptom, it is right first ninety three point six percent "
             "of the time after ten questions, and from five symptoms, ninety nine point eight percent. Thanks for watching."))


# --------------------------------------------------------------------------- render
def render(name, slides):
    segs = []
    for i, (slide, narration) in enumerate(slides):
        png, aiff, seg = WORK / f"{name}_{i:02d}.png", WORK / f"{name}_{i:02d}.aiff", WORK / f"{name}_{i:02d}.mp4"
        slide.im.save(png)
        subprocess.run(["say", "-v", VOICE, "-r", "172", "-o", str(aiff), narration], check=True)
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-loop", "1", "-framerate", "25", "-i", str(png),
                        "-i", str(aiff), "-af", "apad=pad_dur=0.9", "-c:v", "libx264", "-tune", "stillimage",
                        "-pix_fmt", "yuv420p", "-r", "25", "-c:a", "aac", "-ar", "44100", "-b:a", "128k",
                        "-shortest", str(seg)], check=True)
        segs.append(seg)
    lst = WORK / f"{name}.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in segs))
    out = ROOT / "videos" / f"{name}.mp4"
    out.parent.mkdir(exist_ok=True)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    print("wrote", out, len(slides), "slides")


render("4_models_explained", S)
