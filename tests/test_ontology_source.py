"""The hand-maintained TTL files are the ontology source; editing them changes the model."""

import shutil

import pytest

from ontoproduct.services.mapping_service import PropertyAliases
from ontoproduct.services.ontology_service import OntologyService
from ontoproduct.services.ontology_source import RDF_DIR
from ontoproduct.services.product_ontology_service import ProductOntology


@pytest.fixture
def rdf_copy(tmp_path):
    for name in ("product_ontology.ttl", "product_shapes.ttl"):
        shutil.copy(RDF_DIR / name, tmp_path / name)
    return tmp_path


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_default_model_is_read_from_ttl():
    model = ProductOntology()
    assert model.ontology_graph is not None and model.shapes_graph is not None
    assert model.model.classes["BLDCMotor"].required == [
        "rated_voltage",
        "rated_power",
        "rated_speed",
    ]
    assert model.model.properties["rated_power"].definition.units == ["W", "kW"]
    assert model.units.catalog.units["kW"].multiplier == 1000.0
    assert model.model.comparisons[0].left == "inner_diameter"
    assert PropertyAliases().resolve("정격 회전수") == "rated_speed"
    assert OntologyService().definition == model.operational_definition()


def test_editing_ttl_changes_requiredness_and_aliases_without_generation(rdf_copy):
    shapes = rdf_copy / "product_shapes.ttl"
    edit(
        shapes,
        "    sh:path op:mass ;\n    sh:maxCount 1 ;",
        "    sh:path op:mass ;\n    sh:minCount 1 ; sh:maxCount 1 ;",
    )
    edit(shapes, '"질량"@ko ;', '"질량"@ko, "중량"@ko ;')
    model = ProductOntology(rdf_copy)
    assert model.model.classes["BLDCMotor"].required[-1] == "weight"
    assert model.model.classes["BLDCMotor"].optional == []
    assert PropertyAliases(rdf_copy).resolve("중량") == "weight"


def test_unit_mismatch_between_ontology_and_shapes_is_rejected(rdf_copy):
    edit(
        rdf_copy / "product_ontology.ttl",
        "op:canonicalUnit opunit:W .",
        "op:canonicalUnit opunit:kW .",
    )
    with pytest.raises(ValueError, match="rated_power"):
        ProductOntology(rdf_copy)


def test_field_outside_any_class_shape_is_rejected(rdf_copy):
    edit(
        rdf_copy / "product_shapes.ttl",
        "opfield:rated_speed, opfield:weight .",
        "opfield:rated_speed .",
    )
    with pytest.raises(ValueError, match="weight"):
        ProductOntology(rdf_copy)
