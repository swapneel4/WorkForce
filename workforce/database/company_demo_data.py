from dataclasses import dataclass


@dataclass(frozen=True)
class CompanyDemo:
    first_names: tuple
    surnames: tuple
    chief_titles: tuple
    teams: tuple
    sales_accounts: tuple
    sales_work: str
    service_records: dict
    hr_projects: tuple
    salary_factor: int
    deal_value: int


SHOEI = CompanyDemo(
    first_names=('Hana', 'Ren', 'Aiko', 'Jun', 'Miki', 'Daichi', 'Yui', 'Hiro', 'Mei', 'Akira', 'Nao', 'Emi',
                 'Sora', 'Riku', 'Mao', 'Aya', 'Kei', 'Nami', 'Haru', 'Rina'),
    surnames=('Mori', 'Okada', 'Sato', 'Fujita', 'Ito', 'Nakamura', 'Kato', 'Yamamoto', 'Kobayashi', 'Ishii', 'Watanabe'),
    chief_titles=('CHRO', 'Chief Commercial Officer', 'Chief Brand Officer', 'Chief Financial Officer',
                  'Chief Product Officer', 'Chief Manufacturing Officer', 'Chief Quality Officer',
                  'Chief Procurement Officer', 'Chief Information Officer', 'Chief Customer Officer', 'Chief Operating Officer'),
    teams=('People & Training', 'Helmet Dealer Sales', 'Rider Community Marketing', 'Dealer Finance',
           'Helmet Design Engineering', 'Shell & Paint Production', 'Helmet Safety & Quality',
           'Materials Sourcing', 'Retail Systems', 'Rider Support', 'Distribution Operations'),
    sales_accounts=('Kestrel Moto Gear', 'North Pines Rider Shop', 'Ridgecrest Motorsport',
                    'Blue Paddock Helmets', 'Seaward Moto Supply', 'Maple Ride Outfitters',
                    'Sunfield Powersports', 'Vista Track Store', 'Canyon Visor Retail', 'Pine Circuit Supply',
                    'Stormland Rider Studio', 'Oakroad Helmet Shop'),
    sales_work='Confirm helmet sizes, visor options, and the dealer delivery window.',
    service_records={
        'finance': (('Carbon shell tooling invoice', 'Sora Composite Works'), ('Dealer stocking invoice', 'Kestrel Moto Gear'),
                    ('Track fitting clinic expense', 'Rider Training Team'), ('Visor mould supply invoice', 'Clearcrest Optics'),
                    ('Helmet launch display invoice', 'Blue Paddock Helmets')),
        'marketing': (('Touring helmet launch campaign', 'Rider Press Desk'), ('Visor care content review', 'Shieldline Studio'),
                      ('Weekend fitting clinic', 'North Pines Rider Shop'), ('Rider track-day campaign', 'Ridgecrest Motorsport'),
                      ('Winter helmet care series', 'Touring Media Group')),
        'engineering': (('Vent channel geometry change', 'Shell Design Lab'), ('Visor latch friction issue', 'Visor Mechanisms Lab'),
                        ('Wind-tunnel noise validation', 'Aerodynamics Lab'), ('Liner fit tolerance change', 'Fit Engineering Lab'),
                        ('Peak mount vibration issue', 'Adventure Design Team')),
        'manufacturing': (('Composite shell layup order', 'Shell Line East'), ('Paint booth air filter service', 'Paint Shop Two'),
                          ('Visor bonding station stoppage', 'Assembly Cell Four'), ('Comfort liner trim batch', 'Liner Cell West'),
                          ('Graphic transfer fixture servicing', 'Finishing Cell North')),
        'quality': (('Helmet strap stitching audit', 'Wearables Inspection'), ('Shield optical distortion case', 'Incoming Optics'),
                    ('Liner bond corrective action', 'Assembly Quality'), ('Shell finish sampling audit', 'Coating Inspection'),
                    ('Visor edge inspection failure', 'Final Test Bench')),
        'supply chain': (('Composite cloth purchase order', 'Sora Composite Works'), ('Liner foam supplier onboarding', 'Evernook Polymers'),
                         ('Tinted shield shipment delay', 'Clearcrest Optics'), ('Helmet carton restock order', 'Harbor Paperworks'),
                         ('Retention strap supplier review', 'Weavebrook Textiles')),
        'information technology': (('Helmet fit kiosk sync outage', 'Dealer Fit Portal'), ('Warranty agent access request', 'Rider Service Desk'),
                                   ('Serial lookup reporting change', 'Production Traceability'), ('Stock scanner disconnects', 'Distribution Network'),
                                   ('Dealer catalogue reporting access', 'Product Catalogue')),
        'customer service': (('Visor seal warranty claim', 'Blue Paddock Helmets'), ('Incorrect helmet size complaint', 'Maple Ride Outfitters'),
                             ('Replacement liner service enquiry', 'Kestrel Moto Gear'), ('Shield fogging warranty claim', 'Seaward Moto Supply'),
                             ('Helmet fitting appointment complaint', 'North Pines Rider Shop')),
        'operations': (('Helmet size-bin layout improvement', 'Central Distribution'), ('Weekend fitting staff gap', 'Training Centre'),
                       ('Dealer display kit service request', 'Retail Operations'), ('Returns inspection handoff', 'Service Operations'),
                       ('Helmet carton labelling issue', 'Dispatch Operations')),
    },
    hr_projects=('Helmet fitting induction', 'Paint booth training', 'Warehouse shift handovers',
                 'Rider support cross-training', 'Seasonal staffing and onboarding'),
    salary_factor=98,
    deal_value=375_000,
)

