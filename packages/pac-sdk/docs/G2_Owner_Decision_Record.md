# PAC-04 · Verbale di ratifica G2

**G0** PASSED · **G1** RATIFIED · **G2** RATIFIED / EXECUTION AUTHORIZED · WIP=1.

Prima della mutazione Git sono stati verificati con SHA256SUMS strict e inventario ricorsivo tutti i 153 artefatti negli undici pacchetti storici. R01 conserva SHA-256 `60f830ea6548e2ea1ebf40902bb14854c55e0303a404f83d98b19da8a781fc34`. Il retest congelato reca `READY_FOR_G2_ADJUDICATION` e `CLOSED_AT_CONTRACT / INDEPENDENTLY_VERIFIED` per FND-001..003. La ratifica deriva dalla dichiarazione del titolare, acquisita per canale conversazionale.

> Approvo esplicitamente le seguenti disposizioni G2:
>
> G2-1 — Contract baseline: Adozione formale di PAC-M1-CONTRACT-REV/1.0.1 come baseline contrattuale effettiva di PAC-04.
>
> G2-2 — Distribution name: Approvazione di pac-sdk come nome di distribuzione interno/provvisorio, senza autorizzazione alla pubblicazione.
>
> G2-3 — Workspace e Git: Autorizzazione 010.A: worktree esterno dedicato, branch feat/pac-m1-sdk, base 101407212f698ea493d4a93cd3e111800b52dda8, scrittura in packages/pac-sdk/, acquisizione verificata dei soli asset contrattuali necessari e commit locali. Nessun push o promozione.
>
> G2-4 — Legacy e workspace hygiene: Differimento di 010.B. Nessuna modifica al legacy, agli ambienti preesistenti o alle configurazioni operative.
>
> G2-5 — Implementazione M1: Autorizzazione G2 e PAC-04 come unica tranche implementativa M1, con sei checkpoint tecnici sequenziali, WIP=1, test incrementali e revisione indipendente finale. G2-INT, G3, M2, provider call e deployment restano esclusi.
>
> Approvo inoltre la Definition of Done M1 proposta. Produci un unico mandato /goal per Codex che formalizzi G2 e realizzi materialmente l'intero SDK M1 dopo la verifica delle precondizioni. Mantieni WIP=1, preserva le baseline e interrompi dopo il freeze del candidato implementativo pronto per la revisione indipendente di Antigravity. Nessun push, promozione, pubblicazione, G2-INT, G3 o M2.

| Disposizione | Effetto |
|---|---|
| G2-1 | Contract set `PAC-M1-CONTRACT-REV/1.0.1`, wire `1.0.0`, rules `mandate-rules/1.0.1`. |
| G2-2 · PAC-DEC-REQ-009.C | Approvato nome interno provvisorio `pac-sdk`. Disponibilità su registry e pubblicazione rimangono distinte e pendenti. |
| G2-3 · PAC-DEC-REQ-010.A | Approvato `/opt/pac-m1-sdk` su `feat/pac-m1-sdk` dalla base `101407212f698ea493d4a93cd3e111800b52dda8`. Src, test e prove persistenti limitati a `packages/pac-sdk/`. |
| G2-4 · PAC-DEC-REQ-010.B | Differita dal titolare la bonifica del legacy e dei file locali. |
| G2-5 | Autorizzata l'implementazione M1 e accettati DOD-01..17. |

Proiezione delle 45 scelte storiche per riferimento al registro PAC-03-ADJ: 17 approvate, 2 differite esplicitamente (008 a G4p/M2 e 010.B), 26 pendenti. Restano pendenti licenza, canale e policy advisory G3. Il custode V09, il provider pilota M2, egress e spesa rimangono riservati ai gate previsti. G2-INT è definito e resta da eseguire sul consumer effettivo prima di G3. Il mandato conclude alla readiness per review indipendente, con freeze locale.
