Technical version: [README.md](../../README.md)

# GeoKnowledgeGraph, in plain English

GeoKnowledgeGraph connects public records about exploration for oil and gas on the Norwegian Continental Shelf (Norway's offshore area). It uses a knowledge graph (a database that stores things and how they connect). The project demonstrates ways to organise and explore real geoscience data (information about the Earth).

The data comes from the Norwegian Offshore Directorate FactPages under NLOD 2.0 (the Norwegian Licence for Open Government Data). The code is licensed under [MIT](../../LICENSE). The real data is a filtered and transformed extract of FactPages.

## What it connects

The saved dataset includes 2,015 wellbores (individual drilled holes), 598 production licences (permissions covering oil and gas activity), 137 formations (named rock units), 358 companies, 587 official discovery entries, 134 fields (oil or gas areas recorded by FactPages), and 3,179 seismic surveys (studies of the ground using sound waves). It covers the North Sea, Norwegian Sea and Barents Sea.

You can explore who drilled a well, which rocks it passed through, who held a share in a licence, and which recorded survey outlines contain its surface location. The project includes 20 prepared questions and [five findings](findings.md) from the saved data.

## Read the results with care

“Discovery” has two meanings here: a well with a reported oil or gas result, or an entry in the official discovery register. Those counts differ. Neither a successful well result nor a nearby well proves commercial success.

Survey outlines are available for only 654 of the 3,179 surveys. **No link does not mean no seismic coverage.** Distances compare surface locations, using converted coordinates; they do not show whether underground reservoirs connect.

An AI assistant can ask the live database questions through MCP (a connection standard for AI tools). Its answers include the database request used. In a recorded evaluation, GPT-6.1 Sol answered 50/52 questions correctly with requests it wrote itself. This was one model in one run, before later glossary and coordinate updates. Later replays are not a new blind evaluation. Treat this as a limited check, not a benchmark.

## Explore the documentation

- [Project overview](README.md): this page.
- [Changelog](changelog.md): what changed and when.
- [Findings](findings.md): five results and their limits.
- [Graph model](graph-schema.md): what the database stores and connects.
- [Glossary](glossary.md): meanings that affect the answers.
- [Data](data.md): sources, selection rules and licences.
- [OSDU export](osdu-export.md): a small export in a shared energy-data format.
- [Pipeline](pipeline.md): how the loading tools fit together.
- [Questions](queries.md): what the 20 prepared questions ask.
- [Schema folder](schema-folder.md): where to find the model documentation.
- [Notebooks](notebooks.md): an interactive way to explore results.

The technical README explains how to run the project. Its Quickstart resets its own database containers and stored data on every run. The separate demo contains invented geology and ownership, even where names are real.

[Plain-English index](README.md)
