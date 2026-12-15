"""Read the hand-maintained RDF ontology and SHACL profile into application definitions.

product_ontology.ttl and product_shapes.ttl are the only ontology source. This module
parses them once per directory with rdflib and returns plain dictionaries for the
Pydantic models used by the workflow; it never writes files.
"""

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SH, SKOS, XSD

RDF_DIR = Path(__file__).parents[1] / "ontology" / "rdf"
ONTOLOGY_FILE = "product_ontology.ttl"
SHAPES_FILE = "product_shapes.ttl"
MEASUREMENT_TERMS = {
    "quantity_value": "QuantityValue",
    "quantity_kind": "QuantityKind",
    "unit": "Unit",
    "numeric_value": "numericValue",
    "has_unit": "hasUnit",
    "has_quantity_kind": "hasQuantityKind",
}
DIMENSIONS = {
    "mass": "siMass",
    "length": "siLength",
    "time": "siTime",
    "current": "siCurrent",
    "temperature": "siTemperature",
    "amount": "siAmount",
    "luminosity": "siLuminosity",
}


class OntologySource(NamedTuple):
    ontology: Graph
    shapes: Graph
    model: dict
    units: dict
    aliases: dict


def load_source(directory=None) -> OntologySource:
    ontology, shapes, model, units, aliases = _load(
        str(Path(directory) if directory is not None else RDF_DIR)
    )
    # Graphs and dictionaries are shared by the cache; callers get their own copies.
    return OntologySource(
        copy_graph(ontology),
        copy_graph(shapes),
        deepcopy(model),
        deepcopy(units),
        deepcopy(aliases),
    )


def copy_graph(graph):
    result = Graph()
    for prefix, namespace in graph.namespaces():
        result.bind(prefix, namespace)
    result += graph
    return result


@lru_cache
def _load(directory):
    ontology = Graph().parse(Path(directory) / ONTOLOGY_FILE, format="turtle")
    shapes = Graph().parse(Path(directory) / SHAPES_FILE, format="turtle")
    return (ontology, shapes, *_Reader(ontology, shapes).read())


