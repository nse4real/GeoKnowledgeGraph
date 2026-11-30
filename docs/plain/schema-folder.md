Technical version: [schema/README.md](../../schema/README.md)

# The schema folder

A schema (the plan for what a database stores) explains the kinds of records and how they connect. The [plain-English model guide](graph-schema.md) explains the full model. Its [technical version](../../schema/graph_schema.md) includes a diagram, every stored detail, database rules and design decisions.

The folder overview introduces the three Norwegian Continental Shelf areas, production licences (permissions covering oil and gas activity), exploration wellbores (individual drilled holes), formations (named rock units), companies, seismic surveys (studies using sound waves) and the source record.

The connections show which area contains a licence, which licence contains a well, who drilled it and which formations it passed through. They also connect surveys to their area and reporting company. Formation depths belong to each well's connection to the formation, because depths differ between wells.

The area records are called “Basins” in the database, but they represent the North Sea, Norwegian Sea and Barents Sea main areas. The full model guide also covers official discoveries, fields, licence histories and survey outlines.

[Plain-English index](README.md)