BREMBO = CompanyDemo(
    first_names=('Giulia', 'Luca', 'Elena', 'Marco', 'Sofia', 'Paolo', 'Chiara', 'Matteo', 'Sara', 'Nico',
                 'Alba', 'Enzo', 'Nadia', 'Carlo', 'Viola', 'Tomas', 'Irene', 'Dario', 'Bianca', 'Pietro'),
    surnames=('Riva', 'Moretti', 'Costa', 'Bianchi', 'Gallo', 'Ricci', 'Villa', 'Serra', 'Gatti', 'Marin', 'Russo'),
    chief_titles=('Chief Human Resources Officer', 'Chief Market Officer', 'Chief Marketing Officer',
                  'Chief Financial Officer', 'Chief Technology Officer', 'Chief Industrial Officer',
                  'Chief Quality Officer', 'Chief Supply Chain Officer', 'Chief Digital Officer',
                  'Chief Service Officer', 'Chief Operating Officer'),
    teams=('Plant People Operations', 'OEM & Aftermarket Sales', 'Brake Systems Marketing', 'Industrial Finance',
           'Brake Systems Engineering', 'Disc & Caliper Manufacturing', 'Brake Validation & Quality',
           'Foundry & Component Sourcing', 'Industrial Systems', 'Technical Aftermarket Support', 'Plant Operations'),
    sales_accounts=('Ironvale Performance Parts', 'Red Summit Garage Network', 'Westlake Component Group',
                    'Bridgepoint Auto Supply', 'Summit Brake Specialists', 'Silverline Workshop Group',
                    'Rivermark Vehicle Programmes', 'Clearwater Track Engineering', 'Copper Ridge Fleet Service',
                    'Pinewheel OEM Solutions', 'Broadfield Motorsport Supply', 'Orchard Axle Systems'),
    sales_work='Confirm disc and caliper compatibility, trial quantities, and the delivery milestone.',
    service_records={
        'finance': (('Caliper machining supplier invoice', 'Redmill Alloy Works'), ('Brake service kit invoice', 'Bridgepoint Auto Supply'),
                    ('Brake dynamometer test travel expense', 'Validation Engineering'), ('Disc blank casting invoice', 'Stonebridge Foundry'),
                    ('Aftermarket caliper order invoice', 'Ironvale Performance Parts')),
        'marketing': (('Track brake kit launch campaign', 'Circuit Media Studio'), ('Rotor materials content review', 'Workshop Education Desk'),
                      ('OEM brake technology briefing', 'Westlake Component Group'), ('Aftermarket brake service campaign', 'Silverline Workshop Group'),
                      ('Brake disc bedding guide review', 'Performance Media Group')),
        'engineering': (('Caliper bridge stiffness revision', 'Caliper Engineering'), ('Rotor heat-cycle distortion issue', 'Thermal Lab'),
                        ('Brake fade dynamometer validation', 'Dynamometer Cell Three'), ('Pad backing plate tolerance change', 'Friction Systems'),
                        ('Electric parking brake connector issue', 'Actuation Engineering')),
        'manufacturing': (('Vented rotor machining order', 'Rotor Line Two'), ('Caliper bore honing maintenance', 'Caliper Cell West'),
                          ('Disc coating conveyor stoppage', 'Finishing Line East'), ('Brake bracket casting order', 'Casting Cell Three'),
                          ('Leak test fixture calibration', 'Hydraulic Assembly')),
        'quality': (('Caliper pressure test audit', 'Hydraulic Inspection'), ('Rotor runout nonconformance', 'Runout Inspection'),
                    ('Brake pad delamination corrective action', 'Friction Quality'), ('Foundry traceability audit', 'Foundry Quality'),
                    ('Anti-corrosion coating defect', 'Coating Inspection')),
        'supply chain': (('Rotor casting purchase order', 'Stonebridge Foundry'), ('Piston seal supplier onboarding', 'Lakeview Seals'),
                         ('Friction compound freight delay', 'Redwood Friction Materials'), ('Caliper fastener purchase order', 'Torquecrest Fasteners'),
                         ('Brake sensor connector onboarding', 'Northline Sensors')),
        'information technology': (('Dynamometer telemetry outage', 'Validation Network'), ('CNC supervisor access request', 'Manufacturing Systems'),
                                   ('Calibration dashboard change', 'Quality Reporting'), ('Batch scanner network incident', 'Plant Network'),
                                   ('Supplier traceability access request', 'Supplier Portal')),
        'customer service': (('Caliper seal warranty claim', 'Summit Brake Specialists'), ('Wrong rotor format complaint', 'Bridgepoint Auto Supply'),
                             ('Brake kit fitment enquiry', 'Ironvale Performance Parts'), ('Disc vibration warranty claim', 'Red Summit Garage Network'),
                             ('Service kit delivery complaint', 'Silverline Workshop Group')),
        'operations': (('Brake test cell handover improvement', 'Validation Logistics'), ('Finished-disc dispatch incident', 'Central Warehouse'),
                       ('Spare caliper handling request', 'Aftermarket Operations'), ('Packaging cell throughput improvement', 'Packaging Operations'),
                       ('Foundry material intake delay', 'Plant Receiving')),
    },
    hr_projects=('Hydraulic assembly induction', 'Foundry safety training', 'Dynamometer operator certification',
                 'Aftermarket support staffing', 'Brake inspection cross-training'),
    salary_factor=108,
    deal_value=695_000,
)

DEMO_COMPANIES = {'shoei': SHOEI, 'brembo': BREMBO}