class _Reader:
    def __init__(self, ontology, shapes):
        self.g, self.s = ontology, shapes
        roots = list(ontology.subjects(RDF.type, OWL.Ontology))
        if len(roots) != 1:
            raise ValueError(f"{ONTOLOGY_FILE} must declare exactly one owl:Ontology")
        self.namespace = str(roots[0])
        self.root = roots[0]
        self.op = Namespace(self.namespace)
        self.qk = self.namespace + "quantitykind/"
        self.unit = self.namespace + "unit/"
        self.src = self.namespace + "source/"
        self.field = self.namespace + "field/"
        self.lt = URIRef(self.namespace + "shacl/lessThan")

    def local(self, node, base=None):
        base = self.namespace if base is None else base
        if not isinstance(node, URIRef) or not str(node).startswith(base):
            raise ValueError(f"Expected a local IRI under {base}: {node}")
        return unquote(str(node)[len(base) :])

    def text(self, graph, node, predicate):
        value = graph.value(node, predicate)
        return None if value is None else str(value)

    def sources(self, node):
        return sorted(
            self.local(o, self.src) for o in self.g.objects(node, DCTERMS.source)
        )

    def read(self):
        model = {
            "namespace": self.namespace,
            "version": self.text(self.g, self.root, OWL.versionInfo),
            "sources": self.read_sources(),
            "measurement": self.read_measurement(),
        }
        self.profiles = self.read_profiles()
        model["entity_classes"] = self.read_entities()
        model["relations"] = self.read_relations(model["entity_classes"])
        fields = self.read_fields()
        model["classes"] = self.attach_fields(fields)
        model["properties"] = {key: f["property"] for key, f in fields.items()}
        model["classification_rules"] = self.read_rules(fields)
        model["comparisons"] = self.read_comparisons(fields)
        units = {
            "units": self.read_units(),
            "property_quantities": {
                key: f["property"]["quantity"]
                for key, f in fields.items()
                if f["property"]["kind"] == "quantity"
            },
            "quantity_definitions": self.read_quantities(),
        }
        aliases = {"aliases": {key: f["aliases"] for key, f in fields.items()}}
        return model, units, aliases

    def read_sources(self):
        return {
            self.local(node, self.src): {
                "title": self.text(self.g, node, DCTERMS.title),
                "version": self.text(self.g, node, OWL.versionInfo),
                "license": self.text(self.g, node, DCTERMS.license),
                "attribution": self.text(self.g, node, DCTERMS.creator),
                "usage": self.text(self.g, node, RDFS.comment),
            }
            for node in sorted(self.g.subjects(RDF.type, self.op.SourceRecord))
        }

    def read_measurement(self):
        result, sources = {}, set()
        for key, name in MEASUREMENT_TERMS.items():
            node = self.op[name]
            result[key] = {
                "name": name,
                "label": self.text(self.g, node, RDFS.label),
                "description": self.text(self.g, node, RDFS.comment),
            }
            sources.update(self.sources(node))
        return {"sources": sorted(sources), **result}

    def read_profiles(self):
        """Application classes from op:applicationClass on model and item classes."""
        found = {}
        for cls, code in self.g.subject_objects(self.op.applicationClass):
            ancestors = set(self.g.transitive_objects(cls, RDFS.subClassOf))
            if self.op.ProductModel in ancestors:
                kind = "model_class"
            elif self.op.ManufacturedItem in ancestors:
                kind = "item_class"
            else:
                raise ValueError(f"Application class is neither model nor item: {cls}")
            entry = found.setdefault(str(code), {})
            if kind in entry:
                raise ValueError(f"Duplicate {kind} for application class {code}")
            entry[kind] = cls
        profiles = {}
        for code, entry in found.items():
            if entry.keys() != {"model_class", "item_class"}:
                raise ValueError(
                    f"Application class {code} needs a model and an item class"
                )
            model_class = entry["model_class"]
            parents = [
                str(self.g.value(p, self.op.applicationClass))
                for p in self.g.objects(model_class, RDFS.subClassOf)
                if (p, self.op.applicationClass, None) in self.g
            ]
            if len(parents) > 1:
                raise ValueError(f"Application class {code} has several parents")
            profiles[code] = {
                "label": self.text(self.g, model_class, RDFS.label),
                "description": self.text(self.g, model_class, RDFS.comment),
                "parent": parents[0] if parents else None,
                "model_class": self.local(model_class),
                "item_class": self.local(entry["item_class"]),
            }
        return profiles

    def read_entities(self):
        excluded = {
            self.op.SourceRecord,
            *(self.op[n] for n in MEASUREMENT_TERMS.values()),
        }
        excluded |= {
            self.op[p[k]]
            for p in self.profiles.values()
            for k in ("model_class", "item_class")
        }
        return {
            self.local(cls): {
                "label": self.text(self.g, cls, RDFS.label),
                "description": self.text(self.g, cls, RDFS.comment),
                "parents": sorted(
                    self.local(p)
                    for p in self.g.objects(cls, RDFS.subClassOf)
                    if isinstance(p, URIRef)
                ),
                "sources": self.sources(cls),
            }
            for cls in sorted(self.g.subjects(RDF.type, OWL.Class))
            if isinstance(cls, URIRef) and cls not in excluded
        }

    def read_relations(self, entities):
        return {
            self.local(p): {
                "label": self.text(self.g, p, RDFS.label),
                "description": self.text(self.g, p, RDFS.comment),
                "domain": self.local(self.g.value(p, RDFS.domain)),
                "range": self.local(self.g.value(p, RDFS.range)),
                "sources": self.sources(p),
            }
            for p in sorted(self.g.subjects(RDF.type, OWL.ObjectProperty))
            if self.g.value(p, RDFS.range) is not None
            and self.local(self.g.value(p, RDFS.range)) in entities
        }

    def nested(self, field, path):
        """Constraint values on `path` inside the field's sh:node shapes."""
        values = {}
        for node in self.s.objects(field, SH.node):
            for prop in self.s.objects(node, SH.property):
                if self.s.value(prop, SH.path) == path:
                    for p, o in self.s.predicate_objects(prop):
                        values.setdefault(p, o)
        return values

    def read_fields(self):
        fields = {}
        for field in self.s.subjects(RDF.type, SH.PropertyShape):
            key = self.local(field, self.field)
            predicate = self.s.value(field, SH.path)
            quantity = self.g.value(predicate, RDFS.range) == self.op.QuantityValue
            prop = {
                "label": self.text(self.s, field, SH.name),
                "description": self.text(self.s, field, SH.description),
                "kind": "quantity" if quantity else "entity",
                "predicate": self.local(predicate),
                "domain": self.local(self.g.value(predicate, RDFS.domain)),
                "definition": {"type": "string"},
            }
            if quantity:
                kind = self.local(
                    self.g.value(predicate, self.op.quantityKind), self.qk
                )
                unit = self.local(
                    self.g.value(predicate, self.op.canonicalUnit), self.unit
                )
                value = self.nested(field, self.op.numericValue)
                checked = (
                    self.nested(field, self.op.hasUnit).get(SH.hasValue),
                    self.nested(field, self.op.hasQuantityKind).get(SH.hasValue),
                )
                if checked != (URIRef(self.unit + unit), URIRef(self.qk + kind)):
                    raise ValueError(
                        f"Field {key}: SHACL unit/quantity kind {checked} differs from "
                        f"op:canonicalUnit {unit} / op:quantityKind {kind} in {ONTOLOGY_FILE}"
                    )
                prop["quantity"] = kind
                prop["definition"] = {
                    "type": "integer"
                    if value.get(SH.datatype) == XSD.integer
                    else "number",
                    "canonical_unit": unit,
                    "units": sorted(
                        self.local(u, self.unit)
                        for u in self.s.objects(field, self.op.acceptedUnit)
                    ),
                }
                for name, constraint in (
                    ("minimum", SH.minInclusive),
                    ("maximum", SH.maxInclusive),
                ):
                    if constraint in value:
                        prop["definition"][name] = float(value[constraint])
            order = self.s.value(field, SH.order)
            fields[key] = {
                "node": field,
                "order": float(order) if order is not None else float("inf"),
                "required": int(self.s.value(field, SH.minCount) or 0) >= 1,
                "aliases": sorted(str(a) for a in self.s.objects(field, SKOS.altLabel)),
                "property": prop,
            }
        return dict(
            sorted(fields.items(), key=lambda item: (item[1]["order"], item[0]))
        )

    def owner(self, cls):
        """Application class code of a model class IRI."""
        code = self.g.value(cls, self.op.applicationClass)
        if code is None or self.profiles.get(str(code), {}).get(
            "model_class"
        ) != self.local(cls):
            raise ValueError(f"Not an application model class: {cls}")
        return str(code)

    def attach_fields(self, fields):
        by_node = {f["node"]: key for key, f in fields.items()}
        owners = {}
        for shape in self.s.subjects(RDF.type, SH.NodeShape):
            target = self.s.value(shape, SH.targetClass)
            if target is None or (target, self.op.applicationClass, None) not in self.g:
                continue
            code = self.owner(target)
            for field in self.s.objects(shape, SH.property):
                key = by_node.get(field)
                if key is None:
                    raise ValueError(f"{shape} must list named opfield: shapes")
                if key in owners:
                    raise ValueError(f"Field {key} belongs to several class shapes")
                owners[key] = code
        if fields.keys() - owners.keys():
            raise ValueError(
                f"Fields without a class shape: {sorted(fields.keys() - owners.keys())}"
            )
        classes = {}

        def visit(code):
            profile = dict(self.profiles[code])
            own = [k for k in fields if owners[k] == code]
            profile["required"] = [k for k in own if fields[k]["required"]]
            profile["optional"] = [k for k in own if not fields[k]["required"]]
            classes[code] = profile
            for child in sorted(
                c for c, p in self.profiles.items() if p["parent"] == code
            ):
                visit(child)

        for code in sorted(c for c, p in self.profiles.items() if p["parent"] is None):
            visit(code)
        self.owners = owners
        return classes

    def field_keys(self, fields, nodes):
        by_node = {f["node"]: key for key, f in fields.items()}
        keys = set()
        for node in nodes:
            if node not in by_node:
                raise ValueError(f"Unknown field in classification rule: {node}")
            keys.add(by_node[node])
        return [k for k in fields if k in keys]

    def read_rules(self, fields):
        rules = []
        for rule in self.s.subjects(RDF.type, self.op.ClassificationRule):
            refinements = {}
            for node in self.s.objects(rule, self.op.candidateRefinement):
                candidate = self.owner(self.s.value(node, self.op.candidateClass))
                refinements[candidate] = self.owner(
                    self.s.value(node, self.op.refinedClass)
                )
            minimum = self.s.value(rule, self.op.minimumMatches)
            rules.append(
                {
                    "product_class": self.owner(
                        self.s.value(rule, self.op.classifiesAs)
                    ),
                    "all_of": self.field_keys(
                        fields, self.s.objects(rule, self.op.allOf)
                    ),
                    "any_of": self.field_keys(
                        fields, self.s.objects(rule, self.op.anyOf)
                    ),
                    "minimum_matches": int(minimum) if minimum is not None else 0,
                    "none_of": self.field_keys(
                        fields, self.s.objects(rule, self.op.noneOf)
                    ),
                    "candidate_refinements": refinements,
                }
            )
        return sorted(rules, key=lambda r: r["product_class"])

    def read_comparisons(self, fields):
        by_predicate = {
            self.op[f["property"]["predicate"]]: k for k, f in fields.items()
        }
        comparisons = []
        for key, field in fields.items():
            for other in self.s.objects(field["node"], self.lt):
                if other not in by_predicate:
                    raise ValueError(
                        f"Field {key} compares with an unknown predicate: {other}"
                    )
                comparisons.append(
                    {
                        "product_class": self.owners[key],
                        "left": key,
                        "right": by_predicate[other],
                        "operator": "less_than",
                    }
                )
        return comparisons

    def read_units(self):
        units = {}
        for node in self.g.subjects(RDF.type, self.op.Unit):
            symbol = self.local(node, self.unit)
            if self.text(self.g, node, self.op.symbol) != symbol:
                raise ValueError(f"Unit {node} needs op:symbol {symbol!r}")
            units[symbol] = {
                "quantity": self.local(
                    self.g.value(node, self.op.measuresQuantityKind), self.qk
                ),
                "canonical": self.local(
                    self.g.value(node, self.op.conversionTargetUnit), self.unit
                ),
                "multiplier": float(self.g.value(node, self.op.conversionMultiplier)),
                "label": self.text(self.g, node, RDFS.label),
                "sources": self.sources(node),
            }
        return dict(sorted(units.items()))

    def read_quantities(self):
        return {
            self.local(node, self.qk): {
                "label": self.text(self.g, node, RDFS.label),
                "description": self.text(self.g, node, RDFS.comment),
                "dimension": {
                    name: int(self.g.value(node, self.op[term]))
                    for name, term in DIMENSIONS.items()
                    if self.g.value(node, self.op[term]) is not None
                },
                "sources": self.sources(node),
            }
            for node in sorted(self.g.subjects(RDF.type, self.op.QuantityKind))
        }
