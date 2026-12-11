# PAC SDK M1

SDK Python tipizzato per comporre e verificare mandati `engineering_mandate/1` offline. Il contratto effettivo è `PAC-M1-CONTRACT-REV/1.0.1`. La distribuzione `pac-sdk` è interna e richiede Python 3.11 o successivo. La matrice qualificata per questo candidato è CPython 3.11 e 3.12.

I prodotti di PAC sono dati con `authority="none"`. Il processo chiamante applica le proprie policy prima di qualunque uso privilegiato. Gli hash descrivono integrità e, con una specifica attesa e lo stesso bundle, corrispondenza al rendering deterministico.

[Fonti contrattuali](docs/Contract_Provenance_Manifest.json)

## Uso

```python
from pac_sdk import analyze_structure, compose, parse_spec_json, validate, validate_artifact

def prepare(raw: bytes) -> tuple[bytes, bytes]:
    spec = parse_spec_json(raw)
    analysis = analyze_structure(spec)
    if not validate(spec).valid:
        return analysis.canonical_json, b""
    artifact = compose(spec)
    check = validate_artifact(artifact.canonical_json, expected_spec=spec)
    if check.assurance == "expected_source":
        return analysis.canonical_json, artifact.canonical_json
    return check.canonical_json, b""
```

Per gli errori di forma o di chiamata, gestire `PromptOptimizerError` e registrare soltanto il suo DTO redatto. La reference integration in [examples/reference_consumer/run.py](examples/reference_consumer/run.py) mostra acquisizione bounded, esiti negativi e handoff a un receiver in memoria.

Le prove usano il package installato da wheel. [Build offline](tests/build_offline.sh) costruisce una wheel da sdist con un interprete di build che dispone di setuptools e wheel alle versioni fissate in `pyproject.toml`. [Qualificazione offline](tests/qualify_offline.sh) esegue smoke e suite con entrambi gli interpreti, a partire dai wheel locali per gli strumenti di test. Le procedure e gli hash del candidato sono richiamati nell'[evidenza PAC-04](docs/PAC-04_Implementation_Evidence.md).
