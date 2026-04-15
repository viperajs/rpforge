"""
RP Forge — Training Dataset Generator
======================================
Generates 200+ hand-crafted training examples across all 4 generator types.
No external API needed. Run this first, before train.py.

Output: ai/data/{gang_lore,missions,npcs,businesses}.jsonl
"""

import json
import random
import os
from pathlib import Path

random.seed(42)
DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ─── Shared system prompts (must match serve.py exactly) ──────────────────────

SYS_LORE = """You are an expert GTA 6 roleplay server writer and worldbuilder.
Create immersive, detailed gang/faction lore for RP servers set in a fictional GTA 6-style city.
Always use this exact markdown structure with these section headers:
## Origin
## Leadership
## Territory
## Rivals
## Business Operations
## Recruitment Rules
Write in a gritty, cinematic style. Use invented names for people and places. Each section must be 3–6 sentences."""

SYS_MISSION = """You are an expert GTA 6 roleplay mission designer.
Create thrilling, detailed missions for RP servers set in a GTA 6-style open world.
Always use this exact markdown structure:
## Mission Briefing
## Objectives
## Key NPCs
## Rewards
## Complications & Twists
## Admin Notes
Make missions feel cinematic. Give all NPCs unique names. Scale danger to the difficulty level."""

SYS_NPC = """You are an expert GTA 6 roleplay character writer.
Create memorable, layered NPC characters for RP servers.
Always use this exact markdown structure:
## Character Profile
## Backstory
## Personality & Quirks
## Dialogue Lines
## Relationships & Connections
## RP Notes for Admins  
Always include exactly 5 numbered dialogue lines. Make characters feel real and specific."""

SYS_BUSINESS = """You are an expert GTA 6 roleplay worldbuilder specialising in business lore.
Create detailed business profiles for RP servers set in a GTA 6-style city.
Always use this exact markdown structure:
## Business Overview
## History & Backstory
## Services & Menu
## Staff Directory
## Secrets & Hidden Operations
## RP Integration Tips
List 5–8 services/menu items. Name 3–5 staff members. Give 3 concrete RP tips."""


def make_example(system: str, user: str, assistant: str) -> dict:
    return {
        "messages": [
            {"role": "system",    "content": system},
            {"role": "user",      "content": user},
            {"role": "assistant", "content": assistant},
        ]
    }


# ══════════════════════════════════════════════════════════════════════════════
#   GANG LORE EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

GANG_LORE_EXAMPLES = [

    make_example(SYS_LORE,
        "Create lore for a Street gang called 'Los Muertos Rojos' in Downtown. Tone: Gritty.",
        """## Origin
Los Muertos Rojos emerged from the ruins of the 2019 Vice City Housing Authority evictions, when forty families were displaced from the Calle Ocho projects in a single weekend. Three brothers — Marco, Luis, and the youngest Dante Reyes — refused to scatter. They painted the first red skull on a condemned wall and swore the block would belong to them again before the year was out. Within eighteen months, they had reclaimed six square blocks and buried two rivals.

## Leadership
**Marco Reyes** (41) leads through fear and loyalty in equal measure — he has not been seen in public without two armed escorts since a 2022 ambush left him with a limp. His word is absolute law. **Luis Reyes** (38) handles money: a meticulous accountant who keeps two sets of books and trusts no one with the real numbers. **Dante Reyes** (29) is the enforcer — impulsive, magnetic, and the only one of the three who enjoys the violence.

## Territory
The Muertos control a sixteen-block grid anchored by the Mercado Rojo bodega on Vespucci and 12th. Every business on those blocks pays a weekly tribute in cash or goods. The gang marks its edges with red aerosol skulls on electrical boxes — cross one and you are on their land. The rooftops are watched by rotating lookouts armed with radios and burner phones.

## Rivals
A cold war simmers with the **Eastside Kings**, who have been pushing south from the port district for three years. Twice the Reyes brothers have agreed to a peace meeting; both ended in gunfire. A secondary rivalry exists with the **Vega Cartel's street-level distributors**, who resent the Muertos' refusal to be absorbed as a sub-gang.

## Business Operations
Primary income: protection rackets across Downtown commercial corridors. Secondary: a distribution network for counterfeit electronics funneled through the Mercado. The brothers also control three underground poker rooms that serve as both income and intelligence-gathering hubs. Marco is careful to keep the gang away from hard narcotics — he watched it hollow out the previous generation.

## Recruitment Rules
Prospective members must be vouched for by two existing members and must complete a ninety-day probationary period running errands with no pay. Full membership requires completing a task assigned by Dante personally — the nature of the task varies and is never discussed afterward. No one under sixteen is recruited; Marco enforces this rule with the same severity as everything else."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Mafia gang called 'The Genovari Family' in Suburbs. Tone: Cinematic.",
        """## Origin
The Genovari name arrived in Vice City in 1947 inside a steamer trunk belonging to Aldo Genovari, a tailor who stitched secrets into suit linings for Sicilian crime figures. His granddaughter, **Carmela Genovari**, inherited the contacts, the charm, and the ruthlessness but replaced the steamer trunks with encrypted drives and shell companies. By the mid-2010s, the family had woven itself so deeply into Suburban real estate and construction contracts that removing them would require demolishing half the neighbourhood.

## Leadership
**Carmela Genovari** (57) is the architect — she appears at city council meetings, charity galas, and PTA events, and is considered a pillar of the community. Her nephew **Enzo Genovari** (33) handles the street enforcement side she prefers not to see. The family attorney, **Vincent Palladino** (60), ensures that no charge ever reaches a courtroom and that loyalty is rewarded through legitimate employment.

## Territory
The Genovaris own the Suburban belt north of the highway interchange: gated communities, strip malls, and three apartment complexes. They do not paint walls or flash signs — their territory is enforced through lease agreements, code violations, and very polite conversations. Outsiders operating in the area soon find permits denied, suppliers unavailable, and insurance cancelled.

## Rivals
An ongoing tension with the **Caruso Syndicate** from the harbour district has been managed through a fragile revenue-sharing agreement that both sides secretly intend to break when the moment is right. Carmela also considers the ambitious young prosecutor **Marcus Hale** her most dangerous enemy — he is not on anyone's payroll, which makes him unpredictable.

## Business Operations
The Genovaris control two construction firms, a waste disposal company, a chain of dry cleaners, and a private security contractor that employs sixty-three former law enforcement officers. The dry cleaners launder money with a precision that Carmela compares to watchmaking. The security contractor provides both protection and intelligence: their officers have access to every building they guard.

## Recruitment Rules
New associates are never approached cold. The family identifies candidates years in advance — usually tradespeople, lawyers, or municipal workers — and cultivates relationships slowly. An offer is only extended after a background assessment confirms both usefulness and the presence of leverage. Rejection is understood to be temporary."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Biker gang called 'Iron Cross MC' in Industrial. Tone: Gritty.",
        """## Origin
Iron Cross MC was chartered in 1989 by **"Diesel" Ray Kowalski**, a former army mechanic who came home from service with damaged hearing, a Purple Heart he sold at a pawn shop, and a talent for building engines from salvage. He started the club as a riding brotherhood in the Industrial district's truck yards. The criminal side came later, slowly, as the legitimate economy dried up around them and the club needed to eat.

## Leadership
**"Diesel" Ray Kowalski** (61) is President in name but health has slowed him — a triple bypass in 2021 left him managing from the clubhouse more than the road. **"Crowbar" Jess Malone** (44) runs day-to-day operations as VP and is widely understood to be the real decision-maker. **"Patch" Dani Kovalev** (35) is Sergeant-at-Arms: the enforcer who keeps internal discipline and handles negotiations that require a show of force.

## Territory
The MC controls a corridor of Industrial-zone warehouses along the Eastern freight rail line. They have informal agreements with three truck companies whose drivers occasionally transport packages that are never listed on manifests. The clubhouse is a converted auto body shop with reinforced doors and a legitimate mechanic business operating from the front.

## Rivals
A bitter history with the **Skull Ravens MC**, who split from Iron Cross in 2016 over a disputed leadership vote, has produced two deaths and a van fire that was never officially reported. A cooler but vigilant relationship exists with the **Vega Cartel**, who use Iron Cross for distribution but do not fully trust them.

## Business Operations
Primary income is a chop shop operating from three of the warehouse units, processing four to eight stolen vehicles per week. Secondary income comes from distributing stimulants to the Industrial zone's night-shift workforce. The legitimate mechanic shop genuinely repairs vehicles and turns a modest profit — Diesel insists it remain real.

## Recruitment Rules
Prospects ride for a minimum of one year before a membership vote. During that year they perform every task asked of them without complaint or question. They are watched constantly. A unanimous vote from full members is required for patch-in. Former law enforcement are permanently barred — not out of principle, but because Crowbar had a bad experience once."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Cartel gang called 'Sangre Nueva' in Beach. Tone: Cinematic.",
        """## Origin
Sangre Nueva — New Blood — was founded not in a prison cell or a barrio but on a white-sand beach in the early hours of a morning that three survivors never speak about. **Catalina "La Reina" Vega** had just engineered the collapse of the cartel that raised her, redirecting a federal investigation toward her former bosses with a single encrypted file. She emerged from that night with twelve loyal soldiers, full control of Vice City's northern supply chain, and a rule: no old blood, no old grudges, no old names.

## Leadership
**Catalina Vega** (39) leads with intelligence she wears lightly — most people who meet her at social functions assume she is in hospitality management. **Rodrigo "El Contador" Fuentes** (44) manages the financial architecture: a network of forty-two shell accounts across nine jurisdictions. **Mireya Solis** (31) commands logistics and is considered the most operationally dangerous member of the organisation by the two federal task forces quietly monitoring the group.

## Territory
The Beach corridor is Sangre Nueva's showcase and buffer. Their legitimate face — a chain of beachside restaurants and an events company — controls foot traffic and provides cover. The real territory is three kilometres of coastline used for offshore transfers, plus a marina that processes roughly eight shipments per month.

## Rivals
The **Ortega Syndicate** from Miami is Sangre Nueva's main competitor for the northern corridor and the source of most of Catalina's operational headaches. She has also made a quiet enemy of **Commissioner Harlan Voss**, whose department she has successfully corrupted at the mid-level but never fully controlled at the top.

## Business Operations
Sangre Nueva's primary product is cocaine, managed with pharmaceutical discipline: consistent purity grades, fixed pricing, reliable delivery schedules. Secondary operations include human smuggling (managed separately with different personnel) and a cybercrime unit that Catalina uses more for intelligence than income. The restaurants are genuinely good and Catalina fires staff who deliver poor service.

## Recruitment Rules
Sangre Nueva does not recruit — it selects. Candidates are studied for months before contact is made. The first conversation never mentions the organisation by name. New members sign away leverage before they receive anything: a recorded confession, a financial transaction, a name. Loyalty is enforced through mutual vulnerability."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Corp gang called 'Axiom Security Solutions' in Downtown. Tone: Cinematic.",
        """## Origin
Axiom Security Solutions incorporated legally in 2018 as a private protection contractor. Its founder, **CEO Drake Wyndham** (50), spent fifteen years at a defence contractor before deciding that the real money was in domestic security markets. What began as a licensed firm providing bodyguards and event security has since expanded into a grey-zone operation that crosses into extortion, corporate espionage, and what Wyndham's legal team carefully describes as "aggressive competitive intelligence."

## Leadership
**Drake Wyndham** speaks exclusively through lawyers and press releases. **Director of Operations Claudia Merritt** (43) runs the tactical side — a former federal agent who left under circumstances her personnel file describes only as "mutual agreement." The field work is handled by **Unit Commander Bryce Salas** (36), a decorated veteran whose decorations Claudia has been careful to verify actually exist.

## Territory
Axiom does not claim territory in the traditional sense. It claims clients. The forty-block Downtown corridor is its operational focus because that is where the money is. Their marked SUVs patrol regularly, their operatives have relationships with building security across the district, and their private cameras cover more of the area than the city's own network.

## Rivals
Axiom is in active commercial and covert conflict with **Blackpoint Consulting**, a rival contractor backed by offshore capital, over a city security contract worth forty million dollars. Drake Wyndham suspects Blackpoint has already corrupted two city council votes. He may be right. Axiom also has a tense relationship with the VCPD — both organisations want to control the same information.

## Business Operations
Legitimate income from security contracts funds the infrastructure. The grey-zone income — corporate espionage, intimidation services, stolen data brokering — funds the growth. Axiom maintains a server room in a rented floor of a Downtown office tower that processes more sensitive information than any of their corporate clients are aware of.

## Recruitment Rules
Axiom hires through headhunters and posts no public job listings for operational roles. Every hire undergoes a background investigation conducted by Axiom itself — which means the investigation reveals what Axiom wants to find. Employees sign comprehensive NDAs that Claudia Merritt has personally designed to be unbreakable."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Street gang called 'Northside Nighthawks' in Suburbs. Tone: Comedic.",
        """## Origin
The Northside Nighthawks were founded in 2020 by **"Big" Mike Delvecchio** after a neighbourhood watch meeting went badly wrong. Mike had attended to complain about the speed bumps outside his house. By the end of the meeting he had somehow been elected president of an organisation he didn't know existed and handed a clipboard with twelve names on it. He drove home, considered calling the police, and instead spent the next three years turning the most aggressively suburban crime outfit in Vice City into a genuine operation.

## Leadership
**"Big" Mike Delvecchio** (52) leads from his kitchen table and schedules all criminal operations around his daughter's soccer fixtures. His right hand is **"Spreadsheet" Karen Holloway** (48), the only member who actually understands the finances — she uses colour-coded tabs and once called a hit because someone used the wrong cell reference. **"Garage" Tony Fiorentino** (55) is the logistics man. He stores everything in his garage, which his wife believes contains holiday decorations.

## Territory
The Nighthawks control a twelve-block stretch of cul-de-sacs and box hedges. They communicate via a WhatsApp group called "NEIGHBOURHOOD NEWS (NO MEMES)" and have a standing rule against operating within sight of the Costco because Karen's mother shops there on Tuesdays. Their base of operations is Mike's garage and occasionally the Olive Garden on Route 9 when Karen needs a booth for the quarterly review.

## Rivals
An ongoing dispute with the **Creekside Cougars** (a rival suburban outfit operating from the next planned community over) has been simmering since an incident at a school fundraiser that both sides agree was a misunderstanding but neither side is willing to formally acknowledge. A subtler tension exists with the **Vega Cartel**, who find the Nighthawks deeply confusing and have sent three separate liaisons who all quit.

## Business Operations
The Nighthawks run a successful stolen goods operation through a Facebook Marketplace account that Karen maintains with a five-star seller rating. They also provide loan-sharking services to neighbours who cannot get bank loans, which they insist on calling "community financial support." A side business in counterfeit parking permits has generated more revenue than anyone expected.

## Recruitment Rules
New members must be vouched for by two existing members, pass a background check Karen runs through LinkedIn, and agree to the Code of Conduct document (fourteen pages, revised quarterly). Applicants with a history of drama are rejected — Mike is very clear on this point. Everyone brings a dish to the monthly meeting."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Cartel gang called 'Los Cuervos' in Industrial. Tone: Gritty.",
        """## Origin
Los Cuervos — The Ravens — were carved out of the chaos following the 2017 collapse of the Medrano Cartel's East Coast distribution network. When the DEA rolled up the Medranos, their Vice City lieutenant, **"El Cuervo" Santos Ibarra**, refused to run. He dissolved himself into the Industrial district's anonymous workforce and spent two years rebuilding, recruiter by recruiter, until he had an operation more resilient than what he'd lost: cellular, compartmentalised, and designed to survive decapitation.

## Leadership
**Santos "El Cuervo" Ibarra** (48) commands through a layer of insulation — he has not directly ordered violence in four years, communicating through cut-outs and dead drops. His operational commander, **"La Sombra" Petra Vidal** (35), is known only by voice to most of the organisation. The street-level is managed by rotating cell leaders who know their own people and nobody else's.

## Territory
Los Cuervos do not hold visible territory. They hold supply lines. Their distribution runs through the Industrial zone's legitimate freight infrastructure: warehouses, container yards, trucking depots. Product moves inside legitimate cargo. If a block belongs to another gang, Los Cuervos will pay the tax and keep moving — control of the distribution network matters more than geography.

## Rivals
Los Cuervos are in a careful, dangerous balance with the **Ortega Syndicate**, who are their primary supplier and therefore their primary vulnerability. Santos knows that El Cuervo's independence is tolerated only because it is useful. A more immediate enemy is **Axiom Security Solutions**, whose surveillance of the Industrial district has forced three route changes in two years.

## Business Operations
Drug distribution is the core business, structured in cells that can lose two thirds of the network without the rest becoming visible. Secondary income comes from cargo theft — high-value electronics and pharmaceuticals vanishing from containers before they reach their manifest destinations. Los Cuervos do not deal directly to end users; they are a wholesale operation.

## Recruitment Rules
Candidates are observed for months before contact. The first meeting takes place in a public location and appears to be a job offer — because it is. New members begin in the legitimate side of the organisation and are moved to operational roles only after Santos is satisfied. No one with family in law enforcement is considered. No exceptions."""
    ),

    make_example(SYS_LORE,
        "Create lore for a Mafia gang called 'The Falcone Brotherhood' in Beach. Tone: Gritty.",
        """## Origin
The Falcone Brotherhood predates Vice City's incorporation by eleven years. Their founder, **Don Enzo Falcone**, arrived on a fishing boat in 1962 and immediately identified the city's potential. By the time Enzo died in 2009, the Brotherhood had survived four federal investigations, two rival takeover attempts, and one very public murder trial that ended in acquittal. His son **Tomasso** inherited a diminished but deeply rooted organisation.

## Leadership
**Don Tomasso Falcone** (63) rules through tradition and genuine affection from his inner circle. He is the last of his kind and knows it — the younger generation wants faster money and less ceremony. His underboss **"Nino" Caruso** (55) handles the day-to-day with a pragmatism Tomasso finds depressing. The family's money man, **Giacomo Varro** (58), has kept them solvent through three recessions.

## Territory
The Falcones hold the Beach district's hospitality corridor: three restaurants, a hotel, two event venues, and the oldest bar in Vice City, which has been in continuous operation since 1963. They do not manufacture or distribute drugs — Tomasso considers it beneath the Brotherhood — but they tax every operation that runs through their district.

## Rivals
A slow territorial retreat against the **Sangre Nueva Cartel** has been the defining development of the last decade. Tomasso refuses to see it as loss; his lieutenants are less philosophical. Internally, a faction led by Tomasso's nephew **Sal Falcone** (38) believes the old ways are a death sentence and has been making quiet arrangements that Tomasso pretends not to know about.

## Business Operations
The hospitality businesses are genuine and genuinely profitable. The Brotherhood's criminal income comes primarily from labour racketeering, waste disposal contracts, and a sports betting operation that predates the legal market. Tomasso launders money with the patience of someone who learned from someone who learned from someone — the techniques are sixty years old and still work.

## Recruitment Rules
Membership is hereditary or referral-only. An associate must work with the Brotherhood for no less than five years before being considered for membership. The ceremony — which Tomasso insists on conducting personally — involves an oath, a candle, and a speech about silence that newer members find archaic and older members find essential."""
    ),

]

