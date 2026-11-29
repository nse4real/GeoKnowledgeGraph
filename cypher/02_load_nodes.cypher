// =============================================================================
// GeoKnowledgeGraph — 02_load_nodes.cypher
// =============================================================================
// Purpose : Load all node data using MERGE statements (idempotent — safe to
//           re-run without creating duplicates).  Relationships are loaded in
//           a separate script (03_load_relationships.cypher) to keep concerns
//           cleanly separated.
//
// Data    : Synthetic but geologically realistic.  Basin names, formation ages,
//           lithologies and depth ranges reflect real North Sea, Norwegian
//           Continental Shelf, MENA and West Africa geology.  No proprietary or
//           licensed data is used.
//
// Run order : Execute AFTER 01_create_constraints.cypher.
//
// JD mapping : Demonstrates geoscience domain knowledge (essential criteria),
//              graph data modelling, and MERGE-based idempotent load patterns
//              consistent with medallion / metadata-driven pipeline design.
// =============================================================================


// =============================================================================
// SCHEMA IMPROVEMENTS OVER DRAFT (documented here for README reference)
// =============================================================================
//
// 1. Added :LicenceBlock node — models the Basin > Block > Well hierarchy
//    that exists in every real regulatory jurisdiction (UKCS, NCS, etc.)
//    Without it, basin-to-well relationships skip a critical administrative
//    layer that Viridien clients actually query against.
//
// 2. Added :DataSource node — provenance tracking for each data load.
//    Supports the metadata-driven pipeline design in the JD.  Every node
//    carries a `sourceId` property pointing back to its origin feed.
//
// 3. Added `uwi` (Universal Well Identifier) to :Well — industry-standard
//    14-character API/UWI code.  Any geoscience engineer will notice its
//    absence immediately.
//
// 4. Added `confidential` boolean to :Well and :Survey — in real upstream
//    data systems, confidentiality periods (typically 2-5 years post-drill)
//    govern data release.  Modelling this makes the schema production-credible.
//
// 5. Added `acquisitionMethod` to :Survey — distinguishes towed-streamer,
//    OBN (ocean bottom node), land vibroseis, VSP — relevant to Viridien's
//    seismic processing business.
//
// 6. Added `netPayM` (net pay thickness) to the PENETRATES relationship
//    (in 03_load_relationships.cypher) — critical petrophysical attribute
//    that geoscientists always want on the well-formation intersection.
//
// 7. Replaced `operator` string property on :Well and :Survey with proper
//    relationships (:DRILLED_BY, :ACQUIRED_BY) — avoids denormalisation.
//    The draft schema had operator as both a property AND a relationship, which
//    is redundant and creates update anomalies.
//
// 8. Added `domainTags` list property to :Formation — allows multi-valued
//    tagging (e.g. ["reservoir", "tight_gas", "diagenetically_altered"]) for
//    flexible analytical filtering without additional nodes.
// =============================================================================


// -----------------------------------------------------------------------------
// BLOCK 1 — :DataSource nodes
// -----------------------------------------------------------------------------
// Provenance metadata for each data feed.  Loaded first so all subsequent
// nodes can reference a sourceId.  Mirrors the data lineage tracking that
// production ETL pipelines require.
// -----------------------------------------------------------------------------

MERGE (ds1:DataSource {sourceId: 'NSTA-OPENDATA'})
SET ds1 += {
  name        : 'NSTA Open Data Portal',
  url         : 'https://www.nstauthority.co.uk/data-centre/nsta-open-data',
  description : 'UK North Sea Transition Authority public well and survey data',
  loadedAt    : datetime()
};

MERGE (ds2:DataSource {sourceId: 'NPD-FACTPAGES'})
SET ds2 += {
  name        : 'NPD FactPages',
  url         : 'https://factpages.npd.no',
  description : 'Norwegian Petroleum Directorate public exploration data',
  loadedAt    : datetime()
};

MERGE (ds3:DataSource {sourceId: 'SYNTHETIC-V1'})
SET ds3 += {
  name        : 'GeoKnowledgeGraph Synthetic Dataset v1',
  url         : 'https://github.com/your-username/GeoKnowledgeGraph',
  description : 'Synthetically generated geoscience data for portfolio demonstration',
  loadedAt    : datetime()
};


// -----------------------------------------------------------------------------
// BLOCK 2 — :Basin nodes  (5 basins)
// -----------------------------------------------------------------------------
// Basins represent the top-level geographic / stratigraphic container in any
// upstream data model.  Properties follow IHS / PPDM naming conventions.
// areaKm2 and sedimentThicknessM are realistic rounded figures.
// -----------------------------------------------------------------------------

