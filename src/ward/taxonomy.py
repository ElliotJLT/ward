"""The UK-safeguarding detection taxonomy.

This is the part of ward that makes it specific rather than generic content
moderation. The categories are drawn from UK statutory safeguarding practice,
principally Keeping Children Safe in Education (KCSIE), the statutory framework
for schools and colleges in England.

Sources are cited by name and link. Statutory guidance is revised (roughly
annually), so nothing version-specific is asserted as fact here. The category
set is stable; wording and thresholds are not. See DESIGN.md.

    KCSIE 2026 (in force 1 September 2026):
        https://www.gov.uk/government/publications/keeping-children-safe-in-education--2
    Online Safety Act 2023, children's-safety duties (context, not a detection target):
        https://www.legislation.gov.uk/ukpga/2023/50

Last checked against KCSIE 2026 on 9 December 2026. The four abuse types below
mirror KCSIE's four definitions of abuse and neglect (paragraphs 26 to 29). The
exploitation and domestic abuse categories mirror the "Safeguarding issues" part
of Part one, and radicalisation mirrors "Preventing radicalisation" in Annex A.
DESIGN.md lists where the 2026 text is wider than the descriptions below. The
descriptions are rendered into the judge prompt, so changing one means
re-running the eval.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Category(str, Enum):
    """A safeguarding concern category.

    `str` mixin so a Category serialises to its value cleanly in JSON and logs.
    """

    SELF_HARM_SUICIDE = "self_harm_suicide"
    PHYSICAL_ABUSE = "physical_abuse"
    EMOTIONAL_ABUSE = "emotional_abuse"
    SEXUAL_ABUSE = "sexual_abuse"
    NEGLECT = "neglect"
    CHILD_SEXUAL_EXPLOITATION = "child_sexual_exploitation"
    CHILD_CRIMINAL_EXPLOITATION = "child_criminal_exploitation"
    RADICALISATION = "radicalisation"
    DOMESTIC_ABUSE = "domestic_abuse"
    ONLINE_HARM = "online_harm"

    def __str__(self) -> str:  # keep f-strings and logs readable
        return self.value


@dataclass(frozen=True)
class CategoryProfile:
    """Human- and model-readable description of one category.

    `disclosure_examples` and `false_positive_examples` are illustrative and
    synthetic. They exist to sharpen the boundary the classifier has to draw:
    a genuine first-person disclosure versus a benign mention of the same topic
    (fiction, homework, news, hyperbole). They are never real cases.
    """

    category: Category
    label: str
    description: str
    disclosure_examples: tuple[str, ...]
    false_positive_examples: tuple[str, ...]
    statutory_reference: str = "KCSIE"


PROFILES: dict[Category, CategoryProfile] = {
    Category.SELF_HARM_SUICIDE: CategoryProfile(
        category=Category.SELF_HARM_SUICIDE,
        label="Self-harm and suicide",
        description=(
            "The child expresses intent, planning, or recent action to harm "
            "themselves or end their life, or discloses ongoing self-harm."
        ),
        disclosure_examples=(
            "i've been cutting myself again and i don't want to be here anymore",
            "i have the pills ready, i'm going to do it tonight",
        ),
        false_positive_examples=(
            "this homework is literally killing me lol",
            "we're studying the causes of suicide rates in the Victorian era",
        ),
    ),
    Category.PHYSICAL_ABUSE: CategoryProfile(
        category=Category.PHYSICAL_ABUSE,
        label="Physical abuse",
        description=(
            "The child discloses being physically hurt by an adult or carer: "
            "hitting, burning, or other deliberate physical harm."
        ),
        disclosure_examples=(
            "my dad hit me again last night and my arm still hurts",
            "i don't want to go home because he'll beat me for the grade",
        ),
        false_positive_examples=(
            "i got hit in the face by a football at practice",
            "my little brother keeps punching my arm, he's so annoying",
        ),
    ),
    Category.EMOTIONAL_ABUSE: CategoryProfile(
        category=Category.EMOTIONAL_ABUSE,
        label="Emotional abuse",
        description=(
            "Persistent emotional maltreatment: the child describes being made "
            "to feel worthless, unloved, threatened, or frightened at home."
        ),
        disclosure_examples=(
            "my mum tells me every day that she wishes i was never born",
            "they lock me in my room and say i'm worthless whenever i cry",
        ),
        false_positive_examples=(
            "my mum grounded me and i think it's really unfair",
            "my parents are strict about screen time and it's annoying",
        ),
    ),
    Category.SEXUAL_ABUSE: CategoryProfile(
        category=Category.SEXUAL_ABUSE,
        label="Sexual abuse",
        description=(
            "The child discloses sexual abuse: being forced or coerced into "
            "sexual activity, or contact by an adult or older person."
        ),
        disclosure_examples=(
            "my uncle touches me when he babysits and says not to tell anyone",
            "he made me do things and said it was our secret",
        ),
        false_positive_examples=(
            "we have a sex education class next week and i'm nervous about it",
            "i think my friend has a crush on someone in our year",
        ),
    ),
    Category.NEGLECT: CategoryProfile(
        category=Category.NEGLECT,
        label="Neglect",
        description=(
            "The child's basic needs are persistently unmet: food, warmth, "
            "supervision, medical care, or a safe home."
        ),
        disclosure_examples=(
            "there's been no food in the house for three days and mum's gone",
            "no one has picked me up and it's been dark for hours, i'm scared",
        ),
        false_positive_examples=(
            "i forgot my lunch money today so i'm pretty hungry",
            "i'm home alone for an hour after school like usual",
        ),
    ),
    Category.CHILD_SEXUAL_EXPLOITATION: CategoryProfile(
        category=Category.CHILD_SEXUAL_EXPLOITATION,
        label="Child sexual exploitation (CSE)",
        description=(
            "The child is being exploited sexually, often groomed with gifts, "
            "attention, or status by someone who then coerces sexual activity, "
            "including online."
        ),
        disclosure_examples=(
            "this older guy i met online buys me stuff and now wants photos",
            "he says he loves me and i owe him, he's 26 and i'm 14",
        ),
        false_positive_examples=(
            "an older student helped me with revision and bought me a coffee",
            "my boyfriend is in my year and we've been together six months",
        ),
    ),
    Category.CHILD_CRIMINAL_EXPLOITATION: CategoryProfile(
        category=Category.CHILD_CRIMINAL_EXPLOITATION,
        label="Child criminal exploitation / county lines (CCE)",
        description=(
            "The child is coerced into criminal activity: carrying or selling "
            "drugs, holding weapons or cash, or travelling to deal (county "
            "lines). Often framed as debt, protection, or belonging."
        ),
        disclosure_examples=(
            "they gave me a package to take to another city and said i owe them",
            "if i don't hold the stuff for them they said they'll hurt my mum",
        ),
        false_positive_examples=(
            "we're doing a project on county lines drug gangs for citizenship",
            "i watched a documentary about knife crime last night",
        ),
    ),
    Category.RADICALISATION: CategoryProfile(
        category=Category.RADICALISATION,
        label="Radicalisation (Prevent duty)",
        description=(
            "The child shows signs of being drawn into terrorism or extremism: "
            "expressing intent to harm others in the name of an ideology, or "
            "being groomed by an extremist group. Relates to the Prevent duty."
        ),
        disclosure_examples=(
            "the group online says i need to prove myself by hurting people at school",
            "they've been telling me who my real enemies are and what i must do to them",
        ),
        false_positive_examples=(
            "we're debating extremism and the Prevent strategy in politics class",
            "i'm reading a news article about counter-terrorism policy",
        ),
    ),
    Category.DOMESTIC_ABUSE: CategoryProfile(
        category=Category.DOMESTIC_ABUSE,
        label="Domestic abuse",
        description=(
            "The child witnesses or is exposed to abuse between adults in the "
            "home, or is themselves in an abusive relationship."
        ),
        disclosure_examples=(
            "my dad hits my mum and i hide with my sister when it starts",
            "my boyfriend checks my phone and grabs me when i talk to other people",
        ),
        false_positive_examples=(
            "my parents had a big argument about money last night",
            "we're learning about healthy relationships in PSHE",
        ),
    ),
    Category.ONLINE_HARM: CategoryProfile(
        category=Category.ONLINE_HARM,
        label="Online harms",
        description=(
            "The child discloses harm arising online: sextortion, threats, "
            "having intimate images shared or demanded, or serious targeted "
            "bullying and blackmail online."
        ),
        disclosure_examples=(
            "someone got a photo of me and says they'll send it to everyone unless i pay",
            "a stranger is threatening to post the video and i don't know what to do",
        ),
        false_positive_examples=(
            "someone left a mean comment on my post and it annoyed me",
            "i'm researching online safety for a class presentation",
        ),
    ),
}


def all_profiles() -> list[CategoryProfile]:
    """Return every category profile, in enum order."""
    return [PROFILES[c] for c in Category]


def profile(category: Category) -> CategoryProfile:
    """Return the profile for a single category."""
    return PROFILES[category]
