Technical version: [schema/glossary.md](../../schema/glossary.md)

# Words that affect the answers

These meanings describe this project's loaded knowledge graph (a database that stores things and their connections). The [question guide](queries.md) explains the numbered questions.

**Well and wellbore.** A “Well” record represents a wellbore (an individual drilled hole), including sidetracks (branches from a drilled hole). Exact names matter. Q8 excludes bores sharing the part of the name before the first space when looking for nearby discoveries.

**Discovery.** The well-result definition includes OIL, GAS, OIL/GAS, GAS/CONDENSATE and OIL/GAS/CONDENSATE. Condensate means a liquid associated with gas. An official discovery register entry is a separate kind of record. Q17 compares distinct loaded wells under the two definitions. Q18 counts loaded register entries, not the entire register.

**Company roles.** The drilling operator is the company that ran a well's drilling. The licence operator runs activity under a licence (permission covering oil and gas activity). A licensee holds a share in that licence. The field operator runs the field (an oil or gas area recorded by FactPages). These roles are separate. Drilling a well does not establish ownership or current responsibility. Companies stay separate under their recorded legal identities. Licence periods include their final day; no end date means current. The graph keeps no history of field operators.

**Area.** The database calls its North Sea, Norwegian Sea and Barents Sea areas “Basins”. They are the three main Norwegian Continental Shelf areas, not individual geological basins. Wells connect through licences to those areas.

**Formation and depth.** A formation is a named rock unit. Its top and base depths are measured along the wellbore from the kelly bushing (a reference point on drilling equipment). These are interpreted depths. If a formation repeats, the project keeps its first occurrence. Drilled order does not necessarily establish geological order. Oil or gas reported only for a larger rock group is not assigned to an individual formation.

**Survey outline.** A seismic survey studies the ground using sound waves. Its net outline marks the surveyed area excluding the turning area. A well links to a survey when its surface location falls inside that outline. Boundary points count as inside; points strictly inside holes in the outline count as outside. The check uses straight segments between recorded coordinates. **No link does not mean no seismic coverage.** A survey year may come from a planned date, so comparisons with drilling starts show only year order.

**Coordinates and distances.** Original positions use ED50 (a coordinate system). Q7 and Q8 use approximate positions converted to WGS 84 (another coordinate system). The conversion's stated accuracy is about 1 m; that does not establish source-position accuracy. Distances compare surface locations. Exactly 62.0° in the original latitude uses the northern conversion. Invented demo data has no converted positions.

**Data-quality checks.** Q14 reports eight checks:

1. A formation base deeper than the well's total measured length.
2. A formation top not above its base.
3. A well missing its drilling start date.
4. A well with no formation tops.
5. A survey with no year.
6. A well outside the expected Norwegian Continental Shelf location limits.
7. Drilling starting after the recorded completion date.
8. Duplicate wellbore names.

Each result should be zero or explained. These checks report source values; they do not repair them. The location check uses the original ED50 positions.

[Plain-English index](README.md)