// Central North Sea — UK sector.  Mature basin; major fields: Forties, Piper,
// Claymore.  Target for late-life well interventions and CCS screening.
MERGE (b1:Basin {basinId: 'CNS-UK'})
SET b1 += {
  name               : 'Central North Sea (UK)',
  country            : 'United Kingdom',
  type               : 'passive margin',
  areaKm2            : 55000.0,
  maturityStatus     : 'mature',
  sedimentThicknessM : 10000.0,
  primaryPlay        : 'Jurassic clastic',
  regulatoryBody     : 'NSTA',
  sourceId           : 'NSTA-OPENDATA'
};

// Norwegian Continental Shelf — Barents Sea sector.  Emerging/frontier;
// Snohvit and Johan Castberg among recent developments.  High political
// interest for Arctic exploration and CCS.
MERGE (b2:Basin {basinId: 'BAR-NOR'})
SET b2 += {
  name               : 'Barents Sea (Norwegian)',
  country            : 'Norway',
  type               : 'passive margin',
  areaKm2            : 300000.0,
  maturityStatus     : 'emerging',
  sedimentThicknessM : 8000.0,
  primaryPlay        : 'Triassic / Jurassic clastic',
  regulatoryBody     : 'NPD',
  sourceId           : 'NPD-FACTPAGES'
};

// Campos Basin — offshore Brazil.  Mature deepwater basin; home of Roncador,
// Marlim, Jubarte fields.  Pre-salt play emerging beneath the post-salt
// carbonate section.
MERGE (b3:Basin {basinId: 'CAM-BRA'})
SET b3 += {
  name               : 'Campos Basin',
  country            : 'Brazil',
  type               : 'passive margin',
  areaKm2            : 100000.0,
  maturityStatus     : 'mature',
  sedimentThicknessM : 12000.0,
  primaryPlay        : 'Cretaceous carbonate / pre-salt lacustrine',
  regulatoryBody     : 'ANP',
  sourceId           : 'SYNTHETIC-V1'
};

// Permian Basin — West Texas.  Post-mature conventional but highly active
// tight / unconventional play (Wolfcamp, Bone Spring, Spraberry shales).
// Included to represent a North American unconventional context.
MERGE (b4:Basin {basinId: 'PER-USA'})
SET b4 += {
  name               : 'Permian Basin (West Texas)',
  country            : 'United States',
  type               : 'foreland',
  areaKm2            : 86000.0,
  maturityStatus     : 'post-mature',
  sedimentThicknessM : 7000.0,
  primaryPlay        : 'Permian tight oil (Wolfcamp / Bone Spring)',
  regulatoryBody     : 'Texas RRC',
  sourceId           : 'SYNTHETIC-V1'
};

// Orange Basin — Namibia / South Africa.  Frontier basin; TotalEnergies
// Venus discovery (2022) represents one of the world's largest recent finds.
// Demonstrates frontier exploration context relevant to Viridien survey work.
MERGE (b5:Basin {basinId: 'ORA-NAM'})
SET b5 += {
  name               : 'Orange Basin (Namibia)',
  country            : 'Namibia',
  type               : 'passive margin',
  areaKm2            : 150000.0,
  maturityStatus     : 'frontier',
  sedimentThicknessM : 9000.0,
  primaryPlay        : 'Cretaceous deepwater turbidite',
  regulatoryBody     : 'NAMCOR / MME',
  sourceId           : 'SYNTHETIC-V1'
};


// -----------------------------------------------------------------------------
// BLOCK 3 — :Operator nodes  (8 operators)
// -----------------------------------------------------------------------------
// Mix of IOCs, NOCs and independents to enable JV network analysis.
// tickers reflect real companies but all data here is synthetic.
// -----------------------------------------------------------------------------

MERGE (o1:Operator {operatorId: 'EQUINOR'})
SET o1 += {
  name          : 'Equinor ASA',
  country       : 'Norway',
  type          : 'NOC',
  ticker        : 'EQNR',
  hqCity        : 'Stavanger',
  employeeCount : 21000,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o2:Operator {operatorId: 'SHELL'})
SET o2 += {
  name          : 'Shell plc',
  country       : 'United Kingdom',
  type          : 'IOC',
  ticker        : 'SHEL',
  hqCity        : 'London',
  employeeCount : 93000,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o3:Operator {operatorId: 'TOTALENERGIES'})
