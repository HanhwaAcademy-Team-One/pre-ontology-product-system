"""RDF/OWL product modeling and offline SHACL validation.

The ontology and shapes graphs are the hand-maintained TTL source; this service only
converts products to RDF and validates them. The workflow JSON remains a model
specification. Physical items and identified organizations are added only when
explicitly supplied by the caller. Every business
concept, quantity kind and unit is a local IRI; only standard RDF/RDFS/OWL/XSD/SHACL,
SKOS and Dublin Core terms come from outside the project namespace.
"""

import json
from urllib.parse import quote

from pyshacl import validate
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SH

from ontoproduct.schemas.product import NormalizedProduct
from ontoproduct.services.evidence_service import evidence_candidates, is_conflict
from ontoproduct.services.ontology_source import copy_graph
from ontoproduct.services.product_ontology_service import ProductOntology


class RdfOntologyService:
    def __init__(self, model=None):
        self.model = model if model is not None else ProductOntology()
        namespace = self.model.model.namespace
        self.op = Namespace(namespace)
        self.qk = Namespace(namespace + "quantitykind/")
        self.unit = Namespace(namespace + "unit/")
        self.src = Namespace(namespace + "source/")
        terms = self.model.model.measurement
        self.quantity_value = self.op[terms.quantity_value.name]
        self.quantity_kind_class = self.op[terms.quantity_kind.name]
        self.unit_class = self.op[terms.unit.name]
        self.numeric_value = self.op[terms.numeric_value.name]
        self.has_unit = self.op[terms.has_unit.name]
        self.has_quantity_kind = self.op[terms.has_quantity_kind.name]

    def unit_uri(self, symbol):
        return URIRef(self.unit + quote(symbol, safe=""))

    def quantity_uri(self, key):
        return URIRef(self.qk + quote(key, safe=""))

    def source_uri(self, key):
        return URIRef(self.src + quote(key, safe=""))

    def entity_types(self, name):
        return [self.op[name], *(self.op[a] for a in self.model.entity_ancestors(name))]

    def _graph(self):
        graph = Graph()
        for prefix, uri in {
            "op": self.op,
            "opqk": self.qk,
            "opunit": self.unit,
            "opsrc": self.src,
            "sh": SH,
            "owl": OWL,
            "dcterms": DCTERMS,
        }.items():
            graph.bind(prefix, uri)
        return graph

    def _ancestors(self, code):
        profiles = self.model.model.classes
        if code not in profiles:
            raise ValueError(f"Unknown product semantic class: {code}")
        result = []
        while code is not None:
            result.append(code)
            code = profiles[code].parent
        return result

    def _properties(self, code):
        required, optional = {}, {}
        for current in reversed(self._ancestors(code)):
            profile = self.model.model.classes[current]
            for key in profile.required:
                optional.pop(key, None)
                required[key] = self.model.model.properties[key]
            for key in profile.optional:
                required.pop(key, None)
                optional[key] = self.model.model.properties[key]
        return required, optional

    def _source_graph(self, graph):
        if graph is None:
            raise ValueError(
                "RDF graphs require a product model read from the TTL source"
            )
        return copy_graph(graph)

    def ontology_graph(self):
        """A copy of product_ontology.ttl as loaded by the product model."""
        return self._source_graph(self.model.ontology_graph)

    def shapes_graph(self):
        """A copy of product_shapes.ttl as loaded by the product model."""
        return self._source_graph(self.model.shapes_graph)

    @staticmethod
    def record_uri(record_id):
        if not isinstance(record_id, str) or not record_id.strip():
            raise ValueError("record_id must be a nonempty explicit identifier")
        return URIRef("urn:ontoproduct:record:" + quote(record_id, safe=""))

    def _evidence(self, graph, product_node, key, attr):
        op = self.op
        evidence = URIRef(f"{product_node}:attribute:{quote(key, safe='')}")
        graph.add((product_node, op.attributeEvidence, evidence))
        graph.add((evidence, op.applicationField, Literal(key)))
        graph.add(
            (
                evidence,
                op.recordJSON,
                Literal(
                    json.dumps(
                        attr.model_dump(mode="json"),
                        ensure_ascii=False,
                        allow_nan=False,
                    )
                ),
            )
        )
        graph.add((evidence, op.hasConflict, Literal(is_conflict(attr))))
        for candidate in evidence_candidates(attr):
            node = BNode()
            graph.add((evidence, op.candidateEvidence, node))
            for field in (
                "value",
                "unit",
                "evidence",
                "source_file",
                "page",
                "confidence",
                "provenance",
            ):
                value = getattr(candidate, field)
                if value is not None:
                    graph.add((node, op[field], Literal(value)))
        return evidence

    def product_graph(
        self, product, *, record_id, item_id=None, manufacturer_is_organization=False
    ):
        if type(manufacturer_is_organization) is not bool:
            raise ValueError(
                "Organization status must be explicitly supplied as a boolean"
            )
        product = NormalizedProduct.model_validate(product)
        codes = self._ancestors(product.product_class)
        graph, op, node = self._graph(), self.op, self.record_uri(record_id)
        model = self.model.model
        for code in codes:
            graph.add((node, RDF.type, op[model.classes[code].model_class]))
        for cls in self.entity_types("ProductModel"):
            graph.add((node, RDF.type, cls))
        if product.product_name is not None:
            graph.add((node, RDFS.label, Literal(product.product_name)))
        required, optional = self._properties(product.product_class)
        supported = {**required, **optional}
        for key, attr in product.attributes.items():
            evidence = self._evidence(graph, node, key, attr)
            if key not in supported or attr.value is None:
                continue  # Preserve the complete record without inventing a value.
            prop = supported[key]
            target = URIRef(f"{node}:value:{quote(key, safe='')}")
            graph.add((node, op[prop.predicate], target))
            graph.add((target, op.attributeEvidence, evidence))
            if prop.kind == "entity":
                entity = (
                    "ManufacturerOrganization"
                    if manufacturer_is_organization
                    else model.relations[prop.predicate].range
                )
                for cls in self.entity_types(entity):
                    graph.add((target, RDF.type, cls))
                graph.add((target, RDFS.label, Literal(attr.value)))
            else:
                value, unit = attr.value, attr.unit
                try:
                    value, unit = self.model.units.normalize(
                        prop.definition, value, unit, property_name=key
                    )
                except ValueError:
                    pass  # Invalid types/units survive and fail validation.
                graph.add((target, RDF.type, self.quantity_value))
                graph.add((target, self.numeric_value, Literal(value)))
                if unit is not None:
                    # Unknown units stay literal so SHACL reports them instead of guessing an IRI.
                    unit_node = (
                        self.unit_uri(unit)
                        if unit in self.model.units.catalog.units
                        else Literal(unit)
                    )
                    graph.add((target, self.has_unit, unit_node))
                graph.add(
                    (target, self.has_quantity_kind, self.quantity_uri(prop.quantity))
                )
        if item_id is not None:
            if not isinstance(item_id, str) or not item_id.strip():
                raise ValueError("item_id must be a nonempty explicit identifier")
            item = URIRef("urn:ontoproduct:item:" + quote(item_id, safe=""))
            for code in codes:
                graph.add((item, RDF.type, op[model.classes[code].item_class]))
            for cls in self.entity_types("ManufacturedItem"):
                graph.add((item, RDF.type, cls))
            graph.add((item, op.hasMakeAndModel, node))
        return graph

    def validate_graph(self, graph):
        if not isinstance(graph, Graph):
            raise TypeError(
                "Pass an in-memory RDF graph; remote graph loading is not supported"
            )
        conforms, report, report_text = validate(
            graph,
            shacl_graph=self.shapes_graph(),
            ont_graph=self.ontology_graph(),
            inference="rdfs",
            inplace=False,
            do_owl_imports=False,
            advanced=False,
        )
        issues = []
        for result in report.subjects(RDF.type, SH.ValidationResult):
            issues.append(
                {
                    "focus_node": str(report.value(result, SH.focusNode)),
                    "path": str(report.value(result, SH.resultPath) or ""),
                    "message": str(report.value(result, SH.resultMessage) or ""),
                    "constraint": str(
                        report.value(result, SH.sourceConstraintComponent) or ""
                    ),
                }
            )
        return {"valid": bool(conforms), "issues": issues, "report": report_text}

    def validate_product(self, product, *, record_id="validation"):
        return self.validate_graph(self.product_graph(product, record_id=record_id))
