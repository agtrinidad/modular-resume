"""Fictional people for the import fixtures. Nobody here is real."""

from __future__ import annotations

from typing import Any

Data = dict[str, Any]


def job(
    org: str,
    title: str,
    loc: str = "",
    dates: str = "",
    details: tuple[str, ...] = (),
    bullets: tuple[str, ...] = (),
    goal: str = "",
) -> Data:
    """`dates` is 'start/end' in ISO form, with 'now' for a current role.

    `goal` holds the words before a date that has not come yet, such as 'Expected graduation:'.
    """
    made = dict(
        org=org, title=title, loc=loc, dates=dates, details=list(details), bullets=list(bullets)
    )
    return made | {"goal": goal} if goal else made


def section(
    title: str,
    *entries: Data,
    texts: tuple[str, ...] = (),
    bullets: tuple[str, ...] = (),
    skills: tuple[tuple[str, str], ...] = (),
) -> Data:
    kind = "text" if texts else "bullets" if bullets else "skills" if skills else "entries"
    return dict(
        title=title,
        kind=kind,
        entries=list(entries),
        texts=list(texts),
        bullets=list(bullets),
        skills=[dict(label=a, items=b.split("; ")) for a, b in skills],
    )


def person(
    name: str,
    email: str,
    phone: str,
    loc: str,
    links: tuple[str, ...],
    *sections: Data,
    headline: str = "",
) -> Data:
    return dict(
        name=name, email=email, phone=phone, location=loc, links=list(links), headline=headline,
        sections=list(sections),
    )  # fmt: skip


