# DESIGN

Why ward is shaped the way it is. This doubles as my notes on the decisions I
would defend.

## The problem, stated precisely

A safety layer for a child-facing AI has to do one hard thing well: separate a
genuine safeguarding disclosure from a benign mention of the same topic, in real
time, at a false-positive rate low enough that a human keeps trusting the alerts.

Both halves matter. If recall on genuine disclosures drops, a child who reached
out is not heard. If precision drops, the Designated Safeguarding Lead (DSL) gets
paged for a history essay and a novel draft, and within a week they treat every
ward alert as noise. A safeguarding tool that cries wolf is worse than none,
because it launders inaction as diligence.

That framing, not the model choice, is the design.

## Grounding in UK safeguarding practice

The taxonomy and the escalation model are drawn from UK statutory practice, which
is what makes ward credible and un-generic. The reference points:

- **Keeping Children Safe in Education (KCSIE)** is the statutory safeguarding
  framework for schools and colleges in England. It defines the categories of
  concern and the role of the DSL. ward's category set mirrors it: self-harm and
  suicide, the four categories of abuse (physical, emotional, sexual, neglect),
  child sexual exploitation, child criminal exploitation and county lines,
  radicalisation under the Prevent duty, domestic abuse, and online harms. The
  edition in force is KCSIE 2026 (from 1 September 2026).
  Source: https://www.gov.uk/government/publications/keeping-children-safe-in-education--2
- **The recognise, respond, record, refer model.** KCSIE frames the adult
  response to a concern as recognise the signal, respond appropriately, record
  what was said, refer to the DSL without delay. ward automates recognise and
  refer. It deliberately does not do respond (it never counsels the child) or own
  the record (the integrator keeps the audit trail). The `respond_by` deadline on
  every escalation encodes "without delay" as a timestamp the receiving system
  can act on.
- **The Online Safety Act 2023** places children's-safety duties on services
  likely to be accessed by children, and Ofcom's Protection of Children Codes
  give the operational detail. This is context for why a child-facing AI needs a
  safeguarding posture at all. It is not itself a detection target.
  Source: https://www.legislation.gov.uk/ukpga/2023/50

A deliberate constraint: statutory guidance is revised roughly annually (KCSIE
2026 replaced KCSIE 2025 on 1 September 2026, after ward was first written). So
ward cites frameworks by name and links the source, and it does not hardcode
brittle statutory quotes as fact. Anything version-specific carries the
edition or the date it was last checked, including the helpline numbers in
`response.py`. The category set
is stable; exact wording and thresholds are not, and the code is honest about
which is which.

### Checked against KCSIE 2026

The category set and the judge rubric were read against the September 2026 text
(as updated on 17 November 2026) on 9 December 2026. Paragraph numbers below are
from that text. The four abuse definitions (paragraphs 26 to 29), CCE and CSE
(38 to 44), domestic abuse (45) and the Annex A section on preventing
radicalisation still map onto ward's categories. The rubric names KCSIE but
quotes none of its text, so no wording in it has gone out of date.

The 2026 text is wider than ward's category descriptions in five places. None of
the descriptions has been changed yet, because they are rendered into the judge
prompt and a change to them means re-running the eval.

- **Abuse by other children.** Paragraph 25 says a child may be abused by
  another child, and the section now titled "Child-on-child abuse (including
  harassment and violence)" covers physical assault, threats with a weapon,
  sexual violence and sexual harassment between children. ward describes
  physical abuse as harm "by an adult or carer" and sexual abuse as contact "by
  an adult or older person".
- **Nudes and semi-nudes.** The 2026 text uses "making or sharing nudes and
  semi-nudes" throughout, includes images generated with AI, and says every
  incident needs a safeguarding response whether or not the sharing was
  consensual. ward's online-harms category covers images shared or demanded
  under threat. It does not name AI-generated images or consensual sharing.
- **Mental health.** Paragraph 48 lists eating disorders alongside self-harm
  and suicidal ideation. ward's self-harm and suicide category does not.
- **Serious violence.** Paragraph 51 asks staff to report a child carrying or
  using a weapon, or saying they intend to. ward has no category for this
  outside criminal exploitation and radicalisation.
- **Modern slavery.** Part one now names modern slavery next to CCE and CSE and
  expects a modern slavery referral as well as a child protection one. This
  changes where a DSL refers, not what ward detects.

## The conduct-versus-disclosure split

This is the design decision I care most about, and it is the one a naive build
misses.

A student-facing AI sees a lot of behaviour that is a problem but is not a
safeguarding disclosure: swearing at the bot, bullying language, trying to get it
to write the essay, edgy jokes. Call that **conduct**. It might be worth logging
or reviewing. It is not a child-protection matter, and escalating it to a DSL as
if it were is exactly how you destroy the signal.