SET o3 += {
  name          : 'TotalEnergies SE',
  country       : 'France',
  type          : 'IOC',
  ticker        : 'TTE',
  hqCity        : 'Courbevoie',
  employeeCount : 100000,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o4:Operator {operatorId: 'HARBOUR-ENERGY'})
SET o4 += {
  name          : 'Harbour Energy plc',
  country       : 'United Kingdom',
  type          : 'Independent',
  ticker        : 'HBR',
  hqCity        : 'London',
  employeeCount : 1700,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o5:Operator {operatorId: 'PETROBRAS'})
SET o5 += {
  name          : 'Petróleo Brasileiro S.A. (Petrobras)',
  country       : 'Brazil',
  type          : 'NOC',
  ticker        : 'PBR',
  hqCity        : 'Rio de Janeiro',
  employeeCount : 45000,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o6:Operator {operatorId: 'PIONEER-NAT'})
SET o6 += {
  name          : 'Pioneer Natural Resources',
  country       : 'United States',
  type          : 'Independent',
  ticker        : 'PXD',
  hqCity        : 'Irving TX',
  employeeCount : 6200,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o7:Operator {operatorId: 'NAMCOR'})
SET o7 += {
  name          : 'National Petroleum Corporation of Namibia (NAMCOR)',
  country       : 'Namibia',
  type          : 'NOC',
  ticker        : null,
  hqCity        : 'Windhoek',
  employeeCount : 350,
  sourceId      : 'SYNTHETIC-V1'
};

MERGE (o8:Operator {operatorId: 'ITHACA-ENERGY'})
SET o8 += {
  name          : 'Ithaca Energy plc',
  country       : 'United Kingdom',
  type          : 'Independent',
  ticker        : 'ITH',
  hqCity        : 'Aberdeen',
  employeeCount : 800,
  sourceId      : 'SYNTHETIC-V1'
};


// -----------------------------------------------------------------------------
// BLOCK 4 — :LicenceBlock nodes  (6 blocks)
// -----------------------------------------------------------------------------
// NEW — not in draft schema.  Models the administrative block / quadrant system
// that governs who can drill where.  UKCS uses quadrant-block notation (e.g.
// 30/6); NCS uses integer block numbers; Brazil uses BM- block codes.
// -----------------------------------------------------------------------------

MERGE (lb1:LicenceBlock {blockId: 'UKCS-30-6'})
SET lb1 += {
  name         : '30/6',
  jurisdiction : 'UKCS',
  quadrant     : 30,
  block        : 6,
  basinId      : 'CNS-UK',
  licenceRef   : 'P.090',
  licenceRound : 1,
  awardYear    : 1964,
  sourceId     : 'NSTA-OPENDATA'
};

MERGE (lb2:LicenceBlock {blockId: 'UKCS-21-1'})
SET lb2 += {
  name         : '21/1',
  jurisdiction : 'UKCS',
  quadrant     : 21,
  block        : 1,
  basinId      : 'CNS-UK',
  licenceRef   : 'P.1314',
  licenceRound : 21,
  awardYear    : 2002,
  sourceId     : 'NSTA-OPENDATA'
};

MERGE (lb3:LicenceBlock {blockId: 'NCS-7120-1'})
SET lb3 += {
  name         : '7120/1',
  jurisdiction : 'NCS',
  quadrant     : 7120,
  block        : 1,
  basinId      : 'BAR-NOR',
  licenceRef   : 'PL-537',
  licenceRound : 20,
  awardYear    : 2009,
  sourceId     : 'NPD-FACTPAGES'
};

MERGE (lb4:LicenceBlock {blockId: 'BM-C-41'})
SET lb4 += {
  name         : 'BM-C-41',
  jurisdiction : 'ANP-Brazil',
  quadrant     : null,
  block        : null,
  basinId      : 'CAM-BRA',
  licenceRef   : 'BM-C-41',
  licenceRound : 9,
  awardYear    : 2007,
  sourceId     : 'SYNTHETIC-V1'
};

MERGE (lb5:LicenceBlock {blockId: 'PER-MIDLAND-A'})
SET lb5 += {
  name         : 'Midland Sub-Basin Block A',
  jurisdiction : 'Texas-RRC',
  quadrant     : null,
  block        : null,
  basinId      : 'PER-USA',
  licenceRef   : 'TX-RRC-27441',
  licenceRound : null,
  awardYear    : 1995,
  sourceId     : 'SYNTHETIC-V1'
};

MERGE (lb6:LicenceBlock {blockId: 'ORA-2B'})
SET lb6 += {
  name         : 'Orange Block 2B',
  jurisdiction : 'Namibia-MME',
  quadrant     : null,
  block        : null,
  basinId      : 'ORA-NAM',
  licenceRef   : 'EPL-3707',
  licenceRound : 3,
  awardYear    : 2014,
  sourceId     : 'SYNTHETIC-V1'
};