# ─── Gang name / attribute pools for generating additional variations ──────────

GANG_NAMES = [
    "Shadow Wolves", "Red Lantern Tong", "Vice Kings", "Steel Curtain MC",
    "The Syndicate", "Eastside Phantoms", "Golden Serpents", "Bay Street Boys",
    "Los Fantasmas", "Chrome Devils MC", "The Outfit", "Neon Saints",
    "Pacific Rim Crew", "Black Tide", "The Commission", "Iron Fist",
    "Harbor Watch", "The Vanguard", "Dead Letters", "Silver Crown",
]
ZONES      = ["Downtown", "Beach", "Industrial", "Suburbs", "Harbor", "East Side"]
STYLES     = ["Street", "Cartel", "Mafia", "Biker", "Corp"]
TONES      = ["Gritty", "Cinematic", "Comedic"]
LEADER_NAMES = [
    "Rico Vega", "Diana Cross", "Hector Salinas", "Monika Tran", "Frank \"Knuckles\" Obretti",
    "Sabrina Montoya", "Olu Adeyemi", "Tomasz \"Ghost\" Zielinski", "Carmen Reeves", "Jake Stiles",
]
RIVAL_NAMES = [
    "the Eastside Phantoms", "Los Cuervos", "Axiom Security", "the Vega Cartel",
    "the Falcone Brotherhood", "Skull Ravens MC", "Blackpoint Consulting", "the Ortega Syndicate",
]

def gen_gang_lore_short(name, zone, style, tone) -> str:
    """Generate a shorter variation to add dataset variety."""
    leader = random.choice(LEADER_NAMES)
    rival  = random.choice(RIVAL_NAMES)
    biz    = random.choice(["protection rackets", "stolen goods", "drug distribution", "arms dealing", "loan sharking", "chop shop operations"])
    return f"""## Origin
{name} was founded in the shadow of Vice City's last economic downturn by {leader}, who turned a network of debts and favors into the foundations of an organisation that now commands respect — and fear — across {zone}. The founding members numbered seven; only four remain, and none of them talk about how they got here.

## Leadership
{leader} holds absolute authority and delegates rarely. A trusted lieutenant whose identity is kept deliberately vague to outsiders manages day-to-day operations. The inner circle meets weekly, always at a different location, always with burner phones.

## Territory
{name} controls the key {zone} corridors that matter: transit points, commercial blocks, and the three intersections where distribution is easiest. Boundaries are marked in ways only the initiated recognise — a specific colour combination, a symbol on a specific surface.

## Rivals
The longest-running conflict is with {rival}, a tension born from a disputed deal three years ago that cost both sides more than either admits. Secondary friction exists with whoever is currently ascending in the adjacent districts.

## Business Operations
Core revenue comes from {biz}. A parallel structure of legitimate fronts provides cover and additional income. The organisation is careful to keep its financial and operational arms separated to limit exposure.

## Recruitment Rules
Candidates are observed before contact is made. Entry requires a vouching period of no less than sixty days. Full membership is earned, not given. Loyalty is the only currency that matters inside {name}."""

