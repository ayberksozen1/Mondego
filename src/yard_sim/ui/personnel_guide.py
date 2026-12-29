"""Player-facing reference for the staff the yard can hire, assign or schedule."""

from dataclasses import dataclass

from yard_sim.catalogs.management import ADMIN_GRADES, ADMIN_ROLES, PR_REPUTATION_SHIFTS
from yard_sim.catalogs.policies import TRIAL_CREW_LARGE_LENGTH
from yard_sim.catalogs.trades import (
    DIVER_REFIT_SPEED_BONUS,
    DIVER_TRIAL_FAULT_REDUCTION,
    ROLES,
    TRIAL_CREW_ROLES,
)
from yard_sim.catalogs.workshops import CAREER_TIERS, PROJECT_SPECIALIST_ROLES, YACHT_DESIGN_TEAM_MIN_LENGTH
from yard_sim.resources import localized_text


@dataclass(frozen=True)
class PersonnelEntry:
    group: str
    label: str
    art: tuple
    summary: str
    detail: str
    location: str


PERSONNEL_GROUPS = {
    'workshop': 'Workshop',
    'engineering': 'Project team',
    'sea': 'Sea trials',
    'office': 'Office',
    'security': 'Site safety',
}


def _build_guide():
    entries = {}
    trade_hiring = 'Crew › Hire / dismiss'
    _add_trade_entries(entries, trade_hiring)
    _add_career_entries(entries, trade_hiring)
    _add_engineering_entries(entries)
    _add_sea_trial_entries(entries)
    _add_office_entries(entries)
    _add_security_entries(entries)
    return entries


def _add_trade_entries(entries, trade_hiring):
    """Add one entry per production trade."""
    trade_notes = {
        'hull': (
            'Assembles and welds hulls.',
            'Assign welders to metal hull work. A crew matched to the current stage makes faster progress.',
        ),
        'laminate': (
            'Lays up composite hulls.',
            'Choose composites staff for the hull stage of a fiberglass or other composite vessel.',
        ),
        'mechanical': (
            'Fits machinery and handles repairs.',
            'Assign mechanics to machinery installation and final fitting. They also handle repair work on non-wooden refits.',
        ),
        'electrical': (
            'Installs onboard electrical systems.',
            'Assign electricians when the stage calls for electrical work, typically during systems installation.',
        ),
        'carpentry': (
            'Builds and repairs wooden sections.',
            'Assign carpenters to woodwork stages and to the repair stage on wooden vessels.',
        ),
    }
    for role, spec in ROLES.items():
        entries['trade_' + role] = PersonnelEntry(
            'workshop', spec['label'], ('technical_role', role), *trade_notes[role], trade_hiring
        )


def _add_career_entries(entries, trade_hiring):
    """Add the career grades and the temporary cover booking."""
    grade_notes = {
        'intern': 'A low-cost hire for a trade with experienced staff.',
        'graduate': 'A lower-cost hire still developing speed and workmanship.',
        'specialist': 'The standard for trade wages, pace and workmanship.',
        'senior': 'An experienced hire for time-sensitive or demanding work.',
    }
    for tier, spec in CAREER_TIERS.items():
        detail = (
            f'In any production trade, this grade earns {spec["pay"]:.0%} of specialist pay and works at '
            f'{spec["rate"]:.0%} of specialist pace. '
        )
        quality = spec['quality']
        if quality:
            detail += (
                f'Its contribution to crew quality is {abs(quality)} points '
                f"{'above' if quality > 0 else 'below'} the trade's current experience score."
            )
        else:
            detail += "Its contribution to crew quality equals the trade's current experience score."
        entries['career_' + tier] = PersonnelEntry(
            'workshop', spec['label'], ('career', ('hull', tier)), grade_notes[tier], detail, trade_hiring
        )
    entries['temporary_cover'] = PersonnelEntry(
        'workshop',
        'Temporary cover',
        ('career', ('mechanical', 'specialist')),
        'Replaces an absent worker for a short booking.',
        'Choose an existing trade in Leave. A single fee books a substitute for the next three shifts '
        'who can cover one absent worker in that trade at a time.',
        'Crew › Leave',
    )


