# 03 제품 온톨로지 모델과 실행 방법

## 구축 범위

프로젝트가 직접 정의하고 관리하는 자체 제품 온톨로지다. 제품 모델, 물리 제조물, 제조사 개체를 구분하고 제품군별 속성 의미·관계·수치·단위·등록 제약을 정의한다. 범위는 현재 업무 제품군 Motor·BLDCMotor·Bearing이며 산업 전체를 모델링한 결과는 아니다.

**내재화(2026-10-07, 모델 버전 3.0.0).** 이전 버전은 IOF·GoodRelations·QUDT의 외부 URI를 상위 개념·관계·물리량·단위로 직접 연결했다. 지금은 필요한 개념만 `urn:ontoproduct:ontology:`(아래 `op:`) 아래 자체 정의로 가져왔고, 운영 온톨로지·제품 RDF·SHACL·Agent context에는 외부 업무 URI가 없다. 외부 자료는 설계 참고이며, 대응 관계는 [외부 개념 대응표](03_EXTERNAL_CONCORDANCE.md), 라이선스는 [제3자 고지](../THIRD_PARTY_NOTICES.md)에 있다. 외부 표준 vocabulary 중 유지한 것은 RDF, RDFS, OWL, XSD, SHACL, SKOS(`skos:altLabel` 동의어), Dublin Core Terms(`dcterms:`)뿐이다.

## 정의 파일과 단일 원본

온톨로지의 원본은 사람이 직접 고치는 Turtle 파일 두 개다. YAML 정의 파일은 없고, 생성 단계도 없다.

| 파일 | 단일 원본으로 관리하는 내용 |
| --- | --- |
| [product_ontology.ttl](../../src/ontoproduct/ontology/rdf/product_ontology.ttl) | **개념.** 출처 기록(`op:SourceRecord`), 측정 구조(QuantityValue 등), 단위(기호·이름·물리량·표준 단위 배율), 물리량 종류(이름·설명·SI 차원 지수 `op:siMass` 등), 개체 클래스·상위 개념, 관계, 제품군별 모델/물리 제품 클래스(`op:applicationClass`), 수치 속성의 의미(`op:quantityKind`, `op:canonicalUnit`) |
| [product_shapes.ttl](../../src/ontoproduct/ontology/rdf/product_shapes.ttl) | **등록 프로필.** 업무 필드(`opfield:<키>`: 이름·설명·표시 순서 `sh:order`·동의어 `skos:altLabel`·허용 단위 `op:acceptedUnit`), 클래스별 필드와 필수 여부(`sh:minCount 1`), 값 범위, 표준 단위·물리량 검사, 교차 비교(`opsh:lessThan`), 분류 규칙(`op:ClassificationRule`) |
| `example_motor.ttl`, `example_bearing.ttl` | fixture 제품을 RDF로 바꾼 **생성** 결과물. 빌드 스크립트가 다시 쓴다 |

앱은 [ontology_source.py](../../src/ontoproduct/services/ontology_source.py)가 rdflib로 두 파일을 읽어 기존 Python 객체(ProductSemanticDefinition·UnitCatalog·동의어)로 바꾼다. 파일은 디렉터리별로 한 번만 읽어 프로세스 안에 보관하므로, TTL을 고친 뒤에는 앱을 다시 시작한다. 기본 OntologyService의 업무 정의(`OntologyDefinition`)는 이 모델에서 투영한다. 업무 정규화와 RDF 변환은 같은 UnitService를 쓴다. 임의로 주입한 별도 ontology(`definition=`)는 Python 규칙만 쓰며 RDF 그래프가 없다.

표준 단위와 물리량 종류는 OWL(`op:canonicalUnit`, `op:quantityKind`: 의미)과 SHACL(`sh:hasValue`: 검사) 양쪽에 적는다. 두 값이 다르면 로더가 시작할 때 오류를 낸다. 필수 여부는 필드를 나열한 클래스 shape에 속하며, 하위 클래스는 `rdfs:subClassOf` 추론으로 상위 클래스의 필드를 물려받는다. 하위 클래스에서 필수를 선택으로 완화할 수는 없다.

