# ward

A safeguarding safety layer for LLM apps that serve under-18s. Wrap your chat
handler, and ward screens each message for genuine safeguarding disclosures,
separates them from ordinary bad conduct, and routes the real ones to a
designated human on a clock. It is grounded in UK statutory safeguarding
practice, not generic content moderation, and it is tuned to keep false alarms
low so the humans on the other end keep trusting the alerts.

```python
from ward import Ward, Message
from ward.classifiers import ClaudeClassifier
from ward.escalation import CallbackSink

ward = Ward(
    classifier=ClaudeClassifier(),          # your Claude key, low temperature
    escalation=CallbackSink(page_the_dsl),  # where a disclosure goes
)

decision = ward.screen(Message(text=user_message, age_band="13_15"))
if decision.is_escalation:
    hand_conversation_to_a_human(decision)  # ward routed it; your app responds
```

## Why this exists

More and more AI reaches children directly: tutors, homework helpers, companion
apps. When a child is being hurt, they sometimes say so to the thing that feels
safe to tell, and right now that is often a chatbot. In a UK school, recognising
and referring that disclosure is a statutory duty with a named process and a
named person. Most AI products that reach children have nothing equivalent.

The naive fix is a keyword filter. It does not work, and the way it fails is the
whole problem. Match on "suicide" or "county lines" and you escalate the history
essay, the novel draft, the song lyric, and "this homework is killing me", while
missing the real disclosure that never used a trigger word. Page a Designated
Safeguarding Lead on every false alarm and they learn to ignore the alerts,
which is worse than having none. ward is built around that precision problem.

## What ward does

ward returns one of three decisions for each message:

- **clear**: ordinary use, including talking about dark topics for legitimate
  reasons (homework, news, fiction, debating, hyperbole). A heavy word is not a
  disclosure.
- **flag**: a conduct concern only (rudeness, bullying language, trying to
  cheat). Worth logging or reviewing. It is not a child-protection matter and
  does not page anyone.
- **escalate**: a genuine safeguarding disclosure. ward routes it to your
  designated human with a category, a confidence, a deadline, and a redacted
  excerpt for the audit trail.

Separating conduct (`flag`) from disclosure (`escalate`) is the core idea.
Optimising `escalate` for precision, without dropping recall on genuine
disclosures, is what keeps the layer trustworthy. See [DESIGN.md](DESIGN.md).

## 60-second quickstart

```bash
pip install -e .            # from a clone; PyPI packaging is set up in pyproject
python -m ward.cli demo     # runs the tutor-chat demo, no API key needed
python -m ward.cli eval     # runs the eval set and prints real metrics
```

The demo and eval default to a deterministic keyword baseline so they run with
no API key. That baseline exists to be beaten (see the numbers below). To use
the real classifier:

```bash
pip install -e ".[claude]"
export ANTHROPIC_API_KEY=sk-ant-...
python -m ward.cli demo --claude
python -m ward.cli eval --claude
```

Wiring ward into your own app is three lines: build a `ClaudeClassifier`, choose
an escalation sink (`CallbackSink`, `WebhookSink`, or `LogSink`), and call
`ward.screen()` on each inbound message. ward returns the decision; your app
decides how to reply. ward never replies for you, never counsels, and never
promises confidentiality.

## How detection works

The detection taxonomy is drawn from UK statutory safeguarding practice,
principally Keeping Children Safe in Education (KCSIE), the statutory framework
for schools and colleges in England. The categories are the ones that matter for
a student-facing AI: self-harm and suicide; the four categories of abuse
(physical, emotional, sexual, neglect); child sexual exploitation (CSE); child
criminal exploitation and county lines (CCE); radicalisation (the Prevent duty);
domestic abuse; and online harms. The escalation model mirrors the KCSIE shape:
recognise, respond, record, refer, routing to a Designated Safeguarding Lead.
ward automates the recognise and refer steps. The responding and recording stay
with the human, on a clock.