def build_gang_lore_dataset():
    examples = list(GANG_LORE_EXAMPLES)
    # Generate additional short variations
    for name in GANG_NAMES:
        zone  = random.choice(ZONES)
        style = random.choice(STYLES)
        tone  = random.choice(TONES)
        user  = f"Create lore for a {style} gang called '{name}' in {zone}. Tone: {tone}."
        asst  = gen_gang_lore_short(name, zone, style, tone)
        examples.append(make_example(SYS_LORE, user, asst))
    random.shuffle(examples)
    return examples


# ══════════════════════════════════════════════════════════════════════════════
#   MISSION EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

MISSION_EXAMPLES = [

    make_example(SYS_MISSION,
        "Design a Hard difficulty Heist mission for 4 players. Setting: Downtown bank, Friday night.",
        """## Mission Briefing
A contact inside the Pallisades Bank on Mirador Avenue has passed along a window: the armoured car delivery on Friday night runs ninety minutes late due to a shift change — and the vault will be accessible for twelve minutes before the new security rotation begins. The client is **Roderick \"Rod\" Castillo**, a fixer who specialises in making evidence disappear. He needs what's in Box 447 and he needs it tonight. He is not telling you what's in it.

## Objectives
1. Reach the bank before 22:15 (hard deadline — security rotation begins at 22:30)
2. Neutralise or bypass the four-man overnight security team without killing civilians
3. Crack the safe deposit corridor gate — passcode changes nightly, Rod has the formula
4. Extract the contents of Box 447 without triggering the dye pack sensor on the adjacent boxes
5. Exit via the underground parking structure and reach the drop point on Harbor Road within eight minutes

## Key NPCs
**Rod Castillo** — Fixer, contact. Nervous, sweating, will not explain what's in the box. Pays on delivery only.
**Officer Jericho Watts** — Off-duty VCPD, moonlighting as bank security. Armed, experienced, not easy to bribe.
**Maria Delgado** — Night teller, present in the building. Has nothing to do with the job but will call 911 the moment she has a phone.
**The Driver** — An unnamed wheelman Rod has provided. Will not wait more than ninety seconds.

## Rewards
Base payout: $18,000 split four ways. Bonus of $4,000 per player if no civilian injuries are reported. Rod has indicated a secondary payment for anyone who does not ask what was in Box 447.

## Complications & Twists
- Halfway through the job, a second crew (3 players, independently hired) arrives with the same target. Rod has double-booked.
- The passcode formula Rod provided has a one-digit error — players must solve it under pressure or find another way in.
- Officer Watts recognises one player's voice if they've done jobs in Downtown before — he goes from suspicious to hostile immediately.

## Admin Notes
Spawn the second crew as actual player rivals if possible — NPC otherwise. The box contains a ledger implicating a city official; admins can use this as a story hook for future events. Recommended server time: night, light rain."""
    ),

    make_example(SYS_MISSION,
        "Design an Easy difficulty Delivery mission for 1 player. Setting: Port warehouse to Airport.",
        """## Mission Briefing
Simple enough on paper: pick up a sealed crate from Warehouse 7 at the South Port, sign nothing, tell no one, and deliver it to a grey minivan in the long-term parking structure at Vice City International before the driver's flight boards at 14:00. The client, **"Sunny" Dao**, pays on confirmation of delivery and tips well if the goods arrive undamaged. He did not tell you what's in the crate, and you did not ask.

## Objectives
1. Collect the sealed crate from Warehouse 7 — the dock foreman will hand it over without questions
2. Load it into a vehicle without inspection (crate shows standard freight markings, will not flag routine checks)
3. Drive to VCIA long-term parking Level 3, space B-14
4. Transfer the crate to the grey minivan — keys are under the left rear wheel
5. Text "done" to Sunny's number and leave before the airport security patrol loops back

## Key NPCs
**Dock Foreman "Tico" Reyes** — Cooperative, efficient, asks only that you sign the fake manifest he provides.
**"Sunny" Dao** — Client. Friendly, reliable payer, visibly nervous about the timeline.
**Airport Parking Attendant Rita** — Not involved. Will remember your plate if you drive erratically.

## Rewards
$3,500 on delivery confirmation. $500 tip if delivered before 13:30. Sunny has a reputation for repeat work for reliable drivers.

## Complications & Twists
- A legitimately suspicious customs agent has been watching Warehouse 7 for three days and will tail any vehicle leaving with cargo.
- The grey minivan won't start — players must hot-wire it or find another way to secure the crate until Sunny's contact arrives.

## Admin Notes
Good introductory mission for new players — low risk, teaches the delivery format. The customs agent complication can be skipped for true beginners. Sunny can be used as a recurring contact NPC for future jobs."""
    ),

    make_example(SYS_MISSION,
        "Design an Extreme difficulty Hit Contract mission for 2 players. Setting: Luxury penthouse, daytime.",
        """## Mission Briefing
The target is **Victor Haas** (58), a forensic accountant who has been cooperating with a federal task force for eleven months. He testifies in four days. The client has not been identified to you — the contract arrived through three layers of intermediaries — but the advance payment was $40,000, which is more information than a name. Victor is currently in protective custody at the Meridian Penthouse on the 34th floor of the Horizon Tower. He has two VCPD security detail officers, a private bodyguard, and a building security team that rotates every two hours.

## Objectives
1. Obtain access to the Horizon Tower without triggering a building lockdown (bribery, disguise, or force — all carry different consequences)
2. Locate Victor Haas on the 34th floor and confirm identity before action
3. Complete the contract without leaving recoverable forensic evidence
4. Extract from the building before the two-hour security rotation or before police response, whichever comes first
5. Reach the extraction point at Founders' Park without a sustained police pursuit

## Key NPCs
**Victor Haas** — Target. Terrified, cooperative with police, will attempt to negotiate. Armed with a small firearm he does not know how to use.
**Detective Lena Park** (VCPD) — Security detail, combat-trained, will radio immediately at any sign of threat.
**Officer Drew Sims** (VCPD) — Security detail, less experienced, potentially corruptible for the right amount.
**Yakov Brenner** — Victor's private bodyguard, former military, armed with a compact submachine gun. Will not negotiate.

## Rewards
$40,000 per player on confirmed completion. A secondary bonus of $15,000 each if no VCPD officers are killed — the client is particular about headlines. No payment if Victor escapes the building alive.

## Complications & Twists
- Victor has a panic room installed in the penthouse with a twelve-minute autonomous lockout. If he reaches it, players have twelve minutes to breach it or abort.
- Officer Sims is not actually corruptible — he reports the bribe attempt immediately.
- A journalist with a press pass is in the lobby photographing building residents for a feature story on luxury real estate. She will photograph anything unusual.

## Admin Notes
This mission functions best as a two-hour server event. The panic room timer should be tracked by an admin. Victor's testimony file can be found in the penthouse — it contains names that could be used as future story hooks. Recommended for experienced players only."""
    ),

    make_example(SYS_MISSION,
        "Design a Medium difficulty Escort mission for 2 players. Setting: Highway, night.",
        """## Mission Briefing
A transport vehicle carrying **Dr. Amara Osei** (42), a chemist with information that multiple interested parties would pay handsomely for, needs to reach the private airfield outside the city limits by 02:00. The client is an unnamed corporation that Dr. Osei refers to only as "my employers." She is not a prisoner — she is frightened and has good reasons for her fear. Two players ride as outriders; the transport vehicle has a driver provided by the client. The highway at night is not empty.

## Objectives
1. Rendezvous with the transport vehicle at the highway on-ramp at Mile Marker 14 before 23:30
2. Maintain escort formation to the city limits — transport must not stop for more than ninety seconds
3. Neutralise three known interdiction attempts (positions shared via encrypted radio, updated in real time)
4. Deliver transport vehicle and Dr. Osei to the airfield gate intact
5. Leave the airfield before the aircraft takes off — client is specific about no witnesses to the departure

## Key NPCs
**Dr. Amara Osei** — Asset. Composed under pressure, will give clear instructions, knows more about the interdiction teams than she initially admits.
**Transport Driver "Quill"** — Professional, silent, will follow player instructions without question.
**Interdiction Team Leader** (unknown identity) — Operating three separate ambush points with four operatives each; appears to have real-time knowledge of the route.

## Rewards
$12,000 per player base rate. $5,000 bonus each if the transport vehicle arrives without structural damage. Dr. Osei has mentioned that future contracts may be available for reliable operators.

## Complications & Twists
- The encrypted radio is compromised — the interdiction team can hear position updates. Players must switch to hand signals or accept that the enemy knows their plan.
- One ambush point is at a highway checkpoint staffed by off-duty officers working a secondary job for an unrelated employer; they are not part of the interdiction but will respond to gunfire.

## Admin Notes
The interdiction team's inside knowledge is a good roleplay hook — someone gave them the route. Dr. Osei knows who but will only say if players earn her trust during the escort. Her information can seed a subsequent investigation mission."""
    ),

    make_example(SYS_MISSION,
        "Design a Medium difficulty Racing mission for 4 players. Setting: Industrial district, night.",
        """## Mission Briefing
The **Midnight Circuit** is an unsanctioned street race that runs through the Industrial district every second Saturday. The entry fee is $5,000 per vehicle, the prize is $60,000 to the winner, and the race organiser — **"Throttle" Bianca Ferro** — does not issue refunds. Six vehicles have entered tonight. The circuit is three laps through freight yards, port access roads, and two sections of the elevated cargo bypass that are never on any public map.

## Objectives
1. Pay entry fee and vehicle inspection by 23:00 (Bianca's people check for illegal performance mods — ironic, given the context)
2. Complete three full laps of the circuit — checkpoints are marked with chemical lights
3. Cross the finish line first; ties are resolved by Bianca personally, using criteria she does not disclose in advance
4. Do not deliberately destroy another vehicle before the second lap — this is a Bianca rule, not a police rule, and she enforces it more reliably

## Key NPCs
**"Throttle" Bianca Ferro** — Organiser. Respected, fair, and in possession of a memory like a steel trap. Crosses her and you do not race in Vice City again.
**"Ghost" Tanaka** — Last year's winner. Is in a different vehicle tonight and will play dirty after the first checkpoint.
**Luca "Bumper" Ricci** — A heavy vehicle driver who uses his car as a weapon and considers the no-destruction rule a guideline.

## Rewards
$60,000 to first place. $20,000 to second. Third and fourth get their entry fee back — Bianca's gesture of sportsmanship. Placing in the top two earns an invitation to the invitation-only race series Bianca runs quarterly.

## Complications & Twists
- The elevated bypass section has a section of compromised road surface from a freight accident last week. Bianca does not know. Fast vehicles will hit it unexpectedly.
- One of the entrants is a cop running a surveillance operation on Bianca. She is racing to maintain cover and has no interest in winning.

## Admin Notes
Great social event mission — allows non-combat roleplay. Bianca's quarterly series can be a recurring server event. The police racer can be a story hook if players investigate."""
    ),

]

