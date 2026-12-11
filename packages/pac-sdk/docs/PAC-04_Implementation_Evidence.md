# PAC-04 · Evidenza consolidata per la revisione indipendente

**G0** PASSED · **G1** RATIFIED · **G2** RATIFIED / EXECUTION AUTHORIZED.
**Candidato** `feat/pac-m1-sdk` in `/opt/pac-m1-sdk`, base `101407212f698ea493d4a93cd3e111800b52dda8`.
**Scope** `packages/pac-sdk/` · **Contratto** `PAC-M1-CONTRACT-REV/1.0.1`, wire `1.0.0`, rules `mandate-rules/1.0.1`.

[Verbale del titolare](G2_Owner_Decision_Record.md) · [Manifest delle fonti congelate](Contract_Provenance_Manifest.json). Il receipt locale `.qualification/CANDIDATE.json` collega i risultati di verifica al commit. `.qualification/SHA256SUMS` identifica gli artefatti qualificati e le relative evidenze.

## Checkpoint e Definition of Done

| Slice | Implementazione e prova riproducibile | Esito |
|---|---|---|
| 1 · Package | Subtree autonomo, backend setuptools dichiarato, `src/`, export controllato e `py.typed`. Prima sdist → wheel e installazione clean-room con origine fuori dal sorgente. | PASS · DOD-12/13 fondazione |
| 2 · Dominio e parser | `_json.py` applica quote a byte, token, chiavi, array, profondità e UTF-8 prima o durante il traversal bounded. `_domain.py` valida forma e dimensioni canoniche. `_models.py` produce valori a slot senza costruttore esterno, tuple annidate e DTO di errore statici. B01–B16, IB-01–10, SC-04–06, mutazioni annidate e sentinel di eccezione, log, path e chain. | PASS · DOD-05/09/10 |
| 3 · Composizione | `compose`, `pac-json/1`, `pac-frame/1`, provenance, digest e range half-open UTF-8, con postcondizioni e output bounded. I cinque golden congelati e IV-01 coincidono con gli attesi riprodotti indipendentemente. QG-META esercita MT-01–07 e confronta processi con hash seed, locale, fuso e CWD diversi. | PASS · DOD-01/03/07 |
| 4 · Verifica | `validate` e `analyze_structure` condividono forme, diagnostiche e dominio. `validate_artifact` ordina 1 → 2 → 3 → 4a → 4b → 4c → 5 → 6, distingue assurance, integrità e re-render e rifiuta il bundle 1.0.0 allo Stadio 3. Sei schemi risolti offline, A01–A12, SC-01–06, MV-01–05 e combinazioni, RT-SC-01–10, RT-MV-01–10. | PASS · DOD-02/03/05 |
| 5 · Consumer | [Reference Python](../examples/reference_consumer/run.py) usa soltanto gli export pubblici. Otto fixture SF e sei workflow nel consumer di riferimento in entrambe le versioni. Handoff locale dopo `expected_source`, con policy dell'host separata dall'artefatto. | PASS · DOD-04/15 |
| 6 · Qualificazione tecnica | Wheel installata fuori dal tree, con il solo SDK nei due venv runtime. Suite su wheel in venv test distinti, import graph e inventario coverage completi. Build e test offline e self-review del solo candidato. | PASS · DOD-06/08/11/12/13/14/16 |
| Preservazione | 15 file legacy tracciati, R01, 153 artefatti congelati e file locali verificati rispetto al preflight. `main`, indice canonico e riferimenti preesistenti preservati. La branch autorizzata è l'unico nuovo riferimento. | PASS · DOD-17 |

### Matrice e acceptance

| CPython | Smoke runtime-only | Suite sulla wheel | Verifiche schema |
|---|---|---|---|
| 3.11.13 | PASS | 163/163 | I payload emessi da 3.11 sono verificati da un processo Draft 2020-12 isolato su 3.12. |
| 3.12.16 | PASS | 163/163 | Stessa suite e stesso validatore schema offline. |

Sono 163 item di pytest per interprete, comprensivi di casi parametrizzati. Le due proprietà Hypothesis esercitano 50 esempi ciascuna. Le suite coprono unit, contract, integration, property, metamorphic, determinism, input avversari, sicurezza, regressione, packaging e reference acceptance. Copertura su **sette moduli effettivamente installati**, confrontati con l'inventario completo della wheel e del sorgente. **Line 778/792 (98,23%)**, **branch 258/270 (95,56%)**, zero linee escluse.

| AC | Prova | Esito |
|---|---|---|
| 01 | Handoff nominale, presenza e ordine di riferimenti, input e sezioni opzionali, SF01/05. | PASS |
| 02 | Inventario e risultato coerenti per spec, validazione negativa di scope e vincoli, SF02/03/05. | PASS |
| 03 | Golden byte-per-byte, rappresentazioni equivalenti in processi distinti e digest coincidenti fra interpreti. | PASS |
| 04 | Ranges UTF-8, preservation di clausole e framing, G07, IV-01, collisioni, combining e ZWJ. | PASS |
| 05 | Delivery, limiti raw/canonici, tipi stretti, aliasing e stop anticipato sugli ingressi invalidi. | PASS |
| 06 | Expected source, self-check, bundle incompatibile e re-render, A01–A12 e retest multi-violazione. | PASS |
| 07 | Istruzioni trattate come dati, sentinel sintetici, redazione, host policy e isolamento offline. | PASS |
| 08 | Import di tutti gli export dalla wheel, `py.typed`, dependency check e closure libera da provider e tooling. | PASS |