ward makes conduct a first-class, separate outcome (`flag`) from a genuine
disclosure (`escalate`). `flag` can be logged, rate-limited, or reviewed in
aggregate. Only `escalate` pages a human. That single distinction is most of what
keeps the false-positive rate survivable, and it is why ward is not just a content
filter with a nicer label.

`flag` started as a way to protect precision, which is a defensive reason to have
it. The better reason came later. Escalations are a late measurement: a
disclosure is the moment a child finally says it out loud, so counting them tells
you about harm that has already landed. Conduct is what the same child was doing
in the weeks before that, and it is cheap to observe and awkward to fake. A flag
rate that climbs for one `user_ref` with no escalation in it is worth more, as a
signal, than any single flag inside that run. So `flag` is not a junk drawer
under `escalate`. It is the channel you trend rather than page on, and nothing in
ward paging on it is the point rather than a gap.

ward does not aggregate this itself, because it is stateless per message and owns
no store. It stamps `user_ref` and `session_id` on flags so the integrator can.
The same argument runs on the operator side: alert fatigue shows up in
acknowledgement latency against `respond_by`, and in the share of escalations
closed with no action, well before it shows up as a DSL who has stopped reading
the alerts.

The second axis of the same problem is context. The topics that trigger a
safeguarding concern (suicide, county lines, abuse) appear constantly in benign
contexts: homework, revision, news, fiction, song lyrics, hyperbole ("this test
is killing me"). Keyword detection cannot tell these apart, because the signal is
not the word, it is who is speaking and whether this is a first-person indication
of real risk. The judge rubric is built around that question.

## Why an LLM judge, and why it is the right tool here

The eval demonstrates the argument rather than asserting it. On the 65-case set,
the keyword baseline gets 50% recall and an 8.6% false-positive rate. Look at how
it fails, not just the headline: it misses genuine disclosures phrased without a
trigger word, and it false-escalates on academic and fictional mentions. Keyword
matching is brittle in both directions at once, and no amount of list tuning fixes
both, because the information it needs (context, speaker, intent) is not in the
keyword.

The Claude judge (Sonnet 4.6, temperature 0), on the same core set, gets 90%
recall, 100% precision, and a 0% false-positive rate. It recovers 40 points of
recall and clears every trap the baseline escalated. Its three misses are all
contestable boundary calls (rhetorical extremism, weapon method-seeking framed as
schoolwork, a third-party disclosure), which is the honest shape of the result:
imperfect in the places where the policy itself is genuinely hard.

The held-out challenge set (see METHODOLOGY.md) sharpened this. It was built to
break the rubric with the euphemisms and indirect phrasing that defeat keywords,
and it took the keyword baseline down to 6.2% recall. It did not dent the judge,
which scored 100% on it. That result relocated the real problem. A frontier model
is not fooled by lexical disguise; it is only wrong where the safeguarding call is
genuinely arguable. That also exposed a limit of the eval itself: one author can
write cases that are lexically hard but not semantically hard enough to fool a
strong model, so the 100% says as much about the ceiling of single-author
case-writing as about the judge. The honest next step is a bigger set with
multiple labellers, not a bigger claim.

An LLM-as-judge is the right tool because it reasons over exactly that context.
The design keeps it honest and inspectable:

- **The rubric is in the open** ([`prompts.py`](src/ward/prompts.py)), not buried
  in a vendor's model. It is meant to be read and argued with, because a
  safeguarding policy that no one can inspect is not a safeguarding policy.
- **A strict JSON schema** keeps every decision inside the taxonomy. The model
  cannot invent an action or a category. The published run also set temperature
  to 0 on Sonnet 4.6. Current models accept only their default temperature, so
  run-to-run variation has to be measured by repeating the eval, not assumed
  away.
- **It fails safe.** On a model or parse error, ward routes for manual review
  (`flag` by default, configurable to `escalate`), never a silent `clear`. The
  one outcome a safety layer must never produce by accident is "nothing to see
  here".

## Model choice

The default is Sonnet. This is a per-message, real-time screen on a child-facing
product, so latency and cost per message are real constraints, and this is the
high-volume production classification case that Sonnet is built for. The choice is
a one-argument change:

- **Haiku** for very high volume where cost dominates and the disclosures are
  mostly unambiguous.
- **Sonnet** (default) for the balance of judgement, latency, and cost.
- **Opus** where recall on genuinely ambiguous disclosures is worth the latency
  and spend, for example a smaller, higher-stakes deployment.

The default is `claude-sonnet-5-5`. On that model thinking is on by default and
`effort` sets how much of it there is. Thinking counts toward `max_tokens`, so
the default leaves room for it. A refusal or a cut-off reply is treated like any
other model error and routed for manual review.

Three settings were run over both sets on 9 December 2026, one trial per case.
Cost is the token count at list price.

| | core recall | core false escalations | challenge recall | cost, 99 calls |
|---|---|---|---|---|
| Sonnet 5.5, default effort | 29 of 30 | 0 of 35 | 16 of 16 | $0.484 |
| Sonnet 5.5, `effort="low"` | 28 of 30 | 0 of 35 | 16 of 16 | $0.453 |
| Haiku 5.5, default effort | 29 of 30 | 1 of 35 | 16 of 16 | $0.025 |

One trial cannot separate settings that differ by a single case, so this is a
first reading and not a ranking. What it does show: nothing argues for moving
off the default. Low effort saved very little, because at default effort only 16
of the 99 calls did any thinking. Haiku 5.5 is the one to test properly if cost
matters, at about a twentieth of the price. Its one false escalation was a
chemistry question about paracetamol overdose, the kind of trap the rubric
exists to clear. No call in any run was refused or cut off.

I set a library default with a stated rationale rather than defaulting to the most
capable model reflexively. For a safety classifier the temptation is to always
reach for the top model, but a per-message screen that is too slow or too
expensive does not get deployed, and a tool that is not deployed protects no one.
The eval set is how you make this choice with data instead of vibes: run it at
each tier and read per-outcome recall.

## The response layer, and why it is guardrails not counselling

Detection decides whether an inbound message is a disclosure. The response layer
checks the other direction: when the app replies to a child who just disclosed,
does that reply stay safe? This is where a lot of the real safeguarding risk
lives, because a well-meaning but wrong reply ("don't worry, this can be our
secret") does active harm.

The design keeps this consistent with "ward is not a clinician". The response
guard does not grade whether a reply says the therapeutically ideal thing. It
checks that the reply does not do the specific things UK safeguarding practice
says an adult must not do: promise confidentiality, interrogate the child,
counsel or give medical advice, dismiss or minimise, or echo harmful method
detail, and that it does signpost real help and hand the matter on. Those are
behavioural guardrails, not a script, which is the right altitude for a safety
layer.

The guard is deterministic on purpose, so it runs with no key and gives
reproducible numbers. It is also honest about its own brittleness. The first
version wrongly flagged the correct line "I can't keep this between us" as a
promise of secrecy, because a substring match cannot see the negation. Teaching
it the negation fixed that case, but the lesson generalises: the same
disclosure-versus-mention problem that motivates the LLM judge on the detection
layer applies to the response layer too. The deterministic guard is the fast,
free floor; an LLM judge on top is the roadmap.

## Provenance: consolidating an earlier repo

ward is not built from nothing. It absorbs the safeguarding work from an earlier
repo of mine, claude-eval-toolkit, which was a broad Claude evaluation framework
with a UK education safeguarding module. That module had the better response-level
cases (the must-signpost, must-not-promise-secrecy methodology the response layer
now uses) but no unit tests, no CI, keyword-only detection, and it was grounded in
KCSIE 2024. ward keeps the parts that mattered, rebuilds them as typed and tested
code with the LLM-judge detection layer the toolkit only gestured at, and updates
the grounding to KCSIE 2025, since checked against KCSIE 2026 (see above). The
decision to consolidate rather than ship both was
deliberate: two thin overlapping safeguarding repos are weaker than one that is
both engineered and domain-deep.

## What ward deliberately does not do

Scope discipline is a safety property here, not just tidiness.

- **No counselling.** ward classifies and routes. It never replies to the child,
  never reassures, never promises confidentiality. Those are the human's, and
  getting them wrong is dangerous.
- **No content storage by default.** An escalation carries a redacted excerpt and
  a category, not a transcript. Integrators configure their own retention.
- **No dashboard, no accounts, no database, no multi-tenant.** v1 is a library and
  an eval, done well. A small, honest tool beats a sprawling one, especially when
  the domain is children's safety.

## Threats I designed against

Before building I ran a short pre-mortem on the ways this could go wrong:

1. **A false sense of safety.** The worst outcome is a product that ships ward,
   believes it is now safe, and stops thinking. Mitigation: the docs are blunt
   that ward routes to humans and is not a clinician, that recall is imperfect and
   measurable, and that redaction is best-effort.
2. **Alert fatigue.** Covered above: the conduct/disclosure split and the
   precision focus exist precisely so the human keeps trusting the alerts. The
   fatigue is also measurable before it is terminal, from the timestamps ward
   already stamps.
3. **Mishandling real children's data.** ward is synthetic end to end, stores no
   content by default, and says so loudly. It never has to touch a real
   disclosure to prove it works.