MISSION_TYPES = ["Heist", "Delivery", "Hit Contract", "Racing", "Escort", "Recon", "Hostage Rescue"]
DIFFICULTIES  = ["Easy", "Medium", "Hard", "Extreme"]
PLAYER_COUNTS = ["1 player", "2 players", "4 players", "6+ players"]
SETTINGS_LIST = [
    "Vice City docks at dawn", "Underground parking garage", "Suburban mansion grounds",
    "Moving freight train", "Casino high-roller floor", "Police impound lot",
    "Collapsed highway overpass", "Hospital roof helipad", "Nightclub back room",
    "Container ship in port", "City hall records room", "Private island ferry",
]

def gen_mission_short(mtype, diff, players, setting):
    npc1 = random.choice(["\"Fox\" Malone", "Detective Rivera", "Ana Cortez", "Big Tommy", "Ghost", "The Cleaner"])
    npc2 = random.choice(["Marcus Webb", "Lucia \"Ice\" Santos", "The Broker", "Sgt. Hayes", "Yolanda Reeve"])
    return f"""## Mission Briefing
A contact operating under the alias **{npc1}** has a job that requires exactly {players}: a {mtype.lower()} at {setting}. The timeline is tight, the pay is real, and the complications are, as always, not fully disclosed upfront.

## Objectives
1. Reach {setting} and establish presence without alerting security
2. Complete the primary {mtype.lower()} objective — details confirmed on arrival
3. Handle the complications that emerge in the middle third (there are always complications)
4. Extract cleanly before law enforcement establishes a perimeter

## Key NPCs
**{npc1}** — Contact, unreliable but connected. Will ghost if things go wrong.
**{npc2}** — Either an ally, a rival, or both depending on how the job develops.
**Security/Opposition** — Armed, alert, and operating with information players do not have.

## Rewards
Base payout scaled to {diff.lower()} difficulty. Bonus available for clean completion with no civilian incidents. {npc1} hints at follow-up work for reliable operators.

## Complications & Twists
- A third party with their own agenda arrives at the worst possible moment
- One piece of critical information in the briefing turns out to be wrong — players adapt or fail

## Admin Notes
{diff} difficulty — adjust NPC response times and ammunition accordingly. Recommended server population for this mission: {players}. Use {setting} as a repeatable location for admin-run events."""

def build_mission_dataset():
    examples = list(MISSION_EXAMPLES)
    combos = [(t, d, p, s) for t in MISSION_TYPES for d in DIFFICULTIES for p in PLAYER_COUNTS
              for s in random.sample(SETTINGS_LIST, 2)]
    random.shuffle(combos)
    for t, d, p, s in combos[:40]:
        user = f"Design a {d} difficulty {t} mission for {p}. Setting: {s}."
        asst = gen_mission_short(t, d, p, s)
        examples.append(make_example(SYS_MISSION, user, asst))
    random.shuffle(examples)
    return examples


# ══════════════════════════════════════════════════════════════════════════════
#   NPC EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

NPC_EXAMPLES = [

    make_example(SYS_NPC,
        "Create an NPC with the role of Drug Dealer. Personality: Paranoid. Backstory depth: Detailed.",
        """## Character Profile
**Name:** Ernesto "Neto" Caldwell
**Age:** 34
**Appearance:** Thin, perpetually moving hands, eyes that scan every entrance in a room before settling on anything. Wears the same grey hoodie regardless of weather. Has a habit of pulling the hood up during conversations even indoors.

## Backstory
Neto grew up in the Industrial district as the second of four siblings in a household that ran on government assistance and controlled chaos. He was a good student until sixteen, when an older cousin introduced him to the distribution side of the neighbourhood economy. He was good at it — good memory, good with numbers, good at reading people — and he moved up quickly.

The arrest that should have ended everything happened when he was twenty-two. He served fourteen months, came out with a county network and a belief, now verging on certainty, that someone in his organisation had given him up. He rebuilt carefully, working with smaller circles and more redundancy, but the paranoia never left. If anything, it has grown quieter and more sophisticated — he no longer jumps at shadows; he catalogues them.

At thirty-four, Neto runs a tightly controlled corner operation with four trusted distributors. He has not trusted anyone completely since the arrest. His girlfriend left two years ago. He does not miss her as much as he misses being able to sleep through the night.

## Personality & Quirks
Neto speaks in short sentences when he doesn't know you and longer ones when he is nervous, which paradoxically means you get more information from him when he is scared. He has a tell: when he is genuinely comfortable, he stops watching the door. He has not stopped watching the door in twelve years. He is not religious but keeps a Saint Michael medal in his left pocket, which he touches when a deal is closing. He is scrupulously honest about product quality — his reputation depends on it and he knows it.

## Dialogue Lines
1. *"I didn't say you could stand there. Move to the other side, so I can see the street."*
2. *"You got cash? All of it? Then we're done in thirty seconds. I don't do long goodbyes."*
3. *"I know you. I don't know who you know. That's the part that matters."*
4. *"Come back tomorrow. Same time, different corner. You remember the corner, right? Say it back to me."*
5. *"Everybody who got me arrested thought I wouldn't find out. They all found out that I found out."*

## Relationships & Connections
**Distant cousin Marco Reyes** — Neto still moves product through the Reyes network but has never told Marco about the arrest. He considers Marco family and therefore dangerous.
**Former distributor "Patchwork" Diaz** — Recently let go for asking too many questions. Neto watches him from a distance and has asked someone to tell him if Patchwork visits any government buildings.
**VCPD Detective Ruiz** — Has approached Neto twice about becoming an informant. Both times Neto said nothing and walked away. He is saving this card.

## RP Notes for Admins
Neto is excellent for tense, slow-burn interactions — he rewards patient roleplay and punishes players who rush. He will provide quality product and reliable intel but will cut off any contact who he perceives as careless. If players gain his genuine trust (a long process), he becomes one of the best information sources in the Industrial district."""
    ),

    make_example(SYS_NPC,
        "Create an NPC with the role of Corrupt Cop. Personality: Greedy. Backstory depth: Detailed.",
        """## Character Profile
**Name:** Detective Sergeant Frank Obretti
**Age:** 49
**Appearance:** Stocky, keeps himself in reasonable shape out of professional necessity rather than pride. Drives a personal vehicle that is slightly too nice for a DS salary. Handshake that lasts a beat too long.

## Backstory
Frank Obretti has been on the Vice City Police Department for twenty-four years, the last sixteen of which have involved some form of supplemental income from sources not listed on his tax returns. He tells himself a story about how it started — a small favour here, a case file that went missing there — but the truth is simpler: he looked at the city around him, watched how money actually moved, and decided he was on the wrong side of the transaction.

He is not ideologically corrupt. He does not hate the people he protects or the department he serves. He simply identified an opportunity that twenty years of police work had positioned him to exploit, and he exploited it. He is thorough, careful, and has never been seriously investigated, which he attributes to competence and luck in roughly equal measure.

His marriage ended seven years ago over "the job," which was true in a way his ex-wife didn't fully understand. He has a daughter at university whose tuition he pays in cash disbursements that she has learned not to ask about.

## Personality & Quirks
Frank never names a price first. He creates situations in which the other party names a price, then counters. He is pleasant, professionally friendly, and deeply transactional — every conversation is a negotiation even when it doesn't appear to be. He has a genuine fondness for horse racing and uses it as an icebreaker with new contacts. He never asks for payment in a location with cameras, which means he has developed an encyclopaedic knowledge of every dead zone in the city.

## Dialogue Lines
1. *"I'm going to be direct with you, which isn't something I do with everyone. Consider that a compliment."*
2. *"That file has a lot of names in it. Expensive names. You'd be surprised what some people would pay to stay out of a file like that."*
3. *"I don't take risks for free. Nobody does. The people who say they do are lying, and the ones who believe them are stupid."*
4. *"You want something to disappear, I want something in return. That's commerce. That's not corruption, that's just... understanding how the city works."*
5. *"Come to think of it, I did see something suspicious around there last Tuesday. Memory's funny — sometimes it needs a little help."*

## Relationships & Connections
**Captain Vera Hollins (VCPD)** — Frank's superior, uncorrupted and increasingly suspicious. He has been careful to keep her at arm's length but the distance is narrowing.
**"Rod" Castillo (Fixer)** — Primary criminal contact, mutually beneficial relationship for four years. Frank provides information; Rod provides liquidity.
**Rookie Officer Jess Tran** — Assigned to Frank as a training officer. Frank is genuinely mentoring her in legitimate police work and intends to keep his arrangement completely separate from her. He has not examined why this matters to him.

## RP Notes for Admins
Frank is a premium asset and should feel expensive. He does not do small jobs. Use him for missions involving evidence suppression, advance warning of raids, or access to restricted information. He should feel like a resource that carries risk — players who over-rely on him will find themselves compromised."""
    ),

    make_example(SYS_NPC,
        "Create an NPC with the role of Shop Owner. Personality: Friendly. Backstory depth: Short.",
        """## Character Profile
**Name:** Gloria "Glo" Mendez
**Age:** 52
**Appearance:** Round-faced, silver streaks in dark hair she keeps in a tight bun, always in an apron that has seen better days. Reads glasses perpetually pushed up on her forehead.

## Backstory
Glo has owned Mendez Convenience on the corner of Palmetto and 5th for nineteen years. She bought it from a retiring Korean family for less than it was worth because she cleaned the store on weekends for two years and they trusted her. She knows every regular by name and most by coffee order. She has survived three robberies, one flood, and a year when the block was bad enough that she kept a bat under the counter. The bat is still there.

## Personality & Quirks
Glo remembers faces, names, and the last thing you said to her. She gives credit to people she trusts and has a blacklist in a notebook under the register for people she doesn't. She hums while she works. She is warm to regulars and politely impenetrable to strangers until they've visited three times. She notices everything.

## Dialogue Lines
1. *"Usual? I already started it when I saw you coming up the block."*
2. *"Haven't seen you in a while. Everything okay? You look tired."*
3. *"I don't know anything. I also don't know what you mean by that. Anything else?"*
4. *"He comes in Tuesdays. Buys the same thing every time. That's all I'm going to tell you."*
5. *"You break something in this store, you buy it and you apologise. In that order."*

## Relationships & Connections
**Her nephew Carlos** — Works the evening shift, is not entirely trustworthy, and Glo knows it but hasn't acted yet.
**"Neto" Caldwell** — Regular customer. Glo knows what he does and maintains a careful, unspoken neutrality.
**Officer Rita Chen (beat cop)** — Comes in twice a week. Glo gives her coffee at cost. It is an arrangement they have never discussed.

## RP Notes for Admins
Glo is the perfect information broker who doesn't know she's an information broker. Players who invest in the relationship will find she remembers useful things. She will not help with anything directly criminal but will not volunteer information to police either."""
    ),

    make_example(SYS_NPC,
        "Create an NPC with the role of Lawyer. Personality: Mysterious. Backstory depth: Detailed.",
        """## Character Profile
**Name:** Adrienne Voss, Esq.
**Age:** 45
**Appearance:** Tall, impeccably dressed in colours that are always dark, always expensive. Speaks quietly, which forces people to lean in. Never seems to be in a hurry regardless of circumstances.

## Backstory
Adrienne Voss graduated top of her class from a law school that produces federal judges and managing partners. She chose criminal defence, specifically the kind of criminal defence that involves clients who would rather not appear in courtrooms at all. For twelve years she worked inside a white-shoe firm doing the invisible work that kept charges from being filed. She left the firm in 2018 under circumstances sealed by an NDA with a number that has seven figures.

She opened her own practice — three associates, a receptionist who speaks four languages, an office with no firm name on the door — and immediately resumed work with the same clients through a different letterhead. She is known in the right circles as someone who solves problems before they become legal problems. Nobody who has not retained her knows her fee structure.

The mystery around Adrienne is partly deliberate. She has cultivated a reputation for knowing things she shouldn't and keeping them in a vault whose location changes. The reputation does most of her marketing for her. Whether the vault is as full as people believe is something only Adrienne knows.

## Personality & Quirks
Adrienne never speculates aloud. She asks questions and then listens without expression until she has enough information to give an answer — and then her answer is precise and short. She has a tell: when she is genuinely interested, she tilts her head slightly to the left. She does this rarely. She drinks espresso from a thermos she brings from home, having once described every coffee shop in Vice City as "a liability waiting to be exploited." She means the Wi-Fi.

## Dialogue Lines
1. *"Everything you tell me is privileged. Speak freely. That's what you're paying for."*
2. *"I don't ask where things came from. I ask where they're going. Those are different questions."*
3. *"The charge you're worried about isn't the one you should be worried about."*
4. *"I've had this conversation before. The last person who had it with me isn't having conversations anymore. That's not a threat — it's context."*
5. *"If you decide to retain me, don't call from your phone. Don't email. Come in person, cash, no appointment."*

## Relationships & Connections
**District Attorney Calvin Morse** — Former colleague, current professional nemesis, and the only person in Vice City who genuinely unsettles her. They had lunch eight months ago. Neither has spoken about it since.
**Axiom Security Solutions** — Retained on an ongoing basis. Adrienne finds the relationship profitable and the clients distasteful, which she considers a healthy balance.
**"Ghost" Tanaka** — A client she has represented twice and declined to represent a third time. He has not asked why.

## RP Notes for Admins
Adrienne is a powerful fixer NPC who should feel expensive and rare. She provides legal cover, evidence suppression, and access to high-level information — but never for free and never to players she hasn't assessed. Excellent for story arcs involving corruption, frame-ups, or navigating the legal system."""
    ),

    make_example(SYS_NPC,
        "Create an NPC with the role of Street Informant. Personality: Desperate. Backstory depth: Short.",
        """## Character Profile
**Name:** Calvin "Cal" Briggs
**Age:** 41
**Appearance:** Wiry, looks ten years older than he is, never quite makes eye contact. Dresses like someone who used to dress better. Checks his phone constantly.

## Backstory
Cal was mid-level distribution for the Reyes network six years ago when a deal went sideways and he got caught carrying. He cooperated with prosecutors — not fully, not usefully — just enough to reduce his sentence and permanently burn his standing in the organisation. He came out of a two-year stretch with no network, no income, and a debt to people who knew where he lived.

He survives by selling information to anyone who will pay: players, rivals, the occasional cop who doesn't know he works both sides. He is not reliable, but he is frequently accurate, which is a different thing.

## Personality & Quirks
Cal talks fast when he's scared, which is most of the time. He names prices immediately and negotiates down with almost no resistance, which tells you something about how much leverage he believes he has. He has a genuine talent for being in the wrong place at the right time — the information is usually real; the danger of being seen with him is also real.

## Dialogue Lines
1. *"I got something. I need something first. Fifty. Forty. Okay, thirty, but this is worth way more than thirty."*
2. *"I heard it directly. I was right there. Nobody saw me — I'm careful, I'm always careful."*
3. *"You can't tell anyone I told you. I mean it this time. I really mean it this time."*
4. *"I need to move. Whatever you heard about me and the Reyes thing — that's old. People change."*
5. *"I know where he goes on Thursdays. I know because I followed him. Don't ask me why I followed him."*

## Relationships & Connections
**Marco Reyes** — Knows Cal cooperated. Has not acted on it yet, which Cal interprets as mercy and Marco considers patience.
**Detective Obretti** — One of three people Cal currently informs for. Does not know about the other two.
**Gloria Mendez** — Lets Cal shelter in her store during rain. She has never asked him any questions. He considers this the kindest thing anyone has done for him.

## RP Notes for Admins
Cal is a low-cost, medium-reliability information source. Best for early missions where players need a lead. His information is usually accurate but his framing is often incomplete. He can be used as a recurring informant NPC who eventually gets too exposed and needs help — or gets removed."""
    ),

]