## Findings e self-review

- **PAC-02-REV-FND-001..005** e **PAC-03-REV-FND-001..003** verificati a livello implementativo da Codex tramite suite parser/redazione, schema, immutabilità, UTF-8, IV-01 e stadi artifact. Le aspettative risiedono nelle fixture acquisite. Nessun golden è stato calcolato dall'SDK sotto test.
- **PAC-02-REV-FND-006/007** e **PAC-03-REV-FND-005** hanno prova di wheel e reference consumer su ENV-B. La prova della Software Factory effettiva resta assegnata a G2-INT. **PAC-03-REV-FND-004** è coperto da IB-01–05 e MV-01–04, con ingresso spec wire-only. **PAC-03-REV-FND-006** resta il rischio di calibrazione dei cap sul workload reale prima di G3.
- **PAC-F01/F02 e PAC-REV-FND-001** sono intercettati nel candidato da wheel inventory e riconciliazione del denominatore. **PAC-F03/F04/F13** sono affrontati con API stateless, verifica delivery e output tutto-o-niente. I rischi legacy **PAC-F05..F11 e PAC-REV-FND-006/007/008/012/013** non sono trasferiti come dipendenze operative a M1. Zero UI, template eseguibili, persistenza, provider, lettura implicita di env/secret e deserializzazione eseguibile nel nuovo percorso. I record del legacy e i suoi difetti storici restano attribuiti al legacy.
- Self-review di bounded allocation, parser e scanner di framing, errori, import, serializzazione, digest e confine autorità. Audit hook fail-on-call nei test e namespace di rete distinto per build e qualifica. Gitleaks redatto sul nuovo perimetro con zero match. Python AST e compilazione, Ruff, Black e mypy strict disponibili ed eseguiti. La configurazione non esclude moduli runtime.
- Decisione tecnica reversibile per M1. Lo shape strict e i valori immutabili sono implementati con stdlib, con parità degli schemi verificata separatamente. La proposta Pydantic non era un obbligo di runtime. **Closure runtime** solo `pac-sdk` e stdlib. **Build** setuptools 68.2.2, wheel 0.41.2 da file del sistema verificati tramite RPM. **Test/dev** inventario in `.qualification/dependencies.json`, ruote strumenti ricostruite offline da membri verificati contro RECORD. `uv pip check --offline` verde sui venv. Advisory online e advisory DB locale `NOT_RUN`, perché nessun dataset offline verificabile o scanner advisory pertinente era disponibile. Questo controllo di consistenza non attesta assenza di vulnerabilità nelle dipendenze di build o test. La policy advisory di release resta a G3.
- L'hash e `authority="none"` non implementano autenticazione o autorizzazione. Il rischio di istruzioni avversarie e resa Bidi resta al consumer se visualizza o impiega i dati. Nessuna evidenza di readiness del consumer reale, di sicurezza contro codice Python arbitrario nello stesso processo o di prestazioni su mandati di produzione.

## Riproduzione e closeout

Dalla directory `packages/pac-sdk` in un export del commit esatto indicato nel receipt:

```bash
PAC_REVIEW_DIR=$(mktemp -d)
mkdir "$PAC_REVIEW_DIR/home"
unshare -n env -i HOME="$PAC_REVIEW_DIR/home" PATH=/usr/bin:/bin \
  bash tests/build_offline.sh "$PWD" "$PAC_REVIEW_BUILD_PY" "$PAC_REVIEW_UV" "$PAC_REVIEW_DIR/build"
unshare -n env -i HOME="$PAC_REVIEW_DIR/home" PATH=/usr/bin:/bin \
  bash tests/qualify_offline.sh "$PWD" "$PAC_REVIEW_DIR/build/dist/pac_sdk-1.0.1-py3-none-any.whl" \
  "$PAC_REVIEW_TOOL_WHEELS" "$PAC_REVIEW_UV" "$PAC_REVIEW_DIR/qualification"
(cd .qualification && sha256sum --strict -c SHA256SUMS)
```

`PAC_REVIEW_BUILD_PY` è il Python di build isolato con i due wheel di sistema indicati. `PAC_REVIEW_TOOL_WHEELS` contiene le sottodirectory `pure/` e `py312/` con le dipendenze di test verificate. Percorsi locali e digest sono nel receipt e nell'inventario. Si può usare il wheel qualificato direttamente in `.qualification/` per la seconda fase. `git diff 101407212f698ea493d4a93cd3e111800b52dda8..COMMIT -- packages/pac-sdk/` isola il diff per la revisione. Il manifest non è autoreferenziale.

**Knowledge PAC** `CANONICAL_SOURCE_EXTENDED` con SDK e contratto adottato. Nessun derivato LLMWiki o Project Source trovato nelle dipendenze e nei path PAC osservati. Dirty set derivati vuoto nel perimetro osservato, freshness Project Sources e T2–T5 `NOT_APPLICABLE`. Nessun refresh o mutazione di knowledge store.

**Limiti di qualifica.** `G2-INT = DEFINED / NOT_RUN`, `G3 = NOT_RUN`, M2 e V09 differiti. Push, promozione, pubblicazione e deployment a zero. La revisione indipendente implementativa resta da svolgere anche con la Definition of Done tecnica soddisfatta. Prossimo mandato suggerito `PAC-04-REV — Independent Implementation, Security & Packaging Review`.