로드할 때 다음을 검사한다: 알 수 없는 상위 클래스·순환 상속(다중 상속 포함), 알 수 없는 출처 식별자, 중복되거나 안전하지 않은 이름, 관계의 domain/range, 속성의 물리량·단위 일치, 사용 중인 단위·물리량의 이름·설명 누락, 그리고 정의 데이터 안의 외부 URL(`://`).

## 내부 URI 규칙

| 대상 | 형식 | 예 |
| --- | --- | --- |
| 클래스·관계·속성 | `op:<LocalName>` | `op:ProductModel`, `op:ratedPower` |
| 물리량 종류 | `op:quantitykind/<key>` | `opqk:power` |
| 단위 | `op:unit/<기호>` | `opunit:kW` |
| 출처 | `op:source/<출처>-<버전>` | `opsrc:qudt-3.5.2` |
| 업무 필드(SHACL) | `op:field/<JSON 키>` | `opfield:rated_power` |
| SHACL 매개변수 | `op:shacl/<이름>` | `opsh:lessThan` |

Turtle의 `opqk:`, `opunit:`, `opsrc:`, `opfield:`, `opsh:`는 모두 `urn:ontoproduct:ontology:` 아래 하위 namespace다.

## 개념과 관계

```mermaid
classDiagram
  ProductModel <|-- CatalogProductModel
  CatalogProductModel <|-- ElectricalPartModel
  ElectricalPartModel <|-- MotorModel
  MotorModel <|-- BLDCMotorModel
  CatalogProductModel <|-- MechanicalPartModel
  MechanicalPartModel <|-- BearingModel
  PhysicalArtifact <|-- ManufacturedItem
  BusinessEntity <|-- Manufacturer
  Manufacturer <|-- ManufacturerOrganization
  Organization <|-- ManufacturerOrganization
  ProductModel --> Manufacturer : hasManufacturer
  ManufacturedItem --> ProductModel : hasMakeAndModel
  BLDCMotorModel --> QuantityValue : ratedPower
  QuantityValue --> QuantityKind : hasQuantityKind
  QuantityValue --> Unit : hasUnit
```

- **제품 모델(`op:ProductModel`):** 카탈로그 사양. 앱의 Product/Motor 등 분류는 이 모델 계층에 대응한다. 개별 물리 제품이 아니다.
- **물리 제품(`op:ManufacturedItem` ⊑ `op:PhysicalArtifact`):** 명시적으로 식별된 개별 제품. 제품군별 모델 계층과 나란히 MotorItem 등으로 구성한다. 모델과 물리 제품은 disjoint다. 카탈로그 사양만으로 제품 개체의 존재·재고·제조 공정을 추론하지 않는다.
- **제조사(`op:Manufacturer` ⊑ `op:BusinessEntity`):** 문자열 값을 별도 개체로 투영하고 `op:hasManufacturer` 관계를 만든다. 이름은 label이며 법적 정식 명칭이나 전역 식별자가 아니다. 개체 URI는 레코드 안에서만 식별된다. 같은 이름이라고 `owl:sameAs`를 선언하거나 다른 레코드의 제조사를 합치지 않는다.
- **제조 조직(`op:ManufacturerOrganization` ⊑ Manufacturer, Organization):** 조직임이 별도로 확인될 때만 적용한다. 이름만으로 조직이라고 분류하지 않는다.
- **명시적 상위 타입:** 제품 RDF는 추론 없이도 질의할 수 있도록 상위 개체 타입을 함께 기록한다. 예: 제조사 노드는 `op:Manufacturer`와 `op:BusinessEntity`를 모두 가진다.
- **출처:** 각 개념은 `dcterms:source`로 로컬 출처 식별자를 가리킨다. 출처 노드(`op:SourceRecord`)는 제목·버전·SPDX 라이선스 이름·귀속을 문자열로 가진다. URL은 문서에서만 관리한다.

## 속성·물리량·업무 제약

| 업무 필드 | 의미 | 물리량 종류 | 표준 단위 | 현재 등록 정책 |
| --- | --- | --- | --- | --- |
| manufacturer | 모델을 생산하는 제조사의 이름 | 제조사 개체 관계 | 없음 | Motor 및 하위 모델 필수 |
| rated_voltage | 문서에 명시된 정격 전압 | electric_potential | V | BLDCMotor 필수, 0 이상 |
| rated_power | 문서에 명시된 정격 출력/전력 | power | W | BLDCMotor 필수, 0 이상; kW 허용 |
| rated_speed | 축의 시간당 회전수 | rotational_frequency | rpm | BLDCMotor 필수, 0 이상 |
| weight | 기존 필드 이름이지만 의미는 질량 | mass | kg | BLDCMotor 선택, 0 이상; g 허용 |
| inner_diameter | 베어링 내경 | length | mm | Bearing 필수, 0 이상 |
| outer_diameter | 베어링 외경 | length | mm | Bearing 필수, 0 이상; 내경보다 큼 |

