# Step 5: Clean up with rdflib
from rdflib import Graph, URIRef, RDFS, Literal, XSD, RDF

PROJECT = "idr"

g = Graph()

studies = Graph()
g.parse(f"{PROJECT}_samples.ttl")

knows_query = """
PREFIX ome: <http://www.openmicroscopy.org/Schemas/OME/2016-06#>
PREFIX annotation: <http://www.openmicroscopy.org/ns/default/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?studyURL ?studyID  WHERE {
    
    ?s rdfs:label ?label .
    FILTER(CONTAINS(?label, "idr"))  
    # Extract only the study part (idrXXXX)
    BIND(STRAFTER(?label, "idr") AS ?after)
    BIND(CONCAT("idr", SUBSTR(?after, 1, 4)) AS ?studyID)
    
    # Construct the full study URL
    BIND(URI(CONCAT("https://idr.openmicroscopy.org/study/", ?studyID, "")) AS ?studyURL)
}
"""

qres = g.query(knows_query)
for row in qres:
    studies.add(
        (
            row.studyURL,
            RDF.type,
            URIRef("http://www.openmicroscopy.org/Schemas/OME/2016-06#Study"),
        )
    )


knows_query = """
PREFIX ome: <http://www.openmicroscopy.org/Schemas/OME/2016-06#>
PREFIX annotation: <http://www.openmicroscopy.org/ns/default/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX dcterms: <http://purl.org/dc/terms/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?studyURL ?studyID ?annotation_prop ?value  WHERE {
    
    { ?s rdfs:label ?label .
        FILTER(CONTAINS(?label, "idr"))
        # Extract only the study part (idrXXXX)
        BIND(STRAFTER(?label, "idr") AS ?after)
    }
        UNION 
    {
        ?parent dcterms:hasPart* ?s .
        ?parent rdfs:label ?label .
        FILTER(CONTAINS(?label, "idr"))
        # Extract only the study part (idrXXXX)
        BIND(STRAFTER(?label, "idr") AS ?after)
    }
    ?s ?annotation_prop ?value .
    FILTER(CONTAINS(STR(?annotation_prop), "http://www.openmicroscopy.org/ns/default/"))
    FILTER(CONTAINS(?label, "idr"))
    
    # Extract only the study part (idrXXXX)
    BIND(STRAFTER(?label, "idr") AS ?after)
    BIND(CONCAT("idr", SUBSTR(?after, 1, 4)) AS ?studyID)
    
    # Construct the full study URL
    BIND(URI(CONCAT("https://idr.openmicroscopy.org/study/", ?studyID, "")) AS ?studyURL)
}
"""

qres = g.query(knows_query)
for row in qres:
    studies.add((row.studyURL, row.annotation_prop, row.value))
    g.add((row.studyURL, row.annotation_prop, row.value))
    studies.add(
        (
            row.studyURL,
            RDF.type,
            URIRef("http://www.openmicroscopy.org/Schemas/OME/2016-06#Study"),
        )
    )

other_annotations_query = """

PREFIX ome: <http://www.openmicroscopy.org/Schemas/OME/2016-06#>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
prefix dcterms: <http://purl.org/dc/terms/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT DISTINCT ?studyURL ?studyID ?key  ?label ?value WHERE {

    { ?s rdfs:label ?label .
        FILTER(CONTAINS(?label, "idr"))
        # Extract only the study part (idrXXXX)
        BIND(STRAFTER(?label, "idr") AS ?after)
    }
        UNION 
    {
        ?parent dcterms:hasPart* ?s .
        ?parent rdfs:label ?label .
        FILTER(CONTAINS(?label, "idr"))
        # Extract only the study part (idrXXXX)
        BIND(STRAFTER(?label, "idr") AS ?after)
    }
    
    # Extract only the study part (idrXXXX)
    BIND(STRAFTER(?label, "idr") AS ?after)
    BIND(CONCAT("idr", SUBSTR(?after, 1, 4)) AS ?studyID)
    
    # Construct the full study URL
    BIND(URI(CONCAT("https://idr.openmicroscopy.org/study/", ?studyID, "")) AS ?studyURL)

    ?s dcterms:hasPart ?annotation .
    ?annotation ome:Map ?s2 .
    ?s2 ome:Key ?key . 
    ?s2 ome:Value ?value . 
  }
  """
qres = g.query(other_annotations_query)
for row in qres:

    annotation_prop = URIRef(
        f"http://www.openmicroscopy.org/ns/default/{row.key.replace(' ', '')}"
    )

    if "PublicationTitle" in str(annotation_prop):
        studies.add((row.studyURL, RDFS.label, row.value))
        studies.add((row.studyURL, annotation_prop, row.value))

    elif "PMCID" in str(annotation_prop) or "PubMedID" in str(annotation_prop):
        # ID is in the first half
        studies.add((row.studyURL, annotation_prop, Literal(row.value.split(" ")[0])))

    elif "ReleaseDate" in str(annotation_prop):
        studies.add(
            (row.studyURL, annotation_prop, Literal(row.value, datatype=XSD.date))
        )
    else:
        studies.add((row.studyURL, annotation_prop, row.value))
    studies.add(
        (
            row.studyURL,
            RDF.type,
            URIRef("http://www.openmicroscopy.org/Schemas/OME/2016-06#Study"),
        )
    )
    g.add((row.studyURL, annotation_prop, row.value))


g.serialize(destination=f"{PROJECT}_samples_reserialized.ttl")
studies.serialize(destination=f"idr_studies_only_reserialized.ttl")