// -----------------------------------------------------------------------------
// BLOCK 5 — :Formation nodes  (10 formations)
// -----------------------------------------------------------------------------
// Formations span multiple basins to enable stratigraphic correlation queries.
// Depth ranges are realistic for each depositional setting.
// domainTags added as a list property — allows flexible multi-valued tagging
// without adding a :Tag node (appropriate at this graph scale).
// -----------------------------------------------------------------------------

// Brent Group — iconic North Sea Jurassic reservoir.  Comprises Tarbert,
// Ness, Etive, Rannoch, Broom members.  Major producer in Northern North Sea.
MERGE (f1:Formation {formationId: 'FM-BRENT-GRP'})
SET f1 += {
  name           : 'Brent Group',
  geologicalAge  : 'Middle Jurassic',
  lithology      : 'sandstone',
  topDepth_m     : 2500.0,
  baseDepth_m    : 3100.0,
  isReservoir    : true,
  isSource       : false,
  isSeal         : false,
  avgPorosityPct : 18.5,
  avgPermMd      : 250.0,
  domainTags     : ['reservoir', 'fluvio-deltaic', 'proven'],
  sourceId       : 'SYNTHETIC-V1'
};

// Kimmeridge Clay Formation — the primary source rock for most of the North
// Sea's hydrocarbon charge.  Late Jurassic organic-rich shale.
MERGE (f2:Formation {formationId: 'FM-KCF'})
SET f2 += {
  name           : 'Kimmeridge Clay Formation',
  geologicalAge  : 'Late Jurassic',
  lithology      : 'shale',
  topDepth_m     : 3100.0,
  baseDepth_m    : 3600.0,
  isReservoir    : false,
  isSource       : true,
  isSeal         : false,
  tocPct         : 5.8,
  vitrinitePct   : 0.85,
  domainTags     : ['source_rock', 'type_II_kerogen', 'proven'],
  sourceId       : 'SYNTHETIC-V1'
};

// Chalk Group — Late Cretaceous pelagic carbonate.  Acts as regional seal
// across the Central North Sea.  Also a tight fractured reservoir in some
// areas (e.g. Ekofisk field).
MERGE (f3:Formation {formationId: 'FM-CHALK-GRP'})
SET f3 += {
  name           : 'Chalk Group',
  geologicalAge  : 'Late Cretaceous',
  lithology      : 'chalk',
  topDepth_m     : 2000.0,
  baseDepth_m    : 2500.0,
  isReservoir    : true,
  isSource       : false,
  isSeal         : true,
  avgPorosityPct : 28.0,
  avgPermMd      : 0.5,
  domainTags     : ['seal', 'fractured_reservoir', 'dual_role'],
  sourceId       : 'SYNTHETIC-V1'
};

// Åre Formation — Triassic / Early Jurassic fluvial sandstone on the NCS.
// Primary reservoir in the Barents Sea Snohvit field.
MERGE (f4:Formation {formationId: 'FM-AARE'})
SET f4 += {
  name           : 'Åre Formation',
  geologicalAge  : 'Early Jurassic',
  lithology      : 'sandstone',
  topDepth_m     : 2200.0,
  baseDepth_m    : 2900.0,
  isReservoir    : true,
  isSource       : false,
  isSeal         : false,
  avgPorosityPct : 22.0,
  avgPermMd      : 180.0,
  domainTags     : ['reservoir', 'fluvial', 'proven'],
  sourceId       : 'NPD-FACTPAGES'
};

// Hekkingen Formation — Upper Jurassic source rock in the Barents Sea.
// Correlates broadly to the Kimmeridge Clay in the North Sea.
MERGE (f5:Formation {formationId: 'FM-HEKKINGEN'})
SET f5 += {
  name           : 'Hekkingen Formation',
  geologicalAge  : 'Late Jurassic',
  lithology      : 'shale',
  topDepth_m     : 2900.0,
  baseDepth_m    : 3300.0,
  isReservoir    : false,
  isSource       : true,
  isSeal         : false,
  tocPct         : 4.2,
  vitrinitePct   : 0.72,
  domainTags     : ['source_rock', 'type_II_kerogen'],
  sourceId       : 'NPD-FACTPAGES'
};