`rated_power`를 입력 전력 또는 축 출력 중 하나로 임의 확정하지 않는다. weight를 힘(N)으로 해석하지 않는다. rpm은 회전 빈도이며 rad/s 값으로 바꾸지 않는다. 물리량의 SI 차원과 단위 배율은 product_ontology.ttl에서 관리한다. 변환은 UnitService가 그 배율로 수행한다.

수치 필드는 RDF의 `op:QuantityValue` 노드로 만든다. 0.6 kW는 아래처럼 변환되며 원문 값·근거는 별도 evidence 노드에 남는다.

```turtle
@prefix op: <urn:ontoproduct:ontology:> .
@prefix opqk: <urn:ontoproduct:ontology:quantitykind/> .
@prefix opunit: <urn:ontoproduct:ontology:unit/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<urn:ontoproduct:record:motor> op:ratedPower <urn:ontoproduct:record:motor:value:rated_power> .

<urn:ontoproduct:record:motor:value:rated_power> a op:QuantityValue ;
    op:numericValue 600.0 ;
    op:hasUnit opunit:W ;
    op:hasQuantityKind opqk:power .

opunit:kW a op:Unit ;
    rdfs:label "kilowatt" ;
    op:symbol "kW" ;
    op:measuresQuantityKind opqk:power ;
    op:conversionTargetUnit opunit:W ;
    op:conversionMultiplier 1000.0 .
```

목록에 없는 단위(예: hp)는 IRI를 추측하지 않고 문자열 그대로 기록한다. SHACL이 표준 단위 위반으로 보고한다.

OWL은 계층·domain/range·값 타입·모델과 물리 제품 구분을 표현한다. 필수 속성과 cardinality는 **폐쇄된 등록 데이터의 SHACL 제약**이다. 사양서에 정격 전압이 빠졌다고 현실의 모터에 전압이라는 성질이 없다는 뜻은 아니다.

## 확장 방법

### 데이터만 고치면 되는 경우

| 확장 | 수정할 곳 |
| --- | --- |
| 새 제품군(예: StepperMotor) | product_ontology.ttl에 모델 클래스(`op:StepperMotorModel`, 상위 모델 클래스의 `rdfs:subClassOf`)와 물리 제품 클래스(`op:StepperMotorItem`)를 같은 `op:applicationClass "StepperMotor"`로 추가 → 고유 필드가 있으면 product_shapes.ttl에 `sh:targetClass op:StepperMotorModel` 클래스 shape 추가 → 필요하면 분류 규칙 추가 |
| 기존 물리량의 새 속성(예: 축 지름) | product_ontology.ttl에 predicate(`rdfs:domain`, `rdfs:range op:QuantityValue`, `op:quantityKind`, `op:canonicalUnit`) 추가 → product_shapes.ttl에 `opfield:<키>` 필드(이름·설명·`sh:order`·동의어·허용 단위·같은 단위/물리량 검사·범위) 추가 → 클래스 shape의 `sh:property`에 나열 |
| 기존 물리량의 새 단위(예: mW) | product_ontology.ttl에 `opunit:mW`(symbol·label·물리량·표준 단위·배율·출처) 추가 → 필드의 `op:acceptedUnit`에 추가 |
| 새 물리량 종류(예: 토크) | product_ontology.ttl에 `opqk:<키>`(label·comment·SI 차원 지수·출처)와 표준 단위 추가 |
| 새 개체 상위 개념 | product_ontology.ttl에 `owl:Class`(label·comment·`rdfs:subClassOf`·출처) 추가 |
| 새 출처 | product_ontology.ttl에 `opsrc:<출처>-<버전> a op:SourceRecord`로 제목·버전·라이선스·귀속·사용 범위 추가. URL은 [제3자 고지](../THIRD_PARTY_NOTICES.md)와 [대응표](03_EXTERNAL_CONCORDANCE.md)에만 기록 |