PEOPLE: dict[str, Data] = {
    "maren": person(
        "Maren Quillfeather",
        "maren.q@example.com",
        "(555) 555-0101",
        "Pittsburgh, PA",
        ("example.com/in/marenq",),
        section(
            "Education",
            job(
                "Three Rivers University",
                "Master of Science in Public Policy and Management, Data Analytics",
                "",
                "/2027-05",
                ("GPA: 3.91/4.0", "Concentration: Applied Economics"),
            ),
            job(
                "Lakeshore College",
                "Bachelor of Arts in Political Science",
                "",
                "/2021-06",
                ("Minor in Statistics",),
            ),
        ),
        section(
            "Coursework",
            texts=(
                "Database Management, Applied Econometrics, Program Evaluation, Machine Learning for Public Policy, Decision Modeling, Statistical Programming in Python",
            ),
        ),
        section(
            "Experience",
            job(
                "Fernhill Housing Trust",
                "Program Analyst",
                "",
                "2023-08/now",
                (),
                (
                    "Built a weekly dashboard in SQL and Tableau that 14 caseworkers use to plan home visits, replacing a set of 6 spreadsheets that had to be merged by hand",
                    "Interviewed 32 tenants and turned their feedback into 5 changes to the intake form",
                    "Cut the time to prepare the board report from 3 days to 1 by scripting the data pull",
                ),
            ),
            job(
                "Office of the City Controller",
                "Policy Intern",
                "",
                "2022-01/2023-07",
                (),
                (
                    "Reviewed 48 vendor contracts for compliance and flagged 7 with missing insurance records for follow-up by the legal team before renewal",
                    "Drafted 3 briefing memos on procurement reform",
                ),
            ),
        ),
        section(
            "Projects",
            job(
                "",
                "Bus Stop Access Map",
                "",
                "/2026-04",
                (),
                (
                    "Mapped walking distance to 1,900 stops in Python to show where shelters are missing",
                ),
            ),
        ),
        section(
            "Awards",
            texts=(
                "Dean's List, Lakeshore College, 2019 and 2020",
                "Harlow Fellowship for Public Service, 2025",
            ),
        ),
        section(
            "Skills",
            skills=(
                ("Tools", "Python; SQL; R; Tableau; Excel"),
                ("Languages", "Spanish (working proficiency); Tagalog"),
            ),
        ),
    ),
    "tobias": person(
        "Tobias Venn",
        "tobias.venn@example.com",
        "555-555-0112",
        "Columbus, OH",
        ("example.com/tobias",),
        section(
            "Summary",
            texts=(
                "Mechanical engineer with 9 years of experience in pump design and field service. Comfortable leading small teams and explaining trade-offs to customers who are not engineers.",
            ),
        ),
        section(
            "Professional Experience",
            job(
                "Bracken Pump Company",
                "Senior Mechanical Engineer",
                "Columbus, OH",
                "2019-03/now",
                (),
                (
                    "Led the redesign of a 40 hp slurry pump that lowered bearing failures from 11 a year to 2",
                    "Wrote the test plan and ran 60 hours of endurance testing with 2 technicians",
                    "Trained 5 new engineers on tolerance analysis",
                ),
            ),
            job(
                "Aldergate Fluid Systems",
                "Field Service Engineer",
                "Dayton, OH",
                "2015-06/2019-02",
                (),
                (
                    "Diagnosed vibration problems at 35 customer sites across 4 states",
                    "Built a parts forecast in Excel that reduced emergency shipments by 18 percent",
                ),
            ),
        ),
        section(
            "Education",
            job(
                "Ohio Valley Institute of Technology",
                "Bachelor of Science in Mechanical Engineering",
                "Athens, OH",
                "2011-08/2015-05",
            ),
        ),
        section(
            "Certifications",
            bullets=(
                "Professional Engineer, State of Ohio",
                "Certified Maintenance and Reliability Professional",
            ),
        ),
        section(
            "Technical Skills",
            skills=(("Software", "SolidWorks; ANSYS; MATLAB"), ("Shop", "MIG welding; CNC setup")),
        ),
    ),
    "ines": person(
        "Inês Carvalho-Strand",
        "ines@example.com",
        "+1 555 555 0123",
        "Boston, MA",
        ("example.com/ines",),
        section(
            "Work Experience",
            job(
                "Copperline Media",
                "Product Designer",
                "Boston, MA",
                "2021/now",
                (),
                (
                    "Redesigned the subscriber checkout and measured a 12 percent lift in completed orders",
                    "Ran 24 usability sessions with readers aged 60 and older",
                ),
            ),
            job(
                "Nightjar Studio",
                "Junior Designer",
                "Providence, RI",
                "2018/2021",
                (),
                (
                    "Produced brand guidelines for 9 small businesses",
                    "Set up a shared component library used by 4 designers",
                ),
            ),
        ),
        section(
            "Education",
            job(
                "Narragansett School of Design",
                "Bachelor of Fine Arts, Graphic Design",
                "Providence, RI",
                "2014/2018",
            ),
        ),
        section(
            "Skills",
            skills=(
                ("Design", "Figma; Illustrator; Prototyping"),
                ("Research", "Interviews; Surveys; Card sorting"),
            ),
        ),
        headline="Product Designer",
    ),
    "desmond": person(
        "Desmond Achterberg",
        "d.achterberg@example.com",
        "(555) 555-0134",
        "Tacoma, WA",
        ("example.com/desmond",),
        section(
            "Profile",
            texts=(
                "Registered nurse with experience in emergency and community care, now moving into health program management.",
            ),
        ),
        section(
            "Experience",
            job(
                "Commencement Bay Hospital",
                "Registered Nurse, Emergency Department",
                "Tacoma, WA",
                "2019-09/now",
                (),
                (
                    "Care for up to 5 patients at a time in a 38-bed emergency department",
                    "Chair the falls committee, which brought falls down from 9 to 3 a quarter",
                    "Precepted 6 new graduate nurses through 12-week orientations",
                ),
            ),
            job(
                "Puyallup Valley Clinic",
                "Community Health Nurse",
                "Puyallup, WA",
                "2017-07/2019-08",
                (),
                (
                    "Organized 14 vaccination events that reached 2,300 residents",
                    "Wrote discharge instructions in plain language with a health literacy specialist",
                ),
            ),
        ),
        section(
            "Education",
            job(
                "Cascade State University",
                "Master of Health Administration",
                "Seattle, WA",
                "2024-09/2026-06",
                ("GPA: 3.7",),
            ),
            job(
                "Cascade State University",
                "Bachelor of Science in Nursing",
                "Seattle, WA",
                "2013-09/2017-06",
            ),
        ),
        section(
            "Volunteer Experience",
            job(
                "Hilltop Food Bank",
                "Volunteer Coordinator",
                "Tacoma, WA",
                "2020-04/2022-12",
                (),
                ("Scheduled 45 volunteers across 3 weekly shifts",),
            ),
        ),
        section("Skills", skills=(("Clinical", "Triage; IV therapy; Electronic health records"),)),
    ),
    "yuki": person(
        "Yuki Farrow",
        "yuki.farrow@example.com",
        "555.555.0145",
        "Durham, NC",
        ("example.com/yukifarrow", "example.com/yuki-lab"),
        section(
            "Education",
            job(
                "Carolina Piedmont University",
                "Ph.D. in Ecology",
                "Durham, NC",
                "2018-08/2023-05",
                (
                    "Dissertation: Seed dispersal by small mammals in fragmented longleaf pine forests",
                ),
            ),
            job(
                "Blue Ridge College",
                "B.S. in Biology",
                "Asheville, NC",
                "2014-08/2018-05",
                ("Honors: Summa cum laude",),
            ),
        ),
        section(
            "Research Experience",
            job(
                "Longleaf Ecology Lab",
                "Postdoctoral Researcher",
                "Durham, NC",
                "2023-07/now",
                (),
                (
                    "Lead a 3-year field study of rodent movement across 26 forest fragments, coordinating the work of 2 graduate students and 5 seasonal technicians",
                    "Developed an open source R package for camera trap data that has been downloaded 1,400 times",
                    "Secured a seed grant from the university to extend monitoring to a fourth season",
                ),
            ),
            job(
                "Carolina Piedmont University",
                "Graduate Research Assistant",
                "Durham, NC",
                "2018-08/2023-06",
                (),
                (
                    "Collected and genotyped 780 tissue samples from live-trapped mice over four field seasons",
                    "Built hierarchical models of dispersal distance in Stan and compared them against simulated data",
                    "Presented results at 6 national and regional conferences",
                ),
            ),
        ),
        section(
            "Teaching Experience",
            job(
                "Carolina Piedmont University",
                "Teaching Assistant, Introductory Statistics",
                "Durham, NC",
                "2019-01/2021-12",
                (),
                (
                    "Taught 3 weekly lab sections of 24 students and rewrote the lab manual to use reproducible examples",
                    "Held review sessions before each exam",
                ),
            ),
        ),
        section(
            "Publications",
            texts=(
                "Farrow, Y. and Adeyemi, T. Small mammals and the spread of longleaf pine. Journal of Imagined Ecology, 14(2), 2023.",
                "Farrow, Y. Camera traps without tears: an introduction for field crews. Fictional Methods in Biology, 8(1), 2022.",
                "Adeyemi, T., Farrow, Y. and Lind, R. Fragment size predicts seed fate. Annals of Invented Forestry, 31(4), 2021.",
            ),
        ),
        section(
            "Grants and Awards",
            texts=(
                "Graduate Research Fellowship, Piedmont Science Fund, 2020",
                "Best Student Talk, Southeastern Ecology Meeting, 2022",
            ),
        ),
        section(
            "Skills",
            skills=(
                ("Programming", "R; Stan; Python; Git"),
                ("Field", "Live trapping; Radio telemetry; GIS"),
            ),
        ),
    ),
    "callum": person(
        "Callum Ashdown-Reyes",
        "callum@example.com",
        "(555) 555-0156",
        "Albuquerque, NM",
        ("example.com/callum",),
        section(
            "Summary",
            texts=(
                "Operations manager who has opened 4 restaurants and kept food costs under 29 percent.",
            ),
        ),
        section(
            "Employment History",
            job(
                "Juniper Table Restaurant Group",
                "Operations Manager",
                "Albuquerque, NM",
                "2020-02/now",
                (),
                (
                    "Oversee 3 locations with 74 staff and a combined budget of $5.2M",
                    "Negotiated supplier contracts that saved $140,000 in the first year",
                ),
            ),
            job(
                "Rio Grande Catering",
                "Assistant Manager",
                "Santa Fe, NM",
                "2016-05/2020-01",
                (),
                (
                    "Planned menus and staffing for 120 events a year",
                    "Introduced a tablet ordering system that cut order errors in half",
                ),
            ),
            job(
                "Blue Agave Cafe",
                "Shift Supervisor",
                "Santa Fe, NM",
                "2014-03/2016-04",
                (),
                ("Supervised a team of 8 during weekend service",),
            ),
        ),
        section(
            "Education",
            job(
                "Santa Fe Community College",
                "Associate of Applied Science in Culinary Arts",
                "Santa Fe, NM",
                "/2014-05",
            ),
        ),
        section(
            "Skills",
            skills=(("", "Budgeting; Scheduling; Inventory control; Food safety; Spanish"),),
        ),
        section("Interests", texts=("Trail running, bread baking and restoring old radios",)),
    ),
    # Held out: used only by files in the held-out split.
    "saoirse": person(
        "Saoirse Lindqvist",
        "saoirse.l@example.com",
        "(555) 555-0167",
        "Minneapolis, MN",
        ("example.com/saoirse",),
        section(
            "Education",
            job(
                "Northern Prairie University",
                "Master of Public Administration",
                "Minneapolis, MN",
                "2024-09/2026-05",
                ("GPA: 3.85/4.0",),
            ),
            job(
                "Saint Brannoc College",
                "Bachelor of Arts in Economics",
                "Duluth, MN",
                "2016-09/2020-05",
                ("Minor: Environmental Studies",),
            ),
        ),
        section(
            "Experience",
            job(
                "Hennepin Water Alliance",
                "Grants Manager",
                "Minneapolis, MN",
                "2022-10/now",
                (),
                (
                    "Manage a portfolio of 21 active grants worth $3.4M from federal and private funders",
                    "Rebuilt the reporting calendar so that every report since 2023 has gone out on time",
                    "Coach 7 program leads on writing measurable outcomes and budget narratives, with a short guide that partner groups in two other counties now use",
                ),
            ),
            job(
                "Lakes Region Development Corporation",
                "Economic Development Associate",
                "Duluth, MN",
                "2020-06/2022-09",
                (),
                (
                    "Reviewed 130 small business loan applications and presented recommendations to the loan committee",
                    "Published a quarterly brief on downtown vacancy",
                ),
            ),
        ),
        section(
            "Leadership",
            job(
                "Duluth Youth Rowing Club",
                "Board Treasurer",
                "Duluth, MN",
                "2021-01/2023-12",
                (),
                ("Kept the books for a $60,000 annual budget",),
            ),
        ),
        section(
            "Skills",
            skills=(
                ("Analysis", "Stata; Excel; Power BI"),
                ("Languages", "Swedish (fluent); Irish (basic)"),
            ),
        ),
    ),
    "obafemi": person(
        "Obafemi Castellanos",
        "oba@example.com",
        "555-555-0178",
        "Austin, TX",
        ("example.com/oba", "example.com/oba/code"),
        section(
            "Profile",
            texts=(
                "Backend developer focused on payment systems. I like boring technology, small pull requests and clear runbooks.",
            ),
        ),
        section(
            "Technical Skills",
            skills=(
                ("Languages", "Go; Python; TypeScript"),
                ("Infrastructure", "PostgreSQL; Kafka; Terraform"),
            ),
        ),
        section(
            "Work History",
            job(
                "Larkspur Payments",
                "Staff Software Engineer",
                "Austin, TX",
                "2022-04/now",
                (),
                (
                    "Designed an idempotent ledger service that handles 900 transactions per second",
                    "Reduced on-call pages from 30 a week to 4 by fixing the 6 noisiest alerts",
                ),
            ),
            job(
                "Meridian Freight",
                "Software Engineer",
                "Houston, TX",
                "2018-08/2022-03",
                (),
                (
                    "Moved 11 services from a shared database to separate schemas without downtime",
                    "Mentored 3 interns who all returned as full-time engineers",
                ),
            ),
        ),
        section(
            "Projects",
            job(
                "",
                "Pocket Transit",
                "",
                "/2024-11",
                (),
                ("Wrote an offline bus schedule app used by 600 riders",),
            ),
        ),
        section(
            "Education",
            job(
                "Gulf Coast University",
                "Bachelor of Science in Computer Science",
                "Houston, TX",
                "2014-08/2018-05",
            ),
        ),
    ),
    "wilhelmina": person(
        "Wilhelmina Oduya",
        "w.oduya@example.com",
        "(555) 555-0189",
        "Portland, OR",
        ("example.com/wilhelmina",),
        section(
            "Objective",
            texts=("Elementary teacher seeking a curriculum role in a public school district.",),
        ),
        section(
            "Teaching Experience",
            job(
                "Tabor Hill Elementary School",
                "Fourth Grade Teacher",
                "Portland, OR",
                "2017-08/now",
                (),
                (
                    "Teach reading, math and science to classes of 26 to 29 students",
                    "Raised the share of students reading at grade level from 54 to 71 percent over two years",
                    "Lead the science adoption team for 5 schools",
                ),
            ),
            job(
                "Willamette Reading Program",
                "Literacy Tutor",
                "Salem, OR",
                "2015-09/2017-06",
                (),
                ("Tutored 18 students each week and shared progress notes with families",),
            ),
        ),
        section(
            "Education",
            job(
                "Cascadia Teachers College",
                "Master of Education",
                "Portland, OR",
                "2015-09/2017-06",
            ),
            job("Umpqua College", "Bachelor of Arts in History", "Eugene, OR", "2011-09/2015-06"),
        ),
        section(
            "Certifications",
            bullets=(
                "Oregon Teaching License, Elementary Multiple Subjects",
                "Reading Intervention Endorsement",
            ),
        ),
        section(
            "Skills",
            skills=(("Classroom", "Curriculum design; Small group instruction; Family outreach"),),
        ),
    ),
    # Second held-out set, written after the first one had been examined.
    "marguerite": person(
        "Marguerite Tan-Holloway",
        "marguerite@example.com",
        "(555) 555-0190",
        "Savannah, GA",
        ("example.com/marguerite",),
        section(
            "Professional Summary",
            texts=(
                "Museum registrar with 12 years of collections experience, from small historic houses to a 90,000 object natural history collection.",
            ),
        ),
        section(
            "Relevant Experience",
            job(
                "Telfair Marsh",
                "Senior Registrar",
                "Savannah, GA",
                "2018-02/now",
                (),
                (
                    "Track loans of 340 objects a year with 22 lending institutions",
                    "Moved the paper accession files into a searchable catalog with the help of 6 interns, finishing two months early",
                ),
            ),
            job(
                "Oglethorpe and Daughters",
                "Collections Assistant",
                "Augusta, GA",
                "2013-06/2018-01",
                (),
                ("Packed and couriered fragile textiles for 9 traveling exhibitions",),
            ),
        ),
        section(
            "Education",
            job(
                "Coastal Georgia College",
                "Master of Arts in Museum Studies",
                "Brunswick, GA",
                "2011-08/2013-05",
            ),
            job(
                "Peach State University",
                "Bachelor of Arts in Art History",
                "Macon, GA",
                "2007-08/2011-05",
                ("GPA: 3.6",),
            ),
        ),
        section(
            "Skills",
            skills=(
                ("Systems", "TMS; PastPerfect; Excel"),
                ("Handling", "Crating; Condition reports"),
            ),
        ),
    ),
    "jonah": person(
        "Jonah Abernethy",
        "jonah.a@example.com",
        "555-555-0199",
        "Boise, ID",
        ("example.com/jonah",),
        section(
            "Education",
            job(
                "Snake River University",
                "Bachelor of Business Administration, Finance",
                "Boise, ID",
                "/2025-12",
                ("GPA: 3.44/4.0",),
            ),
        ),
        section(
            "Internships",
            job(
                "Treasure Valley Credit Union",
                "Finance Intern",
                "Boise, ID",
                "2025-05/2025-08",
                (),
                (
                    "Reconciled 1,200 transactions a week and wrote up the 3 most common posting errors",
                    "Built a cash flow model that the lending team now updates each month",
                ),
            ),
            job(
                "Sawtooth Outfitters",
                "Accounting Clerk",
                "Ketchum, ID",
                "2024-05/2024-08",
                (),
                ("Entered invoices for 85 suppliers with no late payments",),
            ),
        ),
        section(
            "Leadership and Activities",
            job(
                "Student Investment Club",
                "Vice President",
                "",
                "2023-09/2025-05",
                (),
                ("Ran weekly meetings for 40 members",),
            ),
        ),
        section("Honors", texts=("Dean's List, 2023 and 2024", "Gem State Scholarship, 2022")),
        section(
            "Skills",
            skills=(
                ("Software", "Excel; QuickBooks; Python"),
                ("Languages", "Portuguese (conversational)"),
            ),
        ),
    ),
    # Third held-out set, written after the second one had been examined.
    "bastian": person(
        "Bastian Okonkwo-Reed",
        "bastian@example.com",
        "(555) 555-0128",
        "Baltimore, MD",
        ("example.com/bastian", "example.com/bastian/photos"),
        section(
            "Career Profile",
            texts=(
                "Union electrician and site supervisor moving into energy efficiency work. Licensed in two states and comfortable reading plans, pricing jobs and talking with homeowners.",
            ),
        ),
        section(
            "Employment",
            job(
                "Harbor Light Electric",
                "Site Supervisor",
                "Baltimore, MD",
                "2020-01/now",
                (),
                (
                    "Supervise crews of 4 to 9 on commercial retrofits worth up to $1.1M",
                    "Cut rework calls from 1 in 8 jobs to 1 in 30 by adding a second check before walls are closed",
                ),
            ),
            job(
                "Castellano Brothers",
                "Journeyman Electrician",
                "Towson, MD",
                "2015-04/2019-12",
                (),
                (
                    "Wired 63 homes and 5 schools",
                    "Taught an evening class on code changes for 15 apprentices",
                ),
            ),
        ),
        section(
            "Education and Training",
            job(
                "Chesapeake Trades Institute",
                "Certificate in Electrical Technology",
                "Baltimore, MD",
                "2013-09/2015-03",
            ),
        ),
        section(
            "Licenses",
            texts=(
                "Master Electrician, State of Maryland",
                "Journeyman Electrician, Commonwealth of Virginia",
            ),
        ),
        section(
            "Core Competencies",
            skills=(("", "Estimating; Lighting controls; Heat pumps; Crew scheduling"),),
        ),
    ),
    "noor": person(
        "Noor El-Amin",
        "noor.elamin@example.com",
        "+1 (555) 555-0163",
        "Ann Arbor, MI",
        ("example.com/noor",),
        section(
            "Education",
            job(
                "Huron Valley University",
                "Master of Urban Planning",
                "Ann Arbor, MI",
                "2024-08/2026-04",
                (
                    "GPA: 3.92/4.0",
                    "Relevant Coursework: Transportation Finance, Land Use Law, Spatial Statistics",
                ),
            ),
            job(
                "Wayfarer College",
                "Bachelor of Science in Civil Engineering",
                "Toledo, OH",
                "2018-08/2022-05",
            ),
        ),
        section(
            "Professional Experience",
            job(
                "Washtenaw Transit Collaborative",
                "Planning Intern",
                "Ann Arbor, MI",
                "2025-05/2025-08",
                (),
                (
                    "Compared 4 route options for a crosstown bus and briefed the board on cost and ridership",
                ),
            ),
            job(
                "Brightwater and Sons",
                "Project Engineer",
                "Toledo, OH",
                "2022-06/2024-07",
                (),
                (
                    "Prepared drawings and quantity estimates for 12 culvert replacements across three rural counties",
                    "Answered contractor questions within one business day",
                ),
            ),
        ),
        section(
            "Academic Projects",
            job(
                "",
                "Sidewalk Gap Finder",
                "",
                "2025-01/2025-04",
                (),
                ("Scored 800 blocks by missing sidewalk length and distance to schools",),
            ),
        ),
        section(
            "Skills",
            skills=(
                ("Software", "ArcGIS; AutoCAD; Python; R"),
                ("Languages", "Arabic (native); French (basic)"),
            ),
        ),
    ),
    "linnea": person(
        "Linnea Brackwater",
        "linnea.b@example.com",
        "(555) 555-0189",
        "Pittsburgh, PA",
        ("example.com/linnea",),
        section(
            "Education",
            job(
                "Three Rivers University",
                "Master of Public Policy - Data Analytics",
                "Pittsburgh, PA",
                "/2027-05",
                ("GPA: 3.77/4.33",),
                goal="Expected graduation:",
            ),
            job(
                "Lakeshore College",
                "Bachelor of Arts in Economics",
                "Erie, PA",
                "2017-08/2021-05",
                ("Minor in History and Physics", "GPA: 3.8/4.0", "Magna cum laude"),
            ),
            job(
                "Fernhill College",
                "Associate of Arts",
                "Dayton, OH",
                "/2017-06",
                ("GPA: 3.5",),
            ),
        ),
        section(
            "Experience",
            job(
                "Moss Agency",
                "Policy Analyst",
                "Pittsburgh, PA | Remote",
                "2021-06/now",
                (),
                ("Wrote 14 briefs on housing rules for 3 county offices",),
            ),
        ),
        section("Skills", skills=(("Tools", "Python; SQL; Excel"),)),
    ),
}