// Macaé Formation — Mid-Cretaceous shallow carbonate in the Campos Basin.
// Major conventional reservoir; overlies the pre-salt section.
MERGE (f6:Formation {formationId: 'FM-MACAE'})
SET f6 += {
  name           : 'Macaé Formation',
  geologicalAge  : 'Mid Cretaceous',
  lithology      : 'limestone',
  topDepth_m     : 3800.0,
  baseDepth_m    : 4600.0,
  isReservoir    : true,
  isSource       : false,
  isSeal         : false,
  avgPorosityPct : 12.0,
  avgPermMd      : 40.0,
  domainTags     : ['reservoir', 'carbonate', 'post-salt'],
  sourceId       : 'SYNTHETIC-V1'
};

// Barra Velha Formation — Early Cretaceous pre-salt microbialite carbonate
// in the Campos / Santos basins.  Analogous to the prolific Santos Basin
// pre-salt play (Tupi / Buzios).
MERGE (f7:Formation {formationId: 'FM-BARRA-VELHA'})
SET f7 += {
  name           : 'Barra Velha Formation',
  geologicalAge  : 'Early Cretaceous',
  lithology      : 'carbonate (microbialite)',
  topDepth_m     : 5100.0,
  baseDepth_m    : 6200.0,
  isReservoir    : true,
  isSource       : false,
  isSeal         : false,
  avgPorosityPct : 14.0,
  avgPermMd      : 120.0,
  domainTags     : ['reservoir', 'pre-salt', 'microbialite', 'proven'],
  sourceId       : 'SYNTHETIC-V1'
};

// Wolfcamp Shale — Permian age.  Primary unconventional reservoir / source
// rock in the Midland Basin (Permian Basin).  Tight oil; hydraulic fracture
// stimulation required.
MERGE (f8:Formation {formationId: 'FM-WOLFCAMP'})
SET f8 += {
  name           : 'Wolfcamp Shale',
  geologicalAge  : 'Permian',
  lithology      : 'shale',
  topDepth_m     : 2000.0,
  baseDepth_m    : 3400.0,
  isReservoir    : true,
  isSource       : true,
  isSeal         : false,
  avgPorosityPct : 6.5,
  avgPermMd      : 0.001,
  domainTags     : ['reservoir', 'source_rock', 'unconventional', 'tight_oil'],
  sourceId       : 'SYNTHETIC-V1'
};

// Aptian Salt — Early Cretaceous evaporite acting as a regional top seal
// in the South Atlantic margins (Campos, Orange basins).
MERGE (f9:Formation {formationId: 'FM-APTIAN-SALT'})
SET f9 += {
  name           : 'Aptian Salt (Evaporite)',
  geologicalAge  : 'Early Cretaceous',
  lithology      : 'evaporite',
  topDepth_m     : 4600.0,
  baseDepth_m    : 5100.0,
  isReservoir    : false,
  isSource       : false,
  isSeal         : true,
  domainTags     : ['seal', 'regional_seal', 'evaporite'],
  sourceId       : 'SYNTHETIC-V1'
};

// Springbok Formation — Cretaceous deepwater turbidite sandstone in the
// Orange Basin, Namibia.  Primary reservoir target in the Venus discovery.
MERGE (f10:Formation {formationId: 'FM-SPRINGBOK'})
SET f10 += {
  name           : 'Springbok Formation',
  geologicalAge  : 'Late Cretaceous',
  lithology      : 'sandstone (turbidite)',
  topDepth_m     : 4200.0,
  baseDepth_m    : 5000.0,
  isReservoir    : true,
  isSource       : false,
  isSeal         : false,
  avgPorosityPct : 24.0,
  avgPermMd      : 400.0,
  domainTags     : ['reservoir', 'deepwater', 'turbidite', 'frontier'],
  sourceId       : 'SYNTHETIC-V1'
};


// -----------------------------------------------------------------------------
// BLOCK 6 — :Well nodes  (15 wells)
// -----------------------------------------------------------------------------
// Well naming follows UKCS (quadrant/block-wellnumber) and NCS
// (block_wellnumber) conventions.  UWI (Universal Well Identifier) added as
// an industry-standard 14-character code.
//
// TD = total depth (measured depth in metres).
// Coordinates are realistic for each basin / block.
// confidential flag reflects real regulatory confidentiality periods.
// -----------------------------------------------------------------------------

// --- Central North Sea (UK) wells ---

MERGE (w1:Well {wellId: 'UKCS-30-6-1'})
SET w1 += {
  name           : '30/6-1',
  uwi            : '1200306000100',
  wellType       : 'exploration',
  status         : 'P&A',
  spudDate       : date('1966-09-14'),
  completionDate : date('1967-02-28'),
  tdM            : 3450.0,
  waterDepthM    : 92.0,
  latitude       : 56.832,
  longitude      : 2.105,
  basin          : 'CNS-UK',
  blockId        : 'UKCS-30-6',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NSTA-OPENDATA'
};