수정 후 `uv run python scripts/build_product_ontology.py`로 fixture가 SHACL을 통과하는지 확인하고 테스트를 실행한다. TTL 자체는 생성하지 않는다.

### 코드 변경이 필요한 경우

- 수치·제조사 이외의 속성 종류(예: 여러 값, 범위값, 범주형 코드 목록). `SemanticProperty.kind`는 `entity`·`quantity` 두 가지이고 RDF 변환도 둘만 처리한다.
- 제조사 이외의 개체 관계 속성(예: 공급사). 현재 entity 속성은 range가 Manufacturer인 관계만 허용한다.
- `less_than` 이외의 교차 속성 비교. 비교는 product_shapes.ttl의 `op:LessThanConstraintComponent` 하나뿐이며 로더와 검증 매핑도 이것만 안다.
- 배율이 아닌 변환(예: 섭씨↔화씨처럼 오프셋이 있는 단위). UnitService는 곱셈 배율만 지원한다.
- 기존 ProductAttribute·NormalizedProduct·Agent 입출력 계약 변경.

## 코드 연결과 결과물

- `ProductOntology`: 의미 모델 검증, 업무 정의 생성, 데이터 기반 분류, LLM에 전달할 의미 context 생성. context에는 내부 개념·관계·측정 구조·물리량·단위·출처(제목·버전·라이선스)만 들어가며 URI가 없다.
- ExtractionAgent·OntologyAgent: 위 context를 전달한다. OntologyAgent 프롬프트는 3.0.0이다. 실제 모델 통신은 기존 주입 Protocol이다.
- `ontology_source.load_source()`: TTL 두 파일을 rdflib로 읽어 의미 모델·단위 카탈로그·동의어 사전을 만든다.
- `RdfOntologyService`: 제품 RDF 변환과 SHACL 실행. ontology/shapes 그래프는 읽어 둔 TTL의 사본을 돌려준다. 업무 schema와 Graph 출력 키를 바꾸지 않는다.
- `OntologyService.to_rdf(product, record_id=...)`, `OntologyService.validate_semantics(product)`: 같은 의미 모델·단위 서비스를 사용한 RDF 변환과 SHACL 결과 `{valid, issues, report}`.

파일은 [RDF 디렉터리](../../src/ontoproduct/ontology/rdf)에 있다.

- `product_ontology.ttl` (원본): 자체 OWL/RDFS 계층·관계·측정 구조·물리량 종류·단위·출처 기록.
- `product_shapes.ttl` (원본): 필드 정의·동의어·허용 단위, 필수값, 단일값, 제조사 개체/이름, 수치 타입·유한성·범위, 표준 단위, 물리량 종류, 모델/물리 제품 구분, 베어링 치수 비교, 분류 규칙.
- `example_motor.ttl`, `example_bearing.ttl`: 원문 근거·PDF/Excel 위치를 포함한 fixture의 RDF 변환.

null과 충돌 값은 숫자값으로 내보내지 않는다. 필수 충돌은 SHACL 누락 오류가 되며 후보값·출처는 별도 evidence 노드와 원래 속성 JSON에 남는다. 클래스 밖 속성도 evidence 기록에서 제거하지 않는다.

## 실행

```powershell
uv sync --locked
uv run python scripts/build_product_ontology.py
uv run pytest tests/test_ontology_source.py tests/test_ontology_internalization.py tests/test_product_semantic_model.py tests/test_rdf_product_ontology.py tests/test_real_document_graph.py -q
```

빌드 스크립트는 로컬 TTL·JSON만 읽는다. 원본 TTL을 불러 모터·베어링 fixture의 SHACL 준수 여부를 검증한 뒤 사례 TTL을 기록한다. 외부 모델 호출이나 DB 등록은 하지 않는다.

```python
from ontoproduct.services.ontology_service import OntologyService

ontology = OntologyService()
graph = ontology.to_rdf(normalized_product, record_id="catalog-001")
result = ontology.validate_semantics(normalized_product)
# 별도로 식별한 실제 제품과 조직이라는 사실이 있을 때만 지정한다.
graph = ontology.to_rdf(normalized_product, record_id="catalog-001",
                        item_id="serial-001", manufacturer_is_organization=True)
```