def _add_engineering_entries(entries):
    """Add the naval architect, the project specialists and the research engineer."""
    project_hiring = 'Crew › Project staff'
    entries['project_naval_engineer'] = PersonnelEntry(
        'engineering',
        localized_text('engineer.ship'),
        ('technical_role', 'naval_engineer'),
        'Oversees one vessel project at a time.',
        'Assign a naval architect to each project so work can proceed. The architect becomes available for another project after delivery.',
        project_hiring,
    )
    specialist_notes = {
        'mechanical': (
            'Oversees propulsion installation.',
            'Assign one engineer for a powered new build during machinery installation, or two from 32 m. '
            'Some powered refits with machinery or electrical defects also need one.',
        ),
        'industrial_design': (
            'Prepares the hull design.',
            'Assign a designer for the hull stage of new vessels from 12 m and for new submersibles. '
            'A large yacht also needs an interior designer before hull work starts.',
        ),
        'interior': (
            'Designs cabins and yacht interiors.',
            f'Yachts from {YACHT_DESIGN_TEAM_MIN_LENGTH:g} m need an interior designer for hull work. '
            'Yachts and floating homes also need interior staff during fit-out, and yacht refits need one for repairs.',
        ),
    }
    for role, spec in PROJECT_SPECIALIST_ROLES.items():
        entries['project_' + role] = PersonnelEntry(
            'engineering', spec['label'], ('project_specialist', role), *specialist_notes[role], project_hiring
        )
    entries['project_research_engineer'] = PersonnelEntry(
        'engineering',
        localized_text('engineer.research'),
        ('technical_role', 'research_engineer'),
        'Develops technology at the R&D center.',
        'Open the R&D center, then hire and assign engineers to research. Assigning more engineers shortens research time within the center’s staffing limit.',
        project_hiring,
    )


def _add_sea_trial_entries(entries):
    """Add the sea trial crew roles."""
    trial_size = f'{TRIAL_CREW_LARGE_LENGTH:g} m'
    trial_notes = {
        'captain': (
            'Commands a powered sea trial.',
            'Reserve a captain to book and run a powered sea trial. Each captain covers one booking on a given day.',
        ),
        'marine_engineer': (
            'Runs the engine room on large-vessel trials.',
            f'Powered trials from {trial_size} need a marine engineer alongside the captain and deckhand. '
            'Reserve one per vessel testing that day.',
        ),
        'deckhand': (
            'Works the deck during large-vessel trials.',
            f'Powered trials from {trial_size} need a deckhand alongside the captain and marine engineer. '
            'Reserve one per vessel testing that day.',
        ),
        'diver': (
            'Supports underwater repairs and trial checks.',
            f'Assign a diver to raise the refit repair work rate by {DIVER_REFIT_SPEED_BONUS:.0%} '
            f'or cut the chance of a technical fault on the first powered sea trial by {DIVER_TRIAL_FAULT_REDUCTION:.0%}.',
        ),
    }
    for role, spec in TRIAL_CREW_ROLES.items():
        entries['sea_' + role] = PersonnelEntry(
            'sea', spec['label'], ('sea_crew', role), *trial_notes[role], 'Crew › Sea trial crew'
        )


def _add_office_entries(entries):
    """Add the office staff roles and the office experience grades."""
    office_notes = {**_office_desk_notes(), **_office_operations_notes()}
    for role, (category, summary, detail) in office_notes.items():
        spec = ADMIN_ROLES[role]
        entries['office_' + role] = PersonnelEntry(
            'office', spec['label'], spec['art'], summary, detail, 'Crew › Office › Office Staff › ' + category
        )
    grade_names = ', '.join(spec['label'] for spec in ADMIN_GRADES.values())
    entries['office_grades'] = PersonnelEntry(
        'office',
        'Office experience',
        ('admin_role', 'operations_manager'),
        'Higher grades cost more and have stronger effects.',
        f'The four grades are {grade_names}. The operations manager and CEO use leadership titles for the same four experience levels.',
        'Crew › Office › Office Staff',
    )