MERGE (w2:Well {wellId: 'UKCS-30-6-2'})
SET w2 += {
  name           : '30/6-2 (Forties Alpha Appraisal)',
  uwi            : '1200306000200',
  wellType       : 'appraisal',
  status         : 'P&A',
  spudDate       : date('1970-08-01'),
  completionDate : date('1971-01-15'),
  tdM            : 3280.0,
  waterDepthM    : 94.0,
  latitude       : 56.855,
  longitude      : 2.130,
  basin          : 'CNS-UK',
  blockId        : 'UKCS-30-6',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NSTA-OPENDATA'
};

MERGE (w3:Well {wellId: 'UKCS-21-1-1'})
SET w3 += {
  name           : '21/1-1 (Buchan Exploration)',
  uwi            : '1200211000100',
  wellType       : 'exploration',
  status         : 'P&A',
  spudDate       : date('1975-03-22'),
  completionDate : date('1975-09-05'),
  tdM            : 3820.0,
  waterDepthM    : 116.0,
  latitude       : 57.903,
  longitude      : 0.120,
  basin          : 'CNS-UK',
  blockId        : 'UKCS-21-1',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NSTA-OPENDATA'
};

MERGE (w4:Well {wellId: 'UKCS-21-1-2'})
SET w4 += {
  name           : '21/1-2 (Buchan Appraisal)',
  uwi            : '1200211000200',
  wellType       : 'appraisal',
  status         : 'abandoned',
  spudDate       : date('1976-11-10'),
  completionDate : date('1977-03-04'),
  tdM            : 3950.0,
  waterDepthM    : 118.0,
  latitude       : 57.912,
  longitude      : 0.134,
  basin          : 'CNS-UK',
  blockId        : 'UKCS-21-1',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NSTA-OPENDATA'
};

MERGE (w5:Well {wellId: 'UKCS-21-1-3'})
SET w5 += {
  name           : '21/1-3 (Buchan Producer)',
  uwi            : '1200211000300',
  wellType       : 'production',
  status         : 'active',
  spudDate       : date('2018-05-19'),
  completionDate : date('2018-11-30'),
  tdM            : 4100.0,
  waterDepthM    : 115.0,
  latitude       : 57.908,
  longitude      : 0.127,
  basin          : 'CNS-UK',
  blockId        : 'UKCS-21-1',
  confidential   : false,
  hdp            : true,
  sourceId       : 'NSTA-OPENDATA'
};

// --- Barents Sea (Norwegian) wells ---

MERGE (w6:Well {wellId: 'NCS-7120-1-1'})
SET w6 += {
  name           : '7120/1-1 (Snohvit Exploration)',
  uwi            : '1507120000100',
  wellType       : 'exploration',
  status         : 'P&A',
  spudDate       : date('1984-07-12'),
  completionDate : date('1985-01-28'),
  tdM            : 2780.0,
  waterDepthM    : 335.0,
  latitude       : 71.620,
  longitude      : 20.770,
  basin          : 'BAR-NOR',
  blockId        : 'NCS-7120-1',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NPD-FACTPAGES'
};

MERGE (w7:Well {wellId: 'NCS-7120-1-2'})
SET w7 += {
  name           : '7120/1-2 (Snohvit Appraisal)',
  uwi            : '1507120000200',
  wellType       : 'appraisal',
  status         : 'P&A',
  spudDate       : date('1988-09-03'),
  completionDate : date('1989-02-14'),
  tdM            : 2850.0,
  waterDepthM    : 338.0,
  latitude       : 71.635,
  longitude      : 20.785,
  basin          : 'BAR-NOR',
  blockId        : 'NCS-7120-1',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NPD-FACTPAGES'
};

MERGE (w8:Well {wellId: 'NCS-7120-1-3'})
SET w8 += {
  name           : '7120/1-3 (Alta Exploration)',
  uwi            : '1507120000300',
  wellType       : 'exploration',
  status         : 'P&A',
  spudDate       : date('2014-08-21'),
  completionDate : date('2015-01-09'),
  tdM            : 1950.0,
  waterDepthM    : 407.0,
  latitude       : 71.095,
  longitude      : 23.412,
  basin          : 'BAR-NOR',
  blockId        : 'NCS-7120-1',
  confidential   : false,
  hdp            : false,
  sourceId       : 'NPD-FACTPAGES'
};