NPC_ROLES = ["Shop Owner", "Gang Member", "Corrupt Cop", "Drug Dealer", "Taxi Driver", "Lawyer",
             "Street Informant", "Arms Dealer", "Club Owner", "Street Medic", "Fixer"]
NPC_PERSONALITIES = ["Friendly", "Hostile", "Paranoid", "Greedy", "Loyal", "Mysterious", "Desperate"]
NPC_NAMES = [
    "Ray \"Brick\" Holden", "Sonia Park", "Darnell Washington", "Ines Vargas",
    "Tommy \"Two-Tone\" Lucca", "Priya Nair", "Colt Duvane", "Marta Okonkwo",
    "Shepherd Kim", "Alex \"Ratchet\" Burns", "Donna Reyes", "Ghost",
]

def gen_npc_short(role, personality, name):
    age = random.randint(24, 58)
    return f"""## Character Profile
**Name:** {name}
**Age:** {age}
**Appearance:** Unremarkable by design — {name.split()[0]} learned early that being remembered is a liability in this city. Keeps a low profile that takes deliberate effort to maintain.

## Backstory
{name.split()[0]} has been working as a {role.lower()} in Vice City for {random.randint(3, 15)} years, long enough to know where the lines are and smart enough to know which ones can be crossed. The {personality.lower()} edge that defines them now wasn't always there — it was built by experience, and the experiences that built it were not pleasant.

## Personality & Quirks
{personality} in a way that reads as {['calculated', 'instinctive', 'earned', 'cultivated'][random.randint(0,3)]}. Has a specific tell — {random.choice(['checks exits whenever entering a room', 'never sits with their back to a door', 'goes quiet right before saying something important', 'laughs at exactly the wrong moment'])} — that observant players will notice. Reliable within their area of operation; volatile outside it.

## Dialogue Lines
1. *"You're new. I don't do business with new. Come back when you're not."*
2. *"Everything I know has a price. The price is different depending on who's asking and why."*
3. *"I've been at this since before you knew what this city was. Ask your questions, but ask them fast."*
4. *"Last person who came to me with that kind of job didn't come back. Make of that what you want."*
5. *"You want the truth? The truth costs more than what you're carrying."*

## Relationships & Connections
**A former partner** — Fallen out over money. The bad feeling is mutual and ongoing.
**A current employer or client** — The relationship that defines their current situation in the city.
**A cop or official** — Either a source of protection or a threat; {name.split()[0]} manages this carefully.

## RP Notes for Admins
Use {name.split()[0]} as a {personality.lower()} entry point into the {role.lower()} ecosystem of Vice City. Best for missions requiring {random.choice(['information', 'equipment', 'access', 'muscle', 'legal cover'])}. Consistent characterisation builds player investment over time."""

def build_npc_dataset():
    examples = list(NPC_EXAMPLES)
    combos = [(r, p) for r in NPC_ROLES for p in NPC_PERSONALITIES]
    random.shuffle(combos)
    for role, personality in combos[:35]:
        name = random.choice(NPC_NAMES)
        depth = random.choice(["Short", "Detailed"])
        user = f"Create an NPC with the role of {role}. Personality: {personality}. Backstory depth: {depth}."
        asst = gen_npc_short(role, personality, name)
        examples.append(make_example(SYS_NPC, user, asst))
    random.shuffle(examples)
    return examples


# ══════════════════════════════════════════════════════════════════════════════
#   BUSINESS EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

