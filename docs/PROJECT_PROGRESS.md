# Michel's Life Releases — distribución

**50% (4/8 hitos)** · 2026-12-09. Baseline of the distribution repository, distinct from app progress 53% (8/15).

Finite distribution acceptance route: official Windows v3.0.237 and preserved paired Android Direct v0.2.24, distinct from application development; exact provenance, independent delivery, owner/device acceptance and HEAD audit.

| Hito | Estado | Evidencia / límite |
| --- | --- | --- |
| D01 Validación de autorización, provenance y artefactos exactos Windows | Verificado | Publisher job 148230259302: isolated intent, exact source, installed visual/upgrade and package checks. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48283013829) |
| D02 Publicación estable Windows separada | Verificado | 2026-12-09T10:38:31Z; 9 public assets; neither draft nor prerelease. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/releases/tag/v3.0.237) |
| D03 Descarga y verificación independiente del Windows estable | Verificado | Job 148231079093: VERIFIED_WINDOWS_STABLE v3.0.237; nine downloaded hashes, exact source/native/upgrade. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48283245124) |
| D04 Conservación del canal Android Direct pareado | Verificado | 13 public assets; latest unchanged confirmed by independent Windows verifier and live API. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/releases/tag/v3.0.235-android-v0.2.24) · [evidencia 2](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48283245124) |
| D05 Reverificación independiente de la APK pareada, firma y descarga exactas | Pendiente | Current read verified metadata and Windows/paired-channel preservation, not fresh independent Android binary/signature verification.  |
| D06 Actualización/instalación Windows en equipo real del propietario | Pendiente | Hosted synthetic upgrade is not physical owner acceptance.  |
| D07 Instalación/actualización Android Direct en dispositivo real | Pendiente | Android development remains suspended; preserve existing stable and do not dispatch new Android work.  |
| D08 Atestación File Steward de HEAD de distribución verificada externamente | Pendiente | Existing reports do not contain AUDIT_PROOF.json; candidate producer does not certify its own success.  |

No new release, Android work or physical acceptance. Existing PR #34 remains separate. See [RELEASE_AUDIT_LOG](../RELEASE_AUDIT_LOG.md).