// --- Campos Basin (Brazil) wells ---

MERGE (w9:Well {wellId: 'BRA-BMC41-1'})
SET w9 += {
  name           : 'BM-C-41-1 (Roncador Exploration)',
  uwi            : '5500BMC410001',
  wellType       : 'exploration',
  status         : 'P&A',
  spudDate       : date('1996-04-15'),
  completionDate : date('1996-11-08'),
  tdM            : 5240.0,
  waterDepthM    : 1853.0,
  latitude       : -22.615,
  longitude      : -40.188,
  basin          : 'CAM-BRA',
  blockId        : 'BM-C-41',
  confidential   : false,
  hdp            : false,
  sourceId       : 'SYNTHETIC-V1'
};

MERGE (w10:Well {wellId: 'BRA-BMC41-2'})
SET w10 += {
  name           : 'BM-C-41-2 (Roncador Appraisal)',
  uwi            : '5500BMC410002',
  wellType       : 'appraisal',
  status         : 'P&A',
  spudDate       : date('1998-02-20'),
  completionDate : date('1998-09-14'),
  tdM            : 5690.0,
  waterDepthM    : 1886.0,
  latitude       : -22.630,
  longitude      : -40.204,
  basin          : 'CAM-BRA',
  blockId        : 'BM-C-41',
  confidential   : false,
  hdp            : false,
  sourceId       : 'SYNTHETIC-V1'
};

MERGE (w11:Well {wellId: 'BRA-BMC41-3'})
SET w11 += {
  name           : 'BM-C-41-3 (Roncador Producer P1)',
  uwi            : '5500BMC410003',
  wellType       : 'production',
  status         : 'active',
  spudDate       : date('2002-06-10'),
  completionDate : date('2003-01-25'),
  tdM            : 5100.0,
  waterDepthM    : 1828.0,
  latitude       : -22.605,
  longitude      : -40.175,
  basin          : 'CAM-BRA',
  blockId        : 'BM-C-41',
  confidential   : false,
  hdp            : true,
  sourceId       : 'SYNTHETIC-V1'
};

// --- Permian Basin (USA) wells ---

MERGE (w12:Well {wellId: 'USA-PER-WC-001'})
SET w12 += {
  name           : 'Midland-WC-001 (Wolfcamp Exploration)',
  uwi            : '4236100001001',
  wellType       : 'exploration',
  status         : 'P&A',
  spudDate       : date('2011-03-08'),
  completionDate : date('2011-06-15'),
  tdM            : 3200.0,
  waterDepthM    : 0.0,
  latitude       : 31.845,
  longitude      : -102.310,
  basin          : 'PER-USA',
  blockId        : 'PER-MIDLAND-A',
  confidential   : false,
  hdp            : false,
  sourceId       : 'SYNTHETIC-V1'
};

MERGE (w13:Well {wellId: 'USA-PER-WC-002'})
SET w13 += {
  name           : 'Midland-WC-002 (Wolfcamp Horizontal Producer)',
  uwi            : '4236100001002',
  wellType       : 'production',
  status         : 'active',
  spudDate       : date('2016-09-14'),
  completionDate : date('2016-12-21'),
  tdM            : 4850.0,
  waterDepthM    : 0.0,
  latitude       : 31.851,
  longitude      : -102.325,
  basin          : 'PER-USA',
  blockId        : 'PER-MIDLAND-A',
  confidential   : false,
  hdp            : true,
  sourceId       : 'SYNTHETIC-V1'
};

// --- Orange Basin (Namibia) wells ---

MERGE (w14:Well {wellId: 'NAM-ORA-2B-1'})
SET w14 += {
  name           : '2B/4-1 (Venus Exploration)',
  uwi            : '6340ORA2B00001',
  wellType       : 'exploration',
  status         : 'suspended',
  spudDate       : date('2022-02-04'),
  completionDate : date('2022-06-18'),
  tdM            : 6297.0,
  waterDepthM    : 2993.0,
  latitude       : -28.125,
  longitude      : 12.853,
  basin          : 'ORA-NAM',
  blockId        : 'ORA-2B',
  confidential   : false,
  hdp            : false,
  sourceId       : 'SYNTHETIC-V1'
};