def _office_desk_notes():
    """Return the category, summary and detail of each back-office role."""
    return {
        'accountant': (
            'Office',
            'Collects late customer payments sooner.',
            'Follows up one overdue invoice per day, starting with the oldest eligible bill. This can bring its payment forward.',
        ),
        'finance_specialist': (
            'Office',
            'Improves borrowing and deposit terms.',
            'Negotiates lower rates on new loans and lets you put spare cash into an interest-bearing term deposit.',
        ),
        'insurance_specialist': (
            'Office',
            'Negotiates cheaper project insurance.',
            'Reduces premiums when you take out a new project policy. Coverage and deductibles depend on the policy you choose.',
        ),
        'marketing': (
            'Office',
            'Finds customers and refit opportunities.',
            'Looks for work that fits your capacity. An on-time delivery from a marketing lead earns extra reputation when customer satisfaction reaches 80.',
        ),
        'public_relations': (
            'Office',
            'Helps with protests and union talks.',
            'Extends new environmental warning deadlines, reduces strike risk and the union signing bonus, and limits protest-related reputation loss. '
            f'Earns one reputation point per {PR_REPUTATION_SHIFTS} shifts without a strike or protest.',
        ),
        'purchasing': (
            'Office',
            'Lowers eligible bulk material prices.',
            'Use larger qualifying orders to get the procurement discount. The supplier quote shows the price before purchase.',
        ),
        'hr': (
            'Office',
            'Arranges cover and improves practical training.',
            'Uses available substitutes to cover absences and increases the experience gained in practical training.',
        ),
        'lawyer': (
            'Office',
            'Improves contract terms and legal defense.',
            'Reduces concessions on extensions and can limit accident costs or environmental fines. '
            'Improves the yard’s defense in employment and marine claims.',
        ),
    }


def _office_operations_notes():
    """Return the category, summary and detail of each production, health and leadership role."""
    return {
        'industrial_engineer': (
            'Production',
            'Speeds up work in eligible workshops.',
            'Improves throughput on eligible workshop jobs. The number of available workshop slots still limits how many can run at once.',
        ),
        'project_manager': (
            'Production',
            'Warns you about approaching deliveries.',
            'Tracks deadlines and flags upcoming deliveries in the shift plan. More experience extends the warning window.',
        ),
        'quality_controller': (
            'Production',
            'Improves workmanship and reduces defects.',
            'Raises production quality, lowers error risk and adds inspection capacity for project quality checks.',
        ),
        'logistics': (
            'Production',
            'Shortens eligible supplier lead times.',
            'Brings qualifying deliveries forward. The saving depends on the shipment and the specialist’s experience.',
        ),
        'it_specialist': (
            'Production',
            'Improves efficiency and digital security.',
            'Speeds up production planning and reduces both the chance of an information security incident and the financial loss if one occurs.',
        ),
        'nurse': (
            'Health',
            'Helps injured workers return sooner.',
            'First aid and follow-up care shorten recovery and lower accident risk. A clinic increases the nurse’s effectiveness.',
        ),
        'doctor': (
            'Health',
            'Prevents injuries and supports recovery.',
            'Occupational health monitoring lowers accident risk and shortens recovery after an injury. A clinic extends the doctor’s coverage.',
        ),
        'psychologist': (
            'Health',
            'Supports morale and reduces fatigue.',
            'Improves the morale target, eases grievances and relieves fatigue. These services also reduce occupational injury risk.',
        ),
        'operations_manager': (
            'Leadership',
            'Handles authorized routine decisions.',
            'Choose the manager’s authority and spending limits to delegate shift assignments, stock, crane operations and maintenance.',
        ),
        'ceo': (
            'Leadership',
            'Reviews decisions against your strategy.',
            'Choose a strategy and authority level for the CEO. Advice highlights cash, safety and delivery risks, and decision warnings can flag risky spending.',
        ),
    }


def _add_security_entries(entries):
    """Add the site safety specialist and the guard."""
    entries['security_safety'] = PersonnelEntry(
        'security',
        localized_text('labor.role.expert'),
        ('technical_role', 'safety'),
        'Helps prevent workplace accidents and fires.',
        'Hiring the specialist improves the safety score and reduces accident and fire risks. '
        'Training the workforce provides further accident protection.',
        'Crew › Protection',
    )
    entries['security_guard'] = PersonnelEntry(
        'security',
        localized_text('labor.role.guard'),
        ('technical_role', 'guard'),
        'Patrols the yard to reduce theft.',
        'Hire one or two guards to protect stored inventory. An operational guardhouse adds protection when a guard is on duty.',
        'Crew › Protection',
    )


PERSONNEL_GUIDE = _build_guide()
