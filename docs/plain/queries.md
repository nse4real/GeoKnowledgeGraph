Technical version: [cypher/README.md](../../cypher/README.md)

# Questions you can ask

This folder holds the database scripts. They set up record rules and search aids, provide an invented demo, and hold 20 prepared questions about the real Norwegian Continental Shelf data. Neo4j (the database software) runs them.

A well here means a wellbore (an individual drilled hole). A formation is a named rock unit. A licence is permission covering oil and gas activity. A seismic survey studies the ground using sound waves. A field is an oil or gas area recorded by FactPages.

| Question | What it asks |
|---|---|
| Q1 | What share of wildcats (exploration wells looking for new discoveries) found oil or gas, by area and decade? |
| Q2 | Which formations most often have oil or gas reported in each area? |
| Q3 | How do drilling companies compare by wells drilled and discovery share? |
| Q4 | Which formations did one well pass through, and at what measured depths? |
| Q5 | At what depths do formations begin in each area? |
| Q6 | Which pairs of formations most often follow each other in drilled order? |
| Q7 | Which wells have surface locations within 25 km of a chosen well? |
| Q8 | Which dry Barents Sea wildcats are closest to a well with a discovery result? |
| Q9 | How many wells and discovery results belong to each licence? |
| Q10 | Which companies drilled wells on the same licence? |
| Q11 | What is the shortest permitted chain of connections between two companies? |
| Q12 | How do survey counts and reported areas vary by area, type and decade? |
| Q13 | Which companies report 4D surveys (repeated seismic studies over time), and did they also drill exploration wells? |
| Q14 | What do the eight recorded data-quality checks report? |
| Q15 | Which companies were responsible for one licence over time? |
| Q16 | Which companies held shares in the same licences during overlapping periods? |
| Q17 | How do well-result and official-register definitions of discovery compare? |
| Q18 | Which fields have the most loaded discovery register entries, who runs them now, and what is their earliest loaded discovery year? |
| Q19 | Which recorded survey outlines contain one well's surface location, and how do their years compare with the drilling start year? |
| Q20 | Which well locations fall inside the most distinct recorded 4D survey outlines? |

## What the answers mean

The well-result discovery definition includes OIL, GAS, OIL/GAS, GAS/CONDENSATE and OIL/GAS/CONDENSATE. Condensate means a liquid associated with gas. Official register entries are separate. Q17 compares distinct loaded wells under the two definitions; Q18 counts only loaded register entries. Discovery share does not measure commercial success.

Companies are separate legal entities under their recorded names. Drilling a well does not establish licence ownership. Partner periods include their final day. Field operators are current only, with no history.

Formation depths follow the drilled hole from a drilling-equipment reference point. Drilled order may differ from geological order; tied top depths are ordered by formation name as an approximation. Oil or gas reported only for a larger rock group is not assigned to a formation.

Distances use approximate surface positions converted from ED50 to WGS 84 (two coordinate systems). They do not establish underground connections or seismic coverage. Survey outlines are incomplete: **no link does not mean no seismic coverage**. Q20 counts recorded outline overlap, not complete coverage. Survey years can come from planned dates, so Q19 compares years only. Q14 reports issues without repairing them; see the [eight checks](glossary.md).

All 20 questions were verified using Neo4j 5.26 and the saved data in two fresh setup runs, with 20/20 passing each time. Q1–Q16 took about 3 s in total. The technical guide explains loading the real data and running questions in the database's browser interface. The separate demo scripts contain illustrative data.

[Plain-English index](README.md)