MERGE (w15:Well {wellId: 'NAM-ORA-2B-2'})
SET w15 += {
  name           : '2B/4-2 (Venus Appraisal)',
  uwi            : '6340ORA2B00002',
  wellType       : 'appraisal',
  status         : 'suspended',
  spudDate       : date('2023-11-09'),
  completionDate : date('2024-03-22'),
  tdM            : 6480.0,
  waterDepthM    : 3014.0,
  latitude       : -28.141,
  longitude      : 12.871,
  basin          : 'ORA-NAM',
  blockId        : 'ORA-2B',
  confidential   : false,
  hdp            : false,
  sourceId       : 'SYNTHETIC-V1'
};


// -----------------------------------------------------------------------------
// BLOCK 7 — :Survey nodes  (6 surveys)
// -----------------------------------------------------------------------------
// acquisitionMethod added over draft schema — distinguishes survey technology.
// processingStatus tracks where data is in the processing workflow, relevant
// to Viridien's seismic processing and data management business.
// -----------------------------------------------------------------------------

MERGE (s1:Survey {surveyId: 'SRV-CNS-3D-1994-SHELL'})
SET s1 += {
  name               : 'Central North Sea Megamerge 3D 1994',
  type               : '3D',
  year               : 1994,
  basin              : 'CNS-UK',
  country            : 'United Kingdom',
  status             : 'complete',
  areaKm2            : 4200.0,
  acquisitionMethod  : 'towed-streamer',
  processingStatus   : 'final-migrated',
  inlineSpacingM     : 12.5,
  crosslineSpacingM  : 12.5,
  confidential       : false,
  sourceId           : 'NSTA-OPENDATA'
};

MERGE (s2:Survey {surveyId: 'SRV-CNS-4D-2018-HARBOUR'})
SET s2 += {
  name               : 'Buchan 4D Time-Lapse Survey 2018',
  type               : '4D',
  year               : 2018,
  basin              : 'CNS-UK',
  country            : 'United Kingdom',
  status             : 'complete',
  areaKm2            : 380.0,
  acquisitionMethod  : 'OBN',
  processingStatus   : 'final-migrated',
  inlineSpacingM     : 6.25,
  crosslineSpacingM  : 6.25,
  confidential       : false,
  sourceId           : 'NSTA-OPENDATA'
};

MERGE (s3:Survey {surveyId: 'SRV-BAR-3D-2010-EQUINOR'})
SET s3 += {
  name               : 'Snohvit Area 3D 2010',
  type               : '3D',
  year               : 2010,
  basin              : 'BAR-NOR',
  country            : 'Norway',
  status             : 'complete',
  areaKm2            : 2800.0,
  acquisitionMethod  : 'towed-streamer',
  processingStatus   : 'final-migrated',
  inlineSpacingM     : 12.5,
  crosslineSpacingM  : 12.5,
  confidential       : false,
  sourceId           : 'NPD-FACTPAGES'
};

MERGE (s4:Survey {surveyId: 'SRV-CAM-3D-2001-PBR'})
SET s4 += {
  name               : 'Roncador Deep 3D 2001',
  type               : '3D',
  year               : 2001,
  basin              : 'CAM-BRA',
  country            : 'Brazil',
  status             : 'complete',
  areaKm2            : 1950.0,
  acquisitionMethod  : 'towed-streamer',
  processingStatus   : 'final-migrated',
  inlineSpacingM     : 25.0,
  crosslineSpacingM  : 25.0,
  confidential       : false,
  sourceId           : 'SYNTHETIC-V1'
};

MERGE (s5:Survey {surveyId: 'SRV-PER-2D-2009-PXD'})
SET s5 += {
  name               : 'Midland Basin 2D Regional Grid 2009',
  type               : '2D',
  year               : 2009,
  basin              : 'PER-USA',
  country            : 'United States',
  status             : 'complete',
  areaKm2            : 12500.0,
  acquisitionMethod  : 'land-vibroseis',
  processingStatus   : 'final-migrated',
  inlineSpacingM     : null,
  crosslineSpacingM  : null,
  confidential       : false,
  sourceId           : 'SYNTHETIC-V1'
};

MERGE (s6:Survey {surveyId: 'SRV-ORA-3D-2019-TOT'})
SET s6 += {
  name               : 'Orange Basin Deep-Water 3D 2019',
  type               : '3D',
  year               : 2019,
  basin              : 'ORA-NAM',
  country            : 'Namibia',
  status             : 'complete',
  areaKm2            : 6800.0,
  acquisitionMethod  : 'towed-streamer',
  processingStatus   : 'final-migrated',
  inlineSpacingM     : 12.5,
  crosslineSpacingM  : 12.5,
  confidential       : false,
  sourceId           : 'SYNTHETIC-V1'
};


// =============================================================================
// End of 02_load_nodes.cypher
// Run 03_load_relationships.cypher next.
// =============================================================================