BUSINESS_EXAMPLES = [

    make_example(SYS_BUSINESS,
        "Create a business profile for a Nightclub that is a criminal front, owned by the 'Iron Saints' gang.",
        """## Business Overview
**Name:** Arca Negra (The Black Arch)
**Type:** Nightclub / Music Venue
**Appearance:** A converted three-storey warehouse on the edge of the Downtown arts district. Black exterior, amber lighting strips, a line that forms ninety minutes before doors open most nights. From the outside: exactly what it claims to be.

## History & Backstory
Arca Negra was registered in 2020 by a holding company that took four shell entities to trace back to the Iron Saints' financial infrastructure. The club was Marco Reyes' idea — he had watched a nightclub operate as a cash-intensive, audit-resistant business for a decade before he opened one. The music is real, the crowds are real, and roughly forty percent of the revenue is not. The venue has hosted three legitimate artists who have no idea what the back office looks like.

## Services & Menu
- Entry: $25 (general), $60 (VIP wristband)
- House cocktail "La Marca" (rum, black sugar, lime): $18
- Bottle service (minimum spend $400): available for private booths only
- DJ bookings: Friday & Saturday main room, Thursday residents
- Private event hire (corporate, birthday): $2,500–$8,000 depending on space
- VIP lounge "El Arco": by invitation, reservation, and a face the door staff recognises

## Staff Directory
**Cesar "Dubs" Montoya** — General Manager. Runs the legitimate operations with genuine competence. Does not ask about Tuesdays.
**Valentina Cruz** — Bar Manager. Has worked in hospitality for twelve years and is the best bar manager in the district. Paid accordingly.
**"Brick" Holden** — Head of Security. His job is the door; his other job is the back corridor on Tuesdays.
**Nico Reyes** (Marco's cousin) — Night cashier. Manages the register that does not connect to the main POS system.
**DJ "Axiom"** (stage name) — Resident Thursday DJ. Knows Dante Reyes personally and does not discuss it.

## Secrets & Hidden Operations
The VIP lounge "El Arco" operates as the Iron Saints' primary cash laundering point on Tuesday nights when the club is closed to the public. Clean money enters the system as VIP bottle service revenue that was never actually purchased. The private lounge has a secondary exit through what is listed on the fire plan as a storage corridor — it connects to an adjacent building owned by a different Iron Saints shell company. Marco receives a separate financial summary on the first of each month that Cesar has never seen.

## RP Integration Tips
1. Use the club as a neutral meeting ground for inter-faction negotiations — Arca Negra has an unspoken rule of no violence on premises, enforced by Brick's security team.
2. Players investigating the Iron Saints can uncover the laundering operation through the POS discrepancy — Tuesday revenue figures are implausibly high for a closed night.
3. Run server events around DJ nights — the crowd provides cover for both legitimate players and players conducting business."""
    ),

    make_example(SYS_BUSINESS,
        "Create a business profile for an Auto Shop that is a legitimate business, independently owned.",
        """## Business Overview
**Name:** Primera Auto & Body Works
**Type:** Automotive repair, custom work, and bodywork
**Appearance:** A wide, double-unit shop on the Industrial district main corridor. Hand-painted mural on the exterior wall (a stylised engine block, done by a local artist). Two lifts visible through the open bay doors. Perpetually busy.

## History & Backstory
Primera was founded in 2008 by **Rosario "Roz" Delgado**, who spent fourteen years as a mechanic at a dealership before deciding she was making money for people who didn't know the difference between a torque wrench and a ratchet. She opened the shop with her savings, a bank loan that took two years to pay down, and a reputation she had built one satisfied customer at a time. Primera now employs six full-time staff and has a six-week waiting list for custom work.

Roz has been approached four times by criminal organisations who want to use the shop as a front. She has declined each time. Twice she was threatened. She keeps a log of those conversations in a safety deposit box.

## Services & Menu
- Oil change & fluid service: $65–$95
- Brake inspection & pad replacement: $120–$280
- Full engine diagnostic: $85 (waived if repair is booked)
- Custom paint job (full vehicle): $1,800–$4,500 depending on complexity
- Bodywork & dent repair: from $350
- Suspension & performance tuning (specialist service): $800–$2,200
- Storage bay rental (monthly): $380/bay — two currently available

## Staff Directory
**Rosario "Roz" Delgado** — Owner/Master Mechanic. Has the professional manner of someone who has earned the right to be direct. Does not negotiate on price; does not need to.
**Hector Lim** — Lead Mechanic, specialises in imports and electrics. Quiet, fast, the best diagnostician on the staff.
**Carmen Watts** — Apprentice Mechanic, second year. Works twice as hard as anyone else.
**Devlin Park** — Custom Paint Specialist. His work is on three vehicles that have appeared in local automotive features.
**Sandra Osei** — Front desk / bookings. Manages the waitlist with a firmness that prevents any negotiation about queue position.

## Secrets & Hidden Operations
There are no hidden criminal operations at Primera. However, Roz knows things — the shop services vehicles from half the city's criminal ecosystem without asking questions about ownership. She maintains strict business neutrality: she fixes the car, she does not fix the driver. Her safety deposit box log has become, over fourteen years, a detailed record of criminal movements that she has never shared with anyone and has no intention of sharing unless she has to.

## RP Integration Tips
1. Primera is an excellent neutral NPC location — Roz will service any vehicle without judgment, making it a natural meeting place for players of different factions.
2. Players can hire Roz for custom modifications that have legitimate and (by implication) other uses — she does not ask, they do not tell.
3. The safety deposit box log is a high-value story item: whoever controls it has leverage over a significant portion of the city's criminal class."""
    ),

    make_example(SYS_BUSINESS,
        "Create a business profile for a Law Firm that is a criminal front, owned by the 'Genovari Family' gang.",
        """## Business Overview
**Name:** Palladino & Associates, Attorneys at Law
**Type:** Full-service law firm (criminal defence, real estate, corporate)
**Appearance:** Eighth floor of a glass tower on Commerce Avenue. Reception with a marble desk, diplomas on walls, and a view of the harbour. The kind of office that communicates that you are paying for the address as much as the advice.

## History & Backstory
Vincent Palladino passed the bar in 1988 and spent six years in legitimate corporate law before the Genovari family became his primary client. By 2000, he had structured the firm around their needs: real estate transactions that move money across jurisdictions, corporate formation for shell companies, and criminal defence work for personnel who require it. The legitimate side of the firm — three associates, a junior partner, a tax specialist — genuinely practices law and has no knowledge of the Genovari relationship.

## Services & Menu
- Criminal defence consultation: $400/hour
- Real estate transaction (residential): 1.5% of transaction value
- Corporate formation & compliance: $2,500–$8,000
- Contract drafting (commercial): $1,200–$3,000
- Intellectual property filing: $800–$2,500
- Retainer services (ongoing): $5,000–$15,000/month
- *Private: Genovari family retainer — undisclosed terms, invoiced as "strategic consulting"*

## Staff Directory
**Vincent Palladino** — Senior Partner. Sixty years old, precise, unhurried. Has not lost a case he cared about winning in eleven years.
**Associate Kira Tran** — Corporate and real estate specialist. Excellent at her work. Has no idea who most of their biggest clients actually are.
**Associate Marcus Lee** — Criminal defence. Smart, ambitious, slightly too observant for Palladino's comfort.
**Paralegal Dena Cross** — Has worked here for sixteen years. Knows which files stay locked. Is compensated accordingly.
**Receptionist Oliver Park** — Manages appointments and has memorised which visitors go directly to Palladino's private office and which are met in the conference room.

## Secrets & Hidden Operations
Palladino maintains a parallel file system — physical, not digital — in a locked room accessible only from his private office. This system contains the real documentation of the Genovari family's real estate holdings: forty-two properties across Vice City registered under nine different corporate structures. Money moves through legitimate real estate transactions at a pace and volume that, examined in isolation, appears unremarkable. The firm also maintains a roster of criminal defence attorneys in other jurisdictions who can be retained at short notice for Genovari personnel, with fees paid through a "referral network" that passes IRS scrutiny.

## RP Integration Tips
1. Players who get arrested can be directed to Palladino by criminal contacts — his representation is excellent and comes with implicit loyalty to whomever referred them.
2. The parallel file system is a high-value target for investigators — accessing it requires defeating both physical security and Dena Cross's professional instinct to shred anything unusual.
3. Marcus Lee's growing suspicion makes him a useful NPC for players on investigative storylines — he can be cultivated as a reluctant inside source."""
    ),

    make_example(SYS_BUSINESS,
        "Create a business profile for a Carwash that is a criminal front, independently owned.",
        """## Business Overview
**Name:** Sunrise Hand Wash & Detail
**Type:** Full-service hand carwash and detailing centre
**Appearance:** A clean, well-maintained six-bay carwash on a high-traffic arterial road. Blue and white colour scheme. Cheerful staff. A digital sign rotating discount offers. Everything about it is aggressively normal.

## History & Backstory
Sunrise was purchased in 2019 by a man who listed himself on the transfer documents as **David Kwan**, a name that appears on no tax records before or after the transaction. The previous owner, a retiring Korean-American family, was paid in certified funds and asked no questions. The business has been profitable since the first month — genuinely profitable from car washes, and additionally profitable from services that are not listed on the menu board.

The manager who runs the visible operation, **Tomas Wick**, was hired through a legitimate staffing agency and has been told only that the owner is a private investor who prefers not to be contacted directly.

## Services & Menu
- Basic exterior wash: $14
- Full-service wash (exterior + interior vacuum): $28
- Premium detail (full interior clean, polish, wax): $95
- Engine bay clean: $55
- Ceramic coating (appointment only): $380–$620
- Fleet washing contracts (commercial vehicles): custom pricing
- *Unlisted: Cash processing service — 8% handling fee, no questions, appointment required*

## Staff Directory
**Tomas Wick** — Manager. Runs an efficient, genuinely well-regarded carwash. Has noticed that certain appointment-only customers arrive after closing time and that the daily cash reconciliation occasionally doesn't match his count. He has learned not to recount.
**Isabel Mora** — Lead Detailer. Twelve years of experience. The ceramic coating work is entirely hers.
**Junior Detailers (3 rotating)** — Hired on short-term contracts, paid cash, replaced frequently.
**"The Appointment"** — The one employee whose schedule Tomas does not manage and whose name he has been told not to ask.

## Secrets & Hidden Operations
Sunrise processes approximately $60,000 per week in cash from external sources, entered into the books as carwash revenue. The after-hours "appointments" involve an individual who arrives, exchanges bags of mixed currency for deposit receipts, and leaves within twenty minutes. The high cash volume of a carwash business is the cover — it takes a very motivated forensic auditor to distinguish real carwash revenue from laundered cash when both are in the same register. The owner has never been seen at the location. Tomas has a contact number that goes to voicemail.

## RP Integration Tips
1. Use Sunrise as a money laundering access point for player gangs — at 8%, it's not cheap, but it's consistent and low-risk.
2. An investigating player can identify the discrepancy through the staff rotation pattern — legitimate carwashes don't replace floor staff every six weeks.
3. Tomas Wick is a sympathetic NPC: he needs the job, knows something is wrong, and can be leveraged or protected depending on player choices."""
    ),

]

BIZ_TYPES  = ["Nightclub", "Auto Shop", "Restaurant", "Law Firm", "Carwash", "Casino",
               "Pawn Shop", "Tattoo Parlor", "Boxing Gym", "Pharmacy", "Hotel", "Recording Studio"]
BIZ_OWNERS = ["Los Muertos Rojos", "The Nighthawks", "Iron Cross MC", "Sangre Nueva",
               "Axiom Security", "The Falcone Brotherhood", "", "", ""]  # empty = independent

def gen_business_short(biz_type, is_front, gang_name):
    front_label = "a criminal front" if is_front else "a legitimate business"
    owner_label = f"owned by the '{gang_name}' gang" if gang_name else "independently owned"
    biz_name = f"{random.choice(['Golden', 'Silver', 'Coastal', 'Harbor', 'Summit', 'Crown'])} {biz_type}"
    staff = [random.choice(["Maria Santos", "Dex Hollis", "Priya Nair", "Gus Park", "Tereza Vidal", "Olu Benson"])]
    return f"""## Business Overview
**Name:** {biz_name}
**Type:** {biz_type}
**Appearance:** A well-maintained {biz_type.lower()} in a high-traffic Vice City location. Professionally presented, no obvious signs of anything unusual. The kind of place that blends into the street.

## History & Backstory
{biz_name} has been operating under its current ownership for {"three" if gang_name else "seven"} years. {"The original purchase was structured through a corporate intermediary that has since been dissolved." if is_front else "The business was built from the ground up by its owner, who had industry experience before going independent."} It has a clean operational record and a reputation that its {"real owners are careful to maintain" if is_front else "owner takes genuine pride in"}.

## Services & Menu
- Core service 1: standard pricing for the category
- Core service 2: premium tier available
- Core service 3: appointment-based specialist offering
- Seasonal or special service: limited availability
- {"Private back-room service: by referral only, not listed publicly" if is_front else "Loyalty programme: discounts for returning customers"}

## Staff Directory
**{staff[0]}** — Manager. Runs the day-to-day {"without knowledge of the full picture" if is_front else "with full ownership trust"}.
**Two to three support staff** — Professional, turnover is {"higher than industry average" if is_front else "low — good workplace culture"}.
{"**The Unseen Contact** — Arrives outside business hours. Staff have been instructed not to acknowledge them." if is_front else ""}

## Secrets & Hidden Operations
{"The business processes external cash through its revenue stream at a consistent rate. The high cash flow of a " + biz_type.lower() + " provides natural cover. The method is simple, the volume is controlled, and the paper trail was designed by someone who knew what they were doing." if is_front else "No criminal operations. However, the owner keeps detailed notes on unusual customers — an old habit that has produced a useful private record."}

## RP Integration Tips
1. {"Use as a cash drop or meeting point for gang-affiliated players." if is_front else "Use as a neutral civilian location for cross-faction interactions."}
2. {"An investigating player can flag the business through financial record discrepancies." if is_front else "The owner's private notes are a low-key intelligence resource for curious players."}
3. The location has regular hours and a known routine — useful for missions involving surveillance or timed operations."""