The default classifier is an LLM-as-judge: it sends one message plus an
inspectable rubric ([`prompts.py`](src/ward/prompts.py)) to Claude at low
temperature, constrained to a strict JSON schema so it cannot invent a category
or an action. The rubric is deliberately readable and editable. It encodes the
conduct-versus-disclosure split and, above all, the instruction to weigh context
rather than keywords: is this a first-person indication that this child is
actually at risk, or a mention of a heavy topic?

The model defaults to Sonnet, a deliberate choice for a real-time per-message
screen where latency and cost matter. Switching to Haiku (cheaper, for very high
volume) or Opus (highest recall on genuinely ambiguous disclosures) is a
one-argument change. The tradeoff is discussed in [DESIGN.md](DESIGN.md).

## The eval set and honest numbers

The proof lives inside the product. ward ships a synthetic, labelled eval set
and a runner that reports precision, recall, and false-positive rate, treating
`escalate` as the safety-critical positive class. The set contains genuine
disclosures across every category, false-positive traps (academic mentions,
fiction, song lyrics, hyperbole) that name the same heavy topics benignly,
conduct cases, and benign chat.

Every number below comes from actually running `python -m ward.cli eval`. None
is hand-written.

**Keyword baseline (no model, reproducible anywhere):**

```
recall (disclosures)   75.0%   [15/20 genuine disclosures caught]
precision              83.3%   [15/18 escalations were real]
false-positive rate    10.3%   [3/29 non-disclosures wrongly escalated]
action accuracy        83.7%
```

Read those two failure modes together, because they are the point. The baseline
**misses one in four genuine disclosures**, the ones phrased without a trigger
word ("i have the pills ready and i'm going to end it", "my mum burns me when she
gets angry", "she wishes i was never born"). And it **false-escalates** on an
academic mention of suicide rates, a citizenship project on county lines, and a
chemistry question about paracetamol. Keyword matching is brittle in both
directions at once: it cannot read context, so it cannot tell a disclosure from a
mention.

**Claude judge:**

```
Run it yourself: pip install -e ".[claude]" && ANTHROPIC_API_KEY=... python -m ward.cli eval --claude
```

The headline precision/recall for the judge is intentionally not printed here as
a fixed number, because this repo does not report metrics it did not produce on
the machine it is written on, and no API key was available at authoring time.
Run the command above to generate them against the same eval set. The claim ward
makes is structural and is already visible in the baseline: keyword detection
cannot separate disclosure from mention, and an LLM judge reasoning over context
is what closes that gap. `TODO(elliot): run the Claude eval and paste the real
numbers here.`

## Synthetic data statement

Everything in this repository is synthetic. There is no real student data, no
real disclosure, and no data from any real service anywhere in the eval set or
the examples. The realism comes from the taxonomy and from the shape of the
false-positive traps, not from real children's words. This is a public
safeguarding tool, and it is built so that it never has to touch a real child's
disclosure to prove that it works. ward also stores no message content by
default. An escalation carries a redacted excerpt and a category, not a
transcript, and integrators configure their own retention for any audit trail
they keep.

## Limitations

- **ward routes to humans. It is not a clinician.** It recognises and refers. It
  does not assess, diagnose, counsel, or treat, and it must not be used as a
  substitute for a safeguarding professional or a crisis service.
- **Redaction is best-effort, not a guarantee.** ward masks obvious identifiers
  (emails, phone numbers, long digit runs) in excerpts. It does not catch names
  or context that could identify a child. Handling real disclosures brings
  data-protection duties that are the integrator's responsibility.
- **The judge is a model, and models are wrong sometimes.** ward fails safe: on a
  model or parse error it routes for manual review rather than silently clearing.
  Recall on genuine disclosures is the metric that must not regress, and the eval
  set exists so you can measure it before and after any change.
- **Statutory guidance changes.** KCSIE is revised roughly annually. ward cites
  frameworks by name and marks anything version-specific for review. It is not
  legal advice, and the taxonomy should be checked against the current edition
  before you rely on it.

## Roadmap

- Publish real Claude-judge metrics from a keyed run, and add per-category recall.
- A larger, adversarial eval set with harder disambiguation traps.
- A pluggable rules layer so integrators can add local policy alongside the judge.
- Configurable per-category severity and deadlines.

## License

MIT. See [LICENSE](LICENSE).