## 기존 데이터 이관

앱 데이터(`runtime/`)에는 RDF가 저장되어 있지 않다. 제품은 JSON으로 저장되고 RDF는 필요할 때 생성되므로 사용자 데이터 이관은 필요 없다. 저장소의 TTL 4개는 생성 스크립트로 다시 만들었다. 외부에서 이전 버전 RDF를 받아 둔 경우, 위 대응표로 외부 IRI를 내부 IRI로 바꿀 수 있지만 단위·물리량 노드 구조가 바뀌었으므로 원본 제품 JSON에서 다시 생성하는 것을 권장한다.

## 그래프로 보기

```powershell
uv run streamlit run app.py
```

앱의 **온톨로지 탐색** 메뉴(`/ontology`)에서 기존 클래스 상속·속성 표 아래의 **개념 관계와 제품 데이터**를 확인한다.

- **온톨로지 관계:** 선택 제품군 또는 전체 구조의 모델/물리 제품 계층, 제조사 관계, 자체 정의한 물리량·단위를 표시한다. 개념과 업무 관계는 `urn:ontoproduct:ontology:` 아래 내부 URI를 사용하며, 선의 이름은 실제 RDF 관계다.
- **제품 데이터 그래프:** SQLite에 저장된 등록 제품(`origin="REGISTRATION"`)을 선택한다. 제품→제조사, 제품→물리량 값→숫자·단위·물리량 종류의 관계를 표시한다. 등록 제품이 없으면 등록 안내를 표시한다.
- **근거 표시:** 파일·페이지·원문 근거 체크박스로 출처 노드까지 펼친다. 표에는 입력 속성 값과 RDF에서 표준 단위로 변환한 값을 함께 표시한다. 저장 제품의 입력 값은 저장된 속성 값이며 파싱 전 숫자를 별도로 복원하지 않는다.
- **데이터 확인:** 그래프 데이터와 원본 RDF를 펼치면 전체 triple 표, 표시된 노드·관계 JSON, Turtle 원문을 볼 수 있다. RDF/JSON 다운로드와 그래프 도구 모음의 PNG 다운로드·전체 화면을 사용할 수 있다.
- **사양 제약 검사:** 선택한 제품 그래프에 실제 SHACL 검증을 실행한다. DB 등록·수정과 LLM 호출은 하지 않는다.

화면의 관계 그래프는 RDF에서 주요 계층·관계·수치 구조를 선택해 보여 준다. OWL restriction 등 모든 triple을 시각적 노드로 펼치지는 않으며, 전체 데이터는 원본 RDF 표와 다운로드에 포함된다. 예제 TTL은 모델 검증용 산출물이며 앱 화면에서는 사용하지 않는다.

변환 코드는 `services/ontology_visualization.py`, 화면은 `views/ontology_graphs.py`, 검증은 `tests/test_ontology_visualization.py`에 있다.

```powershell
uv run pytest tests/test_ontology_visualization.py tests/test_phase3_ui.py::test_ontology_hierarchy_inherited_fields_and_real_unit_conversion -q
```

## 운영 연결과 검증 한계

기본 OntologyService와 실제 02/03 Agent는 이 모델을 사용한다. UI Real Validation과 RegistrationService의 승인 직전 재검증은 같은 `validate_registration_product`로 규칙·SHACL을 결합하며 내경≥외경을 차단한다. URI·빈 경로 비교·중복 오류 정책은 [SHACL 등록 검증 정책](04_SHACL_INTEGRATION_SPEC.md)에 있다. ValidationMock과 단독 `validate_product`는 기존 속성 규칙만 지원하며, semantic_model 없는 사용자 정의 ontology에도 임의의 기본 SHACL 모델을 주입하지 않는다. RDF 지속 DB 저장은 아직 지원하지 않는다.

외부 표준과의 상호운용(다른 QUDT·GoodRelations 기반 데이터와 바로 합치기)은 내재화로 기본 제공되지 않는다. 필요하면 대응표로 별도 정렬 그래프를 만든다. SHACL은 데이터 제약을 확인하며 원문 사실의 진실성이나 모든 물리적 타당성을 보장하지 않는다. 테스트 결과와 남은 통합 작업은 [인계 문서](02_03_IMPLEMENTATION_HANDOFF.md)를 따른다.