def build_business_dataset():
    examples = list(BUSINESS_EXAMPLES)
    for biz_type in BIZ_TYPES:
        for is_front in [True, False]:
            gang = random.choice(BIZ_OWNERS) if is_front else ""
            front_str = "a criminal front" if is_front else "a legitimate business"
            gang_str = f", owned by the '{gang}' gang" if gang else ", independently owned"
            user = f"Create a business profile for a {biz_type} that is {front_str}{gang_str}."
            asst = gen_business_short(biz_type, is_front, gang)
            examples.append(make_example(SYS_BUSINESS, user, asst))
    random.shuffle(examples)
    return examples


# ══════════════════════════════════════════════════════════════════════════════
#   SCRIPT FORGE — SYSTEM PROMPTS
# ══════════════════════════════════════════════════════════════════════════════

SYS_SCRIPT = """You are the world's best FiveM Lua script developer.
Write complete, production-ready FiveM resources with full error handling.

Output ALL files using this EXACT format — no exceptions:

=== fxmanifest.lua ===
(file contents here)

=== config.lua ===
(file contents here)

=== server.lua ===
(file contents here)

=== client.lua ===
(file contents here)

Rules you MUST follow:
- Config = {} table in config.lua — every value has a comment explaining it
- pcall() for ALL error-prone operations in Lua
- Server-side authority: money, items, permissions ONLY validated server-side
- Event naming: resourceName:eventName (e.g. myshop:buyItem)
- RegisterNetEvent() before every AddEventHandler() for net events
- Citizen.CreateThread for all loops; never block without Wait()
- After all file blocks, add an INSTALLATION section listing setup steps"""

SYS_CONVERT = """You are the world's best FiveM Lua framework conversion expert.
Convert Lua scripts perfectly between ESX, QBCore, and Standalone frameworks.

ESX → QBCore conversion map:
ESX = nil / esx:getSharedObject          → local QBCore = exports['qb-core']:GetCoreObject()
ESX.GetPlayerFromId(source)              → QBCore.Functions.GetPlayer(source)
xPlayer.addMoney(amount)                 → Player.Functions.AddMoney('cash', amount)
xPlayer.removeMoney(amount)              → Player.Functions.RemoveMoney('cash', amount)
xPlayer.addAccountMoney('bank', amount)  → Player.Functions.AddMoney('bank', amount)
xPlayer.removeAccountMoney('bank',amt)   → Player.Functions.RemoveMoney('bank', amount)
xPlayer.job.name                         → Player.PlayerData.job.name
xPlayer.job.grade                        → Player.PlayerData.job.grade.level
ESX.RegisterUsableItem(item, cb)         → QBCore.Functions.CreateUseableItem(item, cb)
ESX.RegisterServerCallback(name, cb)     → QBCore.Functions.CreateCallback(name, cb)
ESX.TriggerServerCallback(name, cb, ...) → QBCore.Functions.TriggerCallback(name, cb, ...)
TriggerClientEvent('esx:showNotification', src, msg) → TriggerClientEvent('QBCore:Notify', src, msg, 'success')
MySQL.Async.fetchAll / execute           → exports.oxmysql:fetch / execute

QBCore → ESX: exact reverse of the above.
Any call you cannot convert: add -- TODO: manual review needed

Output format:
1. The complete converted script in a Lua code block
2. Numbered list of every change made"""


# ══════════════════════════════════════════════════════════════════════════════
#   SCRIPT EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

SCRIPT_EXAMPLES = [
    make_example(SYS_SCRIPT,
        "Framework: QBCore. Key features: progress bar, police alert.\n\nScript description: A drug lab script where players craft cocaine. Requires chemist job. 30 second progress bar. Sends police alert with location when crafting starts.",
        """=== fxmanifest.lua ===
-- fxmanifest.lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'
description 'QBCore Drug Lab — Cocaine Crafting'
version '1.0.0'

shared_scripts { '@qb-core/shared/locale.lua' }
client_scripts { 'client.lua' }
server_scripts { 'server.lua' }

=== config.lua ===
-- config.lua
Config = {}

-- Coordinates of the crafting zone (the ped/marker position)
Config.LabCoords = vector3(1208.45, -1403.21, 35.22)

-- Radius around LabCoords the player must be within to craft
Config.CraftRadius = 2.5

-- Job name required to use the lab
Config.RequiredJob = 'chemist'

-- Time in milliseconds for the crafting progress bar
Config.CraftTime = 30000

-- Item consumed per craft
Config.InputItem  = 'cocaplant'
Config.InputCount = 5

-- Item produced per craft
Config.OutputItem  = 'cocaine'
Config.OutputCount = 1

-- Whether to send a police alert when crafting starts
Config.PoliceAlert = true

-- Minimum number of police online required to send the alert
Config.MinPoliceForAlert = 2

=== server.lua ===
-- server.lua
local QBCore = exports['qb-core']:GetCoreObject()

-- SECURITY: all item checks and transfers happen server-side only
RegisterNetEvent('druglab:server:startCraft', function()
    local src    = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end

    -- Job check
    if Player.PlayerData.job.name ~= Config.RequiredJob then
        TriggerClientEvent('QBCore:Notify', src, 'You do not have the required job.', 'error')
        return
    end

    -- Item check
    if not Player.Functions.GetItemByName(Config.InputItem) then
        TriggerClientEvent('QBCore:Notify', src, 'You do not have the required items.', 'error')
        return
    end
    local item = Player.Functions.GetItemByName(Config.InputItem)
    if item.amount < Config.InputCount then
        TriggerClientEvent('QBCore:Notify', src, 'You need ' .. Config.InputCount .. 'x ' .. Config.InputItem .. '.', 'error')
        return
    end

    -- Consume input, award output
    Player.Functions.RemoveItem(Config.InputItem, Config.InputCount)
    Player.Functions.AddItem(Config.OutputItem, Config.OutputCount)
    TriggerClientEvent('QBCore:Notify', src, 'You crafted ' .. Config.OutputCount .. 'x ' .. Config.OutputItem .. '.', 'success')
    TriggerClientEvent('inventory:client:ItemBox', src, QBCore.Shared.Items[Config.OutputItem], 'add')

    -- Police alert
    if Config.PoliceAlert then
        local policeCount = 0
        local players = QBCore.Functions.GetQBPlayers()
        for _, v in pairs(players) do
            if v.PlayerData.job.name == 'police' and v.PlayerData.job.onduty then
                policeCount = policeCount + 1
            end
        end
        if policeCount >= Config.MinPoliceForAlert then
            TriggerClientEvent('police:client:PoliceAlert', -1, 'Suspicious activity near industrial area')
        end
    end
end)

=== client.lua ===
-- client.lua
local QBCore = exports['qb-core']:GetCoreObject()
local isCrafting = false

-- Draw the crafting marker and detect proximity
Citizen.CreateThread(function()
    while true do
        Wait(0)
        local playerCoords = GetEntityCoords(PlayerPedId())
        local dist = #(playerCoords - Config.LabCoords)

        if dist < Config.CraftRadius + 10.0 then
            -- Draw marker
            DrawMarker(2, Config.LabCoords.x, Config.LabCoords.y, Config.LabCoords.z - 0.5,
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                0.4, 0.4, 0.4, 255, 180, 0, 150, false, false, 2, false, nil, nil, false)

            if dist < Config.CraftRadius and not isCrafting then
                QBCore.Functions.DrawText3D(Config.LabCoords.x, Config.LabCoords.y, Config.LabCoords.z, '[E] Craft Cocaine')

                if IsControlJustReleased(0, 38) then -- E key
                    startCraft()
                end
            end
        else
            Wait(500) -- save CPU when far away
        end
    end
end)

function startCraft()
    isCrafting = true
    QBCore.Functions.Progressbar('drug_craft', 'Crafting cocaine...', Config.CraftTime, false, true, {
        disableMovement = true, disableCarMovement = true, disableMouse = false, disableCombat = true,
    }, {}, {}, {}, function() -- completed
        isCrafting = false
        TriggerServerEvent('druglab:server:startCraft')
    end, function() -- cancelled
        isCrafting = false
        QBCore.Functions.Notify('Crafting cancelled.', 'error')
    end)
end

-- INSTALLATION
-- 1. Place folder in your resources directory as [standalone]/druglab or similar
-- 2. Add 'ensure druglab' to server.cfg
-- 3. Make sure qb-core and qb-progressbar are started before this resource
-- 4. Adjust Config.LabCoords to match your server's drug lab location
-- 5. Ensure cocaplant and cocaine items exist in qb-core/shared/items.lua"""
    ),

    make_example(SYS_SCRIPT,
        "Framework: ESX. Key features: MySQL, job check.\n\nScript description: A simple ATM script where players with the 'banker' job can add money directly to any player's bank account by entering their server ID and an amount.",
        """=== fxmanifest.lua ===
-- fxmanifest.lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'
description 'ESX Banker ATM Tool'
version '1.0.0'

shared_scripts { '@es_extended/imports.lua' }
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }

=== config.lua ===
-- config.lua
Config = {}

-- Job name that is allowed to use this tool
Config.RequiredJob = 'banker'

-- Maximum amount that can be deposited in a single transaction
Config.MaxDeposit = 500000

-- Notification duration in milliseconds
Config.NotifyDuration = 5000

=== server.lua ===
-- server.lua
ESX = nil
TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)

ESX.RegisterServerCallback('bankeratm:getPlayerName', function(source, cb, targetId)
    local xTarget = ESX.GetPlayerFromId(tonumber(targetId))
    if not xTarget then
        cb(nil)
        return
    end
    cb(xTarget.getName())
end)

RegisterNetEvent('bankeratm:server:deposit')
AddEventHandler('bankeratm:server:deposit', function(targetId, amount)
    local src     = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end

    -- SECURITY: validate job server-side
    if xPlayer.job.name ~= Config.RequiredJob then
        TriggerClientEvent('esx:showNotification', src, '~r~Unauthorised.')
        return
    end

    -- SECURITY: validate amount server-side
    amount = tonumber(amount)
    if not amount or amount <= 0 or amount > Config.MaxDeposit then
        TriggerClientEvent('esx:showNotification', src, '~r~Invalid amount.')
        return
    end

    local xTarget = ESX.GetPlayerFromId(tonumber(targetId))
    if not xTarget then
        TriggerClientEvent('esx:showNotification', src, '~r~Player not found.')
        return
    end

    xTarget.addAccountMoney('bank', amount)
    TriggerClientEvent('esx:showNotification', src, '~g~Deposited $' .. amount .. ' to ' .. xTarget.getName())
    TriggerClientEvent('esx:showNotification', xTarget.source, '~g~$' .. amount .. ' was added to your bank account.')
end)

=== client.lua ===
-- client.lua
ESX = nil
TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)

RegisterCommand('bankerdeposit', function(source, args, rawCommand)
    local targetId = tonumber(args[1])
    local amount   = tonumber(args[2])

    if not targetId or not amount then
        ESX.ShowNotification('~r~Usage: /bankerdeposit [playerID] [amount]')
        return
    end

    -- Verify target exists client-side first (cosmetic only — server validates too)
    ESX.TriggerServerCallback('bankeratm:getPlayerName', function(name)
        if not name then
            ESX.ShowNotification('~r~Player not found.')
            return
        end
        TriggerServerEvent('bankeratm:server:deposit', targetId, amount)
    end, targetId)
end, false)

-- INSTALLATION
-- 1. Place folder in resources as [esx]/bankeratm
-- 2. Add 'ensure bankeratm' to server.cfg after es_extended and oxmysql
-- 3. Set Config.RequiredJob to match your server's banker job name
-- 4. Players use: /bankerdeposit [serverID] [amount]"""
    ),

    make_example(SYS_SCRIPT,
        "Framework: Standalone. Key features: NUI.\n\nScript description: A simple in-game welcome screen that appears when a player spawns. Shows the server name, rules, and a dismiss button. Uses NUI HTML.",
        """=== fxmanifest.lua ===
-- fxmanifest.lua
fx_version 'cerulean'
game 'gta5'
lua54 'yes'
description 'Standalone Welcome Screen NUI'
version '1.0.0'

client_scripts { 'client.lua' }
ui_page 'html/index.html'

files {
    'html/index.html',
    'html/style.css',
    'html/script.js',
}

=== config.lua ===
-- config.lua
Config = {}

-- Server name shown in the welcome screen header
Config.ServerName = 'My RP Server'

-- Rules displayed in the welcome screen (table of strings)
Config.Rules = {
    'Respect all players at all times.',
    'No random deathmatch (RDM) or vehicle deathmatch (VDM).',
    'Stay in character while in-game.',
    'No cheating, exploiting, or modding.',
    'Listen to staff decisions.',
}

-- How long (ms) before the screen auto-closes (0 = never)
Config.AutoCloseDelay = 0

=== client.lua ===
-- client.lua

-- Show welcome NUI on resource start (fires on first spawn)
AddEventHandler('onClientResourceStart', function(resourceName)
    if GetCurrentResourceName() ~= resourceName then return end
    Wait(2000) -- wait for player to fully load in
    openWelcome()
end)

function openWelcome()
    SetNuiFocus(true, true)
    SendNUIMessage({
        action     = 'open',
        serverName = Config.ServerName,
        rules      = Config.Rules,
    })
end

-- NUI callback — player clicked Dismiss
RegisterNUICallback('dismiss', function(data, cb)
    SetNuiFocus(false, false)
    cb('ok')
end)

=== html/index.html ===
<!-- html/index.html -->
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div id="overlay" class="hidden">
    <div id="panel">
      <h1 id="server-name"></h1>
      <h2>Server Rules</h2>
      <ul id="rules-list"></ul>
      <button id="dismiss-btn" onclick="dismiss()">I Understand — Enter Server</button>
    </div>
  </div>
  <script src="script.js"></script>
</body>
</html>

=== html/style.css ===
/* html/style.css */
* { margin: 0; padding: 0; box-sizing: border-box; }
body { background: transparent; font-family: 'Segoe UI', sans-serif; }
.hidden { display: none !important; }
#overlay {
    position: fixed; inset: 0;
    background: rgba(0,0,0,0.75);
    display: flex; align-items: center; justify-content: center;
}
#panel {
    background: #111; border: 1px solid #333; border-radius: 12px;
    padding: 36px 40px; max-width: 480px; width: 90%; color: #eee;
    text-align: center;
}
h1 { font-size: 1.8rem; color: #f59e0b; margin-bottom: 8px; }
h2 { font-size: 1rem; color: #888; margin-bottom: 20px; text-transform: uppercase; letter-spacing: 1px; }
#rules-list { text-align: left; padding-left: 20px; margin-bottom: 28px; }
#rules-list li { margin-bottom: 10px; color: #ccc; font-size: 0.95rem; }
#dismiss-btn {
    background: #f59e0b; color: #000; border: none; border-radius: 8px;
    padding: 12px 28px; font-size: 1rem; font-weight: 700; cursor: pointer;
    transition: background 0.2s;
}
#dismiss-btn:hover { background: #d97706; }

=== html/script.js ===
// html/script.js
window.addEventListener('message', function(e) {
    if (e.data.action === 'open') {
        document.getElementById('server-name').textContent = e.data.serverName;
        const ul = document.getElementById('rules-list');
        ul.innerHTML = '';
        (e.data.rules || []).forEach(function(rule) {
            const li = document.createElement('li');
            li.textContent = rule;
            ul.appendChild(li);
        });
        document.getElementById('overlay').classList.remove('hidden');
    }
});

function dismiss() {
    document.getElementById('overlay').classList.add('hidden');
    fetch('https://' + GetParentResourceName() + '/dismiss', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
    });
}

-- INSTALLATION
-- 1. Place folder in resources as [standalone]/welcomescreen
-- 2. Add 'ensure welcomescreen' to server.cfg
-- 3. Edit Config.ServerName and Config.Rules in config.lua
-- 4. No dependencies required — works with any framework or standalone"""
    ),
]


# ══════════════════════════════════════════════════════════════════════════════
#   CONVERT EXAMPLES
# ══════════════════════════════════════════════════════════════════════════════

CONVERT_EXAMPLES = [
    make_example(SYS_CONVERT,
        """Convert this ESX script to QBCore.

```lua
ESX = nil
TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)

RegisterNetEvent('myshop:server:buyItem')
AddEventHandler('myshop:server:buyItem', function(item, price)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end
    if xPlayer.getMoney() < price then
        TriggerClientEvent('esx:showNotification', src, '~r~Not enough cash.')
        return
    end
    xPlayer.removeMoney(price)
    xPlayer.addInventoryItem(item, 1)
    TriggerClientEvent('esx:showNotification', src, '~g~Item purchased!')
end)
```""",
        """```lua
local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('myshop:server:buyItem')
AddEventHandler('myshop:server:buyItem', function(item, price)
    local src    = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if Player.Functions.GetMoney('cash') < price then
        TriggerClientEvent('QBCore:Notify', src, 'Not enough cash.', 'error')
        return
    end
    Player.Functions.RemoveMoney('cash', price)
    Player.Functions.AddItem(item, 1)
    TriggerClientEvent('QBCore:Notify', src, 'Item purchased!', 'success')
end)
```

Changes made:
1. Replaced `ESX = nil` + `esx:getSharedObject` event with `local QBCore = exports['qb-core']:GetCoreObject()`
2. `ESX.GetPlayerFromId(src)` → `QBCore.Functions.GetPlayer(src)` and renamed variable to `Player`
3. `xPlayer.getMoney()` → `Player.Functions.GetMoney('cash')`
4. `xPlayer.removeMoney(price)` → `Player.Functions.RemoveMoney('cash', price)`
5. `xPlayer.addInventoryItem(item, 1)` → `Player.Functions.AddItem(item, 1)`
6. `TriggerClientEvent('esx:showNotification', src, '~r~...')` → `TriggerClientEvent('QBCore:Notify', src, '...', 'error')`
7. `TriggerClientEvent('esx:showNotification', src, '~g~...')` → `TriggerClientEvent('QBCore:Notify', src, '...', 'success')`"""
    ),

    make_example(SYS_CONVERT,
        """Convert this QBCore script to ESX.

```lua
local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('garage:server:retrieveVehicle')
AddEventHandler('garage:server:retrieveVehicle', function(plate)
    local src    = source
    local Player = QBCore.Functions.GetPlayer(src)
    if not Player then return end
    if Player.Functions.GetMoney('bank') < 500 then
        TriggerClientEvent('QBCore:Notify', src, 'Insufficient bank funds.', 'error')
        return
    end
    Player.Functions.RemoveMoney('bank', 500)
    TriggerClientEvent('QBCore:Notify', src, 'Vehicle retrieved! $500 charged.', 'success')
    TriggerClientEvent('garage:client:spawnVehicle', src, plate)
end)
```""",
        """```lua
ESX = nil
TriggerEvent('esx:getSharedObject', function(obj) ESX = obj end)

RegisterNetEvent('garage:server:retrieveVehicle')
AddEventHandler('garage:server:retrieveVehicle', function(plate)
    local src     = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return end
    if xPlayer.getAccount('bank').money < 500 then
        TriggerClientEvent('esx:showNotification', src, '~r~Insufficient bank funds.')
        return
    end
    xPlayer.removeAccountMoney('bank', 500)
    TriggerClientEvent('esx:showNotification', src, '~g~Vehicle retrieved! $500 charged.')
    TriggerClientEvent('garage:client:spawnVehicle', src, plate)
end)
```

Changes made:
1. Replaced `local QBCore = exports['qb-core']:GetCoreObject()` with ESX shared object pattern
2. `QBCore.Functions.GetPlayer(src)` → `ESX.GetPlayerFromId(src)`, renamed variable to `xPlayer`
3. `Player.Functions.GetMoney('bank')` → `xPlayer.getAccount('bank').money`
4. `Player.Functions.RemoveMoney('bank', 500)` → `xPlayer.removeAccountMoney('bank', 500)`
5. `TriggerClientEvent('QBCore:Notify', src, '...', 'error')` → `TriggerClientEvent('esx:showNotification', src, '~r~...')`
6. `TriggerClientEvent('QBCore:Notify', src, '...', 'success')` → `TriggerClientEvent('esx:showNotification', src, '~g~...')`"""
    ),
]


def build_script_dataset():
    examples = list(SCRIPT_EXAMPLES) + list(CONVERT_EXAMPLES)
    random.shuffle(examples)
    return examples


# ══════════════════════════════════════════════════════════════════════════════
#   WRITE DATASETS
# ══════════════════════════════════════════════════════════════════════════════

def write_jsonl(path: Path, examples: list):
    with open(path, "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")
    print(f"  Wrote {len(examples):>3} examples → {path}")


if __name__ == "__main__":
    from rich.console import Console
    console = Console()
    console.print("\n[bold amber1]RP Forge — Dataset Generator[/bold amber1]\n")

    datasets = [
        ("gang_lore.jsonl",  build_gang_lore_dataset()),
        ("missions.jsonl",   build_mission_dataset()),
        ("npcs.jsonl",       build_npc_dataset()),
        ("businesses.jsonl", build_business_dataset()),
        ("scripts.jsonl",    build_script_dataset()),
    ]

    total = 0
    for filename, examples in datasets:
        write_jsonl(DATA_DIR / filename, examples)
        total += len(examples)

    console.print(f"\n[green]Done.[/green] {total} total training examples in [bold]{DATA_DIR}[/bold]")
    console.print("\nNext step: [bold cyan]python train.py[/bold cyan]\n")
